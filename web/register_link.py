"""Opt in to the fixed, per-user Windows URL handler. No startup entries or URL arguments."""
from pathlib import Path
import argparse
import sys


KEY = r'Software\Classes\jygw-post'
ROOT = Path(__file__).resolve().parents[1]
OWNER = str(ROOT / 'web' / 'server.py')


def handler_command():
    exe = ROOT / '.venv' / 'Scripts' / 'pythonw.exe'
    if not exe.is_file():
        raise SystemExit('请先运行一次「启动工作台.cmd」以准备本机排版环境。')
    # Never interpolate the URL, a shell command, the article, or account data.
    return f'"{exe}" -I -B -X utf8 "{OWNER}" --on-demand'


def register(remove=False):
    if sys.platform != 'win32':
        raise SystemExit('此启动链接仅适用于 Windows。')
    import winreg
    hive = winreg.HKEY_CURRENT_USER
    try:
        key = winreg.OpenKey(hive, KEY)
    except FileNotFoundError:
        if remove:
            return
    else:
        with key:
            try:
                owner = winreg.QueryValueEx(key, 'JygwOwner')[0]
            except FileNotFoundError:
                owner = ''
            if owner != OWNER:
                raise SystemExit('此启动链接已由其他程序或另一份项目占用，未改动注册表。')
    if remove:
        for suffix in (r'\shell\open\command', r'\shell\open', r'\shell', ''):
            try:
                winreg.DeleteKey(hive, KEY + suffix)
            except FileNotFoundError:
                pass
        return
    cmd = handler_command()
    with winreg.CreateKey(hive, KEY) as key:
        winreg.SetValueEx(key, 'JygwOwner', 0, winreg.REG_SZ, OWNER)
        winreg.SetValueEx(key, '', 0, winreg.REG_SZ, 'URL:力工推文工作台')
        winreg.SetValueEx(key, 'URL Protocol', 0, winreg.REG_SZ, '')
    with winreg.CreateKey(hive, KEY + r'\shell\open\command') as key:
        winreg.SetValueEx(key, '', 0, winreg.REG_SZ, cmd)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--remove', action='store_true')
    args = parser.parse_args()
    register(args.remove)
    print('已移除当前用户的启动链接。' if args.remove else '已启用当前用户的网页唤起功能。')
