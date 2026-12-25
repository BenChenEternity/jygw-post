"""Offline comparisons against published Xiumi markup, not regenerated snapshots.

The checked-in fixture contains only styles and indexes. Paragraph rows are
[source paragraph, sample paragraph, indentation characters, source runs, style ids].
Where the local originals exist, verify the fixture against them on every run.
"""
from hashlib import sha256
import json
from pathlib import Path
import sys

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'studio'),str(ROOT)]
import layouts
import native
import preview
import shared_text

GOLD = json.loads((ROOT/'tests/assets/xiumi-styles.json').read_bytes())
ARCHIVE = ROOT/'.local/editorial-audit/references'
EDITIONS = shared_text.decode((ROOT/shared_text.FILE).read_bytes())['templates']


def examples():
    def e(text='',heading='',image='',caption='',url=''):
        return dict(text=text,heading=heading,image=image,caption=caption,url=url)

    def pic(n,cap=''):
        return e(image='P'+str(n),caption=cap)

    url='https://example.org/post'
    opening=e('正文**要点**。')
    reg=e('报名说明',image='QR')
    t=e('本周四（5月28日）14:30-16:30','活动时间')
    where=e('地点值','活动地点')
    guest=e('介绍**经历**。','嘉宾','P7')
    gallery=[pic(n) for n in range(4)]
    quote=e('摘录')
    return {
        'yl1':{0:[opening],1:[e('主题值','分享主题'),t,where],2:[guest],3:[e('介绍内容','标题')]*3,4:[reg]},
        'gz1':{0:[opening],1:[e('主题值','活动主题'),e('甲\n乙','活动嘉宾'),e('6月1日（周一）晚19:00','活动时间'),where],2:[dict(guest,text='嘉宾介绍：甲**经历**。\n获得荣誉：奖**项**。\n分享内容：团队**经验**。'),e('嘉宾介绍：乙**经历**。\n获得荣誉：奖**项**。\n分享内容：项目**经历**。','嘉宾乙','P8')],3:[reg]},
        'yh1':{0:[e('时间：周五\n地点：会场','本期单位')],1:[e('简介**业务**',image='P1')],2:[opening],4:[e('结语')]},
        'qc1':{0:[e(t['text'],'参访时间'),where,e('说明值','活动说明')],1:[e('流程内容','环节')],2:[opening],3:[pic(i) for i in range(3)],4:[reg]},
        'lf1':{0:[pic(1)],1:[pic(2)],2:[reg],3:[e('寄语\n邀请')]},
        'hj1':{0:[opening],1:[e('报道','岗位',url=url)]},
        'yl2':{0:[pic(5,'合影')],1:[opening],2:[pic(6,'现场')],3:[e('开场**重点**\n经历\n观点',image='P7',caption='分享')],4:[e('互动'),e('答疑'),e('总结')],5:[*gallery,pic(4,'图注')],6:[quote]*5},
        'gz2':{0:[pic(6,'现场')],1:[e('正文。')],2:[e('讲解**重点**',image='P7',caption='分享'),e('案例')],3:[dict(x,text='交流' if i==0 else '') for i,x in enumerate(gallery)],4:[pic(4,'合影')],5:[e('总结')],7:[quote]*6,8:[e('回顾',url=url)]*11},
        'qc2':{0:[opening],1:[pic(1,'合影')],2:[e('交流内容')],3:[pic(2,'现场')],4:[e('主题'),e('技术'),e('岗位')],5:[pic(3,'合照')],6:[e('启发'),e('总结')],8:[pic(4)]},
        'pt1':{0:[e('**重点**正文','开篇','P1','图注'),e(heading='收尾')],2:[e('结语')],3:[pic(4)]},
    }


def article_for(key, editions, blocks=None):
    blocks=blocks or examples()[key]
    sections={f'b{i}':items for i,items in blocks.items()}
    files={v['image']:dict(label=v['image']) for items in sections.values() for v in items if v['image']}
    urls={k:'https://img.xiumi.us/test/'+k for k in files}
    plan=native.prepare(dict(template=key,enabled=list(sections)),dict(title='测试',sections=sections),
                        files,'https://example.org/post',editions)
    data=native.article(plan,urls)
    return data['cubes'][0]['pages'][0], preview.draft_preview(data,{**native.fixed,**urls},key)


def native_styles(items):
    """Only properties defining the native component layout. Never material or asset names."""
    for row in items:
        if not row:
            continue
        component = row['_comp']
        yield [component['tplId'],component.get('style',{})]
        for name,cell in row.items():
            if name.startswith('_'):
                continue
            yield [name,cell.get('style',{})]
            if name.startswith('col'):
                yield from native_styles(cell['items'])


def reference_styles(key, archive):
    rows = archive['cubes'][0]['pages'][0]['layers'][0]['comps']['items']
    # Repetitions of the same native card are expanded by the composer.
    skip = {'yl1':range(21,25), 'yl2':range(25,29), 'gz1':range(17,20), 'gz2':range(13,21)}
    if key=='gz2':
        rows[9]['col1']['items'] = rows[9]['col1']['items'][:2]
    items = [row for i,row in enumerate(rows) if i not in skip.get(key,())]
    entries = list(native_styles(items))
    if key=='lf1':
        # Approved flat gold replaces the old gradients and their decoration colors.
        ink = {'rgb(231,183,122)':'#966a1b','rgb(140, 0, 0)':'#966a1b',
               'rgb(168,75,36)':'#966a1b','rgba(255, 25, 25, 0.23)':'rgba(150,106,27,0.23)'}
        for _, props in entries:
            for name in ('color','borderColor','backgroundColor'):
                if name in props:
                    props[name] = ink.get(props[name],props[name])
    return entries


def signature(items):
    return sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()


def snap(page,html,ref=False):
    # Keep original and generated markup isolated and disable external resources.
    css=(ROOT/'frontend/style.css').read_text('utf8')
    css+= ' #ref{font:16px/1.75 "Helvetica Neue","PingFang SC","Microsoft YaHei",sans-serif;width:415px}'
    page.set_content("""<!doctype html><meta charset=utf-8><meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'"><style>"""+css+'</style><article id="'+('ref' if ref else 'paper')+'">'+html+'</article>',wait_until='domcontentloaded')
    return page.evaluate(r"""()=>{
       const fmt=e=>{let s=getComputedStyle(e);return [s.fontSize,s.color,s.fontWeight,s.lineHeight,s.letterSpacing,s.textAlign,s.textIndent,s.fontStyle,s.textDecorationLine,s.fontFamily,s.webkitTextFillColor,s.textAutospace]}
       return [...document.querySelectorAll('article p,article li:not(:has(p))')].map(p=>{
          const it=document.createTreeWalker(p,NodeFilter.SHOW_TEXT),segments=[];
          for(let n=it.nextNode();n;n=it.nextNode()){
             if(!n.textContent.trim()) continue;
             segments.push([n.textContent.trim(),fmt(n.parentElement)]);
          }
          return [p.textContent.trim(),segments,fmt(p),p.querySelectorAll("br").length, p.textContent.match(/^\s*/)[0].length]
       })
    }""")


@pytest.fixture(scope='module')
def browser_page():
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge' if sys.platform=='win32' else None,headless=True)
        page=browser.new_page()
        page.route('**/*',lambda route:route.abort())
        yield page
        browser.close()


def distinct_styles(row):
    return [list(v) for v in dict.fromkeys(tuple(style) for _,style in row[1])]


def baseline(key, index, row, runs):
    styles = distinct_styles(row)
    if key=='lf1':
        replace = {'rgba(0, 0, 0, 0)','rgb(231, 183, 122)','rgb(168, 75, 36)','rgb(140, 0, 0)'}
        for style in styles:
            for i in (1,10):
                if style[i] in replace:
                    style[i]='rgb(150, 106, 27)'
    # The HTML export strips leading spaces before a span in three prefaces.
    # Keep the indentation specified in the editable original instead.
    indent = {('yl1',20):6, ('gz2',1):4, ('yl2',4):4}.get((key,index),row[4])
    return indent, [styles[i] for i in runs]


def test_no_unchecked_edition():
    assert set(GOLD['editions'])==set(layouts.SAMPLES)==set(examples())


@pytest.mark.parametrize('key',GOLD['editions'])
def test_published_styles(browser_page,key):
    expected = GOLD['editions'][key]
    assert signature(list(native_styles(layouts.SAMPLES[key])))==expected['native']
    source = None
    if ARCHIVE.is_dir():
        tree=reference_styles(key,json.loads((ARCHIVE/(key+'.json')).read_bytes()))
        assert signature(tree)==expected['native']
        source=snap(browser_page,(ARCHIVE/(key+'.html')).read_text('utf8'),True)
    _,html=article_for(key,EDITIONS)
    output=snap(browser_page,html)
    assert [i for i,row in enumerate(output) if row[0]]==[p[1] for p in expected['paragraphs']]
    for index,j,indent,runs,ids in expected['paragraphs']:
        styles = [GOLD['styles'][n] for n in ids]
        if source is not None:
            assert baseline(key,index,source[index],runs)==(indent,styles), (key,index)
        assert (output[j][4],distinct_styles(output[j]))==(indent,styles), (key,index,j,output[j][0])
    if key=='lf1':
        assert 'gradient' not in html and 'transparent' not in html
        assert '#966a1b' in html
    if key=='hj1':
        assert BeautifulSoup(html,'html.parser').select_one('ol li a')['href']=='https://example.org/post'


@pytest.mark.parametrize('when,date,hours',[
    ('本周四（5月28日） 14:30-16:30','本周四（5月28日）','14:30-16:30'),
    ('5月28日（周四）14:30-16:30','5月28日（周四）','14:30-16:30'),
    ('5月28日\n14:30-16:30','5月28日','14:30-16:30'),
    ('2026年5月28日 下午 14：30 至 16：30','2026年5月28日','下午 14：30 至 16：30'),
])
def test_alumni_details_native_and_preview(browser_page,when,date,hours):
    blocks=examples()['yl1']
    blocks[1][1]['text']=when
    blocks[1][0]['text']='**分享**主题'
    native_page,html=article_for('yl1',EDITIONS,blocks)
    rows=native_page['layers'][0]['comps']['items']
    # Ignore missing audience. The preceding rows must not shift or lose bold.
    expected=['1.分享主题','分享主题','','2.活动时间',date,hours,'','3.活动地点','地点值']
    markup=next(row['txt1']['text'] for row in rows if '1.分享主题' in row.get('txt1',{}).get('text',''))
    paragraphs=BeautifulSoup(markup,'html.parser').find_all('p')
    assert [p.get_text() for p in paragraphs]==expected
    for i,p in enumerate(paragraphs):
        if not expected[i]:
            assert p.br
            continue
        assert p.strong.get_text()==expected[i]
        ink='#8c0000' if i in (0,3,7) else '#3e3e3e'
        assert 'color:'+ink in p.strong['style']
    rendered=snap(browser_page,html)
    assert [row[0] for row in rendered[29:38]]==expected
    assert browser_page.locator('#paper p').evaluate_all(
        'ps=>ps.slice(29,38).map(p=>p.getBoundingClientRect().height)')==[24.5]*9


def test_alumni_same_material_pixels(browser_page):
    """Compare the source and composed components with identical content."""
    if not ARCHIVE.is_dir():
        return
    doc=BeautifulSoup((ARCHIVE/'yl1.html').read_bytes(),'html.parser')
    fields=doc.select('p')[32:41]
    blocks=examples()['yl1']
    for entry,indices in zip(blocks[1],[(1,),(4,5),(8,)],strict=True):
        entry['text']='\n'.join(fields[i].get_text() for i in indices)
    _,html=article_for('yl1',EDITIONS,blocks)
    def capture(markup,ref,start):
        snap(browser_page,markup,ref)
        p=browser_page.locator('article p').nth(start)
        # Same viewport and origin. Remove only the unrelated audience from the reference.
        p.evaluate("""p=>{
           const box=p.parentElement;
           for(const extra of Array.from(box.children).slice(9)) extra.remove();
           Object.assign(box.style,{position:'fixed',top:'0px',left:'0px',width:'415px',backgroundColor:'white',zIndex:100});
        }""")
        return p.locator('..').screenshot()
    assert capture(str(doc),True,32)==capture(html,False,29)
