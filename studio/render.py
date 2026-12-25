"""Bundle the desktop UI, templates and artwork for WebView2."""
import base64
import json
from pathlib import Path
from preview import DECOR, skeleton
from emphasis import COLORS
from shared_text import CATALOG, EDIT_URL, FILE, REPO, BRANCH, decode
from departments import default_pack

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / 'frontend'


def js(value):
    return json.dumps(value, ensure_ascii=False).replace('<', r'\u003c')


def render(config):
    assets = {}
    for name in json.loads((ROOT / 'studio/images.json').read_text('utf-8')):
        ext = 'gif' if name == CATALOG['brand'] else 'webp'
        data = (FRONTEND / 'assets' / (name + '.' + ext)).read_bytes()
        assets[name] = f'data:image/{ext};base64,' + base64.b64encode(data).decode('ascii')
    for filename in DECOR:
        stem, ext = filename.split('.')
        data = (FRONTEND / 'assets' / filename).read_bytes()
        assets[stem] = f'data:image/{ext};base64,' + base64.b64encode(data).decode('ascii')
    variables = {
        'paperTemplates': {key: skeleton(key) for key in CATALOG['templates']},
        'templates': config['templates'],
        'bundledRevision': config['revision'],
        'columns': CATALOG['columns'],
        'employmentPack': default_pack(),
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
    styles = '\n'.join((FRONTEND / f).read_text('utf-8') for f in ('style.css','library.css'))
    app = '\n'.join((FRONTEND / f).read_text('utf-8') for f in ('config.js', 'desktop.js', 'library.js', 'editor.js', 'app.js'))
    return (html.replace('__EDIT_URL__', EDIT_URL).replace('/*STYLE*/', styles)
            .replace('/*APP*/', app).replace('/*BUNDLE*/', bundle))
