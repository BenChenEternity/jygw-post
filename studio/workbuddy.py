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

from ai_contract import Problem, checked, load_json
import generation
import artwork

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


def instructions(code, request, shape, images):
    request = '不要写入错误、日志、阅读记录或未完成的 JSON。\n'+request
    if 'department' in shape['properties']:
        request = '只有确实需要用户补充信息时才在当前会话中提问。'+request
        return (f'# 从范文生成模板 {code}\n\n'+request+'\n\n'
                '范文图片（同目录）：'+('、'.join(images) or '无')+'。'
                '按以下 JSON Schema 生成数据，并在最外层额外加入 "job":"'+code+'"。'
                '将完整 JSON 一次写入同目录 reply.json。\n'+json.dumps(shape,ensure_ascii=False))
    sections = shape['properties']['sections']['properties']
    rows = {}
    for name, spec in sections.items():
        props = spec['items']['properties']
        rows[name] = [dict.fromkeys(props, '')]
    sample = dict(job=code, title='', summary='', sections=rows, notices=[])
    if 'cover' in shape['properties']:
        sample['cover'] = ''
    if 'references' in shape['properties']:
        sample.update(references=[],webImages=[])
    if 'sources' in shape['properties']:
        sample['sources'] = [dict(unit='',title='',url='',fact='')]
    if 'marks' in shape['properties']:
        sample.update(unitName='',marks=[dict(page='',file='',kind='logo',marking='')])
    return (
        f'# 力工写稿 {code}\n\n'
        '只写本次任务。将下列样例中的空内容替换为正文，保留所有字段名和数组结构。'
        '示例仅说明字段。按写作要求展开，多人或多节分别添加条目。不使用的可选模块、无引用和无配图时相应数组留空。'
        '无需提问或等待确认。仅在确有事实冲突时将简短陈述放入 notices，不影响交稿。每次交付前对照样例和规则检查所有字段，一次性写入同目录 reply.json。在本会话收到后续修改要求时，基于前稿修订，保留任务码和全部字段，仍将整篇更新后的 JSON 覆盖写回同一个 reply.json。不要另存副本或仅在聊天区给出修改。\n\n'
        + json.dumps(sample, ensure_ascii=False, indent=2)
        + '\n\n本次联系表文件（与本文件同目录）为 ' + ('、'.join(images) or '无本地附件')
        + '。本地照片只可使用图片左上角的 P 编号。\n\n' + request + '\n'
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
            name = artwork.EXAMPLE.name if source==artwork.EXAMPLE else f'photos-{i}.jpg'
            shutil.copyfile(source, folder / name)
            images.append(name)
        (folder / 'request.md').write_text(instructions(code, request, shape, images), encoding='utf-8')
        yield code, folder / 'reply.json'
    finally:
        # Only remove the files this exchange owns. Never follow a replaced directory.
        if not folder.is_symlink() and folder.resolve() == INBOX.resolve() / code:
            generated = [ref+'.png' for ref in artwork.REFS] if 'sections' in shape['properties'] else []
            for name in ['request.md', 'reply.json', *images, *generated]:
                try:
                    (folder / name).unlink(missing_ok=True)
                except OSError:
                    pass
            try:
                folder.rmdir()
            except OSError:
                pass


def decode_reply(raw, code, shape):
    value = load_json(raw)
    if not isinstance(value, dict) or value.pop('job', None) != code:
        raise Problem('返回的任务码不匹配，未写入秀米。')
    return checked(value, shape)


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


def instruction(code, reply, *, lookup=False, marks=False, template=False):
    path = (reply.parent / 'request.md').as_posix()
    kind = '模板' if template else '写稿'
    prefix = f'请为力工推文工作台完成{kind}任务 {code}。用文件工具读取「{path}」'
    if template:
        return (prefix + '及其中列出的范文图片，按文件要求生成或调整模板。仅用内置网页工具读取用户提供的公开范文。'
                '将包含原 job 字段的完整 JSON 写入同目录 reply.json。只读本任务的文件，只写该文件，不执行命令或发布。')
    access = '使用内置网页搜索查找背景和配图。本期安排只认本期材料。若能设置会话名称，请使用稿件标题。'
    if lookup:
        access += '打开原文，将依据填入 sources。'
    if marks:
        access += '自行检索该单位的正式标识。能核实则填写 marks 和 b3，否则两者都用空数组。'
    return (prefix + '，按本期要求取材、撰稿、选图和排版，直接交稿，不要提问或等待用户确认。'
            '每次都把包含原 job 字段的完整 JSON 写入同目录 reply.json。后续我会在此会话提出修改，'
            '每次修改后请覆盖写回同一文件，工作台会自动刷新预览。只读本任务、指定图片联系表和本任务已有回稿，'
            '仅交付 reply.json 及必要时用内置生图工具生成的 G1.png 至 G12.png，不操作秀米。'+access)


def handoff(code, reply, **options):
    """The preview must match the exact instruction sent to the clipboard helper."""
    phrase = instruction(code, reply, **options)
    return dict(start(phrase), code=code, folder=str(reply.parent), phrase=phrase)


def launch():
    path = desktop_path()
    if not path:
        raise Problem('未检测到 WorkBuddy 桌面版。')
    subprocess.Popen([str(path)], cwd=path.parent, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return path


def start(phrase):
    """Copy just the instruction, and launch only after a successful clipboard write."""
    root = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1] / 'build/desktop'))
    binary = root / 'host/JygwWindow.exe'
    if not binary.is_file():
        raise Problem('工作台组件不完整，请重新下载桌面版。')
    try:
        copied = generation.run(
            [str(binary), '--copy-workbuddy'], input=phrase.encode('utf-8'),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        ).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        copied = False
    if not copied:
        return dict(copied=False, opened=False)
    generation.check()
    try:
        launch()
    except (Problem, OSError):
        return dict(copied=True, opened=False)
    return dict(copied=True, opened=True)
