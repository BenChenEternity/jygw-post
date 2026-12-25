"""Offline tests of the real visit preview, original image lifecycle and rejection paths."""
import base64
from io import BytesIO
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from PIL import Image
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'studio'),str(ROOT)]
import author
import branding
import drafting
import native
import workbuddy

UNIT = '云湖工程研究所'
PAGE = 'https://example.edu.cn/'
FILE = PAGE+'logo.png'
MARK = dict(page=PAGE,file=FILE,marking=UNIT,kind='logo')
HTML = ('<meta charset="utf-8"><title>'+UNIT+'</title><img src="/logo.png">').encode()


def image_bytes():
    buf = BytesIO()
    im = Image.new('RGBA',(380,120),(0,90,160,0))
    im.paste((0,90,160,255),(40,30,340,90))
    im.save(buf,format='PNG')
    return buf.getvalue()


def entry(text='',image=''):
    return dict(heading='',text=text,image=image,caption='',url='')


def response():
    return dict(title='启程｜走进'+UNIT,summary='',unitName=UNIT,marks=[MARK],
                sections={'b0':[entry('地点：'+UNIT)],'b3':[entry(image='B1')]},
                notices=['集合时间待核对。'])


def make_data():
    return dict(template='qc1',enabled=['b0','b3'],notes='参访'+UNIT)


def web(monkeypatch,html=HTML,data=None):
    hits = []
    def download(url,limit):
        hits.append(url)
        return {PAGE:html,FILE:image_bytes() if data is None else data}[url]
    monkeypatch.setattr(branding,'download',download)
    return hits


@pytest.fixture
def draft():
    d = drafting.Draft()
    yield d
    d.close()


def test_only_checked_unit_image_field_opens_search(monkeypatch,tmp_path):
    shape = author.schema({'b3':[]},{},template='qc1')
    assert 'marks' in shape['properties'] and 'sources' not in shape['properties']
    for key,part in [('qc1','b0'),('qc2','b3'),('yh1','b3')]:
        assert 'marks' not in author.schema({part:[]},{},template=key)['properties']
    commands = []
    def run(cmd,**kwargs):
        commands.append(cmd)
        reply=response()
        del reply['sections']['b0']
        (tmp_path/'result.json').write_text(json.dumps(dict(result=reply)),'utf8')
        return SimpleNamespace(returncode=0,stdout=b'')
    monkeypatch.setattr(author,'codex_path',lambda:'codex')
    monkeypatch.setattr(author.subprocess,'run',run)
    assert author.write(tmp_path,'',shape,[])['marks']==[MARK]
    assert '--search' in commands[0]


def test_verified_bytes_flow_to_preview_and_upload_only_on_explicit_save(draft,monkeypatch):
    hits = web(monkeypatch)
    result = draft.generate(make_data(),lambda m:None,writer=lambda *args:response())
    assert hits==[FILE] and list(result['previews'])==['B1']
    assert result['plan']['notices']==['集合时间待核对。']
    assert result['plan']['sources'][0]['url']==PAGE
    assert 'data-asset="B1"' in result['layout'] and PAGE not in result['layout']
    preview=Image.open(BytesIO(base64.b64decode(result['previews']['B1'].split(',')[1])))
    assert preview.getpixel((0,0))==(255,255,255)
    original = Path(draft.photos['B1']['path'])
    class Fake:
        def login(self): pass
        def upload_images(self,doc):
            assert len(doc['blocks'])==1
            assert Path(doc['blocks'][0]['path']).read_bytes()==original.read_bytes()==image_bytes()
            return {str(original):'https://img.xiumi.us/test/logo.png'}
        def save_new_draft(self,data,template):
            self.doc = data
            assert 'https://img.xiumi.us/test/logo.png' in json.dumps(data) and PAGE not in json.dumps(data)
            return {'show_id':'1234512345'},None
        def reload_saved(self,ident):return self.doc
    native.save(draft.plan,draft.photos,lambda *a,**kw:None,Fake())
    draft.close()
    assert not original.exists()


@pytest.mark.parametrize('failure',['wrong unit','no name','missing page','external image','corrupt','offline',
                                   'different marking','ambiguous','wrong id','no file'])
def test_unverified_never_enters_article(draft,monkeypatch,failure):
    reply = response()
    if failure=='wrong unit':reply['unitName']='其他工程研究所'
    if failure=='no name':reply['unitName']=''
    if failure=='different marking':reply['marks']=[dict(MARK,marking='云湖集团')]
    if failure=='missing page':reply['marks']=[dict(MARK,page='')]
    if failure=='wrong id':reply['sections']['b3']=[entry(image='P2')]
    if failure=='ambiguous':reply['marks']=[MARK,MARK]
    if failure=='no file':reply['marks']=[dict(MARK,file='')]
    if failure=='external image':reply['marks']=[dict(MARK,file='https://elsewhere.example/logo.png')]
    hits=web(monkeypatch,data=b'failed' if failure=='corrupt' else None)
    if failure=='offline':
        def offline(*args):
            hits.append(args[0])
            raise TimeoutError()
        monkeypatch.setattr(branding,'download',offline)
    with pytest.raises(author.Problem):
        draft.generate(make_data(),lambda msg:None,writer=lambda *args:reply)
    assert draft.version==0 and draft.plan is None
    assert hits==([FILE] if failure in ('corrupt','offline') else [])


def test_ai_attachment_selection_is_exact_and_does_not_change_qr(draft,monkeypatch):
    reply=response()
    reply['sections'].update(b3=[entry(image='P1')],b4=[entry(image='P2')])
    reply['marks']=[dict(MARK,file='P1',page='')]
    buf=BytesIO()
    Image.new('RGB',(250,250),'gray').save(buf,'PNG')
    files = [dict(name=name,data=base64.b64encode(data).decode()) for name,data in
             [('单位标志.png',image_bytes()),('本期报名二维码.png',buf.getvalue())]]
    hits=web(monkeypatch)
    result = draft.generate(dict(make_data(),enabled=['b0','b3','b4'],files=files),
                            lambda msg:None,writer=lambda *args:reply)
    assert set(result['previews'])=={'P1','P2'} and not hits
    assert [e['ref'] for e in result['plan']['flow'] if e['part'] in ('b3','b4') and e['kind']=='image']==['P1','P2']
    reply['sections']['b0'][0]['image']='P1'
    with pytest.raises(author.Problem,match='重复'):
        draft._render(reply,None)
    assert draft.version==1


def test_empty_selection_cannot_use_a_cached_photo(tmp_path,monkeypatch):
    hits=web(monkeypatch)
    images=branding.UnitImages(tmp_path,{})
    assert 'B1' in images.apply(response(),UNIT)[0]
    with pytest.raises(author.Problem):
        images.apply(dict(response(),marks=[]),UNIT)
    assert hits==[FILE]


def test_unreadable_logo():
    buf=BytesIO()
    Image.new('RGBA',(316,68),'white').save(buf,'PNG')
    with pytest.raises(ValueError,match='白底'):
        branding.validate_bytes(buf.getvalue())


def test_credited_building_uses_full_width_and_no_duplicate_signup_warning(draft,monkeypatch):
    web(monkeypatch)
    reply=dict(response(),marks=[dict(MARK,kind='sign')])
    reply['sections']['b4']=[]
    reply['notices'].append('未提供本期报名二维码或其他报名方式，请补充。')
    result=draft.generate(dict(make_data(),enabled=['b0','b3','b4']),lambda msg:None,writer=lambda *args:reply)
    assert len([n for n in result['plan']['notices'] if '报名' in n])==1
    assert [row['ref'] for row in result['plan']['flow'] if row.get('sign')]==['B1']
    from bs4 import BeautifulSoup
    photo=BeautifulSoup(result['layout'],'html.parser').select_one('img[data-asset="B1"]')
    assert 'width:100%' in photo['style'].replace(' ','')


def test_workbuddy_refresh_cache_and_new_revision_without_mark(draft,tmp_path,monkeypatch):
    hits=web(monkeypatch)
    monkeypatch.setattr(workbuddy,'INBOX',tmp_path)
    monkeypatch.setattr(workbuddy,'start',lambda phrase:dict(phrase=phrase))
    output=draft.generate(dict(make_data(),agent='workbuddy'),lambda msg:None)
    assert 'marks' in output['desktop']['phrase']
    assert 'unitName' in (draft.reply.parent/'request.md').read_text('utf8')
    for version,reply in enumerate((response(),dict(response(),title='修订'),dict(response(),marks=[]))):
        draft.reply.write_text(json.dumps(dict(reply,job=draft.code)),'utf8')
        if version==2:
            with pytest.raises(author.Problem):
                draft.refresh(version)
            assert draft.version==2 and draft.plan['title']=='修订'
        else:
            view=draft.refresh(version)
            assert view['previews'] and view['plan']['sources']
    assert hits==[FILE]


@pytest.mark.parametrize('url',['file:///abc','http://example.com','https://localhost/','https://a.local/',
                               'https://a.com:80/','https://a.com@remote.example','https://127.0.0.1/',
                               'https://internal.example/'])
def test_local_resources_blocked(monkeypatch,url):
    monkeypatch.setattr(branding.socket,'getaddrinfo',lambda *args,**kwargs:[(0,0,0,'',('192.168.0.1',443))])
    with pytest.raises(ValueError):
        branding.download(url,200)
