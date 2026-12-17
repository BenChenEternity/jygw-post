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
