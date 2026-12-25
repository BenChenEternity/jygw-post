"""Offline integration tests. No Agent, login, network or save operations."""
from pathlib import Path
import sys, io, base64, json, tempfile
from copy import deepcopy
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'studio'),str(ROOT)]
import drafting,native,author
from xiumi_writer.template import content_signature
from docx import Document
from PIL import Image
from xiumi_writer.verification import verify_saved
class Fake:
    stage='测试'
    def __init__(self,*a,**kw):pass
    def __enter__(self):return self
    def __exit__(self,*a):pass
    def login(self):pass
    def redact(self,t):return t
    def upload_images(self,doc):return {b['path']:'https://img.xiumi.us/offline-'+str(i) for i,b in enumerate(doc['blocks'])}
    def save_new_draft(self,data,source):
        assert not data.get('showId')
        self.a=data
        return {'show_id':12345},data
    def reload_saved(self,id):return deepcopy(self.a)
class Broken(Fake):
    def reload_saved(self,id):
        a=deepcopy(self.a)
        a['title']='changed'
        return a
def row(txt,name='',image=''):
    return dict(text=txt,heading=name,image=image,caption='',url='')
for key,t in author.templates.items():
    fields=author.sections(t)
    enabled=[id for id,b in fields.items() if b[0]!='固定']
    excluded='credit'
    data={'template':key,'enabled':enabled,'notes':'会议材料'}
    res={'title':'新稿','sections':{id:([] if fields[id][0]=='选图' else [row('正文**重点**测试'+id)]) for id in enabled},'summary':'测试'}
    res['sections'][excluded]=[row('旧人员')]
    plan=native.prepare(data,res,{},'')
    article=native.article(plan,{})
    signature=content_signature(article)
    assert signature[0][1].split('/')[-1].startswith('396e4f4a'),signature[0]
    assert '旧人员' not in str(signature) and '===正文' not in str(signature) and '图1 图注' not in str(signature)
    assert 'showId' not in article and 'owner' not in article
    assert 'targetContext' in article and 'cubes' in article
    if t.get('text'):assert t['text'].split('\n')[0].replace(' ','')[:24] in str(signature).replace(' ','')
    assert verify_saved(article,deepcopy(article))['verified']
    print(key,len(signature),'OK')
def file(name,content):return {'name':name,'data':base64.b64encode(content).decode()}
def testpic(color):
    b=io.BytesIO()
    Image.new('RGB',(8,8),color).save(b,'PNG')
    return b.getvalue()
doc=Document()
doc.add_paragraph('双嘉宾文字测试')
doc.add_paragraph('分享顺序：林甲、陈乙。主持人：朱丙。')
doc.add_picture(io.BytesIO(testpic('green')))
buf=io.BytesIO();doc.save(buf)
data={'template':'yl1','enabled':['b2'],'files':[file('陈乙.png',testpic('red')),file('林甲.png',testpic('blue')),file('会务.docx',buf.getvalue())]}
def fake(root,task,shape,sheets):
    assert '双嘉宾文字测试' in task and 'P3' in task and len(sheets)==1
    assert '自动识别本期全部分享嘉宾' in task and '用户指定嘉宾' not in task
    info=json.loads(task.split('输入材料如下\n',1)[1])
    assert info['图片编号及文件名']['P2']=='林甲.png' and '林甲、陈乙' in info['本期材料']
    assert set(shape['properties']['sections']['properties'])=={'b2'}
    return {'title':'本期双嘉宾','summary':'摘要','sections':{'b2':[row('简介A','林甲','P2'),row('简介B','陈乙','P1')]},'notices':[]}
for mode in (Fake,Broken):
    log=[]
    def emit(text,**more):log.append((text,more))
    draft=drafting.Draft()
    output=draft.generate(data,emit,writer=fake)
    try:
        with mode() as client:native.save(output['plan'],draft.photos,emit,client)
    except author.Problem as exc:
        assert mode==Broken and '核验失败' in str(exc)
        assert log[-1][1]['checking'].endswith('/12345/cube/0')
    else:assert mode==Fake
    finally:draft.close()
    plan=output['plan']
    assert [x['ref'] for x in plan['flow'] if x['kind']=='image' and x['ref'].startswith('P')]==['P2','P1']
    assert [x['text'] for x in plan['flow'] if x['kind']=='sub']==['林甲','陈乙']
    assert '禁用模块' not in str(plan) and '错误署名' not in str(plan)
    print(mode.__name__,'OK')
with tempfile.TemporaryDirectory() as folder:
    source,photos=author.collect(data,Path(folder))
    for pics in [('P1','P2'),('P3','P3'),('','')]:
        rows=[row('简介A','林甲',pics[0]),row('简介B','陈乙',pics[1])]
        result={'title':'照片归属测试','sections':{'b2':rows}}
        if pics[0]:
            try:native.prepare(data,result,photos,source)
            except author.Problem:continue
            raise AssertionError('Duplicate or conflicting guest photo should stop the draft')
        plan=native.prepare(data,result,photos,source)
        assert [x['text'] for x in plan['flow'] if x['kind']=='body']==['简介A','简介B']
        assert not any(x.get('ref') in photos for x in plan['flow'])
        assert not plan['notices']
    for key,t in author.templates.items():
        for k,b in author.sections(t).items():
            if b[1] not in author.guest_titles:continue
            payload={'template':key,'enabled':[k],'notes':'林甲分享'}
            s,p=author.collect(payload,Path(folder))
            assert '自动识别本期全部分享嘉宾' in author.prompt(*author.selection(payload),s,p)
            plan=native.prepare(payload,{'title':'单人','sections':{k:[row('分享内容','林甲')]}},p,s)
            assert [x['text'] for x in plan['flow'] if x['kind']=='sub']==['林甲']
    payload={'template':'yl1','enabled':['b0'],'notes':'本期预告'}
    assert '自动识别本期全部分享嘉宾' not in author.prompt(*author.selection(payload),'本期预告',{})
    print('Guest modules OK')
with tempfile.TemporaryDirectory() as folder:
    from pypdf import PdfReader,PdfWriter
    w=PdfWriter();w.add_blank_page(width=500,height=500)
    stream=io.BytesIO();w.write(stream)
    try:author.collect(dict(template='pt1',enabled=['b0'],files=[file('扫描页.pdf',stream.getvalue())]),Path(folder))
    except author.Problem as e:assert '扫描页' in str(e)
    else:raise AssertionError()
    print('PDF OK')
import shared_text
from emphasis import presets
raw=(ROOT/shared_text.FILE).read_bytes()
start=shared_text.decode(raw)
assert set(start['templates'])==set(author.templates)
settings=json.loads(raw)
settings['版式']['共振预告'].update(署名={},署名顺序=['文字','编辑','审核'])
settings['版式']['阅·力预告']['署名顺序']=['文字','编辑','审核']
settings['通用署名'].update(文字='默认撰稿',编辑='默认编辑',审核='默认审核')
settings['版式']['阅·力预告'].update(编者按=['不应使用的远程文案'],栏目引语=['**新引语**'],
    主办单位='测试单位',署名={'文字':'','编辑':'栏目编辑'})
settings['版式']['启程回顾']['前言']=['第一段','**新编者按**']
settings['版式']['共振回顾']['栏目寄语']=['新的寄语']
settings['版式']['普通推文']['前言']=['**可选前言**']
updated=json.dumps(settings,ensure_ascii=False).encode()
with tempfile.TemporaryDirectory() as folder:
    cache=Path(folder)/'last.json'
    def offline():raise OSError()
    store=shared_text.TextStore(cache=cache,fetch=offline)
    assert store.refresh()['source']=='内置'
    store.fetch=lambda:updated
    new=store.refresh(force=True)
    assert new['source']=='GitHub' and new['revision']!=start['revision']
    for key,t in start['templates'].items():
        if t['type']!='回顾':
            assert new['templates'][key]['text']==t['text']
            assert new['templates'][key]['fixedRuns']['preface']==t['fixedRuns']['preface']
    assert new['templates']['gz2']['fixedRuns']['closing']==[dict(text='新的寄语')]
    broken_mark=updated.replace('**新编者按**'.encode(),'**新编者按'.encode())
    for invalid in (b'{',b'{}',b'{"a":1,"a":3}',broken_mark,updated[:50]):
        store.fetch=lambda:invalid
        snapshot=store.refresh(force=True)
        assert snapshot['source']=='缓存' and snapshot['revision']==new['revision']
        assert cache.read_bytes()==updated
    store=shared_text.TextStore(cache=cache,fetch=offline)
    assert store.refresh()['revision']==new['revision']
    print('Config and recovery OK')
def check_byline(key,enabled,override=None):
    data={'template':key,'enabled':enabled,'notes':'文字：本期作者'}
    if override:data['preface']=override
    def generate(root,task,shape,sheets):
        fields=shape['properties']['sections']['properties']
        assert '默认审核' not in task and '栏目编辑' not in task
        assert 'credit' not in fields and '本期作者' not in task
        return {'title':'测试文章','summary':'摘要','notices':[],'sections':{'b0':[row('正文')]}}
    draft=drafting.Draft()
    try:plan=draft.generate(data,lambda *a,**kw:None,writer=generate,config=new)['plan']
    finally:draft.close()
    assert '不应出现' not in str(plan)
    return plan['flow']
flow=check_byline('yl1',['b0','credit'])
pref=next(x for x in flow if x['kind']=='preface')
assert pref['text']==author.templates['yl1']['text']
review=next(x for x in check_byline('qc2',['b0']) if x['kind']=='preface')
assert review['text']=='第一段\n新编者按' and review['runs'][-1]['style'].startswith('font-weight:700')
assert '仅本机' in str(check_byline('qc2',['b0'],'**仅本机**'))
assert [x['text'] for x in flow if x['kind']=='poem']==['新引语','【主办单位】\n测试单位']
blank='文字  |  \u3000\u3000\n编辑  |  \u3000\u3000\n审核  |  \u3000\u3000'
assert flow[-1]['text']==blank
assert '栏目编辑' not in str(content_signature(native.article({'key':'yl1','title':'测试','summary':'','color':'#8c0000','flow':flow},{})))
flow=check_byline('yl1',['b0'],'**仅本机**')
assert '仅本机' not in str(flow) and flow[-1]['kind']=='credit'
assert flow[-1]['text']==blank
flow=check_byline('gz1',['b0','credit'])
assert flow[-1]['text']==blank
for key, t in start['templates'].items():
    section=next(k for k,b in author.sections(t).items() if k!='credit' and b[0]!='固定' and b[0]!='选图')
    payload={'template':key,'enabled':[section,'credit']}
    result={'title':'测试', 'sections':{section:[row('正文')], 'credit':[]}}
    plan=native.prepare(payload,result,{},'',start['templates'])
    byline=plan['flow'][-1]
    expected=[label+'  |  \u3000\u3000' for label in t['credits']]
    assert byline['kind']=='credit' and byline['text'].splitlines()==expected
    saved=native.article(plan,{})['cubes'][0]['pages'][0]['layers'][0]['comps']['items'][-1]
    assert saved['txt1']['text'].count('<p>')==len(t['credits'])
print('Fixed bylines, overrides, missing names and native components OK')
print('PASS')
