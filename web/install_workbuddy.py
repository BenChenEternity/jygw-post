"""Register the local WorkBuddy desktop skill for the current user only."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'web'), str(ROOT)]
from workbuddy import install, installed
from author import Problem

if __name__ == '__main__':
    try:
        install()
        if not installed():
            raise Problem('未能核对技能文件。')
    except (OSError, Problem) as error:
        sys.exit('安装失败。' + str(error))
    print('已安装「力工写稿」技能。如 WorkBuddy 尚未识别，请重新打开桌面版。')
