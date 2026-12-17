"""A short-lived exchange with the WorkBuddy desktop app. No CLI, skill installation or account access."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys

from author import Problem

INBOX = Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData/Local') / 'JygwDrafts'
LIMIT = 2 * 1024 * 1024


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
        'notices 是需要核对的事项组成的字符串数组。每次完成后一次性写入同目录 reply.json。在本会话收到后续修改要求时，基于前稿修订，保留任务码和全部字段，仍将整篇更新后的 JSON 覆盖写回同一个 reply.json。不要另存副本或仅在聊天区给出修改。\n\n'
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
                try:
                    (folder / name).unlink(missing_ok=True)
                except OSError:
                    pass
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


def read_reply(path, code):
    """Read the current revision only from the exchange created for this window."""
    try:
        info = path.stat()
        if (path.is_symlink() or not path.is_file() or path.resolve() != INBOX.resolve() / code / 'reply.json'
                or info.st_nlink != 1 or info.st_size > LIMIT):
            raise Problem('回稿文件无效，未写入秀米。')
        with path.open('rb') as f:
            raw = f.read(LIMIT + 1)
        after = path.stat()
        if (info.st_mtime_ns, info.st_size, info.st_ino) != (after.st_mtime_ns, len(raw), after.st_ino):
            return None
        if len(raw) > LIMIT:
            raise Problem('回稿过大，未写入秀米。')
        return raw or None
    except (PermissionError, FileNotFoundError):
        return None


def instruction(code, reply):
    path = (reply.parent / 'request.md').as_posix()
    return (f'请为力工推文工作台完成写稿任务 {code}。用文件工具读取「{path}」，按本期要求撰稿和选图。'
            '每次都把包含原 job 字段的完整 JSON 写入同目录 reply.json。后续我会在此会话提出修改，'
            '每次修改后请覆盖写回同一文件，工作台会自动刷新预览。只读本任务、指定图片联系表和本任务已有回稿，'
            '只写这一个文件，不执行命令，不联网，不操作秀米，无需安装技能。')


def launch():
    path = desktop_path()
    if not path:
        raise Problem('未检测到 WorkBuddy 桌面版。')
    subprocess.Popen([str(path)], cwd=path.parent, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return path


def start(phrase):
    """Only report success after the desktop acknowledges. A lost receipt must not resend."""
    root = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1] / 'build/desktop'))
    binary = root / 'host/JygwWindow.exe'
    if not binary.is_file():
        raise Problem('工作台组件不完整，请重新下载桌面版。')
    try:
        path = launch()
        result = subprocess.run([str(binary), '--workbuddy', str(path.parent)],
                                input=phrase.encode('utf-8'), stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=45,
                                creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        return False  # Listen for this job only. The sender may already have submitted it.
    except OSError:
        raise Problem('WorkBuddy 启动失败，请检查桌面版安装。') from None
    errors = {
        1: '未找到已登录的 WorkBuddy 窗口，请登录后重新生成。',
        2: 'WorkBuddy 没有进入新建任务页，已停止，未向旧会话发送。',
        3: '未找到唯一的空白输入框，请保留已有内容并在空白任务页重新生成。',
        4: 'WorkBuddy 输入框没有接收完整指令，已停止发送。',
        5: '无法安全定位当前任务的发送控件，已停止发送。',
        6: '另一窗口正在提交 WorkBuddy 任务，请稍后再生成。',
    }
    if result.returncode in errors:
        raise Problem(errors[result.returncode])
    return result.returncode == 0
