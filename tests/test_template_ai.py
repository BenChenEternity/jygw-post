"""Generate with real input readers and a deterministic model boundary."""
import base64
from io import BytesIO
import json
from pathlib import Path
import sys

from PIL import Image
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'studio')]
import generation
import template_ai as ai
from author import Problem

ARTICLE="""<title>首页</title><script>alert('bad')</script>
<h1 id="activity-name">学术沙龙</h1><span id="js_name">研究生会</span>
<div id="js_content"><p style="color:#125599;font-size:16px">学术沙龙邀请函</p>
<p>本周五在理科楼一层开展学术交流。现场有专题报告、答疑和圆桌讨论。</p>
<img data-src="https://example.org/image?private=1" alt="海报"></div>
<footer>留言区</footer>"""


def reply():
    return dict(department='研究生会',column='学术',description='讲座',icon='cap',
                name='沙龙预告',title='活动名称',color='#125599',fontSize='16',
                heading='bar',align='left',preface='欢迎参加',
                rules='根据材料组织段落',credits=['撰稿','审核'],
                blocks=[dict(role='核对',label='安排',content='提取时间与地点')])


def test_wechat_pasted_article_isolated_no_active_content():
    text=ai.article_text(ARTICLE)
    assert all(v in text for v in ('学术沙龙','研究生会','#125599','16px','配图 海报'))
    assert not any(v in text for v in ('alert','留言区','private','data-src'))


@pytest.mark.parametrize('url',['https://127.0.0.1/a','https://host.local/a','https://user@example.org/foo'])
def test_private_or_credentialed_address_not_requested(url,monkeypatch):
    monkeypatch.setattr(ai.branding.socket,'getaddrinfo',lambda *_args,**_kw:pytest.fail('unexpected DNS'))
    with pytest.raises(Problem):
        ai.create(dict(sample=url),print)


@pytest.mark.parametrize('data',[
    '<title>安全验证</title><p>请完成安全验证</p>', '<div>加载中</div>',
    '<div>该内容已被发布者删除</div>'
])
def test_bad_link_does_not_generate(data,monkeypatch):
    monkeypatch.setattr(ai.branding,'download',lambda *_:pytest.fail('local article request'))
    url='https://example.org/a'
    def report_error(root,task,shape,sheets):
        assert url in task and 'readLinks' not in shape['properties']
        return {'error':'链接读取失败 '+data}
    monkeypatch.setattr(ai.author,'write',report_error)
    with pytest.raises(Problem,match='尚未收到完整结果'):
        ai.create(dict(sample=url,files=[dict(name='备用.txt',data='QUJD')]),print)


def test_screenshot_readable_and_temporary(monkeypatch):
    photo=BytesIO()
    Image.new('RGB',(600,4500),'blue').save(photo,'PNG')
    paths=[]
    def model(folder,request,shape,sheets):
        assert shape is ai.SHAPE and len(sheets)==3
        assert '放到学术部' in request
        paths.extend(sheets)
        for sheet in sheets:
            with Image.open(sheet) as image:
                assert image.width==600 and image.height<=2000
        return reply()
    monkeypatch.setattr(ai.author,'write',model)
    body=dict(files=[dict(name='长截图.png',data=base64.b64encode(photo.getvalue()).decode())],instruction='放到学术部')
    result=ai.create(body,print)
    assert not any(path.exists() for path in paths)
    assert '长截图' not in str(result) and result['pack']['name']=='研究生会'


def test_model_format_and_reusable_content():
    r=reply()
    r['blocks'].append(dict(role='固定',label='报名',content='https://old.example.org'))
    with pytest.raises(Problem,match='可复用'):
        ai.pack_from_reply(r)
    t=ai.pack_from_reply(reply())['columns'][0]['templates'][0]
    assert t['credits']=={'撰稿':'','审核':''}
    with pytest.raises(Problem):
        ai.pack_from_reply(dict(r,html='<script>'))
    with pytest.raises(Problem):
        ai.pack_from_reply(dict(r,blocks=[]))


def test_workbuddy_exchange_includes_template_schema(tmp_path,monkeypatch):
    monkeypatch.setattr(ai.workbuddy,'INBOX',tmp_path)
    copied=[]
    def start(phrase):
        path=next(tmp_path.iterdir())
        copied.append(phrase)
        assert '完成模板任务 '+path.name in phrase
        assert (path/'request.md').as_posix() in phrase
        assert '学术讲座邀请函' not in phrase
        assert 'reply.json' in phrase
        assert 'department' in (path/'request.md').read_text('utf8')
        (path/'reply.json').write_text(json.dumps(dict(reply(),job=path.name)),'utf8')
        return dict(opened=True,copied=True)
    monkeypatch.setattr(ai.workbuddy,'start',start)
    reports=[]
    data=ai.create(dict(agent='workbuddy',sample='学术讲座邀请函'),
                   lambda message,**extra:reports.append(extra))
    handoff=reports[-1]['desktop']
    assert handoff['phrase']==copied[0]
    assert handoff['folder']==str(tmp_path/handoff['code'])
    assert data['pack']['columns'][0]['name']=='学术'
    assert not list(tmp_path.iterdir())


def test_cancel_before_reply(monkeypatch):
    def stop(*_):
        generation.current.get().cancel()
        return reply()
    monkeypatch.setattr(ai.author,'write',stop)
    with generation.Generation(), pytest.raises(generation.Cancelled):
        ai.create(dict(sample='一次活动的通知'),print)


@pytest.mark.parametrize('url',['https://xiumi.us/studio/v5#/paper/for/1234/cube/0','https://mp.weixin.qq.com/s/test'])
def test_example_urls_go_only_to_writer(monkeypatch,url):
    monkeypatch.setattr(ai.branding,'download',lambda *_:pytest.fail('unexpected local download'))
    def design(folder,task,shape,sheets):
        assert url in task and '内置网页工具' in task
        return reply()
    monkeypatch.setattr(ai.author,'write',design)
    assert ai.create(dict(sample=url),print)['pack']['name']=='研究生会'


@pytest.mark.parametrize('bad',[dict(color='red'),dict(name=''),dict(rules=''),dict(credits=[]),
                                dict(credits=['编辑','编辑']),dict(title='2026年12月24日通知')])
def test_never_repair_template_fields(bad):
    with pytest.raises(Problem):
        ai.pack_from_reply(dict(reply(),**bad))
