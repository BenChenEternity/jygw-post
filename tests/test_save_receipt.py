"""Offline boundary checks. No live browser, Xiumi account, application or external writer."""
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'studio'), str(ROOT)]
import drafting
import native
from xiumi_writer.browser import AutomationError
from xiumi_writer.verification import ContentMismatch, check_paper


def material():
    return dict(template='yl1', enabled=['b0'], notes='测试')


def writer(*args):
    row = dict(heading='', text='一段演示内容', image='', caption='', url='')
    return dict(title='测试标题', summary='测试摘要', sections=dict(b0=[row]), notices=[])


def paper():
    return native.article(native.prepare(material(), writer(), {}, ''), {})


def test_semantic_compare_keeps_content_checks_when_style_is_normalized():
    data = paper()
    actual = deepcopy(data)
    actual['cover'] = actual['cover'].replace('https:', '')
    actual['cubes'][0]['pages'][0]['_comp']['style']['color'] = 'black'
    check_paper(data, actual)
    for key, value in [('title', '无标题'), ('cubes', []), ('cover', ''),
                       ('cover', 'https://img.xiumi.us/other'), ('cardTitle', '无标题'),
                       ('desc', '旧的简介')]:
        with pytest.raises(ContentMismatch):
            check_paper(data, {**actual, key: value})
    actual['cubes'][0]['pages'][0]['layers'][0]['comps']['items'].pop(0)
    with pytest.raises(ContentMismatch):
        check_paper(data, actual)


@pytest.mark.parametrize('link_kind', ['html', 'native'])
def test_semantic_compare_rejects_changed_link_with_unchanged_words(link_kind):
    data = paper()
    row = data['cubes'][0]['pages'][0]['layers'][0]['comps']['items'][-1]
    original = 'https://example.org/original'
    replacement = 'https://example.org/other'
    if link_kind == 'html':
        row['txt1']['text'] += f'<p><a href="{original}">点此前往</a></p>'
    else:
        row['_comp']['link'] = [{'href': original}]
    actual = deepcopy(data)
    changed = actual['cubes'][0]['pages'][0]['layers'][0]['comps']['items'][-1]
    if link_kind == 'html':
        changed['txt1']['text'] = changed['txt1']['text'].replace(original, replacement)
    else:
        changed['_comp']['link'][0]['href'] = replacement
    with pytest.raises(ContentMismatch, match='链接'):
        check_paper(data, actual)


@pytest.mark.parametrize('failure', ['empty', 'mismatch', 'timeout'])
def test_id_does_not_mean_success_and_recheck_never_creates_again(monkeypatch, failure):
    actions = []
    saved = {}
    ready = False

    class Client(nullcontext):
        def __enter__(self):
            return self

        def login(self):
            pass

        def upload_images(self, doc):
            actions.append('upload')
            return {}

        def save_new_draft(self, data, source):
            actions.append('create')
            saved.update(deepcopy(data))
            return {'show_id': 12345}, data

        def reload_saved(self, ident):
            assert ident == 12345
            if ready:
                return saved
            if failure == 'timeout':
                raise AutomationError('网络中断')
            if failure == 'mismatch':
                return dict(saved, title='其他稿件')
            return dict(title='无标题', cubes=[])

    monkeypatch.setattr(drafting, 'XiumiBrowser', lambda **kw: Client())
    monkeypatch.setattr(drafting, 'write', writer)
    monkeypatch.setattr(native.time, 'sleep', lambda seconds: None)
    space = drafting.Workspace()
    events = []
    def notify(message, **extra):
        events.append(extra)

    try:
        local = space.generate(material(), notify, None)
        ref = dict(template='yl1', key=local['key'], version=local['version'])
        for _ in range(2):
            result = space.action('publish', ref, notify)
            assert not result['verified'] and 'saved' not in result
            assert result['checking'].endswith('/12345/cube/0')
            assert not any('saved' in event for event in events)
            assert space.drafts['yl1'].plan['title'] == '测试标题'
        ready = True
        result = space.action('publish', ref, notify)
        assert result['verified'] and result['saved'].endswith('/12345/cube/0')
        assert actions == ['upload', 'create']
    finally:
        space.close()
