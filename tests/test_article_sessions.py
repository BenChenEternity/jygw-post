"""Exercise the JSON file exchange and the real RPC client with an offline stdio peer."""
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

from PIL import Image
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'studio'),str(ROOT)]
import author
import branding
import codex_session
import drafting
import workbuddy
from desktop import main


def reply(code,title='参访预告'):
    item=dict(heading='',text='**周五**集合',image='',caption='',url='')
    return dict(job=code,title=title,summary='简讯',sections={'b0':[item]},notices=[])


@pytest.fixture
def app_server(tmp_path,monkeypatch):
    # This program speaks just the lifecycle requests. It cannot invoke an AI.
    program=tmp_path/'peer.py'
    program.write_text(r"""
import json,sys
from pathlib import Path
for line in sys.stdin.buffer:
    data=json.loads(line)
    with Path(sys.argv[1]).open('a',encoding='utf8') as log:
        log.write(json.dumps(data)+'\n')
    if 'id' not in data:continue
    result={}
    if data['method']=='thread/start':result={'thread':{'id':sys.argv[2]}}
    if data['method']=='turn/start':
        print(json.dumps({'method':'item/agentMessage/delta','params':{'delta':'private'}}),flush=True)
    print(json.dumps({'id':data['id'],'result':result}),flush=True)
""",encoding='utf8')
    original=subprocess.Popen
    jobs=[]
    links=[]
    def spawn(cmd,**kwargs):
        assert cmd==['offline-provider','app-server','--listen','stdio://']
        name=tmp_path/f'rpc{len(jobs)}.jsonl'
        ident=str(uuid4())
        jobs.append((name,ident))
        return original([sys.executable,'-u',str(program),str(name),ident],**kwargs)
    monkeypatch.setattr(codex_session.subprocess,'Popen',spawn)
    monkeypatch.setattr(codex_session.os,'startfile',links.append,raising=False)
    monkeypatch.setattr(workbuddy,'INBOX',tmp_path/'tasks')
    monkeypatch.setattr(author,'codex_path',lambda:'offline-provider')
    monkeypatch.setattr(drafting,'write',lambda *a:pytest.fail('silent switch to headless generation'))
    return jobs,links


def test_isolated_visible_conversations_and_title_sync(app_server):
    jobs,links=app_server
    space=drafting.Workspace()
    data=dict(template='pt1',notes='周五集合',supplement='其他学校周四集合',enabled=['b0'],conversation=True)
    try:
        output=space.generate(data,lambda *_:None,None)
        d=space.drafts['pt1']
        assert output['desktop']==dict(agent='codex',opened=True)
        assert links==['codex://threads/'+jobs[0][1]]
        task=(d.reply.parent/'request.md').read_text('utf8')
        assert '"本期材料": "周五集合"' in task and '"补充资料": "其他学校周四集合"' in task
        assert 'readLinks' not in task and 'private' not in task
        ref=dict(template='pt1',key=d.key,version=0)
        space.action('openConversation',ref,None)
        assert links[-1]==links[0] and len(links)==2
        space.generate(dict(data,template='yl1'),lambda *_:None,None)
        other=space.drafts['yl1']
        assert other.code!=d.code and links[-1]!=links[0]
        d.reply.write_text(json.dumps(reply(other.code)),'utf8')
        with pytest.raises(author.Problem,match='任务码'):
            d.refresh(0)
        assert not d.plan and not other.plan
        d.reply.write_text(json.dumps(reply(d.code)),'utf8')
        first=d.refresh(0)
        assert first['version']==1 and '周四' not in first['layout']
        assert d.refresh(1)=={}
        d.reply.write_text('{"job":','utf8')
        with pytest.raises(author.Problem):
            d.publish(1,lambda *_:None,client_factory=lambda **kw:pytest.fail('attempted publish'))
        assert d.version==1 and d.plan['title']=='参访预告'
        d.reply.write_text(json.dumps(reply(d.code,'走进研究所')),'utf8')
        newer=d.publish(1,lambda *_:None,client_factory=lambda **kw:pytest.fail('published unseen revision'))
        assert newer['version']==2 and newer['plan']['title']=='走进研究所'
        assert other.refresh(0)=={}
        log=[json.loads(row) for row in jobs[0][0].read_text('utf8').splitlines()]
        assert [v['method'] for v in log]==['initialize','initialized','thread/start','turn/start','thread/name/set','thread/name/set']
        assert [v['params']['name'] for v in log[-2:]]==['参访预告','走进研究所']
        assert '不要向用户提问' in log[2]['params']['developerInstructions']
        assert '初稿和每次修订都默认使用陈述句' in log[2]['params']['developerInstructions']
        assert '无需提问' in log[3]['params']['input'][0]['text']
        assert log[2]['params']['ephemeral'] is False
        assert log[2]['params']['cwd']==str(d.reply.parent)
        assert log[2]['params']['config']['web_search']=='live'
        assert d.code in log[3]['params']['input'][0]['text']
        assert all(v['params']['threadId']==jobs[0][1] for v in log[3:])
        with pytest.raises(author.Problem):
            space.action('openConversation',dict(ref,key=other.key),None)
    finally:
        space.close()
    assert not list(workbuddy.INBOX.iterdir())
    assert d.session.process.poll() is not None and other.session.process.poll() is not None


def test_only_complete_ai_json_is_synced(app_server,monkeypatch):
    space=drafting.Workspace()
    monkeypatch.setattr(main,'workspace',space)
    try:
        data=dict(template='pt1',notes='通知',enabled=['b0'],conversation=True)
        space.generate(data,lambda *_:None,None)
        d=space.drafts['pt1']
        old=d.reply
        old.write_text(json.dumps(reply(d.code)),'utf8')
        assert d.refresh(0)['version']==1
        space.generate(data,lambda *_:None,None)
        new=space.drafts['pt1']
        assert new.reply!=old and not old.exists()
        assert new.refresh(0)=={}
        assert d.session.process.poll() is not None
    finally:
        space.close()


def test_supplement_alone_is_not_an_activity():
    d=drafting.Draft()
    try:
        with pytest.raises(author.Problem,match='请添加活动材料'):
            d.generate(dict(template='pt1',enabled=['b0'],supplement='https://example.org'),
                       lambda *_:None,writer=lambda *a:pytest.fail('no core material'))
    finally:
        d.close()


def test_research_assets_are_attributed_and_never_inserted_without_reference(monkeypatch):
    image=BytesIO()
    Image.new('RGB',(480,320),'blue').save(image,'PNG')
    calls=[]
    def fetch(url,limit):
        calls.append(url)
        return image.getvalue()
    monkeypatch.setattr(branding,'download',fetch)
    item=reply('unused')
    del item['job']
    row=item['sections']['b0'][0]
    page='https://school.example/about'
    file='https://cdn.example/campus.png'
    item.update(references=[dict(title='学校简介',url=page,fact='研究方向')],
                webImages=[dict(ref='W1',page=page,file=file,description='学校官方建筑配图')])
    d=drafting.Draft()
    try:
        data=dict(template='pt1',notes='周五集合',enabled=['b0'])
        with pytest.raises(author.Problem,match='未对应'):
            d.generate(data,lambda *_:None,writer=lambda *args:item)
        assert calls==[]
        row.update(image='W1',caption='资料图')
        result=d._render(item,None)
        assert 'W1' in result['previews'] and calls==[file]
        assert [s['url'] for s in d.plan['sources']]==[page,page]
        assert page not in result['layout'] and file not in result['layout']
        row.update(image='',caption='')
        item.update(webImages=[],references=[])
        result=d._render(item,None)
        assert not result['previews'] and not result['plan'].get('sources')
        assert calls==[file]
    finally:
        d.close()


def test_thread_launch_never_interprets_generated_input(monkeypatch):
    monkeypatch.setattr(codex_session.os,'startfile',lambda *_:pytest.fail('invalid launch'),raising=False)
    assert not codex_session.open_thread('https://other.example/')


def sample_png(color='white',size=(1150,500)):
    # Small deterministic test payload. It is never used as a real article image.
    buf=BytesIO()
    im=Image.new('RGB',size,color)
    im.putpixel((0,0),(25,30,40))
    im.save(buf,'PNG')
    return buf.getvalue()


def image_row(ref, text=''):
    return dict(heading='',text=text,image=ref,caption='',url='')


@pytest.mark.parametrize('key,section',[
    ('yl1','b0'),('yl2','b1'),('gz1','b0'),('gz2','b1'),('yh1','b2'),
    ('qc1','b0'),('qc2','b0'),('hj1','b1'),('lf1','b1'),('pt1','b0')
])
def test_ai_image_reference_all_editions(key,section):
    from bs4 import BeautifulSoup
    import native
    def writer(folder,request,shape,sheets):
        assert '仅当版式确实需要' in request and 'G1.png' in request
        assert 'G1' in shape['properties']['sections']['properties'][section]['items']['properties']['image']['enum']
        (folder/'G1.png').write_bytes(sample_png())
        assert any(p.name=='lifeng-card.png' for p in sheets)==(key=='lf1')
        return dict(title='示例',summary='',sections={section:[image_row('G1')]},notices=[])
    draft=drafting.Draft()
    try:
        view=draft.generate(dict(template=key,enabled=[section],notes='活动信息'),lambda *_:None,writer=writer)
        assert set(view['previews'])=={'G1'}
        doc=BeautifulSoup(view['layout'],'html.parser')
        assert len(doc.select('img[data-asset=G1]'))==1
        url='https://img.xiumi.us/test/image.png'
        output=native.article(draft.plan,{'G1':url})
        assert json.dumps(output).count(url)==1
    finally:
        draft.close()


def test_mixed_images_revisions_and_native_registration(app_server):
    import base64
    import artwork
    from bs4 import BeautifulSoup
    jobs,_=app_server
    files=[dict(name=label+'.png',data=base64.b64encode(sample_png(color)).decode())
           for label,color in [('嘉宾海报','red'),('本期报名二维码','navy')]]
    draft=drafting.Draft()
    try:
        draft.generate(dict(template='lf1',enabled=['b0','b1','b2','b3'],notes='活动预告',
                            files=files,conversation=True),lambda *_:None)
        folder=draft.reply.parent
        assert (folder/'lifeng-card.png').read_bytes()==artwork.EXAMPLE.read_bytes()
        log=[json.loads(row) for row in jobs[0][0].read_text('utf8').splitlines()]
        assert 'G1.png' in log[2]['params']['developerInstructions']
        assert any(i.get('path','').endswith('lifeng-card.png') for i in log[3]['params']['input'])
        sections=dict(b0=[image_row('P1')],b1=[image_row('G1')],
                      b2=[image_row('P2','长按识别二维码即可报名')],b3=[image_row('','欢迎参加')])
        packet=dict(reply(draft.code),sections=sections)
        draft.reply.write_text(json.dumps(packet),'utf8')
        with pytest.raises(author.Problem,match='配图'):
            draft.refresh(0)
        assert draft.version==0
        (folder/'G1.png').write_bytes(sample_png())
        view=draft.refresh(0)
        assert view['version']==1 and set(view['previews'])=={'P1','G1','P2'}
        soup=BeautifulSoup(view['layout'],'html.parser')
        assert [im['data-asset'] for im in soup.select('img') if im['data-asset'] in view['previews']]==['P1','G1','P2']
        assert soup.get_text().count('活动信息')==soup.get_text().count('活动报名')==1
        assert '长按识别二维码即可报名' in soup.get_text()
        assert 'width:50%' in soup.select_one('[data-asset=P2]')['style']
        assert draft.refresh(1)=={}
        (folder/'G1.png').write_bytes(sample_png('green'))
        changed=draft.publish(1,lambda *_:None,client_factory=lambda **kw:pytest.fail('unseen image'))
        assert changed['version']==2 and changed['previews']['G1']!=view['previews']['G1']
        assert changed['previews']['P2']==view['previews']['P2']
        sections['b1']=[image_row('P1','不允许把活动信息写成一段文字')]
        draft.reply.write_text(json.dumps(packet),'utf8')
        with pytest.raises(author.Problem):
            draft.refresh(2)
        assert draft.version==2
    finally:
        draft.close()
    assert not folder.exists()


@pytest.mark.parametrize('case',['unreadable','tiny','portrait','blank','hardlink','outside'])
def test_reject_invalid_images(tmp_path,case):
    import artwork
    target=tmp_path/'G1.png'
    if case=='hardlink':
        original=tmp_path/'source.png'
        original.write_bytes(sample_png())
        target.hardlink_to(original)
    elif case=='unreadable':
        target.write_bytes(b'bad image')
    elif case=='blank':
        Image.new('RGB',(1150,500),'white').save(target)
    elif case=='outside':
        target.write_bytes(sample_png())
    else:
        target.write_bytes(sample_png(size=(100,50) if case=='tiny' else (1000,1400)))
    with pytest.raises(author.Problem):
        artwork.load('../G1' if case=='outside' else 'G1',tmp_path,tmp_path,card=True)


def test_generated_artwork_protected_slots_and_department_images():
    for key,section in [('lf1','b0'),('lf1','b2'),('yl1','b4'),('qc1','b3'),('qc2','b8')]:
        fields=author.sections(author.templates[key])
        shape=author.schema({section:fields[section]}, {'P1':{}}, template=key)
        refs=shape['properties']['sections']['properties'][section]['items']['properties']['image']['enum']
        assert 'P1' in refs and 'G1' not in refs
    custom=author.schema({'b0':['写稿','介绍','']},{},template='custom',brand={})
    assert 'G1' in custom['properties']['sections']['properties']['b0']['items']['properties']['image']['enum']
    assert 'G1' not in custom['properties']['cover']['enum']


def test_workbuddy_original_and_generated_share_one_upload(tmp_path,monkeypatch):
    import base64
    from contextlib import nullcontext

    monkeypatch.setattr(workbuddy,'INBOX',tmp_path/'tasks')
    monkeypatch.setattr(workbuddy,'start',lambda phrase:dict(copied=True,opened=True))
    uploaded=[]
    class LocalClient:
        def login(self):
            pass

        def upload_images(self,doc):
            uploaded.extend(block['path'] for block in doc['blocks'])
            return {path:f'https://img.xiumi.us/test/{i}.png' for i,path in enumerate(uploaded)}

        def save_new_draft(self,data,source):
            self.paper=data
            assert 'G1.png' not in json.dumps(data)
            return dict(show_id=12345),data

        def reload_saved(self,ident):
            return self.paper

    draft=drafting.Draft()
    try:
        file=dict(name='现场.png',data=base64.b64encode(sample_png('red')).decode())
        result=draft.generate(dict(template='pt1',enabled=['b0'],files=[file],agent='workbuddy'),lambda *_:None)
        assert 'G1.png' in result['desktop']['phrase']
        folder=draft.reply.parent
        (folder/'G1.png').write_bytes(sample_png('blue'))
        packet=dict(reply(draft.code),sections={'b0':[image_row('P1'),image_row('G1','示意图')]})
        draft.reply.write_text(json.dumps(packet),'utf8')
        assert set(draft.refresh(0)['previews'])=={'P1','G1'}
        assert not uploaded
        assert draft.publish(1,lambda *a,**kw:None,client_factory=lambda **kw:nullcontext(LocalClient()))['verified']
        assert uploaded==[draft.photos[ref]['path'] for ref in ('P1','G1')]
    finally:
        draft.close()
    assert not folder.exists()
