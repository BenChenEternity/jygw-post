"""Local-only web surface for the existing JYGW writer."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import base64,json,os,secrets,sys,tempfile,threading,time,webbrowser

BASE=Path(__file__).resolve().parent
ROOT=BASE.parent
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(BASE))
from xiumi_writer import session
from xiumi_writer.browser import XiumiBrowser, AutomationError
from author import Problem,selection,collect,contacts,write,schema,prompt,codex_path
import workbuddy
from workbuddy import write_workbuddy
from native import prepare,save,article,fixed
from preview import draft_preview
from shared_text import TextStore
from render import render
TEXTS=TextStore()
LOCK=threading.Lock()
TOKEN=secrets.token_urlsafe(32)
PAGE=render(TEXTS.default,TOKEN).encode('utf-8')
ADDRESS='127.0.0.1:51871'
ORIGIN='http://'+ADDRESS
SITE='https://bencheneternity.github.io'
LIMIT=172*1024*1024
TICKETS={}
TICKET_LOCK=threading.Lock()
IDLE_SECONDS=20*60


def issue_ticket():
    # The public site never receives the reusable token embedded in the local page.
    with TICKET_LOCK:
        now=time.monotonic()
        for k in list(TICKETS):
            if TICKETS[k]<=now:del TICKETS[k]
        if len(TICKETS)>=32:del TICKETS[next(iter(TICKETS))]
        key=secrets.token_urlsafe(32)
        TICKETS[key]=now+180
        return key


def authorize(origin,key):
    if origin==ORIGIN:return bool(key and key==TOKEN)
    if origin!=SITE or not key:return False
    with TICKET_LOCK:return TICKETS.pop(key,0)>time.monotonic()

AGENTS={'codex':'Codex','workbuddy':'WorkBuddy 桌面版'}


def selected_agent(data):
    agent=data.get('agent','codex')
    if not isinstance(agent,str) or agent not in AGENTS:
        raise Problem('请选择 Codex 或 WorkBuddy。')
    return agent


def stream_job(data,notify,writer=None,client_factory=XiumiBrowser,config=None):
    agent=selected_agent(data)
    editions=(config or TEXTS.default)['templates']
    key,t,fields=selection(data,editions)
    if set(fields)=={'credit'}:raise Problem('请至少勾选一个正文模块。')
    if 'credit' in fields:
        missing=[label for label,person in t['credits'].items() if not person]
        if missing:fields['credit'][2]='、'.join(missing)
        else:del fields['credit']
    notify('正在读取本期材料和内嵌图片')
    with tempfile.TemporaryDirectory(prefix='jygw_') as temp:
        folder=Path(temp)
        source,photos=collect(data,folder)
        sheets=contacts(folder,photos)
        client=client_factory(headless=True,timeout=90,log=notify)
        try:
            with client:
                # Never spend the user's writer quota if they cancel the sign-in dialog.
                notify('正在确认秀米登录状态…')
                client.login()
                notify(f'已整理 {len(photos)} 张图片，正在准备 {AGENTS[agent]} 写稿材料')
                rules=(config or {}).get('rules','')
                request=prompt(key,t,fields,source,photos,rules,desktop=agent=='workbuddy')
                args=(folder,request,schema(fields,photos),sheets)
                if writer is not None:
                    result=writer(*args)
                elif agent=='workbuddy':
                    result=write_workbuddy(*args,notify=notify)
                else:
                    result=write(*args)
                plan=prepare(data,result,photos,source,editions)
                if config and config.get('error'):
                    plan['notices'].insert(0,config['error']+'，本稿采用'+config['source']+'文案，请核对前言和署名。')
                used={e['ref'] for e in plan['flow'] if e['kind']=='image' and e['ref'] not in fixed}
                local_urls = {k:'https://img.xiumi.us/local-check/'+k for k in used}
                preview = draft_preview(article(plan,local_urls), {**fixed,**local_urls})
                from PIL import Image
                import io
                previews={}
                for k in used:
                    with Image.open(photos[k]['path']) as im:
                        im.thumbnail((650,820))
                        buf=io.BytesIO();im.convert('RGB').save(buf,'JPEG',quality=85)
                        previews[k]='data:image/jpeg;base64,'+base64.b64encode(buf.getvalue()).decode('ascii')
                notify('稿件已生成，正在准备秀米原生组件',plan=plan,previews=previews,layout=preview)
                if data.get('completion')=='saved':
                    link=save(plan,photos,notify,client,verify_content=False)
                    notify('已保存到秀米草稿',saved=link,created=True)
                    return
                link=save(plan,photos,notify,client)
        except Problem:
            raise
        except AutomationError as exc:
            raise Problem(str(exc)) from None
        except (BrokenPipeError,ConnectionResetError):raise
        except Exception as exc:
            if client.stage=='重新打开核验':
                raise Problem('秀米草稿已保存。重新打开时未能确认内容和样式，请打开已有稿件核对，无需重复生成。') from None
            msg=str(exc) if isinstance(exc,(ValueError,RuntimeError)) and client.stage!='登录' else '请检查网络、登录状态或秀米编辑器版本。'
            raise Problem(client.stage+'未完成。'+msg[:450]) from None
        notify('已保存并核验秀米新稿',saved=link,verified=True)

def http_info():
    return {'service':'jygw-studio','nativeLayouts':1,'codex':bool(codex_path()),'workbuddy':bool(workbuddy.desktop_path()),
            'workbuddyMode':'desktop-skill-v1','workbuddySkill':workbuddy.installed(),
            'xiumiLogin':'official-v1'}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def cors(self):
        return (self.headers.get('Host')==ADDRESS and self.headers.get('Origin')==SITE
                and self.path in ('/connect','/generate','/desktop/open','/desktop/cancel','/xiumi/login','/xiumi/forget'))
    def end_headers(self):
        if self.cors():
            self.send_header('Access-Control-Allow-Origin',SITE)
            self.send_header('Vary','Origin')
        super().end_headers()
    def do_OPTIONS(self):
        want='GET' if self.path=='/connect' else 'POST'
        if not self.cors() or self.headers.get('Access-Control-Request-Method')!=want:
            return self.send_error(403)
        self.send_response(204)
        self.send_header('Access-Control-Allow-Methods',want)
        self.send_header('Access-Control-Allow-Headers','Content-Type, X-Local-Token, X-Jygw-Client')
        if self.headers.get('Access-Control-Request-Private-Network')=='true':
            self.send_header('Access-Control-Allow-Private-Network','true')
        self.end_headers()
    def send(self,code,kind):
        self.send_response(code);self.send_header('Content-Type',kind+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Connection','close');self.end_headers()
    def do_GET(self):
        if self.headers.get('Host')!=ADDRESS:return self.send_error(403)
        if self.path=='/':
            self.send(200,'text/html')
            self.wfile.write(PAGE)
        elif self.path=='/status':
            self.send(200,'application/json');self.wfile.write(json.dumps(http_info()).encode())
        elif self.path=='/connect':
            if not self.cors() or self.headers.get('X-Jygw-Client')!='direct-v1':return self.send_error(403)
            self.send(200,'application/json')
            self.wfile.write(json.dumps(dict(http_info(),ticket=issue_ticket())).encode())
        elif self.path in ('/fixed','/fixed?refresh=1'):
            if self.headers.get('X-Local-Token')!=TOKEN:return self.send_error(403)
            snapshot=TEXTS.refresh(force=self.path.endswith('=1'))
            self.send(200,'application/json')
            self.wfile.write(json.dumps(snapshot,ensure_ascii=False).encode())
        else:self.send_error(404)
    def do_POST(self):
        if self.path in ('/desktop/open','/desktop/cancel'):
            if (self.headers.get('Host')!=ADDRESS or self.headers.get('Origin') not in (ORIGIN,SITE)
                    or not workbuddy.control(self.headers.get('X-Local-Token'),self.path.split('/')[-1])):
                return self.send_error(403)
            self.send(200,'application/json');self.wfile.write(b'{"ok":true}')
            return
        if (self.path not in ('/generate','/xiumi/login','/xiumi/forget') or self.headers.get('Host')!=ADDRESS
            or self.headers.get_content_type()!='application/json'
            or not authorize(self.headers.get('Origin'),self.headers.get('X-Local-Token'))):return self.send_error(403)
        try:size=int(self.headers.get('Content-Length','0'))
        except ValueError:return self.send_error(400)
        if not 0<size<=LIMIT:return self.send_error(413)
        self.send(200,'application/x-ndjson')
        def emit(message,**more):
            self.wfile.write((json.dumps(dict(message=message,**more),ensure_ascii=False)+'\n').encode());self.wfile.flush()
        if not LOCK.acquire(blocking=False):
            emit('另一个任务还在运行，请稍后再试。',error=True);return
        try:
            self.connection.settimeout(90)
            data=json.loads(self.rfile.read(size))
            if not isinstance(data,dict):raise Problem('请检查提交的材料。')
            if self.path=='/xiumi/forget':
                if data != {'confirm':True}:
                    raise Problem('请先确认清除本机登录。')
                session.forget()
                emit('已清除排版助手中的秀米登录状态。下次生成时将重新登录。',done=True)
                return
            if self.path=='/xiumi/login':
                if data:
                    raise Problem('登录时无需提交材料。')
                with XiumiBrowser(headless=True,timeout=90,log=emit) as client:
                    client.login(fresh=True)
                    if not client.session_saved:
                        raise Problem('本机未能保存新的登录状态，请检查当前 Windows 用户权限。')
                emit('已登录秀米，下次生成将自动使用这个账号。',done=True)
                return
            agent=selected_agent(data)
            if agent=='codex' and not codex_path():raise Problem('本机未找到 Codex，请检查安装环境。')
            if agent=='workbuddy':
                if data.get('workbuddyMode')!='desktop-skill-v1':
                    raise Problem('请刷新网页后使用 WorkBuddy 桌面版。')
                if not workbuddy.desktop_path():raise Problem('未检测到 WorkBuddy 桌面版。')
                if not workbuddy.installed():raise Problem('请从网页下载写稿技能，在 WorkBuddy 的「添加技能」中上传 ZIP。')
            emit('正在同步 GitHub 固定文案和署名')
            snapshot={**TEXTS.refresh(force=True)}
            emit('已选定本稿的固定文案版本',config=dict(snapshot))
            snapshot['rules']=data.get('rules','')
            stream_job(data,emit,config=snapshot)
        except (BrokenPipeError,ConnectionResetError):pass
        except (ValueError,Problem,AutomationError) as exc:emit(str(exc)[:450],error=True)
        except Exception as exc:
            print('任务停止',type(exc).__name__,flush=True)
            msg='未能更新秀米登录状态，请检查浏览器和本机权限。' if self.path.startswith('/xiumi/') else '未能完成任务。请检查材料、写稿工具和秀米登录状态。'
            emit(msg,error=True)
        finally:
            self.server.last_use=time.monotonic()
            LOCK.release()


class LocalServer(ThreadingHTTPServer):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.last_use=time.monotonic()

    def run_on_demand(self):
        self.timeout=2
        while LOCK.locked() or time.monotonic()-self.last_use<IDLE_SECONDS:
            self.handle_request()

if __name__=='__main__':
    try:server=LocalServer(('127.0.0.1',51871),Handler)
    except OSError:
        from urllib.request import urlopen
        try:
            with urlopen(ORIGIN+'/status',timeout=2) as r:
                existing=json.loads(r.read(2048))
        except Exception:existing={}
        if existing.get('service')=='jygw-studio':
            if '--no-open' not in sys.argv and '--on-demand' not in sys.argv:webbrowser.open(ORIGIN)
            sys.exit(0)
        sys.exit('本地端口 51871 已被占用。若已启动工作台，请切回原窗口。')
    if '--on-demand' in sys.argv:
        with server:server.run_on_demand()
        sys.exit(0)
    print('力工推文工作台   '+ORIGIN+'   关闭当前窗口即可停止服务。',flush=True)
    if '--no-open' not in sys.argv:webbrowser.open(ORIGIN)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
