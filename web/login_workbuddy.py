"""Open the official Tencent CLI in a visible terminal. It handles authentication itself."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'web'), str(ROOT)]
from workbuddy import workbuddy_command


def main():
    command = workbuddy_command()
    if not command or Path(command[-1]).name in ('codebuddy-lite-wb.mjs', 'codebuddy.js'):
        raise SystemExit('尚未安装交互式腾讯命令行。请先按 README 中的 WorkBuddy 说明完成项目内安装。')
    folder = ROOT / '.local/workbuddy/login'
    folder.mkdir(parents=True, exist_ok=True)
    print('请在腾讯官方界面完成登录。国内账号通常选择 Chinese Site。登录成功后可关闭本窗口。', flush=True)
    return subprocess.call([*command, '--strict-mcp-config', '--no-session-persistence', '--tools', ''], cwd=folder)


if __name__ == '__main__':
    sys.exit(main())
