from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock
import pytest

from xiumi_writer.browser import XiumiBrowser
from xiumi_writer.verification import ContentMismatch, check_paper, check_preview, verify_saved


def sample():
    return {'title': '标题', 'viewport': {'FONT_SIZE': 16}, 'cubes': [{
        '_comp': {'style': {'fontSize': '75%'}},
        'pages': [{'layers': [{'comps': {'type': 'group', 'items': [
            {'_comp': {'style': {'marginTop': '10px'}, '_$uuid': 'old'},
             'txt1': {'type': 'text', 'text': '<p><strong>重点</strong>正文</p>',
                      'style': {'color': '#111'}}},
            {'img1': {'type': 'image', 'src': 'https://img.xiumi.us/example.jpg',
                      'style': {'width': '88%'}}}
        ]}}]}]}]}


def test_verification_ignores_runtime_ids_but_checks_native_content():
    a = sample()
    b = deepcopy(a)
    b['cubes'][0]['pages'][0]['layers'][0]['comps']['items'][0]['_comp']['_$uuid'] = 'new'
    b['$appendix'] = {'htmlForPreview': 'cached'}
    assert verify_saved(a, b)['verified'] is True


@pytest.mark.parametrize('field,value', [('text', '<p>重点正文</p>'), ('style', {'color': '#f00'})])
def test_verification_detects_lost_bold_or_changed_style(field, value):
    a = sample()
    b = deepcopy(a)
    b['cubes'][0]['pages'][0]['layers'][0]['comps']['items'][0]['txt1'][field] = value
    with pytest.raises(ValueError, match='核验失败'):
        verify_saved(a, b)


def test_verification_detects_lost_image():
    a = sample()
    b = deepcopy(a)
    b['cubes'][0]['pages'][0]['layers'][0]['comps']['items'].pop()
    with pytest.raises(ValueError, match='核验失败'):
        verify_saved(a, b)


@pytest.mark.parametrize('changed', [True, False])
def test_verification_detects_changed_or_missing_description(changed):
    a = sample()
    a['desc'] = '保留摘要'
    b = deepcopy(a)
    if changed:
        b['desc'] = '被改了'
    else:
        del b['desc']
    with pytest.raises(ValueError, match='核验失败'):
        verify_saved(a, b)


def test_xiumi_protocol_relative_image_urls_are_equivalent():
    a = sample()
    b = deepcopy(a)
    b['cubes'][0]['pages'][0]['layers'][0]['comps']['items'][1]['img1']['src'] = '//img.xiumi.us/example.jpg'
    assert verify_saved(a, b)['verified']


def test_different_image_processing_is_not_ignored():
    a = sample()
    b = deepcopy(a)
    b['cubes'][0]['pages'][0]['layers'][0]['comps']['items'][1]['img1']['src'] += '?crop=100x100'
    with pytest.raises(ValueError):
        verify_saved(a, b)


def test_cover_allows_only_equivalent_url_changes():
    a = dict(sample(), cover='https://img.xiumi.us/cover.gif')
    b = dict(a, cover='//img.xiumi.us/cover.gif')
    assert verify_saved(a, b)['verified']
    b['cover'] += '?crop=100x100'
    with pytest.raises(ValueError, match='/cover'):
        verify_saved(a, b)


def reader_sample():
    data = dict(sample(), cover='https://img.xiumi.us/cover.gif')
    text = data['cubes'][0]['pages'][0]['layers'][0]['comps']['items'][0]['txt1']
    text['text'] = '<p>活动信息</p><p>重点<b>正文</b></p><p><a href="https://example.org/">报名</a></p>'
    html = ('<section>活动信息</section><p>重点<strong>正文</strong></p>'
            '<a href="https://example.org/">报名</a>'
            '<img src="//img.xiumi.us/example.jpg?x-oss-process=image/resize,w_640">')
    return data, html


@pytest.mark.parametrize('changed',[
    '重点正文','<b>重点</b>正文','<b>重点正文</b>',
    '重点<strong style="font-weight:normal">正文</strong>',
])
def test_preview_and_saved_body_detect_added_missing_and_shifted_bold(changed):
    data,html = reader_sample()
    with pytest.raises(ContentMismatch,match='加粗'):
        check_preview(data,html.replace('重点<strong>正文</strong>',changed))
    actual = deepcopy(data)
    cell = actual['cubes'][0]['pages'][0]['layers'][0]['comps']['items'][0]['txt1']
    cell['text'] = cell['text'].replace('重点<b>正文</b>',changed)
    with pytest.raises(ContentMismatch,match='加粗'):
        check_paper(data,actual)


def test_preview_accepts_equivalent_style_wrappers():
    data,html = reader_sample()
    check_preview(data,html.replace('<strong>正文</strong>','<span style="font-weight: 700">正</span><b>文</b>'))


@pytest.mark.parametrize('original, changed, message', [
    ('活动信息', '', '缺少标题或正文'),
    ('example.jpg', 'other.jpg', '缺少配图'),
    ('https://example.org/', 'https://example.org/elsewhere', '缺少链接'),
])
def test_preview_requires_content_even_when_the_editor_model_is_complete(original, changed, message):
    data, html = reader_sample()
    check_preview(data, html)
    with pytest.raises(ContentMismatch, match=message):
        check_preview(data, html.replace(original, changed))


def test_editor_waits_for_delayed_heading_before_using_reader_html():
    data, html = reader_sample()
    client = XiumiBrowser()
    client.page = SimpleNamespace(wait_for_timeout=Mock())
    client._service = Mock(side_effect=[
        dict(paper=dict(data, title='无标题'), html=html),
        dict(paper=data, html=html.replace('活动信息', '')),
        dict(paper=data, html=html),
    ])
    assert client._checked_reader_preview(data) == html
    assert client.page.wait_for_timeout.call_count == 2
