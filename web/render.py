"""Build the live page and optional offline preview from the same sources."""
import base64
import json
from pathlib import Path
from downloads import skill_zip
from preview import DECOR, skeleton
from emphasis import COLORS
from shared_text import CATALOG, EDIT_URL, FILE, REPO, BRANCH, decode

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
    for filename in DECOR:
        stem, ext = filename.split('.')
        data = (FRONTEND / 'assets' / filename).read_bytes()
        assets[stem] = f'data:image/{ext};base64,' + base64.b64encode(data).decode('ascii')
    variables = {
        'paperTemplates': {key: skeleton(key) for key in CATALOG['templates']},
        'skillDownload': 'data:application/zip;base64,' + base64.b64encode(skill_zip()).decode('ascii'),
        'templates': config['templates'],
        'bundledRevision': config['revision'],
        'columns': CATALOG['columns'],
        'brand': CATALOG['brand'],
        'tower': '2238ff74',
        'inkColors': COLORS,
        'assets': assets,
        'projectRepo': REPO,
        'projectBranch': BRANCH,
        'defaultRules': (ROOT / 'config/writing-rules.md').read_text('utf-8'),
    }
    bundle = '\n'.join('const ' + key + '=' + js(value) + ';' for key, value in variables.items())
    html = (FRONTEND / 'index.html').read_text('utf-8')
    styles = (FRONTEND / 'style.css').read_text('utf-8')
    app = '\n'.join((FRONTEND / f).read_text('utf-8') for f in ('transfer.js', 'direct.js', 'app.js'))
    app = app.replace('__SERVICE_TOKEN__', token)
    return (html.replace('__EDIT_URL__', EDIT_URL).replace('/*STYLE*/', styles)
            .replace('/*APP*/', app).replace('/*BUNDLE*/', bundle))


if __name__ == '__main__':
    from downloads import windows_zip
    page = render(decode((ROOT / FILE).read_bytes()))
    (ROOT / 'docs').mkdir(exist_ok=True)
    (ROOT / 'docs/jygw-draft.zip').write_bytes(skill_zip())
    (ROOT / 'docs/jygw-windows.zip').write_bytes(windows_zip())
    for destination in (ROOT / 'docs/index.html', ROOT / '力工推文模板库.html'):
        destination.write_text(page, encoding='utf-8', newline='\n')
