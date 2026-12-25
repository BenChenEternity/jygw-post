"""Private desktop transport. The child owns a WebView2 window, with no HTTP listener."""
import ctypes
from contextlib import nullcontext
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
import template_ai
from departments import Library
import generation
import profiles
import workbuddy
from author import Problem, codex_path, wechat_image
from xiumi_writer import session
from xiumi_writer.browser import AutomationError, XiumiBrowser


workspace = drafting.Workspace()
library = Library()


def available():
    return {'codex':bool(codex_path()),'workbuddy':bool(workbuddy.desktop_path())}


def dispatch(action,body,emit):
    if action=='wechatImage':
        return wechat_image(body)
    if action=='makeTemplate':
        return template_ai.create(body,emit)
    if action=='library':
        return library.request(body)
    if action=='link':
        link=body.get('url','')
        url=urlsplit(link)
        if (url.scheme!='https' or url.netloc not in {'github.com','xiumi.us'} or
                any(ord(c)<32 for c in link) or not webbrowser.open(link)):
            raise Problem('无法打开链接，请检查系统默认浏览器。')
        return {}
    if action=='tools':
        return available()
    if action=='accounts':
        # Only report local state. The official login window owns the credentials.
        return {'xiumiSaved':bool(session.load()), **available()}
    if action=='generate':
        generation.check()
        agent=drafting.selected_agent(body)
        if agent=='codex' and not codex_path():
            raise Problem('未检测到 Codex，请检查是否已安装。')
        if agent=='workbuddy' and not workbuddy.desktop_path():
            raise Problem('未检测到 WorkBuddy 桌面版。')
        if body.get('template','').startswith('x.'):
            config=library.config(body['template'],body.get('revision'))
            return workspace.generate(body,emit,config)
        edition=drafting.TEXTS.default['templates'].get(body.get('template'),{})
        if edition.get('type')=='回顾':
            emit('正在同步回顾文案…')
            config=dict(drafting.TEXTS.refresh(force=True))
            emit('回顾文案已就绪',config=dict(config))
        else:
            config=dict(drafting.TEXTS.default)
        config['rules']=body.get('rules','')
        return workspace.generate(body,emit,config)
    if not drafting.LOCK.acquire(timeout=10 if action == "discard" else 2):
        raise Problem('另一项操作尚未完成。')
    try:
        if action=='source':
            draft=workspace.drafts.get(body.get('template'))
            if not draft or not draft.plan or draft.version!=body.get('version'):
                raise Problem('稿件已更新，请从最新预览查看来源。')
            url=body.get('url')
            if not profiles.page_id(url) or not any(row['url']==url for row in draft.plan.get('sources',[])):
                raise Problem('该网址不在本稿的资料来源中。')
            if not webbrowser.open(url):
                raise Problem('无法打开资料来源，请检查系统默认浏览器。')
            return {}
        if action=='forget':
            session.forget()
            return {'message':'本机登录状态已清除。'}
        if action=='login':
            with XiumiBrowser(headless=True,timeout=90,log=emit) as client:
                client.login(fresh=True)
                if not client.session_saved:
                    raise Problem('无法保存登录状态，请检查当前 Windows 用户权限。')
            return {'message':'登录成功，新稿将保存在这个秀米账号下。'}
        if action in ('refresh','publish','discard','recopy','openConversation'):
            return workspace.action(action,body,emit)
        raise Problem('未知操作。')
    finally:
        drafting.LOCK.release()


def run_host(host):
    # Frames are bounded for large base64 attachments. Never write requests or replies to a log.
    lock=threading.Lock()
    jobs={}
    jobs_lock=threading.Lock()
    def send(message):
        text=json.dumps(message,ensure_ascii=False,separators=(',',':'))
        with lock:
            for offset in range(0,len(text),262144):
                piece=text[offset:offset+262144]
                prefix='!' if offset+len(piece)==len(text) else '+'
                host.stdin.write((prefix+piece+'\n').encode('utf-8'))
            host.stdin.flush()

    def run(request, job):
        seq=request['id']
        def emit(message,**extra):
            generation.check()
            send(dict(id=seq,data=dict(message=message,**extra)))
        response=dict(id=seq,done=True)
        try:
            with job or nullcontext():
                response['data']=dispatch(request['action'],request['body'],emit)
        except generation.Cancelled:
            return
        except Problem as exc:
            # The AI owns its conversation. Never display raw tool output or schema errors.
            if request['action']=='refresh':
                response['data']={'waiting':True}
            elif request['action'] in ('publish','recopy') and any(word in str(exc) for word in ('JSON','回稿','任务码','本次模板')):
                response['failure']='稿件尚未更新完成，请在原会话中确认。'
            elif request['action']=='makeTemplate' and any(word in str(exc) for word in ('JSON','会话','回稿')):
                response['failure']='尚未收到可用模板，请检查范文或在 AI 中补充说明。'
            else:
                response['failure']=str(exc)[:450]
        except AutomationError:
            response['failure']='秀米操作未完成，请检查网络和登录状态。'
        except OSError:
            response['failure']='无法访问本机文件或窗口，请检查权限。'
        except Exception:
            response['failure']='任务未完成，请检查材料和工具。若已点击发布，请先查看「我的秀米」。'
        if job:
            with jobs_lock:
                if jobs.get(seq) is not job:
                    return
                del jobs[seq]
        if host.poll() is None:
            send(response)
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
            if request['action']=='recopyTemplate':
                # Only the waiting worker can copy its own instruction. Never accept
                # arbitrary clipboard text or a filesystem path from the UI.
                with jobs_lock:
                    pending=jobs.get(request['body'].get('target'))
                    retry=pending.template_recopy if pending else None
                    if retry is not None:
                        retry.set()
                send(dict(id=request['id'],data={'queued':retry is not None},done=True))
                continue
            # Register before scheduling. A second click may arrive before the worker starts.
            job=None
            if request['action']=='cancel':
                target=request['body'].get('target')
                try:
                    with jobs_lock:
                        pending=jobs.get(target)
                        stopped=bool(pending and pending.cancel())
                        if stopped:
                            del jobs[target]
                except OSError:
                    send(dict(id=request['id'],failure='未能停止本次写稿，请重试。',done=True))
                    continue
                if stopped:
                    send(dict(id=target,data={'cancelled':True},done=True))
                send(dict(id=request['id'],data={'cancelled':stopped},done=True))
                continue
            with jobs_lock:
                if jobs and request['action'] not in ('tools','link'):
                    send(dict(id=request['id'],failure='另一项操作尚未完成。',done=True))
                    continue
                if request['action'] in ('generate','makeTemplate'):
                    job=jobs[request['id']]=generation.Generation()
                    if request['action']=='makeTemplate' and request['body'].get('agent')=='workbuddy':
                        job.template_recopy=threading.Event()
            threading.Thread(target=run,args=(request,job),daemon=True).start()
    with jobs_lock:
        for job in jobs.values():
            job.cancel()
        jobs.clear()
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
