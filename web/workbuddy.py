"""Run the installed WorkBuddy writer in print mode, with data on stdin only."""
import base64
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

from author import Problem

ROOT = Path(__file__).resolve().parents[1]
PROJECT_CLI = ROOT / '.local/workbuddy/node_modules/@tencent-ai/codebuddy-code/bin/codebuddy'


def versions(folder):
    def version(p):
        return tuple(int(n) for n in re.findall(r'\d+', p.name))
    if folder.is_dir():
        yield from sorted((p for p in folder.iterdir() if re.fullmatch(r'\d[\d.-]*', p.name)),
                          key=version, reverse=True)


def desktop_folders():
    if os.name == 'nt':
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r'workbuddy\shell\open\command') as key:
                line = winreg.QueryValueEx(key, '')[0]
            match = re.match(r'^"([^"]+\.exe)"', line, re.I)
            if match and Path(match[1]).name.lower() == 'workbuddy.exe':
                yield Path(match[1]).parent
        except OSError:
            pass
        for var in ('LOCALAPPDATA', 'ProgramFiles'):
            if os.environ.get(var):
                root = Path(os.environ[var])
                yield root / 'Programs/WorkBuddy'
                yield root / 'WorkBuddy'
    elif os.name == 'posix':
        yield Path('/Applications/WorkBuddy.app/Contents')


def workbuddy_command():
    # Only trusted local configuration may select an executable. Never use a web parameter.
    custom = Path(os.environ.get('JYGW_WORKBUDDY', ''))
    if custom.is_absolute() and custom.is_file() and custom.suffix.lower() in ('.exe', ''):
        return [str(custom)]
    try:
        node = next((p / 'node.exe' for p in versions(Path.home() / '.workbuddy/binaries/node/versions')
                     if (p / 'node.exe').is_file()), None) or shutil.which('node')
        if not node:
            return None
        if custom.is_absolute() and custom.is_file() and custom.suffix.lower() in ('.js', '.cjs', '.mjs'):
            return [str(node), str(custom)]
        if PROJECT_CLI.is_file():
            return [str(node), str(PROJECT_CLI)]
        if os.environ.get('APPDATA'):
            npm = Path(os.environ['APPDATA']) / 'npm/node_modules/@tencent-ai/codebuddy-code/bin/codebuddy'
            if npm.is_file():
                return [str(node), str(npm)]
        for root in desktop_folders():
            for folder in (*versions(root / 'versions'), root):
                for resources in ('resources', 'Resources'):
                    dist = folder / resources / 'app.asar.unpacked/cli/dist'
                    for name in ('codebuddy-lite-wb.mjs', 'codebuddy.js'):
                        if (dist / name).is_file():
                            return [str(node), str(dist / name)]
    except OSError:
        return None
    return None


def encode_input(request, shape, sheets):
    spec = json.dumps(shape, ensure_ascii=False, separators=(',', ':'))
    text = ('只返回一个符合以下 JSON Schema 的 JSON 对象，无代码围栏或说明。'
            '请直接从附图读取照片编号。\n' + spec + '\n' + request)
    content = [{'type': 'text', 'text': text}]
    for sheet in sheets:
        content.append({'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/jpeg',
                        'data': base64.b64encode(sheet.read_bytes()).decode('ascii')}})
    event = {'type': 'user', 'message': {'role': 'user', 'content': content}}
    return (json.dumps(event, ensure_ascii=False) + '\n').encode('utf-8')


def validate(value, schema):
    kind = schema['type']
    if kind == 'object' and isinstance(value, dict) and set(value) == set(schema['properties']):
        return all(validate(v, schema['properties'][k]) for k, v in value.items())
    if kind == 'array' and isinstance(value, list):
        return len(value) <= 350 and all(validate(v, schema['items']) for v in value)
    return kind == 'string' and isinstance(value, str) and ('enum' not in schema or value in schema['enum'])


def decode_output(out, shape):
    final = None
    for line in out.stdout.decode('utf-8-sig', 'replace').splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get('type') == 'result':
            final = event
    if out.returncode or not final or final.get('is_error') or final.get('subtype', 'success') != 'success':
        # Do not relay raw output, which may contain private text, local paths or account details.
        why = (out.stderr.decode('utf-8', 'replace') + str(final or '')).lower()
        if any(s in why for s in ('401', 'unauthenticated', 'not logged', 'login', 'log in', '登录', 'authenticat')):
            raise Problem('WorkBuddy 需要命令行登录。请在项目中运行「登录 WorkBuddy.cmd」，完成后再试。未写入秀米。')
        if any(s in why for s in ('quota', '429', '额度', '积分')):
            raise Problem('WorkBuddy 当前额度不足或请求受限，未写入秀米。')
        raise Problem('WorkBuddy 未完成撰稿，请检查登录、网络和版本。未写入秀米。')
    value = final.get('structured_output') or final.get('result')
    if isinstance(value, str):
        text = value.strip()
        fenced = re.fullmatch(r'```(?:json)?\s*(.*?)\s*```', text, re.I | re.S)
        try:
            value = json.loads(fenced[1] if fenced else text)
        except ValueError:
            value = None
    if not validate(value, shape):
        raise Problem('WorkBuddy 返回的稿件格式或配图编号不匹配，未写入秀米。请重新生成。')
    return value


def write_workbuddy(root, request, shape, sheets):
    command = workbuddy_command()
    if not command:
        raise Problem('未找到 WorkBuddy 写稿工具，请检查桌面版是否已安装。')
    args = [*command, '-p', '--input-format', 'stream-json', '--output-format', 'stream-json',
            '--verbose', '--tools', '', '--strict-mcp-config', '--no-session-persistence',
            '--permission-mode', 'dontAsk', '--max-turns', '2',
            '--system-prompt', '你是图文编辑，只返回所要求的 JSON，禁止执行命令、调用工具和访问外部文件。']
    try:
        out = subprocess.run(args, input=encode_input(request, shape, sheets), cwd=root,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=360,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except subprocess.TimeoutExpired:
        raise Problem('WorkBuddy 生成超过 6 分钟，未写入秀米。') from None
    except OSError:
        raise Problem('启动 WorkBuddy 失败，请检查本机安装目录。') from None
    return decode_output(out, shape)
