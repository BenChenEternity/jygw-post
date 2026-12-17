from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import time

import pytest
from bs4 import BeautifulSoup

from xiumi_writer.link_check import (apply_link_result, check_links, collect_links,
                                     link_state, page_problem, prepare_publication)
from xiumi_writer.jobs_template import information_list_html


def document():
    return {'sections': [{'name': '招聘板块', 'items': [
        {'number': 1, 'link_row_id': '0:0', 'text': '招聘甲', 'links': ['https://good/', 'https://bad/']},
        {'number': 2, 'link_row_id': '0:1', 'text': '招聘乙', 'links': ['https://good/']},
        {'number': 3, 'link_row_id': '0:2', 'text': '招聘丙', 'links': []}]}]}


def test_all_links_checked_any_failure_omits_whole_row_without_deleting_information():
    doc = document()
    assert collect_links(doc) == ['https://good/', 'https://bad/']
    with pytest.raises(ValueError, match='尚未完成'):
        prepare_publication(doc)
    assert apply_link_result(doc, 'https://good/', {'ok': True, 'reason': '正常'}) == ['0:0', '0:1']
    assert link_state(doc['sections'][0]['items'][0])[0] == 'pending'
    assert collect_links(doc, pending_only=True) == ['https://bad/']
    apply_link_result(doc, 'https://bad/', {'ok': False, 'reason': 'HTTP 404'})
    before = deepcopy(doc)
    published = prepare_publication(doc)
    items = published['sections'][0]['items']
    assert items[0]['links'] == []
    assert items[0]['text'] == '招聘甲' and items[0]['number'] == 1
    assert items[0]['source_links'] == ['https://good/', 'https://bad/']
    assert items[1]['links'] == ['https://good/']
    assert published['links_omitted_rows'] == 1
    assert prepare_publication(published) == published  # Preparation is idempotent.
    assert doc == before
    soup = BeautifulSoup(information_list_html(doc['sections'][0]), 'html.parser')
    rows = soup.find_all('li')
    assert rows[0].get_text() == '招聘甲' and rows[0].find('a') is None
    assert rows[1].a['href'] == 'https://good/'
    assert rows[2].get_text() == '招聘丙'
    assert not any(row.has_attr('value') for row in rows)


@pytest.mark.parametrize('title,text,url,expected', [
    ('404 Not Found', 'missing', 'https://host/job', '不存在'),
    ('提示', '该内容已被发布者删除', 'https://mp.weixin.qq.com/s/a', '删除'),
    ('Just a moment...', 'challenge', 'https://host/', '安全验证'),
    ('环境异常', '当前环境异常，完成验证后即可继续访问。', 'https://mp.weixin.qq.com/', '安全验证'),
    ('账号登录', '请输入用户名和密码', 'https://host/auth/login?next=/job', '登录'),
    ('账号登录', '请输入用户名和密码', 'https://host/user/login.aspx?next=/job', '登录'),
    ('404个岗位招聘', '招聘说明中讨论404错误，点击登录查看我的投递。', 'https://host/job', None),
    ('企业招聘', '正常招聘内容 ' * 400 + '文章已被删除', 'https://host/job', None),
])
def test_soft_error_screens_without_flagging_normal_articles(title, text, url, expected):
    reason = page_problem(title, text, url)
    assert reason is None if expected is None else expected in reason


@pytest.fixture
def server():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_HEAD(self):
            self.do_GET(head=True)

        def do_GET(self, head=False):
            if self.path == '/slow':
                time.sleep(3)
            if self.path == '/redirect':
                self.send_response(302)
                self.send_header('Location', '/good')
                self.end_headers()
                return
            if self.path == '/redirect404':
                self.send_response(302)
                self.send_header('Location', '/404')
                self.end_headers()
                return
            status = int(self.path[1:]) if self.path in ('/404', '/403') else 200
            content = '<title>招聘信息</title><body>招聘工程师</body>'
            if self.path == '/deleted':
                content = '<title>提示</title><body>原文已被发布者删除</body>'
            elif self.path == '/challenge':
                content = '<title>安全验证</title><body>请完成安全验证</body>'
            elif self.path == '/js-deleted':
                content = '<body>loading<script>setTimeout(()=>document.body.innerText="该内容无法查看",200)</script></body>'
            self.send_response(status)
            self.send_header('Content-Type', 'application/octet-stream' if self.path == '/download' else 'text/html; charset=utf-8')
            if self.path == '/download':
                self.send_header('Content-Disposition', 'attachment; filename="jobs.txt"')
            self.end_headers()
            if not head:
                try:
                    self.wfile.write(content.encode('utf-8'))
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass

    httpd = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f'http://127.0.0.1:{httpd.server_port}'
    httpd.shutdown()
    httpd.server_close()
    thread.join(timeout=2)


def test_actual_browser_status_redirect_soft_errors_download_timeout(server):
    paths = ['/good', '/redirect', '/404', '/redirect404', '/403', '/deleted', '/challenge',
             '/js-deleted', '/download', '/slow']
    urls = [server + path for path in paths]
    results = {}
    check_links(urls + [urls[0]], lambda url, result: results.setdefault(url, result), timeout=1.5)
    assert len(results) == len(urls)
    for path in ('/good', '/redirect', '/download'):
        assert results[server + path]['ok'], (path, results[server + path])
    assert results[server + '/redirect']['final_url'].endswith('/good')
    for path in ('/404', '/redirect404', '/403', '/deleted', '/challenge', '/js-deleted', '/slow'):
        assert results[server + path]['ok'] is False, path
    assert results[server + '/redirect404']['status_code'] == 404
    assert '超时' in results[server + '/slow']['reason']
    assert all(result['checked_at'] for result in results.values())


def test_cancel_running_browser_check(server):
    cancel = threading.Event()
    results = {}
    errors = []

    def run():
        try:
            check_links([server + '/slow'] * 2, lambda url, result: results.update({url: result}), cancel=cancel)
        except Exception as exc:
            errors.append(exc)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    time.sleep(.8)
    cancel.set()
    thread.join(timeout=8)
    assert not thread.is_alive()
    assert not results and not errors
