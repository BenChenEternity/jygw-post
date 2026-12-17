"""Private desktop transport. The child owns a WebView2 window, with no HTTP listener."""
import ctypes
import json
from pathlib import Path
import subprocess
import sys
import threading
import webbrowser
from urllib.parse import urlsplit

FROZEN = getattr(sys,'frozen',False)
ROOT = Path(sys._MEIPASS) if FROZEN else Path(__file__).resolve().parents[1]
if not FROZEN:
    sys.path[:0] = [str(ROOT/'studio'),str(ROOT)]

import drafting
import workbuddy
from author import Problem, codex_path
from xiumi_writer import session
from xiumi_writer.browser import AutomationError, XiumiBrowser


workspace = drafting.Workspace()


def available():
    return {'codex':bool(codex_path()),'workbuddy':bool(workbuddy.desktop_path())}


def dispatch(action,body,emit):
    if action=='link':
        link=body.get('url','')
        url=urlsplit(link)
        if (url.scheme!='https' or url.netloc not in {'github.com','xiumi.us'} or
                any(ord(c)<32 for c in link) or not webbrowser.open(link)):
            raise Problem('无法打开链接，请检查系统默认浏览器。')
        return {}
    if action=='tools':
        return available()
    if not drafting.LOCK.acquire(timeout=10 if action == "discard" else 2):
        raise Problem('另一项操作尚未完成。')
    try:
        if action=='forget':
            session.forget()
            return {'message':'本机登录状态已清除。'}
        if action=='login':
            with XiumiBrowser(headless=True,timeout=90,log=emit) as client:
                client.login(fresh=True)
                if not client.session_saved:
                    raise Problem('无法保存登录状态，请检查当前 Windows 用户权限。')
            return {'message':'登录成功，新稿将保存在这个秀米账号下。'}
        if action in ('refresh','publish','discard','recopy'):
            return workspace.action(action,body,emit)
        if action!='generate':
            raise Problem('未知操作。')
        agent=drafting.selected_agent(body)
        if agent=='codex' and not codex_path():
            raise Problem('未检测到 Codex，请检查是否已安装。')
        if agent=='workbuddy' and not workbuddy.desktop_path():
            raise Problem('未检测到 WorkBuddy 桌面版。')
        emit('正在同步固定文案和署名…')
        config=dict(drafting.TEXTS.refresh(force=True))
        emit('已选定本稿的固定文案版本',config=dict(config))
        config['rules']=body.get('rules','')
        return workspace.generate(body,emit,config)
    finally:
        drafting.LOCK.release()


def run_host(host):
    # Frames are bounded for large base64 attachments. Never write requests or replies to a log.
    lock=threading.Lock()
    def send(message):
        text=json.dumps(message,ensure_ascii=False,separators=(',',':'))
        with lock:
            for offset in range(0,len(text),262144):
                piece=text[offset:offset+262144]
                prefix='!' if offset+len(piece)==len(text) else '+'
                host.stdin.write((prefix+piece+'\n').encode('utf-8'))
            host.stdin.flush()

    def run(request):
        seq=request['id']
        def emit(message,**extra):
            send(dict(id=seq,data=dict(message=message,**extra)))
        try:
            result=dispatch(request['action'],request['body'],emit)
            send(dict(id=seq,data=result,done=True))
        except Problem as exc:
            send(dict(id=seq,failure=str(exc)[:450],done=True))
        except AutomationError:
            send(dict(id=seq,failure='秀米操作未完成，请检查网络和登录状态。',done=True))
        except (BrokenPipeError,OSError) as exc:
            if host.poll() is None:
                send(dict(id=seq,failure='无法访问本机文件或窗口，请检查权限。',done=True))
        except Exception:
            send(dict(id=seq,failure='任务未完成，请检查材料和工具。若已点击发布，请先查看「我的秀米」。',done=True))
    data=bytearray()
    for packet in host.stdout:
        if packet[:1] not in (b'+',b'!'):
            continue
        data.extend(packet[1:].rstrip(b'\r\n'))
        if len(data)>173*1024*1024:
            raise ValueError('request too large')
        if packet.startswith(b'!'):
            request=json.loads(data)
            data.clear()
            threading.Thread(target=run,args=(request,),daemon=True).start()
    return host.wait()


def main():
    binary=ROOT/'host'/'JygwWindow.exe'
    host=subprocess.Popen([str(binary)],cwd=binary.parent,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        return run_host(host)
    finally:
        if host.poll() is None:
            host.terminate()
        host.wait()
        workspace.close()


if __name__=='__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        ctypes.windll.user32.MessageBoxW(None,'工作台启动失败。请确认 Windows 可以运行 WebView2。\n'+type(exc).__name__,
                                          '力工推文工作台',0x10)
        sys.exit(1)
