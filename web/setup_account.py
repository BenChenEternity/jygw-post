"""Set up the current Windows user's local Xiumi account."""
import getpass
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from xiumi_writer.config import Credentials, credentials_path, save_credentials


def main():
    if sys.platform != 'win32' or not sys.stdin.isatty():
        sys.exit('请在 Windows 交互式终端运行此工具。')
    print('秀米账号仅保存在当前 Windows 用户的本机加密设置中。')
    if credentials_path().is_file() and input('已有账号设置。输入 Y 重新设置，直接回车保留原设置。 ').strip().lower() != 'y':
        return
    username = input('秀米账号 ').strip()
    if not username:
        return
    password = getpass.getpass('秀米密码（输入时不显示） ')
    if not password or password != getpass.getpass('请再输入一次密码 '):
        sys.exit('密码为空或两次输入不一致，设置没有更改。')
    save_credentials(Credentials(username, password))
    print('已保存。重新打开工作台即可使用。')


if __name__ == '__main__':
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit('已取消。')
