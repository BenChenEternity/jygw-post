"""Build the live page and optional offline preview from the same sources."""
import base64
import json
from pathlib import Path
from emphasis import COLORS
from shared_text import CATALOG, EDIT_URL, FILE, decode

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / 'frontend'


def js(value):
    return json.dumps(value, ensure_ascii=False).replace('<', r'\u003c')


def render(config, token=''):
    assets = {}
    for name in json.loads((ROOT / 'web/images.json').read_text('utf-8')):
        ext = 'gif' if name == CATALOG['brand'] else 'webp'
        data = (FRONTEND / 'assets' / (name + '.' + ext)).read_bytes()
        assets[name] = f'data:image/{ext};base64,' + base64.b64encode(data).decode('ascii')
    variables = {
        'templates': config['templates'],
        'bundledRevision': config['revision'],
        'columns': CATALOG['columns'],
        'brand': CATALOG['brand'],
        'tower': '2238ff74',
        'inkColors': COLORS,
        'assets': assets,
    }
    bundle = '\n'.join('const ' + key + '=' + js(value) + ';' for key, value in variables.items())
    html = (FRONTEND / 'index.html').read_text('utf-8')
    styles = (FRONTEND / 'style.css').read_text('utf-8')
    app = (FRONTEND / 'app.js').read_text('utf-8').replace('__SERVICE_TOKEN__', token)
    return (html.replace('__EDIT_URL__', EDIT_URL).replace('/*STYLE*/', styles)
            .replace('/*APP*/', app).replace('/*BUNDLE*/', bundle))


if __name__ == '__main__':
    page = render(decode((ROOT / FILE).read_bytes()))
    (ROOT / '力工推文模板库.html').write_text(page, encoding='utf-8')
