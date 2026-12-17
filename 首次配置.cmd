@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
echo 力工推文工作台 - Windows 首次配置
echo 请先完整解压并保留此目录。需要 Python 3.11 或更高版本、Edge 或 Chrome。
echo 将在此目录安装 Python 依赖，为当前用户配置秀米账号并启用网页按需唤起。不会开机自启。
choice /c YN /m "继续配置吗？"
if not "%errorlevel%"=="1" exit /b 0
python -I -c "import sys;sys.exit(sys.version_info < (3,11))"
if errorlevel 1 (
    echo 请先安装 Python 3.11 或更高版本并加入 PATH。
    pause
    exit /b 1
)
call "%~dp0run.bat" --prepare-only
if errorlevel 1 exit /b 1
set "PYEXE=.venv\Scripts\python.exe"
choice /c YN /m "同时安装 WorkBuddy 桌面版写稿技能吗？使用 Codex 可选 N。"
if not "%errorlevel%"=="1" goto :account
"%PYEXE%" -I -B -X utf8 web\install_workbuddy.py
if errorlevel 1 goto :failed
:account
"%PYEXE%" -I -B -X utf8 web\setup_account.py
if errorlevel 1 goto :failed
"%PYEXE%" -I -B -X utf8 web\register_link.py
if errorlevel 1 goto :failed
echo 网页唤起已启用。可在工作台的「使用说明」中检测本机连接。
echo 尚未填写秀米账号时，请在生成前运行「配置秀米账号.cmd」。
pause
exit /b 0
:failed
echo 配置中断，请按上方提示处理后重试。
pause
exit /b 1
