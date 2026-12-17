from copy import deepcopy
import pytest

from xiumi_writer.verification import verify_saved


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
