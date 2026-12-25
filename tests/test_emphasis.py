"""AI marks must survive fixed template rendering, preview and editable Xiumi output."""
import base64
from io import BytesIO
from pathlib import Path
import sys

from bs4 import BeautifulSoup
from docx import Document
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'studio'),str(ROOT)]
import author
import drafting
import native
from emphasis import manual_runs
from xiumi_writer.verification import _paper_weights, _rendered_text


PROSE = {'yl1':'b0','yl2':'b1','gz1':'b0','gz2':'b1','yh1':'b1',
         'qc1':'b2','qc2':'b2','hj1':'b1','lf1':'b3','pt1':'b0'}


def entry(text, heading='', url=''):
    return dict(text=text,heading=heading,url=url,image='',caption='')


def preview(key, sections, source):
    result = dict(title='测试',sections=sections)
    plan = native.prepare(dict(template=key,enabled=list(sections)),result,{},source)
    doc = native.article(plan,{})
    layout = drafting.preview(plan,{})['layout']
    return list(_paper_weights(doc)),BeautifulSoup(layout,'html.parser')


@pytest.mark.parametrize('key',author.templates)
def test_all_templates_render_only_the_ai_marked_span(key):
    original = '单位开展**零件检测**，报名截止6月30日。'
    supplied = '单位开展零件检测，**报名截止6月30日**。'
    cells,doc = preview(key,{PROSE[key]:[entry(supplied)]},original)
    clean = original.replace('**','')
    expected = bytes([int(i>=clean.index('报名') and i<len(clean)-1) for i in range(len(clean))])
    assert '**' not in doc.get_text()
    assert (clean,expected) in cells
    assert _rendered_text(next(p for p in doc.select('p') if clean in p.get_text()))==(clean,expected)
    fields = author.sections(author.templates[key])
    for desktop in (True,False):
        prompt=author.prompt(key,author.templates[key],fields,original,{},desktop=desktop)
        assert '程序不会自动恢复或推断加粗' in prompt


def test_hj1_reordered_linked_duplicate_deadlines_follow_json():
    date='2027年6月30日'
    source=('**国央企板块**\n1. 甲公司网申截止**'+date+'** https://example.org/a\n'
            '2. 甲公司网申截止'+date+' https://example.org/b\n'
            '3. 广州建筑集团春季补录\n4. 国央企板块其他通知')
    rows=[entry('甲公司网申截止**'+date+'**','国央企板块','https://example.org/b'),
          entry('广州建筑集团**春季补录**','国央企板块'),
          entry('甲公司网申截止'+date,'国央企板块','https://example.org/a'),
          entry('**国央企板块**其他通知','国央企板块')]
    _,doc=preview('hj1',{'b0':[entry('国央企板块')],'b1':rows},source)
    assert [[b.get_text() for b in item.select('strong')] for item in doc.select('li')]==[[date],['春季补录'],[],['国央企板块']]
    assert doc.find('strong',string='国央企板块')
    assert [a['href'] for a in doc.select('li a')]==['https://example.org/b','https://example.org/a']


def test_numbers_titles_punctuation_and_repetitions_do_not_spread_bold():
    for text,expected in [('乙公司实习岗位，**实习**两月。',8),('丙公司实习岗位，实习两月。',None),
                          ('甲公司**实习**岗位，实习两月。',3)]:
        runs=manual_runs('hj1',text)
        styled = [i for i,r in enumerate(runs) if r.get('style')]
        if expected is None:
            assert not styled
        else:
            assert len(styled)==1
            assert runs[styled[0]]['text']=='实习'
            assert len(''.join(r['text'] for r in runs[:styled[0]]))==expected


def test_hj1_entire_bold_line_with_number_and_duplicate_plain_line():
    source='**招聘板块**\n**1. 2027届招聘**\n2. 2027届招聘\n3. 2027届招聘'
    rows=[entry('**2027届招聘**','招聘板块'),entry('**2027届招聘**','招聘板块'),
          entry('2027届招聘','招聘板块')]
    _,doc=preview('hj1',{'b0':[entry('招聘板块')],'b1':rows},source)
    assert [li.get_text(strip=True) for li in doc.select('li')]==['2027届招聘']*3
    assert [bool(li.find('strong')) for li in doc.select('li')]==[True,True,False]


def test_renamed_entry_never_inherits_emphasis_by_link():
    link='https://example.org/1'
    source='甲单位网申截止**12月16日** '+link
    _,doc=preview('hj1',{'b1':[entry('申请截至12月16日。',url=link)]},source)
    assert not doc.select('li strong')


def test_one_marked_span_is_not_a_keyword_rule_for_the_whole_article():
    runs=manual_runs('pt1','普通岗位此次开放。另有**普通岗位**的说明。')
    assert [r['text'] for r in runs if r.get('style')]==['普通岗位']
    assert not any(r.get('style') for r in manual_runs('pt1','追加普通岗位。'))


def test_visit_timeline_retains_only_ai_emphasis_inside_details():
    _,doc=preview('qc1',{'b1':[entry('**14:30** 参观样品库。','参观')]},'参观：14:30 参观**样品库**。')
    step=next(p for p in doc.select('p') if '14:30' in p.get_text())
    assert [b.get_text() for b in step.select('strong')]==['1) 参观：','14:30']


def test_normal_article_does_not_infer_bold_from_a_job_title():
    _,doc=preview('pt1',{'b0':[entry('曾任**甲所研究员**，现任乙公司总经理。')]},'曾任甲所研究员，现任乙公司总经理。')
    paragraph=next(p for p in doc.select('p') if '甲所' in p.get_text())
    assert [b.text for b in paragraph.select('strong')]==['甲所研究员']


def test_hj1_word_styles_are_input_only_and_reordered_list_follows_ai():
    doc = Document()
    doc.add_paragraph().add_run('招聘板块').bold=True
    p=doc.add_paragraph('1. 校招代码')
    p.add_run('甲').bold=True
    p.add_run('与乙').bold=False
    doc.add_paragraph('2. 校招代码乙与甲')
    b=BytesIO()
    doc.save(b)
    data=dict(template='hj1',enabled=['b0','b1'],files=[
        dict(name='test.docx',data=base64.b64encode(b.getvalue()).decode())])
    output=dict(title='招聘汇总',summary='',notices=[],sections={'b0':[entry('招聘板块')],
        'b1':[entry('校招代码乙与**甲**','招聘板块'),entry('校招代码甲与乙','招聘板块')]})
    draft=drafting.Draft()
    try:
        result=draft.generate(data,lambda msg:None,writer=lambda *args:output)
        items=BeautifulSoup(result['layout'],'html.parser').select('ol li')
        assert [[b.get_text() for b in li.select('strong')] for li in items]==[['甲'],[]]
    finally:
        draft.close()
