"""Offline checks for selecting and invoking one writer without using a real account."""
from pathlib import Path
from contextlib import nullcontext
from http.client import HTTPConnection
from io import BytesIO
import base64
import json
import re
import sys
import threading

import pytest
from docx import Document
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'web'), str(ROOT)]
import author
import server
import workbuddy


def sample(image=''):
    item = dict(heading='', text='介绍', image=image, caption='', url='')
    return dict(title='示例', summary='测试', sections={'b0': [item]}, notices=[])


@pytest.mark.parametrize('surrounding_text', [False, True])
def test_word_material_accepts_tables_in_place(tmp_path, surrounding_text):
    doc = Document()
    if surrounding_text:
        doc.add_paragraph('开场介绍')
    table = doc.add_table(rows=3, cols=2)
    table.cell(0, 0).merge(table.cell(0, 1)).text = '活动安排'
    table.cell(1, 0).text = '时间'
    table.cell(1, 1).paragraphs[0].add_run('14:00').bold = True
    table.cell(2, 0).text = '活动配图'
    image = BytesIO()
    Image.new('RGB', (12, 12), 'green').save(image, format='PNG')
    table.cell(2, 1).paragraphs[0].add_run().add_picture(BytesIO(image.getvalue()))
    if surrounding_text:
        doc.add_paragraph('报名说明')
    buf = BytesIO()
    doc.save(buf)
    file = dict(name='方案.docx', data=base64.b64encode(buf.getvalue()).decode())
    text, photos = author.collect(dict(template='lf1', files=[file]), tmp_path)
    assert text.count('活动安排') == 1 and '时间 | **14:00**' in text
    assert '活动配图 | 【内嵌图片 P1】' in text and set(photos) == {'P1'}
    if surrounding_text:
        assert text.index('开场介绍') < text.index('活动安排') < text.index('报名说明')


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    app = tmp_path / 'WorkBuddy.exe'
    app.touch()
    monkeypatch.setattr(workbuddy, 'desktop_path', lambda: app)
    monkeypatch.setattr(workbuddy, 'SKILL', tmp_path / 'skills/jygw-draft/SKILL.md')
    monkeypatch.setattr(workbuddy, 'INBOX', tmp_path / 'inbox')
    monkeypatch.setattr(workbuddy, '_pending', {})
    workbuddy.install()
    return app


def test_install_is_idempotent_and_preserves_user_changes(desktop):
    workbuddy.install()
    assert workbuddy.installed()
    assert workbuddy.INBOX.as_posix() in workbuddy.SKILL.read_text('utf-8')
    workbuddy.SKILL.write_text('user changes', encoding='utf-8')
    assert not workbuddy.installed()
    with pytest.raises(author.Problem, match='没有覆盖'):
        workbuddy.install()
    assert workbuddy.SKILL.read_text('utf-8') == 'user changes'


def test_writer_payload_and_structured_reply(monkeypatch, tmp_path, desktop):
    sheet = tmp_path / 'sheet.jpg'
    sheet.write_bytes(b'jpeg')
    shape = author.schema({'b0': []}, {'P1': {}})
    commands = []
    keys = []
    monkeypatch.setattr(workbuddy.subprocess, 'Popen', lambda args, **kw: commands.append(args))

    def receive(msg, **event):
        if 'desktop' not in event:
            return
        code, key = event['desktop']['code'], event['desktop']['key']
        assert re.fullmatch('[A-F0-9]{8}', code)
        keys.append(key)
        folder = workbuddy.INBOX / code
        assert {f.name for f in folder.iterdir()} == {'request.md', 'photos-1.jpg'}
        task = (folder / 'request.md').read_text('utf-8')
        assert all(s in task for s in ('测试材料', code, 'b0', 'photos-1.jpg'))
        assert key not in task and (folder / 'photos-1.jpg').read_bytes() == b'jpeg'
        assert not workbuddy.control(code, 'open') and not workbuddy.control(key, 'other')
        assert workbuddy.control(key, 'open')
        (folder / 'reply.json').write_text(json.dumps(dict(job=code, **sample('P1'))), encoding='utf-8-sig')

    assert workbuddy.write_workbuddy(tmp_path, '测试材料', shape, [sheet], notify=receive) == sample('P1')
    assert commands == [[str(desktop)]]
    assert not workbuddy.control(keys[0], 'cancel') and not list(workbuddy.INBOX.iterdir())


@pytest.mark.parametrize('action', ['cancel', 'timeout', 'disconnect'])
def test_interrupt_always_cleans_exchange(desktop, tmp_path, monkeypatch, action):
    def receive(msg, **event):
        if action == 'cancel':
            key = event['desktop']['key']
            assert workbuddy.control(key, 'cancel')
            assert not workbuddy.control(key, 'open')
        if action == 'disconnect':
            raise BrokenPipeError()

    if action == 'timeout':
        monkeypatch.setattr(workbuddy, 'TIMEOUT', 0)
    with pytest.raises(BrokenPipeError if action == 'disconnect' else author.Problem):
        workbuddy.write_workbuddy(tmp_path, '材料', author.schema({'b0': []}, {}), [], notify=receive)
    assert not list(workbuddy.INBOX.iterdir()) and not workbuddy._pending


def test_writer_rejects_errors_and_wrong_sections():
    shape = author.schema({'b0': []}, {})
    for bad in (sample('P99'), dict(sample(), sections={'b1': []}), {}):
        with pytest.raises(author.Problem, match='模块或配图'):
            workbuddy.decode_reply(json.dumps(dict(bad, job='A')).encode(), 'A', shape)
    with pytest.raises(author.Problem, match='任务码'):
        workbuddy.decode_reply(json.dumps(dict(job='B', **sample())).encode(), 'A', shape)
    with pytest.raises(author.Problem, match='有效 JSON'):
        workbuddy.decode_reply(b'invalid', 'A', shape)


def test_missing_byline_names_do_not_block_valid_reply():
    shape = author.schema({'b0': [], 'credit': ['核对', '署名', '文字、审核']}, {})
    raw = json.dumps(dict(job='A', **sample())).encode()
    assert workbuddy.decode_reply(raw, 'A', shape)['sections']['credit'] == []


@pytest.mark.parametrize('key', ['codex', 'workbuddy', None])
def test_routes_to_only_selected_writer(monkeypatch, key):
    calls = []
    def writer(engine):
        def invoke(*args, **kwargs):
            assert ('notify' in kwargs) == (engine == 'workbuddy')
            assert ('reply.json' in args[1]) == (engine == 'workbuddy')
            calls.append(engine)
            return sample()
        return invoke
    monkeypatch.setattr(server, 'write_workbuddy', writer('workbuddy'))
    monkeypatch.setattr(server, 'write', writer('codex'))
    def mock_save(plan, photos, notify, client):
        assert plan['title'] == '示例' and client.enter_result == 'fake'
        return 'https://xiumi.us/studio/v5#/paper/for/12345/cube/0'
    monkeypatch.setattr(server, 'save', mock_save)
    events = []
    data = dict(template='yl1', notes='测试', enabled=['b0'])
    if key is not None:
        data['agent'] = key
    server.stream_job(data, lambda msg, **event: events.append((msg, event)),
                      credentials=lambda: None, client_factory=lambda *a, **kw: nullcontext('fake'))
    assert calls == [key or 'codex']
    assert any(server.AGENTS[key or 'codex'] in msg for msg, _ in events)
    assert events[-1][1]['verified']


def test_no_fallback_when_workbuddy_fails(monkeypatch):
    def fail(*args, **kwargs):
        raise author.Problem('已取消等待')
    monkeypatch.setattr(server, 'write_workbuddy', fail)
    monkeypatch.setattr(server, 'write', lambda *a: pytest.fail('unexpected fallback'))
    data = dict(template='yl1', notes='测试', enabled=['b0'], agent='workbuddy')
    with pytest.raises(author.Problem, match='已取消等待'):
        server.stream_job(data, lambda *a, **kw: None, credentials=lambda: pytest.fail('unexpected save'))
    for bad in ['other.exe', None, [], {}]:
        with pytest.raises(author.Problem, match='请选择'):
            server.selected_agent(dict(agent=bad))


def test_saved_completion_keeps_link_without_reopening_or_duplicate_notices():
    class Draft:
        stage = '保存草稿'
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def login(self): pass
        def upload_images(self, doc): return {}
        def save_new_draft(self, data, source_id):
            return {'show_id': 12345}, data
        def reload_saved(self, ident):
            pytest.fail('The web flow must stop after obtaining the new draft ID')

    notes = ['未提供具体院友姓名，嘉宾介绍留空。', '未提供报名问卷，留空。',
             '材料未列明署名人员。', '请核实活动时间和地点。']
    events = []
    server.stream_job(dict(template='yl1', enabled=['b0','b2','b4','credit'], notes='测试', completion='saved'),
                      lambda msg, **kw: events.append(kw),
                      writer=lambda *args: dict(sample(), notices=notes),
                      client_factory=lambda *a, **kw: Draft(), credentials=lambda: None)
    assert next(e['plan'] for e in events if 'plan' in e)['notices'] == notes
    assert events[-1] == dict(saved='https://xiumi.us/studio/v5#/paper/for/12345/cube/0', created=True)


def test_desktop_stream_through_native_layout_with_simulated_save(desktop, monkeypatch):
    # Use real HTTP, document collection, temporary files, reply validation and native layout.
    # Simulate only the desktop's response, shared config and the remote Xiumi boundary.
    monkeypatch.setattr(server, 'codex_path', lambda: None)
    monkeypatch.setattr(server, 'credentials_path', lambda: desktop)
    monkeypatch.setattr(server.TEXTS, 'refresh', lambda **kw: server.TEXTS.default)
    monkeypatch.setattr(server, 'write', lambda *a: pytest.fail('unexpected Codex call'))
    link = 'https://xiumi.us/studio/v5#/paper/for/12345/cube/0'
    saved = []

    def fake_save(plan, photos, notify, client):
        assert client.enter_result == 'offline' and set(photos) == {'P1', 'P2'}
        saved.append(plan['title'])
        return link

    stream = server.stream_job
    monkeypatch.setattr(server, 'save', fake_save)
    monkeypatch.setattr(server, 'stream_job',
                        lambda *a, **kw: stream(*a, credentials=lambda: None,
                                                client_factory=lambda *a, **kw: nullcontext('offline'), **kw))
    doc = Document()
    doc.add_heading('色彩体验课', level=1)
    doc.add_paragraph('本期活动将举办红色主题展示。')
    buf = BytesIO()
    doc.save(buf)
    files = [dict(name='体验课方案.docx', data=base64.b64encode(buf.getvalue()).decode())]
    for color in ['blue', 'red']:
        buf = BytesIO()
        Image.new('RGB', (100, 100), color).save(buf, format='PNG')
        files.append(dict(name=color+'.png', data=base64.b64encode(buf.getvalue()).decode()))
    data = dict(template='pt1', notes='', enabled=['b0'], files=files,
                agent='workbuddy', workbuddyMode='desktop-skill-v1')
    with server.LocalServer(('127.0.0.1', 0), server.Handler) as app:
        worker = threading.Thread(target=app.handle_request, daemon=True)
        worker.start()
        http = HTTPConnection(*app.server_address, timeout=8)
        try:
            http.request('POST', '/generate', body=json.dumps(data), headers={
                'Host': server.ADDRESS, 'Origin': server.SITE, 'X-Local-Token': server.issue_ticket(),
                'Content-Type': 'application/json'})
            response = http.getresponse()
            assert response.status == 200
            events = []
            for line in response:
                e = json.loads(line)
                assert not e.get('error'), e
                events.append(e)
                if 'desktop' in e:
                    assert not saved
                    code = e['desktop']['code']
                    folder = workbuddy.INBOX / code
                    assert '本期活动将举办红色主题展示。' in (folder / 'request.md').read_text('utf-8')
                    result = dict(sample('P2'), job=code, title='色彩体验课预告')
                    result['sections']['b0'][0]['text'] = '色彩体验课将举办**红色主题展示**。'
                    (folder / 'reply.json').write_text(json.dumps(result), encoding='utf-8')
            preview = next(e for e in events if 'plan' in e)
            assert set(preview['previews']) == {'P2'}
            flow = preview['plan']['flow']
            assert any(row.get('ref') == 'P2' for row in flow)
            assert any(r['text'] == '红色主题展示' and r.get('style') for row in flow for r in row.get('runs', []))
            assert events[-1]['verified'] and events[-1]['saved'] == link
            assert saved == ['色彩体验课预告'] and not list(workbuddy.INBOX.iterdir())
        finally:
            http.close()
            worker.join(2)
