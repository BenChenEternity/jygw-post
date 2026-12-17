"""Build public downloads only from the named distribution files."""
import io
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
SKILL_FILE = 'workbuddy/jygw-draft/SKILL.md'
RUNTIME = (
    '首次配置.cmd', '启动工作台.cmd', '配置秀米账号.cmd', '启用网页唤起.cmd',
    '安装力工写稿技能.cmd', 'run.bat', 'requirements.txt', SKILL_FILE,
    'config/fixed-text.json', 'config/writing-rules.md',
    'frontend/index.html', 'frontend/style.css', 'frontend/transfer.js',
    'frontend/direct.js', 'frontend/app.js',
    'web/author.py', 'web/catalog.json', 'web/emphasis.py', 'web/images.json',
    'web/install_workbuddy.py', 'web/layouts.json', 'web/layouts.py', 'web/preview.py', 'web/native.json', 'web/native.py',
    'web/register_link.py', 'web/render.py', 'web/server.py', 'web/setup_account.py',
    'web/shared_text.py', 'web/workbuddy.py', 'web/downloads.py',
    'xiumi_writer/__init__.py', 'xiumi_writer/browser.py', 'xiumi_writer/config.py',
    'xiumi_writer/document.py', 'xiumi_writer/jobs.py', 'xiumi_writer/jobs_template.py',
    'xiumi_writer/link_check.py', 'xiumi_writer/template.py', 'xiumi_writer/uploads.py',
    'xiumi_writer/verification.py',
)


def archive(files):
    """Stable paths, timestamps and line endings on every build."""
    data = io.BytesIO()
    with ZipFile(data, 'w') as out:
        for source, name in files:
            path = ROOT / source
            if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
                raise ValueError(source)
            content = path.read_bytes()
            if path.suffix not in ('.gif', '.webp', '.png'):
                content = content.replace(b'\r\n', b'\n')
                if path.suffix in ('.cmd', '.bat'):
                    content = content.replace(b'\n', b'\r\n')
            out.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)
    return data.getvalue()


def skill_zip():
    return archive([(SKILL_FILE, 'jygw-draft/SKILL.md')])


def windows_zip():
    from preview import DECOR
    files = list(RUNTIME) + ['frontend/assets/' + name for name in DECOR]
    images = json.loads((ROOT / 'web/images.json').read_text('utf-8'))
    brand = json.loads((ROOT / 'web/catalog.json').read_text('utf-8'))['brand']
    for name in images:
        if len(name) != 8 or any(c not in '0123456789abcdef' for c in name):
            raise ValueError('Invalid asset name')
        files.append('frontend/assets/' + name + ('.gif' if name == brand else '.webp'))
    return archive((name, 'jygw-windows/' + name) for name in files)
