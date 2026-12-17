"""Local-only web surface for the existing JYGW writer."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import base64,json,os,secrets,sys,tempfile,threading,webbrowser

BASE=Path(__file__).resolve().parent
ROOT=BASE.parent
sys.path.insert(0,str(ROOT))
from xiumi_writer.config import credentials_path,load_credentials
from xiumi_writer.browser import XiumiBrowser
from author import Problem,selection,collect,contacts,write,schema,prompt,codex_path
from native import prepare,save,article,fixed
from shared_text import TextStore
from render import render
TEXTS=TextStore()
LOCK=threading.Lock()
TOKEN=secrets.token_urlsafe(32)
PAGE=render(TEXTS.default,TOKEN).encode('utf-8')
ADDRESS='127.0.0.1:51871'
ORIGIN='http://'+ADDRESS
LIMIT=172*1024*1024

def stream_job(data,notify,writer=write,client_factory=XiumiBrowser,credentials=load_credentials,config=None):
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
        notify(f'已整理 {len(photos)} 张图片，正在使用本地 Codex 撰稿和选图')
        result=writer(folder,prompt(key,t,fields,source,photos),schema(fields,photos),sheets)
        plan=prepare(data,result,photos,source,editions)
        if config and config.get('error'):
            plan['notices'].insert(0,config['error']+'，本稿采用'+config['source']+'文案，请核对前言和署名。')
        used={e['ref'] for e in plan['flow'] if e['kind']=='image' and e['ref'] not in fixed}
        article(plan,{k:'https://img.xiumi.us/local-check' for k in used})
        from PIL import Image
        import io
        previews={}
        for k in used:
            with Image.open(photos[k]['path']) as im:
                im.thumbnail((650,820))
                buf=io.BytesIO();im.convert('RGB').save(buf,'JPEG',quality=85)
                previews[k]='data:image/jpeg;base64,'+base64.b64encode(buf.getvalue()).decode('ascii')
        notify('稿件已生成，正在准备秀米原生组件',plan=plan,previews=previews)
        account=credentials()
        client=client_factory(account,headless=True,timeout=90,log=lambda msg:notify(client.redact(msg)))
        try:
            with client:link=save(plan,photos,notify,client)
        except (BrokenPipeError,ConnectionResetError):raise
        except Exception as exc:
            msg=client.redact(str(exc)) if isinstance(exc,(ValueError,RuntimeError)) else '请检查网络、登录状态或秀米编辑器版本。'
            raise Problem(client.stage+'未完成。'+msg[:450]) from None
        notify('已保存并核验秀米新稿',saved=link,verified=True)

def http_info():
    return {'service':'jygw-studio','codex':bool(codex_path()),'account':credentials_path().is_file()}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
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
        elif self.path in ('/fixed','/fixed?refresh=1'):
            if self.headers.get('X-Local-Token')!=TOKEN:return self.send_error(403)
            snapshot=TEXTS.refresh(force=self.path.endswith('=1'))
            self.send(200,'application/json')
            self.wfile.write(json.dumps(snapshot,ensure_ascii=False).encode())
        else:self.send_error(404)
    def do_POST(self):
        if (self.path!='/generate' or self.headers.get('Host')!=ADDRESS
            or self.headers.get('Origin')!=ORIGIN or self.headers.get('X-Local-Token')!=TOKEN
            or self.headers.get_content_type()!='application/json'):return self.send_error(403)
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
            if not codex_path():raise Problem('未找到本地 Codex CLI，请在安装 Codex 后重新启动工作台。')
            if not credentials_path().is_file():raise Problem('请先运行「配置秀米账号.cmd」保存本机秀米账号。')
            emit('正在同步 GitHub 固定文案和署名')
            snapshot=TEXTS.refresh(force=True)
            emit('已选定本稿的固定文案版本',config=snapshot)
            stream_job(data,emit,config=snapshot)
        except (BrokenPipeError,ConnectionResetError):pass
        except (ValueError,Problem) as exc:emit(str(exc)[:450],error=True)
        except Exception as exc:
            print('任务停止',type(exc).__name__,flush=True)
            emit('未能完成任务。请检查文档格式、Codex 和秀米账号设置。',error=True)
        finally:LOCK.release()

if __name__=='__main__':
    try:server=ThreadingHTTPServer(('127.0.0.1',51871),Handler)
    except OSError:
        from urllib.request import urlopen
        try:
            with urlopen(ORIGIN+'/status',timeout=2) as r:
                existing=json.loads(r.read(2048))
        except Exception:existing={}
        if existing.get('service')=='jygw-studio':
            if '--no-open' not in sys.argv:webbrowser.open(ORIGIN)
            sys.exit(0)
        sys.exit('本地端口 51871 已被占用。若已启动工作台，请切回原窗口。')
    print('力工推文工作台   '+ORIGIN+'   关闭当前窗口即可停止服务。',flush=True)
    if '--no-open' not in sys.argv:webbrowser.open(ORIGIN)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
