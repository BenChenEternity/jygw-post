"""A short-lived exchange with the WorkBuddy desktop skill. No Tencent CLI or account access."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import threading
import time

from author import Problem

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'workbuddy/jygw-draft/SKILL.md'
SKILL = Path.home() / '.workbuddy/skills/jygw-draft/SKILL.md'
INBOX = Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData/Local') / 'JygwDrafts'
TIMEOUT = 15 * 60
LIMIT = 2 * 1024 * 1024
_lock = threading.Lock()
_pending = {}


def desktop_path():
    if os.name != 'nt':
        return None
    import winreg
    paths = []
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r'workbuddy\shell\open\command') as key:
            value = winreg.QueryValueEx(key, '')[0]
        match = re.match(r'^"([^"]+\.exe)"', value, re.I)
        if match:
            paths.append(Path(match[1]))
    except OSError:
        pass
    for var in ('LOCALAPPDATA', 'ProgramFiles'):
        if os.environ.get(var):
            root = Path(os.environ[var])
            paths.extend([root / 'Programs/WorkBuddy/WorkBuddy.exe', root / 'WorkBuddy/WorkBuddy.exe'])
    return next((p for p in paths if p.is_absolute() and p.name.lower() == 'workbuddy.exe'
                 and p.is_file()), None)


def skill_text():
    return SOURCE.read_text('utf-8').replace('%LOCALAPPDATA%/JygwDrafts', INBOX.as_posix())


def skill_kind():
    """Accept our portable ZIP and the original per-user installation."""
    try:
        content = SKILL.read_text('utf-8-sig').strip()
        if content == skill_text().strip():
            return 'local'
        if content == SOURCE.read_text('utf-8').strip():
            return 'portable'
    except (OSError, UnicodeError):
        pass
    return None


def installed():
    return bool(skill_kind())


def install():
    if installed():
        return
    if SKILL.exists() or SKILL.is_symlink():
        raise Problem('同名技能已存在且内容有差异，请先备份核对。没有覆盖原技能。')
    SKILL.parent.mkdir(parents=True, exist_ok=True)
    with SKILL.open('x', encoding='utf-8', newline='\n') as f:
        f.write(skill_text())


def validate(value, schema):
    kind = schema['type']
    if kind == 'object' and isinstance(value, dict) and set(value) == set(schema['properties']):
        return all(validate(v, schema['properties'][k]) for k, v in value.items())
    if kind == 'array' and isinstance(value, list):
        return len(value) <= 350 and all(validate(v, schema['items']) for v in value)
    return kind == 'string' and isinstance(value, str) and ('enum' not in schema or value in schema['enum'])


def instructions(code, request, shape, images):
    sections = shape['properties']['sections']['properties']
    rows = {}
    for name, spec in sections.items():
        props = spec['items']['properties']
        rows[name] = [dict.fromkeys(props, '')]
    sample = dict(job=code, title='', summary='', sections=rows, notices=[])
    return (
        f'# 力工写稿 {code}\n\n'
        '只写本次任务。将下列样例中的空内容替换为正文，保留所有字段名和数组结构。'
        '示例仅说明字段。按写作要求展开，多人或多节分别添加条目。只有完全无依据时才用空数组。每条的所有值都是字符串。'
        'notices 是需要核对的事项组成的字符串数组。完成后一次性写入同目录 reply.json。\n\n'
        + json.dumps(sample, ensure_ascii=False, indent=2)
        + '\n\n本次联系表文件（与本文件同目录）为 ' + ('、'.join(images) or '无，image 一律留空')
        + '。只可使用图片左上角的 P 编号。\n\n' + request + '\n'
    )


@contextmanager
def exchange(request, shape, sheets):
    INBOX.mkdir(parents=True, exist_ok=True)
    code = secrets.token_hex(4).upper()
    folder = INBOX / code
    folder.mkdir()
    try:
        images = []
        for i, source in enumerate(sheets, 1):
            name = f'photos-{i}.jpg'
            shutil.copyfile(source, folder / name)
            images.append(name)
        (folder / 'request.md').write_text(instructions(code, request, shape, images), encoding='utf-8')
        yield code, folder / 'reply.json'
    finally:
        # Only remove the files this exchange owns. Never follow a replaced directory.
        if not folder.is_symlink() and folder.resolve() == INBOX.resolve() / code:
            for name in ['request.md', 'reply.json', *images]:
                (folder / name).unlink(missing_ok=True)
            try:
                folder.rmdir()
            except OSError:
                pass


def decode_reply(raw, code, shape):
    try:
        value = json.loads(raw.decode('utf-8-sig'))
    except (ValueError, RecursionError):
        raise Problem('桌面版返回的文件不是有效 JSON，未写入秀米。') from None
    if not isinstance(value, dict) or value.pop('job', None) != code:
        raise Problem('返回的任务码不匹配，未写入秀米。')
    if isinstance(value.get('sections'), dict) and 'credit' in shape['properties']['sections']['properties']:
        value['sections'].setdefault('credit', [])
    if not validate(value, shape):
        raise Problem('桌面版返回的模块或配图编号不符合本次模板，未写入秀米。')
    return value


def control(key, action):
    """Only the active webpage can open this app or cancel its own pending request."""
    with _lock:
        stop = _pending.get(key)
        if stop is None or stop.is_set():
            return False
        if action == 'cancel':
            stop.set()
            return True
        if action != 'open':
            return False
        path = desktop_path()
        if not path:
            return False
        try:
            subprocess.Popen([str(path)], cwd=path.parent, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            return False
        return True


def write_workbuddy(root, request, shape, sheets, *, notify):
    kind = skill_kind()
    if not desktop_path() or not kind:
        raise Problem('请先安装 WorkBuddy 桌面版，再从网页下载并导入「力工写稿」技能。')
    key = secrets.token_urlsafe(32)
    stop = threading.Event()
    with exchange(request, shape, sheets) as (code, reply):
        with _lock:
            _pending[key] = stop
        try:
            desktop = {'code': code, 'key': key}
            if kind == 'portable':
                # A generic SKILL.md cannot rely on file tools expanding %LOCALAPPDATA%.
                desktop['requestPath'] = (reply.parent / 'request.md').as_posix()
            notify('等待 WorkBuddy 桌面版交回稿件', desktop=desktop)
            deadline = time.monotonic() + TIMEOUT
            ping = time.monotonic()
            last = None
            while time.monotonic() < deadline:
                if stop.wait(0.5):
                    raise Problem('已取消等待，未写入秀米。')
                if time.monotonic() - ping >= 5:
                    notify('', heartbeat=True)
                    ping = time.monotonic()
                if not reply.exists():
                    continue
                if (reply.is_symlink() or not reply.is_file() or reply.resolve() != INBOX.resolve() / code / 'reply.json'
                        or reply.stat().st_nlink != 1 or reply.stat().st_size > LIMIT):
                    raise Problem('桌面版返回文件无效，未写入秀米。')
                try:
                    with reply.open('rb') as f:
                        current = f.read(LIMIT + 1)
                except (PermissionError, FileNotFoundError):
                    continue
                if not current or current != last:
                    last = current
                    continue
                result = decode_reply(current, code, shape)
                with _lock:
                    _pending.pop(key, None)
                    if stop.is_set():
                        raise Problem('已取消等待，未写入秀米。')
                notify('已收到桌面版稿件，正在核验模板和配图')
                return result
            raise Problem('等待 WorkBuddy 超过 15 分钟，任务码已失效，未写入秀米。')
        finally:
            with _lock:
                _pending.pop(key, None)
