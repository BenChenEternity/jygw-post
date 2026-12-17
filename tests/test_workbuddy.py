"""Offline checks for selecting and invoking one writer without using a real account."""
from pathlib import Path
from contextlib import nullcontext
from io import BytesIO
import base64
import json
import re
import sys

import pytest
from docx import Document
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'studio'), str(ROOT)]
import author
import drafting
import workbuddy


class LoggedIn(nullcontext):
    def login(self):
        pass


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
    monkeypatch.setattr(workbuddy, 'INBOX', tmp_path / 'inbox')
    monkeypatch.setattr(workbuddy, 'start', lambda phrase: dict(copied=True, opened=True))
    return app


def test_writer_payload_and_structured_reply(tmp_path, desktop):
    sheet = tmp_path / 'sheet.jpg'
    sheet.write_bytes(b'jpeg')
    shape = author.schema({'b0': []}, {'P1': {}})
    with workbuddy.exchange('测试材料', shape, [sheet]) as (code, reply):
        assert re.fullmatch('[A-F0-9]{8}', code)
        folder = workbuddy.INBOX / code
        assert {f.name for f in folder.iterdir()} == {'request.md', 'photos-1.jpg'}
        task = (folder / 'request.md').read_text('utf-8')
        assert all(s in task for s in ('测试材料', code, 'b0', 'photos-1.jpg', '修改'))
        assert (folder / 'photos-1.jpg').read_bytes() == b'jpeg'
        assert workbuddy.read_reply(reply, code) is None
        reply.write_text(json.dumps(dict(job=code, **sample('P1'))), encoding='utf-8-sig')
        assert workbuddy.decode_reply(workbuddy.read_reply(reply, code), code, shape) == sample('P1')
    assert not list(workbuddy.INBOX.iterdir())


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


def test_no_fallback_when_workbuddy_fails(monkeypatch, desktop):
    def fail(phrase):
        raise author.Problem('已停止发送')
    monkeypatch.setattr(workbuddy, 'start', fail)
    monkeypatch.setattr(drafting, 'write', lambda *a: pytest.fail('unexpected fallback'))
    data = dict(template='yl1', notes='测试', enabled=['b0'], agent='workbuddy')
    with pytest.raises(author.Problem, match='停止发送'):
        drafting.Workspace().generate(data, lambda *a, **kw: None, None)
    assert not list(workbuddy.INBOX.iterdir())
    for bad in ['other.exe', None, [], {}]:
        with pytest.raises(author.Problem, match='请选择'):
            drafting.selected_agent(dict(agent=bad))


def test_desktop_revisions_and_explicit_publish(desktop, monkeypatch):
    saved = []
    link = 'https://xiumi.us/studio/v5#/paper/for/12345/cube/0'
    def emit(*a, **kw): pass
    def no_login(**kw): pytest.fail('must not login before publish')
    monkeypatch.setattr(drafting, 'XiumiBrowser', no_login)
    monkeypatch.setattr(drafting, 'write', lambda *a: pytest.fail('unexpected Codex call'))
    space = drafting.Workspace()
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
                agent='workbuddy',completion='saved')
    result = space.generate(data, emit, None)
    code = result['desktop']['code']
    assert result['desktop'] == {'code': code, 'copied': True, 'opened': True}
    path = workbuddy.INBOX / code / 'reply.json'
    assert '本期活动将举办红色主题展示。' in (path.parent/'request.md').read_text('utf-8')
    ref = dict(template='pt1', key=result['key'], version=0)
    assert space.action('refresh', ref, emit) == {}
    assert space.action('recopy', ref, emit) == {'desktop': result['desktop']}
    with pytest.raises(author.Problem):
        space.action('publish', ref, emit)
    def change(title, photo):
        reply = dict(sample(photo), job=code, title=title)
        reply['sections']['b0'][0]['text'] = '色彩体验课将举办**主题展示**。'
        path.write_text(json.dumps(reply), encoding='utf-8')
    change('初稿', 'P1')
    first = space.action('recopy', ref, emit)
    assert first['version'] == 1 and set(first['previews']) == {'P1'}
    ref['version'] = 1
    change('修订稿', 'P2')
    second = space.action('publish', ref, emit)
    assert second['version'] == 2 and set(second['previews']) == {'P2'}
    assert second['plan']['title'] == '修订稿' and not saved
    ref['version'] = 2
    path.write_text('{', encoding='utf8')
    with pytest.raises(author.Problem):
        space.action('publish', ref, emit)
    change('修订稿', 'P2')
    class Client(LoggedIn):
        def upload_images(self, doc):
            return {row['path']: 'https://img.xiumi.us/test' for row in doc['blocks']}
        def save_new_draft(self, data, source):
            saved.append(data['title'])
            self.paper = data
            return dict(show_id=12345), data
        def reload_saved(self, ident):
            assert int(ident) == 12345
            return self.paper
    monkeypatch.setattr(drafting, 'XiumiBrowser', lambda **kw: Client())
    for _ in range(2):
        assert space.action('publish', ref, emit) == {'saved': link, 'verified': True}
    assert saved == ['修订稿'] and not path.exists()
    space.close()


def test_codex_generates_only_local_preview(monkeypatch):
    monkeypatch.setattr(drafting, 'write', lambda *a: sample())
    monkeypatch.setattr(drafting, 'XiumiBrowser', lambda **kw: pytest.fail('unexpected Xiumi call'))
    space = drafting.Workspace()
    data = dict(template='yl1', notes='测试', enabled=['b0'], agent='codex')
    result = space.generate(data, lambda m: None, None)
    assert result['version'] == 1 and result['plan']['title'] == '示例'
    space.close()


def test_clipboard_retry_preserves_task_and_skips_launch_on_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(workbuddy, 'INBOX', tmp_path / 'inbox')
    monkeypatch.setattr(workbuddy.sys, '_MEIPASS', str(tmp_path), raising=False)
    (tmp_path / 'host').mkdir()
    (tmp_path / 'host/JygwWindow.exe').touch()
    sent, opened = [], []

    def copy(cmd, **options):
        assert cmd[1:] == ['--copy-workbuddy']
        sent.append(options['input'])
        return workbuddy.subprocess.CompletedProcess(cmd, int(len(sent) == 1))

    monkeypatch.setattr(workbuddy.subprocess, 'run', copy)
    monkeypatch.setattr(workbuddy, 'launch', lambda: opened.append(True))
    space = drafting.Workspace()
    data = dict(template='yl1', enabled=['b0'], agent='workbuddy', notes='只在本地的材料')
    emit = lambda *a: None
    try:
        first = space.generate(data, emit, None)
        assert not first['desktop']['copied'] and not opened
        ref = dict(template='yl1', key=first['key'], version=0)
        retry = space.action('recopy', ref, emit)
        assert retry['desktop']['code'] == first['desktop']['code']
        assert retry['desktop']['copied'] and retry['desktop']['opened']
        assert len(sent) == 2 and sent[0] == sent[1] and opened == [True]
        assert '只在本地的材料' not in sent[0].decode() and 'request.md' in sent[0].decode()
    finally:
        space.close()
