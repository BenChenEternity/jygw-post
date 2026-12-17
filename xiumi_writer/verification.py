"""Check a fresh server reload instead of trusting a successful button click."""

from bs4 import BeautifulSoup


def _canonical(value):
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if key.startswith(('_$', '$$', '_o$')) or key in {'_viewport', '_qiBlock'} or item is None:
                continue
            if key == 'text' and value.get('type') == 'text':
                result[key] = str(BeautifulSoup(item, 'html.parser'))
            elif (key == 'cover' or (key == 'src' and value.get('type') == 'image')) and isinstance(item, str):
                result[key] = 'https:' + item if item.startswith('//') else item
            else:
                result[key] = _canonical(item)
        return result
    if isinstance(value, list):
        return [_canonical(v) for v in value]
    return value


def _differences(expected, actual, path=''):
    if type(expected) is not type(actual):
        return [f'{path}: 类型不同']
    if isinstance(expected, dict):
        result = []
        for key in sorted(expected.keys() | actual.keys()):
            if key not in expected or key not in actual:
                result.append(f'{path}/{key}: 字段缺失或新增')
            else:
                result.extend(_differences(expected[key], actual[key], f'{path}/{key}'))
        return result
    if isinstance(expected, list):
        if len(expected) != len(actual):
            return [f'{path}: 组件数量 {len(actual)}，期望 {len(expected)}']
        return [diff for i, (a, b) in enumerate(zip(expected, actual))
                for diff in _differences(a, b, f'{path}/{i}')]
    return [] if expected == actual else [f'{path}: 内容或样式不同']


def verify_saved(expected: dict, actual: dict) -> dict:
    keys = ('title', 'desc', 'viewport', 'cubes', 'cover', 'poster', 'wx_author', 'wx_link',
            'backgroundMusic', 'targetContext', 'displaySystemTitle', 'displaySystemPageMargins')
    a = _canonical({key: expected[key] for key in keys if key in expected})
    b = _canonical({key: actual[key] for key in keys if key in expected and key in actual})
    differences = _differences(a, b)
    if differences:
        raise ValueError('保存后核验失败：' + '；'.join(differences[:12]))
    return {'verified': True, 'checks': ['重新打开草稿', '标题与完整组件顺序',
            '正文及加粗 HTML', '图片地址', '组件及全局样式', '模板外围内容']}


class ContentMismatch(ValueError):
    """The saved paper does not contain the previewed material."""


def _clean_text(text):
    return ''.join(str(text or '').replace('\u200b', '').replace('\ufeff', '').split())


def _asset_url(value):
    url = str(value or '').strip()
    return 'https:' + url if url.startswith('//') else url


def paper_content(data):
    """Ignore editor-only styling changes while checking the ordered text and image cells."""
    from .template import content_signature
    if not isinstance(data, dict) or not data.get('cubes'):
        raise ContentMismatch('没有读取到正文组件')
    title = _clean_text(data.get('title'))
    if not title or title == '无标题':
        raise ContentMismatch('稿件没有标题')
    try:
        rows = data['cubes'][0]['pages'][0]['layers'][0]['comps']['items']
    except (KeyError, IndexError, TypeError):
        raise ContentMismatch('没有读取到正文组件') from None
    if not isinstance(rows, list) or not rows:
        raise ContentMismatch('正文组件为空')
    signature = tuple((kind, _asset_url(value) if kind == 'image' else _clean_text(value))
                      for kind, value in content_signature(data) if _clean_text(value))
    if not signature:
        raise ContentMismatch('正文和配图均为空')
    cover = _asset_url(data.get('cover'))
    if not cover:
        raise ContentMismatch('缺少封面')
    return title, signature, cover


def check_paper(expected, actual):
    title, contents, cover = paper_content(expected)
    actual_title, actual_contents, actual_cover = paper_content(actual)
    if title != actual_title:
        raise ContentMismatch('标题与预览不一致')
    if contents != actual_contents:
        raise ContentMismatch('正文或配图与预览不一致')
    if cover != actual_cover:
        raise ContentMismatch('主题封面与预览不一致')
    if _clean_text(expected.get('desc')) != _clean_text(actual.get('desc')):
        raise ContentMismatch('摘要与预览不一致')

    if 'cardTitle' in actual and _clean_text(actual['cardTitle']) != title:
        raise ContentMismatch('秀米列表标题与预览不一致')
    if 'cardCover' in actual and not actual['cardCover']:
        raise ContentMismatch('秀米列表未显示封面')
