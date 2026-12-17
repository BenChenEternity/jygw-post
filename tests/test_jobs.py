from copy import deepcopy
from datetime import date, timedelta

from bs4 import BeautifulSoup
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
import pytest

from xiumi_writer.jobs import extract_time, filter_jobs, parse_jobs
from xiumi_writer.jobs_template import build_jobs_article, verify_jobs_content
from xiumi_writer.template import TemplateError


TODAY = date(2026, 9, 27)


def test_literal_sections_multiline_and_hidden_hyperlinks(tmp_path):
    doc = Document()
    doc.add_heading('文章总标题', level=1)
    doc.add_paragraph('国央企板块')
    p = doc.add_paragraph('1. 某公司 2027届宣讲会，9月26日 14:30')
    p.add_run('\n地点：学生活动中心')
    doc.add_paragraph('面向应届生。')
    p = doc.add_paragraph('2、第二家公司 ')
    link = OxmlElement('w:hyperlink')
    link.set(qn('r:id'), p.part.relate_to('https://example.com/job?a=1&b=2', RT.HYPERLINK, is_external=True))
    run = OxmlElement('w:r')
    text = OxmlElement('w:t'); text.text = '招聘详情'
    run.append(text); link.append(run); p._p.append(link)
    p = doc.add_paragraph('3. 第三家公司 ')
    for kind in ['begin', 'separate', 'end']:
        run = OxmlElement('w:r'); marker = OxmlElement('w:fldChar')
        marker.set(qn('w:fldCharType'), kind); run.append(marker); p._p.append(run)
        if kind == 'begin':
            # Word can split one field instruction into several nodes.
            for value in [' HYPER', 'LINK "https://example.org/hidden" \\h ']:
                run = OxmlElement('w:r'); node = OxmlElement('w:instrText'); node.text = value
                run.append(node); p._p.append(run)
        elif kind == 'separate':
            p.add_run('https://example.org/hidden')
    # A numbered notice ending in 板块 is an item, never a section header.
    doc.add_paragraph('4. 介绍第2板块')
    doc.add_heading('普通 H2 不改变所属板块', level=2)
    doc.add_paragraph('民营企业板块')
    doc.add_paragraph('（1）新条目 www.example.net/jobs')
    doc.add_paragraph('2. 仅提供联系邮箱 jobs@example.org')
    doc.add_paragraph('3. 网址https://example.com/new，其他说明')
    path = tmp_path / '汇总.docx'; doc.save(path)
    data = parse_jobs(path, TODAY)
    assert data['title'] == '汇聚 | 就业信息汇总 第x期'
    assert [s['name'] for s in data['sections']] == ['国央企板块', '民营企业板块']
    a, b = data['sections']
    assert len(a['items']) == 4
    assert '地点：学生活动中心 面向应届生。' in a['items'][0]['text']
    assert a['items'][0]['display_time'] == '2026-09-26 14:30'
    assert a['items'][1]['links'] == ['https://example.com/job?a=1&b=2']
    assert a['items'][2]['text'] == '第三家公司'
    assert a['items'][2]['links'] == ['https://example.org/hidden']
    assert '普通 H2' in a['items'][3]['text']
    assert b['items'][0]['links'] == ['https://www.example.net/jobs']
    assert 'example.net' not in b['items'][0]['text']
    assert b['items'][1]['links'] == []
    assert 'jobs@example.org' in b['items'][1]['text']
    assert b['items'][2]['links'] == ['https://example.com/new']
    assert b['items'][2]['text'] == '网址，其他说明'


@pytest.mark.parametrize('text,display', [
    ('某公司2027届招聘', '未提取到'),
    ('2027届校园宣讲会(9月26日10点30分地点)', '2026-09-26 10:30'),
    ('宣讲时间：9月23日（星期三）下午2:00', '2026-09-23 14:00'),
    ('报名2026年9月20日9:00至9月29日18:00', '截止 2026-09-29 18:00'),
    ('网申9月1日至10月20日', '截止 2026-10-20'),
    ('网申2026年9月16日至2027年3月7日', '截止 2027-03-07'),
    ('宣讲时间：9月25日14:00，报名截止9月30日', '2026-09-25 14:00'),
    ('官网报名截止:2026年9月24日12:00', '截止 2026-09-24 12:00'),
    ('招聘2026年9月—12月', '未提取到'),
    ('宣讲2026年2月30日', '未提取到'),
])
def test_dates_are_from_content_and_cohort_year_is_not_event_year(text, display):
    assert extract_time(text, TODAY)['display_time'] == display


@pytest.mark.parametrize('today', [TODAY, date(2026, 10, 31), date(2027, 1, 1)])
def test_filter_boundary_yesterday_unknown_and_reversible(today):
    doc = {'sections': [{'name': '测试板块', 'items': [
        {'number': 1, 'expires_on': (today - timedelta(days=2)).isoformat()},
        {'number': 2, 'expires_on': (today - timedelta(days=1)).isoformat()},
        {'number': 3, 'expires_on': today.isoformat()},
        {'number': 4, 'expires_on': (today + timedelta(days=1)).isoformat()},
        {'number': 5, 'expires_on': None}]}]}
    f = filter_jobs(doc, today)
    assert [i['number'] for i in f['sections'][0]['items']] == [1, 2, 3]
    assert [i['source_number'] for i in f['sections'][0]['items']] == [3, 4, 5]
    assert f['filtered_count'] == 2
    assert len(filter_jobs(doc)['sections'][0]['items']) == 5
    assert len(doc['sections'][0]['items']) == 5


def test_selected_cutoff_and_keywords_combine_without_losing_source_items():
    doc = {'sections': [{'name': '测试板块', 'items': [
        {'number': 10, 'expires_on': '2026-10-30', 'text': '国防相关招聘'},
        {'number': 20, 'expires_on': '2026-10-31', 'text': '普通招聘'},
        {'number': 30, 'expires_on': None, 'text': '军工企业招聘'},
        {'number': 40, 'expires_on': None, 'text': '普通招聘'},
        {'number': 50, 'expires_on': '2026-11-01', 'text': '未来招聘'}]}]}
    before = deepcopy(doc)
    preview = filter_jobs(doc, date(2026, 10, 31), ['国防', '军工'])
    assert [i['source_number'] for i in preview['sections'][0]['items']] == [20, 40, 50]
    assert preview['filtered_count'] == 2
    assert preview['date_filtered_count'] == preview['keyword_filtered_count'] == 1
    assert preview['cutoff_date'] == '2026-10-31'
    assert preview['filter_keywords'] == ['国防', '军工']
    earlier = filter_jobs(doc, date(2026, 10, 30))
    assert len(earlier['sections'][0]['items']) == 5
    later = filter_jobs(doc, date(2026, 11, 1))
    assert [i['source_number'] for i in later['sections'][0]['items']] == [30, 40, 50]
    text_only = filter_jobs(doc, keywords=['国防', '军工'])
    assert [i['source_number'] for i in text_only['sections'][0]['items']] == [20, 40, 50]
    assert text_only['date_filtered_count'] == 0
    assert doc == before


def test_keyword_matching_is_literal_case_insensitive_and_can_be_cleared():
    doc = {'sections': [{'name': '测试板块', 'items': [
        {'number': 1, 'text': 'C++ 开发岗位'},
        {'number': 2, 'text': 'Campus 招聘'},
        {'number': 3, 'text': '普通企业', 'links': ['https://example.org/Campus']},
        {'number': 4, 'text': 'C语言开发岗位'}]}]}
    preview = filter_jobs(doc, keywords=[' C++ ', 'campus', '', 'CAMPUS'])
    assert [i['source_number'] for i in preview['sections'][0]['items']] == [3, 4]
    assert preview['filter_keywords'] == ['C++', 'campus']
    assert len(filter_jobs(doc, keywords=[])['sections'][0]['items']) == 4


def _template():
    def text(html):
        return {'txt1': {'type': 'text', 'text': html, 'style': {'fontSize': '16px'}}}
    heading = {'col1': {'type': 'container', 'items': [
        {'shape': {'type': 'code-snippet-module', 'codeSnippet': '<i>decoration</i>'}},
        text('<p><b>板块名称</b></p>')], 'style': {'backgroundColor': 'blue'}}}
    return {'title': '模板', 'cubes': [{'pages': [{'layers': [{'comps': {'items': [
        text('<p>前言</p>'), heading,
        text('<ol><li><p>推文信息1 <a href="https://test/">点此前往</a></p></li></ol>'),
        text('<p>落款</p>')]} }]}]}]}


def test_native_rows_decorations_order_font_and_link_are_preserved():
    template = _template(); before = deepcopy(template)
    doc = {'title': '汇总', 'sections': [
        {'name': '国央企板块', 'items': [
            {'number': 4, 'text': '企业 A & B', 'links': ['https://example.com/?a=1&b=2']},
            {'number': 7, 'text': '无链接企业', 'links': []}]},
        {'name': '已过滤板块', 'items': []},
        {'name': '科研板块', 'items': [{'number': 1, 'text': '研究院', 'links': []}]}]}
    article = build_jobs_article(template, doc)
    assert article['title'] == '汇聚 | 就业信息汇总 第x期'
    rows = article['cubes'][0]['pages'][0]['layers'][0]['comps']['items']
    assert len(rows) == 6  # Introduction, two (heading + one list) pairs, footer.
    assert rows[0] == before['cubes'][0]['pages'][0]['layers'][0]['comps']['items'][0]
    assert rows[-1] == before['cubes'][0]['pages'][0]['layers'][0]['comps']['items'][-1]
    assert rows[1]['col1']['style'] == {'backgroundColor': 'blue'}
    assert rows[1]['col1']['items'][0] == before['cubes'][0]['pages'][0]['layers'][0]['comps']['items'][1]['col1']['items'][0]
    soup = BeautifulSoup(rows[2]['txt1']['text'], 'html.parser')
    assert [li.get_text() for li in soup.ol.find_all('li', recursive=False)] == [
        '企业 A & B\xa0\xa0点此前往', '无链接企业']
    assert soup.ol.get('start', '1') == '1'
    assert all(not li.has_attr('value') for li in soup.ol.find_all('li'))
    assert soup.a['href'] == 'https://example.com/?a=1&b=2'
    assert 'font-size:14px' in soup.p['style']
    assert 'color:rgb(62,62,62)' in soup.p['style']
    assert BeautifulSoup(rows[4]['txt1']['text'], 'html.parser').get_text() == '研究院'
    assert verify_jobs_content(article, doc) == {'information_count': 3, 'link_count': 1,
                                              'information_block_count': 2, 'automatic_numbering': True}
    assert template == before
    rows[2]['txt1']['text'] = rows[2]['txt1']['text'].replace('example.com', 'bad.example')
    with pytest.raises(ValueError, match='链接不符'):
        verify_jobs_content(article, doc)


def test_all_notices_share_one_automatic_list_per_section():
    items = [{'number': 20 + i, 'text': f'招聘条目{i}', 'links': []} for i in range(8)]
    document = {'title': '汇总', 'sections': [{'name': '国央企板块', 'items': items}]}
    article = build_jobs_article(_template(), document)
    rows = article['cubes'][0]['pages'][0]['layers'][0]['comps']['items']
    assert len(rows) == 4
    soup = BeautifulSoup(rows[2]['txt1']['text'], 'html.parser')
    assert len(soup.find_all('ol')) == 1
    assert len(soup.ol.find_all('li', recursive=False)) == 8
    assert not any(li.get_text().startswith(str(i['number']) + '.') for li, i in zip(soup.ol.find_all('li'), items))
    assert verify_jobs_content(article, document)['automatic_numbering'] is True
    # Editing a list entry never requires adjusting number attributes or text.
    soup.ol.find('li').decompose()
    assert len(soup.ol.find_all('li', recursive=False)) == 7
    assert all(not li.has_attr('value') for li in soup.ol.find_all('li'))


def test_ambiguous_and_empty_templates_fail_before_creating_drafts():
    doc = {'title': '汇总', 'sections': []}
    with pytest.raises(ValueError, match='没有可发布'):
        build_jobs_article(_template(), doc)
    template = _template()
    rows = template['cubes'][0]['pages'][0]['layers'][0]['comps']['items']
    rows.append(deepcopy(rows[1]))
    with pytest.raises(TemplateError):
        build_jobs_article(template, doc)


def test_workflow_template_urls_are_independent(tmp_path, monkeypatch):
    from xiumi_writer import config
    monkeypatch.setattr(config, 'settings_path', lambda: tmp_path / 'settings.json')
    config.save_template_url('https://article/')
    config.save_template_url(' https://jobs/ ', 'job_template_url')
    assert config.load_template_url() == 'https://article/'
    assert config.load_template_url('job_template_url') == 'https://jobs/'
    config.save_template_url('', 'job_template_url')
    assert config.load_template_url() == 'https://article/'


def test_preview_numbers_restart_per_section_after_filtering():
    doc = {'sections': [{'name': '甲板块', 'items': [
        {'number': 10, 'expires_on': '2026-09-25'},
        {'number': 20, 'expires_on': None},
        {'number': 30, 'expires_on': None}]},
        {'name': '乙板块', 'items': [{'number': 99, 'expires_on': None}]}]}
    filtered = filter_jobs(doc, TODAY)
    assert [[i['number'] for i in s['items']] for s in filtered['sections']] == [[1, 2], [1]]
    assert [[i['source_number'] for i in s['items']] for s in filtered['sections']] == [[20, 30], [99]]
    unfiltered = filter_jobs(doc)
    assert [[i['number'] for i in s['items']] for s in unfiltered['sections']] == [[1, 2, 3], [1]]
    assert doc['sections'][0]['items'][1]['number'] == 20


def test_url_removal_preserves_email_and_sanitizes_adjacent_word_label(tmp_path):
    doc = Document()
    doc.add_paragraph('国央企板块')
    doc.add_paragraph('1. 招聘，邮箱:xjzp@xj.cee-group.cn https://campus.51job.com/xjzp2027;')
    doc.add_paragraph('2. 联系邮箱 jobs@example.org，公司网址 https://example.org/')
    p = doc.add_paragraph('3. 华数招聘 ')
    field = OxmlElement('w:fldSimple')
    field.set(qn('w:instr'), 'HYPERLINK "https://wasu.hotjob.cn;内推:"')
    run = OxmlElement('w:r'); text = OxmlElement('w:t')
    text.text = 'https://wasu.hotjob.cn;内推:'
    run.append(text); field.append(run); p._p.append(field)
    doc.add_paragraph('4. 带参数的网址 https://example.org/jobs;type=campus?a=1&b=2')
    doc.add_paragraph('5. 参数包含邮箱 https://example.org/jobs?contact=jobs@example.org')
    path = tmp_path / 'urls.docx'; doc.save(path)
    items = parse_jobs(path, TODAY)['sections'][0]['items']
    assert 'xjzp@xj.cee-group.cn' in items[0]['text']
    assert items[0]['links'] == ['https://campus.51job.com/xjzp2027']
    assert 'jobs@example.org' in items[1]['text']
    assert items[1]['links'] == ['https://example.org/']
    assert items[2]['links'] == ['https://wasu.hotjob.cn']
    assert items[3]['links'] == ['https://example.org/jobs;type=campus?a=1&b=2']
    assert items[4]['links'] == ['https://example.org/jobs?contact=jobs@example.org']
    assert items[4]['text'] == '参数包含邮箱'
