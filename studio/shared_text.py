"""Public, read-only GitHub text. Use a single validated version per job."""
import sys, hashlib, json, os, re, threading, time
from copy import deepcopy
from pathlib import Path
from urllib.request import Request, urlopen
from http.client import HTTPException
from emphasis import MARK, manual_runs, fixed_runs

HERE=Path(__file__).resolve().parent
CATALOG=json.loads((HERE/'catalog.json').read_text('utf-8'))
REPO='BenChenEternity/jygw-post'
BRANCH='main'
FILE='config/fixed-text.json'
URL=f'https://raw.githubusercontent.com/{REPO}/{BRANCH}/{FILE}'
EDIT_URL=f'https://github.com/{REPO}/edit/{BRANCH}/{FILE}'
LIMIT=192*1024
CACHE=Path(os.environ.get('LOCALAPPDATA',HERE.parent))/'JygwStudio'/REPO/'last-valid.json'

def check(ok):
    if not ok:raise ValueError('固定文案格式不正确')

def unique(pairs):
    check(len(dict(pairs))==len(pairs))
    return dict(pairs)

def single(value,size):
    check(isinstance(value,str) and len(value)<=size and not re.search(r'[\x00-\x1f\ud800-\udfff]',value))
    return value.strip()

def names(value):
    check(isinstance(value,dict) and len(value)<=20)
    result={}
    for role,person in value.items():
        check(re.fullmatch(r'[\w· -]{1,16}',role) and role.strip()==role and role.strip())
        result[role]=single(person,140)
    return result

def read_block(key,role,lines,optional=False):
    check(isinstance(lines,list) and len(lines)<=250)
    value='\n'.join(single(line,6000) for line in lines)
    check(len(value)<=6000 and (value.strip() or (optional and not lines)))
    plain=MARK.sub(r'\1',value)
    check('**' not in plain)
    # Preserve the exact emphasis colors of the source edition when unchanged.
    runs=fixed_runs(key,role,plain)
    original=''.join('**'+r['text']+'**' if r.get('style') else r['text'] for r in runs)
    return plain,runs if original==value else manual_runs(key,value)

def decode(raw):
    check(len(raw)<=LIMIT)
    data=json.loads(raw.decode('utf-8-sig'),object_pairs_hook=unique)
    check(isinstance(data,dict) and data.get('格式版本')==1)
    common=names(data['通用署名'])
    editions=data['版式']
    templates=deepcopy(CATALOG['templates'])
    check(isinstance(editions,dict) and len(editions)==len(templates))
    for key,t in templates.items():
        column=next(c['name'] for c in CATALOG['columns'] if key.startswith(c['key']))
        item=editions[column+(t['type'] if key!='pt1' else '')]
        check(isinstance(item,dict))
        runs=t['fixedRuns']={}
        note=t.get('note','前言' if key=='pt1' else '编者按')
        t['note']=note
        old=t.get('text','')
        if t['type']=='回顾':
            t['text'],runs['preface']=read_block(key,'preface',item[note])
            if t['text']!=old:t.pop('warning',None)
        else:
            # The packaged catalog owns the preface, even when decoding an older cache.
            t['text']=old
            runs['preface']=fixed_runs(key,'preface',old)
        if 'intro' in t:
            t['intro'],runs['intro']=read_block(key,'intro',item['栏目引语'])
        for row in t['blocks']:
            if row[0]=='固定':
                row[2],runs['closing']=read_block(key,'closing',item[row[1]])
        if 'org' in t:
            t['org']=single(item['主办单位'],240)
            check(t['org'])
            runs['org']=fixed_runs(key,'org','【主办单位】\n'+t['org'])
        roles=item['署名顺序']
        check(isinstance(roles,list) and 1<=len(roles)<=20 and all(isinstance(k,str) for k in roles))
        check(len(set(roles))==len(roles))
        overrides=names(item['署名'])
        check(set(overrides)<=set(roles))
        defaults={**common,**overrides}
        check(set(roles)<=set(defaults))
        t['credits']={role:defaults[role] for role in roles}
        t['credit']='、'.join(roles)
    return {'templates':templates,'revision':hashlib.sha256(raw).hexdigest()[:12]}

def download():
    # A fresh URL bypasses the branch URL's CDN cache. No Git credentials are sent.
    headers={'Cache-Control':'no-cache','User-Agent':'JYGW-Studio'}
    try:
        req=Request(URL+'?t='+str(time.time_ns()),headers=headers)
        with urlopen(req,timeout=5) as r:
            return r.read(LIMIT+1)
    except (OSError,HTTPException):
        req=Request(f'https://api.github.com/repos/{REPO}/contents/{FILE}?ref={BRANCH}',
                    headers={**headers,'Accept':'application/vnd.github.raw+json'})
        with urlopen(req,timeout=5) as r:
            return r.read(LIMIT+1)

class TextStore:
    def __init__(self,default=Path(getattr(sys,'_MEIPASS',HERE.parent))/FILE,cache=CACHE,fetch=download):
        self.lock=threading.Lock()
        self.fetch=fetch
        self.cache=cache
        self.default=decode(default.read_bytes())
        self.last=None
        self.checked=0
        try:
            with cache.open('rb') as f:self.last=decode(f.read(LIMIT+1))
        except (OSError,ValueError,TypeError,KeyError,RecursionError):pass

    def refresh(self,force=False):
        with self.lock:
            if not force and self.checked and time.monotonic()-self.checked<20:
                return self.snapshot
            error=''
            try:
                raw=self.fetch()
                fresh=decode(raw)
            except (OSError,HTTPException):
                error='GitHub 连接失败'
            except (ValueError,KeyError,TypeError,RecursionError):
                error='GitHub 文案格式有误'
            else:
                if not self.last or fresh['revision']!=self.last['revision']:
                    try:
                        self.cache.parent.mkdir(parents=True,exist_ok=True)
                        tmp=self.cache.with_suffix('.tmp')
                        tmp.write_bytes(raw)
                        tmp.replace(self.cache)
                    except OSError:pass
                self.last=fresh
            self.checked=time.monotonic()
            self.snapshot={**(self.last or self.default),'source':('缓存' if self.last else '内置') if error else 'GitHub',
                           'error':error,'checked':time.strftime('%H:%M:%S')}
            return self.snapshot
