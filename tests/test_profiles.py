"""Exercise scoped online research without contacting a search engine or writing a draft."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'studio'),str(ROOT)]
import author
import drafting
import native
import profiles
import workbuddy
from desktop import main

UNIT='云湖工程研究所'
URL='https://university.example/visit?id=1'
SOURCE=dict(title='学院赴云湖工程研究所参访',unit=UNIT,url=URL,fact='研究所开展结构疲劳试验。')


def model_reply(part, text, sources):
    entry=dict(text=text,heading='',image='',url='',caption='')
    return dict(title='本次参访',summary='',sections={part:[entry]},sources=sources,notices=[])


def event(url,ref='turn1view0',domain='university.example'):
    item=dict(type='web_search',action={'type':'other'},results=[
        dict(url=url,ref_id=ref,title='访问报道',domain=domain)])
    return json.dumps(dict(type='item.completed',item=item)).encode()


@pytest.mark.parametrize('key,part',[('qc1','b2'),('yh1','b1'),('qc2','b2')])
def test_background_search_always_available_and_profile_fields_scoped(tmp_path,monkeypatch,key,part):
    commands=[]
    def execute(cmd,**kw):
        commands.append(cmd)
        result=model_reply(part, UNIT+'开展结构疲劳试验。研究所设有疲劳试验台。',[SOURCE])
        if 'sources' not in shape['properties']:
            result=model_reply('b0','地点：一楼',[])
            del result['sources']
        (tmp_path/'result.json').write_text(json.dumps(dict(result=result)),'utf8')
        return SimpleNamespace(returncode=0,stdout=event(URL))
    monkeypatch.setattr(author,'codex_path',lambda:'codex')
    monkeypatch.setattr(author.subprocess,'run',execute)
    fields=author.sections(author.templates[key])
    for ids in [[part],['b0']]:
        shape=author.schema({k:fields[k] for k in ids},{},template=key)
        author.write(tmp_path,'',shape,[])
        assert '--search' in commands[-1] and '--json' not in commands[-1]
        assert ('sources' in shape['properties'])==(part in ids)


@pytest.mark.parametrize('events',[
    event(URL,'turn0search0'),event(URL,domain=None),event(URL+'2'),b'',b'not-json\n'
])
def test_search_telemetry_is_not_required_for_ai_output(tmp_path,monkeypatch,events):
    monkeypatch.setattr(author,'codex_path',lambda:'codex')
    monkeypatch.setattr(author.subprocess,'run',lambda *a,**kw:SimpleNamespace(returncode=0,stdout=events))
    (tmp_path/'result.json').write_text(json.dumps(dict(result=model_reply('b2',UNIT+'开展研究。',[SOURCE]))),'utf8')
    reply=author.write(tmp_path,'',author.schema({'b2':[]},{},template='qc1'),[])
    assert reply['sources']==[SOURCE]


@pytest.mark.parametrize('url', ['javascript:bad()', 'https://localhost/', 'https://a.edu.cn@other.com/', 'file:///C:/', 'http://127.0.0.1'])
def test_invalid_citation_links(url):
    with pytest.raises(ValueError):
        profiles.validate_sources([dict(SOURCE,url=url)],UNIT,UNIT)


def test_profile_sources_are_local_and_bound_to_the_current_revision(monkeypatch):
    data=dict(template='qc1',enabled=['b2'],notes='参观'+UNIT)
    space=drafting.Workspace()
    monkeypatch.setattr(main,'workspace',space)
    links=[]
    monkeypatch.setattr(main.webbrowser,'open',lambda url:links.append(url) or True)
    responses=iter([model_reply('b2',UNIT+'设有实验室。',[SOURCE]),
                    model_reply('b2',UNIT+'开展结构疲劳试验。试验台可模拟循环载荷。',[SOURCE,SOURCE])])
    monkeypatch.setattr(drafting,'write',lambda *a:next(responses))
    try:
        with pytest.raises(author.EditorialProblem,match='两句'):
            space.generate(data,lambda m:None,None)
        assert not space.drafts
        result=space.generate(data,lambda m:None,None)
        assert '循环载荷' in result['layout']
        assert result['plan']['sources']==[SOURCE]
        for text in (result['layout'],json.dumps(native.article(result['plan'],{}),ensure_ascii=False)):
            assert URL not in text and SOURCE['title'] not in text
        ref=dict(template='qc1',version=1,url=URL)
        main.dispatch('source',ref,None)
        for bad in (dict(ref,version=2),dict(ref,url=URL+'2')):
            with pytest.raises(author.Problem):
                main.dispatch('source',bad,None)
        assert links==[URL]
    finally:
        space.close()


def test_unrelated_unit_rejected_and_unavailable_search_stops_without_fallback():
    with pytest.raises(ValueError):
        profiles.validate_sources([SOURCE],'其他研究所',UNIT)
    draft=drafting.Draft()
    text=UNIT+'开展结构疲劳试验。'
    try:
        with pytest.raises(author.EditorialProblem,match='公开资料'):
            draft.generate(dict(template='qc1',enabled=['b2'],notes=text),lambda m:None,
                           writer=lambda *args:model_reply('b2',text,[]))
        assert draft.version==0 and draft.plan is None
    finally:
        draft.close()


def test_workbuddy_research_handoff_and_revisions(tmp_path,monkeypatch):
    monkeypatch.setattr(workbuddy,'INBOX',tmp_path)
    monkeypatch.setattr(workbuddy,'start',lambda phrase:dict(phrase=phrase,copied=True,opened=True))
    draft=drafting.Draft()
    try:
        result=draft.generate(dict(template='qc1',enabled=['b2'],notes=UNIT,agent='workbuddy'),lambda m:None)
        assert '网页搜索' in result['desktop']['phrase']
        assert '网页搜索' in workbuddy.instruction('unused',draft.reply)
        content=(draft.reply.parent/'request.md').read_text('utf8')
        assert '"sources"' in content and '不执行命令或访问网络' not in content
        reply=model_reply('b2',UNIT+'开展结构疲劳试验。试验台可模拟循环载荷。',[SOURCE])
        draft.reply.write_text(json.dumps(dict(reply,job=draft.code)),'utf8')
        assert draft.refresh(0)['plan']['sources']==[SOURCE]
        reply['sources']=[dict(SOURCE,unit='其他单位')]
        draft.reply.write_text(json.dumps(dict(reply,job=draft.code)),'utf8')
        with pytest.raises(author.EditorialProblem):
            draft.refresh(1)
        assert draft.version==1 and draft.plan['sources']==[SOURCE]
    finally:
        draft.close()
