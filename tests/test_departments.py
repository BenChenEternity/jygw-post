"""Use a disposable library. No account, network, or persistent desktop profile."""
import base64
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import sys

from bs4 import BeautifulSoup
from PIL import Image
from playwright.sync_api import expect, sync_playwright
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'studio')]
from desktop import main
import departments
import drafting
import native
import render
import template_ai

SAMPLE = ROOT/'examples/academic/department.json'


def sample():
    return json.loads(SAMPLE.read_bytes())


@pytest.fixture
def library(tmp_path):
    return departments.Library(tmp_path/'library.sqlite')


def action(f, op, **kw):
    return dict(id=f['id'], revision=f['revision'], op=op, **kw)


def test_local_sync_failure_recovery_rollback_and_isolation(library, tmp_path):
    path = tmp_path/'department.json'
    path.write_bytes(SAMPLE.read_bytes())
    source = dict(kind='local', path=str(tmp_path), auto=True, editable=True)
    f = library.request(dict(op='link',source=source))
    g = library.request(dict(op='import',raw=path.read_text('utf8')))
    assert f['pack']==g['pack'] and f['id']!=g['id']
    path.write_text('{"name":"a","name":"b"}')
    with pytest.raises(main.Problem):
        library.request(action(f,'sync'))
    before = departments.Library(library.path).request({})['folders']
    assert before[1]==f and before[0]['pack']['name']=='就业工委'
    path.write_text(json.dumps(dict(sample(),name='新部门')))
    assert library.request(action(f,'check'))['revision']!=f['revision']
    assert library.request({})['folders'][1]==f
    new = library.request(action(f,'sync'))
    with pytest.raises(main.Problem):
        library.request(action(f,'save',pack=f['pack']))
    with pytest.raises(main.Problem):
        library.config('x.'+f['id']+'.notice',f['revision'])
    saved = library.request(action(new,'save',pack=dict(sample(),name='本地')))
    assert saved['modified']
    restored = library.request(action(saved,'rollback',seq=f['history'][0]['seq']))
    assert restored['pack']==sample() and restored['modified']
    assert library.request(action(g,'move',step=-1))['order'][1]==g['id']
    assert library.request(action(g,'delete'))['order']==['employment',f['id']]
    assert path.exists()


def test_github_fetch_uses_only_validated_raw_url(monkeypatch,library):
    seen=[]
    class Remote:
        def open(self, req, timeout):
            seen.append(req.full_url)
            return BytesIO(SAMPLE.read_bytes())
    monkeypatch.setattr(departments,'build_opener',lambda *_:Remote())
    source = dict(kind='github',repo='https://github.com/example/content',branch='main',path='docs/department.json')
    f = library.request(dict(op='link',source=source))
    assert seen[0].startswith('https://raw.githubusercontent.com/example/content/main/docs/department.json?')
    with pytest.raises(main.Problem):
        library.request(action(f,'save',pack=sample()))
    for change in [dict(repo='evil.example/x/y'),dict(path='../bad.json'),dict(branch='a?b')]:
        with pytest.raises(main.Problem):
            library.request(dict(op='link',source={**source,**change}))
    assert len(seen)==1
    assert library.request({})['folders'][-1]['pack']==sample()


@pytest.mark.parametrize('key,value',[
    ('color','red;display:none'),('icon','"></svg>'),('templates',[]),
    ('script','bad'),('id','../oops')])
def test_reject_unsafe_packs(library,key,value):
    p = sample()
    p['columns'][0][key]=value
    with pytest.raises(main.Problem):
        library.request(dict(op='save',pack=p))
    assert len(library.request({})['folders'])==1


def test_history_is_bounded(library):
    f = library.request(dict(op='save',pack=sample()))
    for i in range(14):
        f = library.request(action(f,'save',pack=dict(sample(),name=str(i))))
    assert len(f['history'])==10
    assert f['history']==library.request(action(f,'save',pack=f['pack']))['history']


def example_reply(cover='cover',url='https://example.org/'):
    return dict(title='讲座预告',summary='讲座',notices=[],cover=cover,sections={
        'b0':[dict(heading='',text='**周五**在一楼<会场>',image='',caption='',url=url)]
    })


@pytest.mark.parametrize('artwork',[False,True])
def test_flexible_draft_and_verified_save(library,artwork):
    p=sample()
    if artwork:
        buf=BytesIO()
        Image.new('RGB',(100,90),'red').save(buf,'PNG')
        for key in ('logo','qr','banner'):
            p[key]='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
    f=library.request(dict(op='save',pack=p))
    key='x.'+f['id']+'.notice'
    cfg=library.config(key,f['revision'])
    body=dict(template=key,enabled=['b0','credit'],notes='**周五**在一楼<会场> https://example.org/')
    def writer(root,request,shape,sheets):
        assert '学术部' in request and '就业工作委员会' not in request
        assert p['rules'] in request and p['columns'][0]['templates'][0]['rules'] in request
        assert not sheets and set(shape['properties']['sections']['properties'])=={'b0'}
        return example_reply('banner' if artwork else 'cover')
    draft=drafting.Draft()
    class Client:
        def login(self):pass
        def upload_images(self,doc):
            assert len(doc['blocks'])==(3 if artwork else 1)
            return {b['path']:'https://img.xiumi.us/test-'+str(i) for i,b in enumerate(doc['blocks'])}
        def save_new_draft(self,data,ref):
            assert ref==724511023 and data['cover'].startswith('https://img.xiumi.us/test-')
            self.data=data
            return {'show_id':34567},data
        def reload_saved(self,ident):
            return deepcopy(self.data)
    try:
        result=draft.generate(body,lambda *_:None,cfg,writer)
        soup=BeautifulSoup(result['layout'],'html.parser')
        assert '王青' not in soup.text and '撰稿' in soup.text and '学术部' in soup.text and '内容简介' not in soup.text
        assert '周五' in [v.text for v in soup.select('strong')]
        assert '<会场>' in soup.text and '请提前十分钟入场' in soup.text
        assert len(soup.select('img'))==(3 if artwork else 0)
        assert soup.a['href']=='https://example.org/'
        assert native.save(draft.plan,draft.photos,lambda *a,**k:None,Client()).endswith('/34567/cube/0')
    finally:
        draft.close()


def design_reply():
    return dict(department='学术部',column='学术报告',name='讲座',description='活动预告',
                icon='cap',color='#125599',heading='bar',align='justify',fontSize='16',
                title='讲座主题',rules='核实时间地点',credits=['撰稿','审核'],preface='欢迎**参加**',
                blocks=[dict(role='写稿',label='正文',content='介绍主题'),
                        dict(role='固定',label='说明',content='入场说明')])


def test_edge_folder_editor_roundtrip(tmp_path,library,monkeypatch):
    monkeypatch.setattr(main,'library',library)
    monkeypatch.setattr(main,'workspace',drafting.Workspace())
    monkeypatch.setattr(drafting.workbuddy,'INBOX',tmp_path/'tasks')
    monkeypatch.setattr(drafting.author,'codex_path',lambda:'test')
    class Conversation:
        def __init__(self,exe,folder):
            self.folder=folder
        def start(self,code):
            result=dict(example_reply(url=''),job=code)
            (self.folder/'reply.json').write_text(json.dumps(result),'utf8')
            return dict(agent='codex',opened=True)
        def rename(self,title):assert title=='讲座预告'
        def close(self):pass
        def open(self):return True
    monkeypatch.setattr(drafting.codex_session,'Session',Conversation)
    monkeypatch.setattr(drafting,'write',lambda *args:pytest.fail('expected interactive desktop'))
    monkeypatch.setattr(main,'codex_path',lambda:'test')
    def design(root,request,shape,sheets):
        if '更名为新讲座' in request:
            assert '欢迎**参加**' in request
            return dict(design_reply(),name='新讲座')
        url='https://mp.weixin.qq.com/s/example'
        assert url in request and 'readLinks' not in shape['properties']
        return design_reply()
    monkeypatch.setattr(template_ai.author,'write',design)
    monkeypatch.setattr(template_ai.branding,'download',lambda *_:pytest.fail('local article request'))
    html=tmp_path/'index.html'
    html.write_text(render.render(drafting.TEXTS.default),encoding='utf8')
    def dispatch(msg):
        try:
            data=main.dispatch(msg['action'],msg['body'],lambda *a,**k:None)
            return dict(id=msg['id'],done=True,data=data)
        except Exception as exc:
            return dict(id=msg['id'],done=True,failure=str(exc))
    with sync_playwright() as pw:
        channel='msedge' if sys.platform=='win32' else None
        if not channel and not Path(pw.chromium.executable_path).exists():
            pytest.skip('Requires Edge or Chromium')
        browser=pw.chromium.launch(channel=channel,headless=True)
        p=browser.new_page(viewport={'width':1376,'height':880})
        p.set_default_timeout(4000)
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('dialog',lambda d:d.accept())
        p.route('https://**/*',lambda r:r.abort())
        p.expose_function('hostCall',dispatch)
        p.add_init_script("""let listener,frames='';
         window.chrome.webview={
          addEventListener(name,fn){listener=fn},
          postMessage(packet){
           if(!['+','!'].includes(packet[0]))return;
           frames+=packet.slice(1);if(packet[0]==='+')return;
           const msg=JSON.parse(frames);frames='';
           window.hostCall(msg).then(result=>listener({data:'!'+JSON.stringify(result)}));
          }};""")
        p.goto(html.as_uri())
        p.wait_for_function('folders[0].revision')
        p.locator('[data-fold=employment]').click()
        expect(p.locator('#nav .nav')).to_have_count(0)
        p.click('#addFolder')
        expect(p.locator('#library select')).to_have_count(0)
        p.fill('#exampleText','https://mp.weixin.qq.com/s/example')
        p.click('#makeTemplate')
        expect(p.locator('#paper')).to_contain_text('入场说明')
        expect(p.locator('#heading')).to_contain_text('学术报告')
        expect(p.locator('#paper strong')).to_have_text('参加')
        p.fill('#notes','周五在一楼')
        p.click('#send')
        expect(p.locator('#paper')).to_contain_text('讲座预告')
        expect(p.locator('[data-conversation]')).to_contain_text('打开 Codex 会话')
        p.click('[data-conversation]')
        expect(p.locator('#publish')).to_be_enabled()
        p.click('#refreshText')
        p.fill('#exampleText','更名为新讲座')
        p.click('#makeTemplate')
        expect(p.locator('#heading')).to_contain_text('新讲座')
        expect(p.locator('#publish')).to_be_disabled()
        p.locator('[data-manage]').last.click()
        p.get_by_text('共享与同步').click()
        with p.expect_download() as download:
            p.click('[data-act=export]')
        data=json.loads(download.value.path().read_bytes())
        assert data['name']=='学术部' and '周五' not in str(data)
        p.click('#library header .close')
        p.click('#addFolder')
        p.set_input_files('#exampleFile',str(SAMPLE))
        p.click('#makeTemplate')
        expect(p.locator('#heading')).to_contain_text('学术讲座')
        p.reload()
        expect(p.locator('#nav .folderLine')).to_have_count(3)
        p.locator('[data-manage=employment]').click()
        p.get_by_text('共享与同步').click()
        with p.expect_download() as download:
            p.click('[data-act=export]')
        departments.encode(json.loads(download.value.path().read_bytes()))
        p.click('#library header .close')
        pack=tmp_path/'department.json'
        pack.write_bytes(SAMPLE.read_bytes())
        p.evaluate('(path)=>{chooseDirectory=async()=>path}',str(tmp_path))
        p.locator('[data-manage=employment]').click()
        p.get_by_text('共享与同步').click()
        p.click('[data-act=local]')
        expect(p.locator('#syncState')).to_contain_text('本地目录')
        pack.write_text(json.dumps(dict(sample(),name='改名测试')))
        p.evaluate('autoSync()')
        expect(p.locator('#nav .updateBadge')).to_have_count(1)
        p.locator('[data-manage]').last.click()
        p.click('[data-act=sync]')
        expect(p.locator('#nav')).to_contain_text('改名测试')
        p.locator('[data-manage]').last.click()
        p.click('[data-act=delete]')
        expect(p.locator('#nav')).not_to_contain_text('改名测试')
        assert pack.exists()
        assert not errors
        browser.close()
    main.workspace.close()
