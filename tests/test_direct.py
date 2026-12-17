"""No live credentials, Codex calls or Xiumi operations for the direct connection tests."""
from http.client import HTTPConnection
import json
from pathlib import Path
import shutil
import subprocess
import sys
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'web'))
import server
import register_link


@pytest.fixture
def service(monkeypatch, tmp_path):
    monkeypatch.setattr(server, 'codex_path', lambda: 'test')
    account = tmp_path / 'test-account'
    account.touch()
    monkeypatch.setattr(server, 'credentials_path', lambda: account)
    monkeypatch.setattr(server.TEXTS, 'refresh', lambda **kw: server.TEXTS.default)
    monkeypatch.setattr(server, 'TICKETS', {})
    jobs = []

    def fake_job(data, emit, config):
        jobs.append((data, config))
        emit('已保存', saved='https://xiumi.us/studio/v5#/paper/for/12345/cube/0', verified=True)

    monkeypatch.setattr(server, 'stream_job', fake_job)
    with server.LocalServer(('127.0.0.1', 0), server.Handler) as app:
        thread = threading.Thread(target=app.serve_forever, args=(0.05,), daemon=True)
        thread.start()

        def send(path, method='GET', origin=server.SITE, data=None, **headers):
            connection = HTTPConnection(*app.server_address, timeout=5)
            connection.request(method, path, headers={
                'Host': server.ADDRESS, 'Origin': origin, 'X-Jygw-Client': 'direct-v1',
                'Content-Type': 'application/json', **headers
            }, body=json.dumps(data or {'notes': '测试', 'rules': '测试规则'}) if method == 'POST' else None)
            r = connection.getresponse()
            data = r.read()
            connection.close()
            return r.status, r.headers, data

        try:
            yield send, jobs
        finally:
            app.shutdown()
            thread.join(2)


def test_only_official_origin_gets_one_time_write(service):
    send, jobs = service
    for origin in ('null', 'https://example.org', server.SITE + '.example.org'):
        status, headers, _ = send('/connect', origin=origin)
        assert status == 403 and 'Access-Control-Allow-Origin' not in headers
    assert send('/connect', Host='example.org')[0] == 403
    assert send('/connect', **{'X-Jygw-Client': ''})[0] == 403
    assert 'Access-Control-Allow-Origin' not in send('/')[1]
    assert 'Access-Control-Allow-Origin' not in send('/fixed')[1]
    status, headers, raw = send('/connect')
    ticket = json.loads(raw)['ticket']
    assert status == 200 and headers['Access-Control-Allow-Origin'] == server.SITE
    assert ticket != server.TOKEN
    auth = {'X-Local-Token': ticket}
    assert send('/generate', 'POST', origin='null', **auth)[0] == 403
    assert send('/generate', 'POST', **{'X-Local-Token': server.TOKEN})[0] == 403
    assert jobs == []
    status, headers, raw = send('/generate', 'POST', **auth)
    assert status == 200 and headers['Access-Control-Allow-Origin'] == server.SITE
    assert json.loads(raw.splitlines()[-1])['verified']
    assert send('/generate', 'POST', **auth)[0] == 403
    assert len(jobs) == 1 and jobs[0][0]['notes'] == '测试' and jobs[0][1]['rules'] == '测试规则'
    expired = server.issue_ticket()
    server.TICKETS[expired] = 0
    assert send('/generate', 'POST', **{'X-Local-Token': expired})[0] == 403
    assert send('/generate', 'POST', origin=server.ORIGIN, **{'X-Local-Token': server.TOKEN})[0] == 200


def test_preflight_and_busy_guard(service):
    send, jobs = service
    for path, method in [('/connect', 'GET'), ('/generate', 'POST'),
                         ('/desktop/open', 'POST'), ('/desktop/cancel', 'POST')]:
        request = {'Access-Control-Request-Method': method, 'Access-Control-Request-Private-Network': 'true'}
        status, headers, _ = send(path, 'OPTIONS', **request)
        assert status == 204 and headers['Access-Control-Allow-Origin'] == server.SITE
        assert headers['Access-Control-Allow-Private-Network'] == 'true'
        assert send(path, 'OPTIONS', origin='null', **request)[0] == 403
    with server.LOCK:
        _, _, msg = send('/generate', 'POST', **{'X-Local-Token': server.issue_ticket()})
        assert json.loads(msg)['error']
    assert jobs == []


def test_desktop_requires_current_client_and_separate_control_key(service, monkeypatch):
    send, jobs = service
    monkeypatch.setattr(server.workbuddy, 'desktop_path', lambda: 'WorkBuddy.exe')
    monkeypatch.setattr(server.workbuddy, 'installed', lambda: True)
    info = json.loads(send('/connect')[2])
    assert info['workbuddyMode'] == 'desktop-skill-v1' and info['workbuddySkill']
    data = dict(agent='workbuddy')
    raw = send('/generate', 'POST', data=data, **{'X-Local-Token': info['ticket']})[2]
    assert json.loads(raw.splitlines()[-1])['error'] and not jobs
    data['workbuddyMode'] = info['workbuddyMode']
    send('/generate', 'POST', data=data, **{'X-Local-Token': server.issue_ticket()})
    assert len(jobs) == 1 and jobs[0][0] == data
    stop = threading.Event()
    monkeypatch.setattr(server.workbuddy, '_pending', {'secret': stop})
    auth = {'X-Local-Token': 'secret'}
    assert send('/desktop/cancel', 'POST', origin='null', **auth)[0] == 403
    assert send('/desktop/open', 'POST', **{'X-Local-Token': server.issue_ticket()})[0] == 403
    assert not stop.is_set()
    assert send('/desktop/cancel', 'POST', **auth)[0] == 200 and stop.is_set()
    assert send('/desktop/cancel', 'POST', **auth)[0] == 403


def test_web_action_and_fixed_startup_command(monkeypatch, tmp_path):
    html = server.render(server.TEXTS.default)
    assert '生成到秀米' in html and 'jygw-post://start' in html
    assert '复制口令并打开 WorkBuddy' in html and '登录 WorkBuddy.cmd' not in html
    assert all(w not in html for w in ('生成任务包', '下载 ZIP', 'buildTask(', 'createTransfer(', 'codex://'))
    exe = tmp_path / '.venv/Scripts/pythonw.exe'
    exe.parent.mkdir(parents=True)
    exe.touch()
    monkeypatch.setattr(register_link, 'ROOT', tmp_path)
    cmd = register_link.handler_command()
    assert 'pythonw.exe' in cmd and '--on-demand' in cmd and '%' not in cmd
    if shutil.which('node'):
        subprocess.run(['node', str(ROOT / 'tests/direct.cjs'), '--stdin'], input=html.encode('utf-8'), check=True)
