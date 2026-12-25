"""Integration checks for explicit reading requests and fail-closed AI results."""
import base64
from io import BytesIO
import json
from PIL import Image
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'studio'),str(ROOT)]
import ai_contract
import author
import branding
import drafting
import template_ai
import workbuddy


LINK='https://mp.weixin.qq.com/s/demo?x=1&y=2'
SECOND='https://university.example/news/1'
DATA=dict(template='pt1',enabled=['b0'],notes='本期周五在一楼。',supplement=LINK)
ROW=dict(heading='活动安排',text='**周五**在一楼。',image='',caption='',url='')
ARTICLE=dict(title='讲座预告',summary='讲座',notices=[],sections={'b0':[ROW]})


@pytest.mark.parametrize('supplement',['',LINK+'\n'+SECOND,'其他学校曾参观一号实验室，9:00 集合。'])
def test_task_separates_sources_and_allows_background_search(supplement):
    picked=author.selection(DATA)
    prompt=author.prompt(*picked,DATA['notes'],{},supplement=supplement)
    task=json.loads(prompt.split('输入材料如下\n',1)[1])
    assert task['本期材料']==DATA['notes'] and task['补充资料']==supplement
    assert '主动检索' in prompt and '以本期材料' in prompt and '不能说明本次也会参观' in prompt
    assert '过滤评论区、广告和推荐阅读' in prompt and '内置网页工具' in prompt


@pytest.mark.parametrize('error',[None,'链接要求微信验证','json','duplicates'])
def test_codex_reads_directly_or_stops_once(monkeypatch,error):
    calls=[]
    monkeypatch.setattr(branding,'download',lambda *_:pytest.fail('local download'))
    monkeypatch.setattr(author,'codex_path',lambda:'codex')
    def run(cmd,**kwargs):
        calls.append(cmd)
        request=kwargs['input'].decode()
        assert '--search' in cmd and '--json' not in cmd and LINK in request
        assert '不访问网络' not in request and 'features.shell_tool=false' in cmd
        shape=json.loads((kwargs['cwd']/'schema.json').read_text('utf8'))
        success,failure=shape['properties']['result']['anyOf']
        assert ai_contract.validate(dict(ARTICLE,references=[],webImages=[]),success)
        assert 'readLinks' not in success['properties']
        assert ai_contract.validate({'error':'原因'},failure)
        reply=ARTICLE
        if error=='链接要求微信验证':reply={'error':error}
        packet=json.dumps(dict(result=reply))
        if error=='json':packet='{'
        if error=='duplicates':packet='{"result":{},"result":'+json.dumps(ARTICLE)+'}'
        (kwargs['cwd']/'result.json').write_text(packet,'utf8')
        return SimpleNamespace(returncode=0,stdout=None)
    monkeypatch.setattr(author.generation,'run',run)
    space=drafting.Workspace()
    try:
        if error:
            with pytest.raises(author.Problem,match='尚未收到完整结果' if error=='链接要求微信验证' else None):
                space.generate(DATA,lambda *_:None,None)
            assert not space.drafts
        else:
            view=space.generate(DATA,lambda *_:None,None)
            assert '周五' in view['layout'] and LINK not in view['layout']
        assert len(calls)==1
    finally:
        space.close()


@pytest.mark.parametrize('bad',[dict(ROW,text='**未闭合'),dict(ROW,image='P1'),
                                dict(ROW,caption='无图'),dict(ROW,url=SECOND)])
def test_bad_layout_is_rejected_without_editing_or_retry(bad):
    draft=drafting.Draft()
    calls=[]
    result=dict(ARTICLE,sections={'b0':[bad]})
    original=json.dumps(result)
    try:
        def write(*args):
            calls.append(1)
            return result
        with pytest.raises(author.Problem):
            draft.generate(DATA,lambda *_:None,writer=write)
        assert not draft.version and not draft.plan and calls==[1]
        assert json.dumps(result)==original
    finally:
        draft.close()


def test_supplement_cannot_supply_a_signup_link():
    reply=dict(ARTICLE,sections={'b0':[dict(ROW,url=LINK)]})
    draft=drafting.Draft()
    try:
        with pytest.raises(author.Problem,match='链接无效'):
            draft.generate(DATA,lambda *_:None,writer=lambda *_:reply)
        assert not draft.plan
    finally:
        draft.close()


def test_workbuddy_links_error_and_explicit_revision(tmp_path,monkeypatch):
    monkeypatch.setattr(workbuddy,'INBOX',tmp_path)
    monkeypatch.setattr(workbuddy,'start',lambda phrase:dict(opened=True,copied=True))
    draft=drafting.Draft()
    try:
        out=draft.generate(dict(DATA,agent='workbuddy'),lambda *_:None)
        phrase=out['desktop']['phrase']
        assert '网页搜索' in phrase and '不联网' not in phrase and LINK not in phrase
        task=(draft.reply.parent/'request.md').read_text('utf8')
        assert LINK in task and 'readLinks' not in task and '补充资料' in task
        draft.reply.write_text(json.dumps(dict(job=draft.code,error='微信要求验证')),'utf8')
        for _ in range(2):
            with pytest.raises(author.Problem,match='尚未收到完整结果'):
                draft.refresh(0)
        assert draft.plan is None
        draft.reply.write_text(json.dumps(dict(ARTICLE,job=draft.code)),'utf8')
        assert draft.refresh(0)['version']==1
        assert any(x['text']=='周五在一楼。' for x in draft.plan['flow'])
    finally:
        draft.close()
    assert not list(tmp_path.iterdir())


def test_workbuddy_template_link_cannot_use_attachment_on_failure(tmp_path,monkeypatch):
    monkeypatch.setattr(workbuddy,'INBOX',tmp_path)
    monkeypatch.setattr(branding,'download',lambda *_:pytest.fail('local download'))
    monkeypatch.setattr(author,'write',lambda *_:pytest.fail('agent switched'))
    def start(phrase):
        assert '内置网页工具' in phrase and '不联网' not in phrase
        folder=next(tmp_path.iterdir())
        task=(folder/'request.md').read_text('utf8')
        assert LINK in task and '备用.txt' in task and 'readLinks' not in task
        (folder/'reply.json').write_text(json.dumps(dict(job=folder.name,error='需要验证')),'utf8')
        return dict(opened=True,copied=True)
    monkeypatch.setattr(workbuddy,'start',start)
    with pytest.raises(author.Problem,match='尚未收到完整结果'):
        template_ai.create(dict(agent='workbuddy',sample=LINK,files=[dict(name='备用.txt',data='QUJD')]),
                           lambda *a,**k:None)
    assert not list(tmp_path.iterdir())

@pytest.mark.parametrize('desktop',[True,False])
def test_article_does_not_wait_for_optional_materials_or_legacy_rules(desktop):
    chosen=author.selection(dict(template='yl1',enabled=['b1','b2','b4']))
    old=('缺少关键安排才请用户确认。\n无法查证时在会话中询问用户需要补充的材料。\n'
         '只凭明确的文图关系、图片文字、文件名或图注匹配人物照。正文分两段。')
    task=author.prompt(*chosen,'周四（5月28日）14:30–16:30，模拟展示。',{},old,desktop=desktop)
    if desktop:
        task=workbuddy.instructions('ABC123',task,author.schema(chosen[2],{}),[])
    assert '不要向用户提问' in task and '直接交稿' in task
    assert '不询问身份' in task and '证件照' in task and '示意图' in task
    assert '省略报名模块' in task and '未列面向对象就省略' in task
    assert '不按今天更改' in task and '正文分两段' in task
    for stale in ('暂停交稿','在会话中询问用户','只凭明确的文图关系','才请用户确认','在当前会话中提问'):
        assert stale not in task


@pytest.mark.parametrize('desktop',[False,True])
def test_declarative_style_survives_cached_rules_without_editing_quotes(desktop):
    old=('按议程顺序写。预告可以大胆设问。替他多追问一步。'
         '例如，面对两个岗位，怎样判断自己更喜欢哪一个？'
         '把提纲写成不同的问题。必要时改为编辑设问。')
    source='请保留嘉宾原话“你还记得第一次进实验室吗？”'
    chosen=author.selection(dict(template='yl1',enabled=['b0','b3']))
    task=author.prompt(*chosen,source,{},old,desktop=desktop)
    if desktop:
        task=workbuddy.instructions('ABC123',task,author.schema(chosen[2],{}),[])
    instructions,data=task.split('输入材料如下\n',1)
    assert '用两段陈述写本期预告' in instructions and '第二段自然交代本期嘉宾' in instructions
    assert '不在结尾向读者发问' in instructions and '不编造提问' in instructions
    assert json.loads(data)['本期材料']==source
    assert '按议程顺序写' in data and task.count('？')==1
    assert not any(v in task for v in ('大胆设问','替他多追问','写成不同的问题','编辑设问'))


def test_department_template_and_local_rules_default_to_statements():
    rules=(ROOT/'config/writing-rules.md').read_text('utf8')
    assert '所有栏目默认使用陈述句' in rules and '？' not in rules
    spec=dict(author.templates['pt1'],department='院系',column='交流',brand={})
    task=author.prompt('custom',spec,{'b0':['写稿','分享','活动内容']},'活动主题',{},rules)
    assert '初稿和每次修订都默认使用陈述句' in task
    assert '标题、摘要、导语、小标题、正文、图注、配图文案和结尾' in task
    assert '用户明确要求问句时例外' in task


@pytest.mark.parametrize('template',['yl1','gz1'])
def test_single_guest_illustration_with_no_registration_is_previewable(template):
    files=[]
    for i in range(4):
        buf=BytesIO()
        Image.new('RGB',(200,250) if i==3 else (360,200),(25*i,35,80)).save(buf,'PNG')
        files.append(dict(name=f'example{i}.png',data=base64.b64encode(buf.getvalue()).decode()))
    registration='b4' if template=='yl1' else 'b3'
    payload=dict(template=template,enabled=['b1','b2',registration],notes='5月28日 14:30，嘉宾分享，模拟展示',files=files)
    def writer(folder,request,shape,sheets):
        assert 'P4' in request and sheets
        guest=dict(ROW,heading='嘉宾甲',text='分享求职经历。',image='P4',caption='示意图')
        return dict(ARTICLE,sections={'b1':[dict(ROW,heading='活动时间',text='5月28日 14:30')],'b2':[guest],registration:[]})
    draft=drafting.Draft()
    try:
        view=draft.generate(payload,lambda *_:None,writer=writer)
        assert set(view['previews'])=={'P4'}
        assert '示意图' in view['layout'] and '5月28日' in view['layout']
        assert '面向对象' not in view['layout'] and '报名问卷' not in view['layout']
        assert not view['plan']['notices']
    finally:
        draft.close()


def test_ai_can_explicitly_omit_unverified_optional_modules(monkeypatch):
    monkeypatch.setattr(branding,'download',lambda *_:pytest.fail('unrequested image'))
    data=dict(template='qc1',enabled=['b0','b2','b3','b4'],notes='本期周五在一楼集合。')
    def writer(folder,task,shape,sheets):
        assert '在会话中询问用户' not in task and '向用户说明需要补充' not in task
        return dict(ARTICLE,sections=dict(b0=[ROW],b2=[],b3=[],b4=[]),unitName='',sources=[],marks=[])
    draft=drafting.Draft()
    try:
        result=draft.generate(data,lambda *_:None,writer=writer)
        assert result['version']==1 and '在一楼' in result['layout']
        assert not result['previews'] and not result['plan'].get('sources')
    finally:
        draft.close()
