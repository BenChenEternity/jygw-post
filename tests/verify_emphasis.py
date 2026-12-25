import sys,io,base64,tempfile,copy,zipfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
sys.path.insert(0,str(root/'studio'))
from bs4 import BeautifulSoup
from docx import Document
import author,native,emphasis
from xiumi_writer.template import _walk
from xiumi_writer.verification import verify_saved
def markup(article):
    return '\n'.join(v['text'] for p,v in _walk(article['cubes']) if isinstance(v,dict) and v.get('type')=='text')
def make(key,source='',preface=None):
    t=author.templates[key]
    enabled=[i for i,b in author.sections(t).items() if b[0]!='固定']
    payload={'template':key,'enabled':enabled}
    if preface:payload['preface']=preface
    row=dict(heading='',text='讲解**活动亮点**，特别说明原文重点。<test>',image='',caption='',url='')
    sections={i:([] if author.sections(t)[i][0]=='选图' else [row.copy()]) for i in enabled}
    if key=='hj1':
        sections['b1'][0].update(url='https://example.com/a',heading='岗位')
        source+='\nhttps://example.com/a'
    plan=native.prepare(payload,dict(title='测试',sections=sections),{},source)
    article=native.article(plan,{})
    html=markup(article)
    assert '**' not in html and '<test>' not in html
    soup=BeautifulSoup(html,'html.parser')
    assert not soup.select('script')
    assert 'gradient' not in html and 'transparent' not in html
    return plan,article,soup
def verify(key,source):
    plan,article,soup=make(key,source)
    actual=[(tag.get_text(),tag.get('style','')) for tag in soup.select('strong')]
    for group,runs in emphasis.presets(author.templates)[key].items():
        for r in runs:
            if 'style' in r:
                assert (r['text'],r['style']) in actual,(key,group,r,actual)
    assert ('活动亮点',emphasis.css(emphasis.COLORS[key])) in actual,(key,actual)
    assert not soup.find('strong',string='原文重点'),key
    if key=='lf1':
        assert not [x for x in actual if x[0] in ['锋芒','磨砺','砺锋','“砺锋”求职核心能力提升培训'] and '#966a1b' not in x[1]]
    if key=='hj1':
        assert soup.select_one('ol li strong') and soup.select_one('ol li a')['href']=='https://example.com/a'
    assert verify_saved(article,copy.deepcopy(article))['verified']
    print(key,'OK',len(actual))
doc=Document()
para=doc.add_paragraph('正文开头，')
para.add_run('原文重点').bold=True
para.add_run('，正文结尾。')
buf=io.BytesIO();doc.save(buf)
with tempfile.TemporaryDirectory() as d:
    source,_=author.collect({'template':'yl1','enabled':['b0'],'files':[{'name':'加粗.docx','data':base64.b64encode(buf.getvalue()).decode()}]},Path(d))
    assert '正文开头，**原文重点**，正文结尾。' in source,source
    for key in author.templates:verify(key,source)
plan,article,soup=make('lf1',preface='旧版自定义编者按')
assert '旧版自定义编者按' not in soup.get_text()
assert next(x['text'] for x in plan['flow'] if x['kind']=='preface')==author.templates['lf1']['text']
plan,article,soup=make('gz2',preface='选中**这几个字**\n还有普通文字')
assert ('这几个字',emphasis.css(emphasis.COLORS['gz2'])) in [(tag.get_text(),tag.get('style')) for tag in soup.select('strong')]
assert '这几个字' in soup.get_text()
bad=copy.deepcopy(article)
for _,v in _walk(bad['cubes']):
    if isinstance(v,dict) and '这几个字' in v.get('text',''):
        v['text']=v['text'].replace('strong','span')
try:verify_saved(article,bad)
except ValueError:pass
else:raise AssertionError('unnoticed style loss')
print('verified WORD + inline + list + manual + style-loss detection')
