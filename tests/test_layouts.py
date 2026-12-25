"""Offline native layout checks using generated materials only."""
import json
from pathlib import Path
import re
import sys

from bs4 import BeautifulSoup
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'studio'),str(ROOT)]
import author
from layouts import SAMPLES
import native
import preview

URL = 'https://example.org/event'


def entry(text='', heading='', image='', caption='', url=''):
    return dict(text=text,heading=heading,image=image,caption=caption,url=url)


def draft(key, blocks, editions=None, *, source=URL):
    photos = {row['image']:{'label':row['image']} for group in blocks.values() for row in group if row['image']}
    sections = {f'b{i}':values for i,values in blocks.items()}
    payload = dict(template=key, enabled=list(sections))
    plan = native.prepare(payload, dict(title='本期稿件',sections=sections), photos, source, editions)
    urls = {k:'https://img.xiumi.us/test/'+k for k in photos}
    article = native.article(plan,urls)
    page = article['cubes'][0]['pages'][0]
    assert page['_comp']['style']==author.templates[key]['pageStyle']
    rows = page['layers'][0]['comps']['items']
    html = preview.draft_preview(article,{**native.fixed,**urls},key)
    assert 'data-asset="396e4f4a"' in html
    assert '_area' not in str(rows)
    assert '文字' in rows[-1]['txt1']['text']
    return rows, BeautifulSoup(html,'html.parser')


def shape(row):
    return (row['_comp']['tplId'],tuple((k,tuple(map(shape,v['items']))) for k,v in row.items() if k.startswith('col')))


@pytest.mark.parametrize('key,cover',[
    ('yl1','098d6328'),('yl2','098d6328'),('gz1','c1647f0c'),('gz2','c1647f0c'),
    ('yh1','559ac9a5'),('qc1','93f300b6'),('qc2','93f300b6'),('hj1','455bc3f1'),
    ('lf1','db6fe334'),('pt1','396e4f4a'),
])
def test_draft_cover_is_independent_of_first_body_image(key,cover):
    field = next(i for i,(role,_,_) in author.sections(author.templates[key]).items()
                 if role not in ('固定','选图'))
    plan = native.prepare(dict(template=key,enabled=[field]),
                          dict(title='本期稿件',sections={field:[entry('测试材料')]}),{},'')
    class DraftOnly:
        def login(self): pass
        def upload_images(self,doc):
            assert not doc['blocks']
            return {}
        def save_new_draft(self,data,source):
            assert data['cover']==native.fixed[cover]
            rows=data['cubes'][0]['pages'][0]['layers'][0]['comps']['items']
            assert rows[0]['img1']['src']==native.fixed['396e4f4a']
            if key=='yl2':
                assert data['cover'] not in str(rows)
            elif key!='pt1':
                assert rows[1]['img1']['src']==data['cover']
            self.paper=data
            return {'show_id':12345},data
        def reload_saved(self,ident):
            assert int(ident)==12345
            return self.paper
    assert '12345' in native.save(plan,{},lambda *args,**kwargs:None,DraftOnly())


@pytest.mark.parametrize('key', SAMPLES)
def test_full_template_and_each_module_separately(key):
    source = author.templates[key]
    blocks = {}
    for n,(role,block,_) in enumerate(source['blocks']):
        if role=='固定':
            continue
        text = f'本期文字{n} <script>**重点**</script>'
        if role=='选图' or block=='尾部二维码':
            record = entry(image=f'P{n}',caption=f'照片{n}')
        elif key=='hj1':
            record = entry(text, '岗位', url=URL)
        else:
            record = entry(text, '甲' if block in author.guest_titles else '')
        blocks[n]=[record]
        rows,doc = draft(key,{n:[record]})
        assert not doc.find('script')
        if role=='选图' or block=='尾部二维码':
            assert f'照片{n}' in doc.get_text()
        else:
            assert f'本期文字{n}' in doc.get_text()
    rows,doc = draft(key,blocks)
    assert rows[0]['img1']['src']==native.fixed['396e4f4a']
    assert rows[0]['img1']['style']['width']=='100%'
    assert not doc.find('script')
    assert 'data-area="credit"' in preview.skeleton(key)
    assert all(img.get('data-asset') for img in doc.find_all('img'))
    assert all('data-area="block'+str(i)+'"' in preview.skeleton(key) for i in blocks)
    if key in ('yl2','gz2','qc2','pt1'):
        assert 'END' in doc.get_text()
    if key=='lf1':
        assert '#966a1b' in str(rows)
        assert 'linear-gradient' not in str(rows)
    if key in ('qc2','pt1'):
        assert rows[-4]['img1']['src']==native.fixed['2238ff74']
        assert '/test/P' in rows[-3]['img1']['src']
        assert '照片' in rows[-2]['txt1']['text']


@pytest.mark.parametrize('key', ['yl1','gz1','lf1','qc1','yh1','hj1'])
def test_announcement_shape_matches_original(key):
    topic = entry('开场')
    details = entry('时间：周五\n地点：会场')
    sign = entry('请扫码报名',image='QR')
    portrait = entry('介绍','嘉宾甲','P1')
    blocks = {
        'yl1':{0:[topic],1:[details],2:[portrait],3:[entry('内容',str(i)) for i in range(3)],4:[sign]},
        'gz1':{0:[topic],1:[details],2:[portrait,entry('另一位','嘉宾乙','P2')],3:[sign]},
        'lf1':{0:[entry(image='P1')],1:[entry(image='P2')],2:[sign],3:[topic]},
        'qc1':{0:[details],1:[topic],2:[topic],3:[entry(image='P'+str(i)) for i in range(3)],4:[sign]},
        'yh1':{0:[entry('时间：周五\n地点：会场','本期单位')],1:[entry('单位介绍',image='P1')],2:[topic],4:[topic]},
        'hj1':{0:[topic],1:[entry('岗位','实习',url=URL)]},
    }[key]
    rows,doc = draft(key,blocks)
    original = list(SAMPLES[key])
    if key=='yl1':
        original[21:25]=original[19:21]*2
        assert doc.get_text().count('★')==4
        assert doc.select_one('[data-asset=c5e83d38]')
        assert doc.get_text().index('编者按') < doc.get_text().index('本期预告')
    if key=='gz1':
        original[17:20]=original[14:17]
        assert '01' in doc.get_text() and '02' in doc.get_text()
    assert list(map(shape,rows))==list(map(shape,original))


@pytest.mark.parametrize('key', ['yl1', 'gz1'])
def test_sharing_information_numbers_follow_the_original_across_entries(key):
    rows, doc = draft(key, {1: [
        entry('周五','活动时间'),entry('报告厅','活动地点'),
        entry('学院同学','面向对象'),
    ]})
    words = doc.get_text()
    assert '1.活动时间' in words
    assert '2.活动地点' in words
    assert '3.面向对象' in words
    assert '9.时间' not in words
    assert '周五' in words and '报告厅' in words and '学院同学' in words


def test_visit_announcement_uses_original_details_and_inline_numbered_steps():
    _, doc = draft('qc1', {
        0: [entry('周五\n13:00—16:00','参访时间'),entry('研究中心','活动地点'),entry('集合地点：学院东门','活动说明')],
        1: [
            entry('13:00 学院东门集合', '乘车出发'),
            entry('4.9 14:00 进入装配线', '参观装配'),
        ],
    })
    words = doc.get_text()
    assert '丨参访时间周五13:00—16:00丨活动地点研究中心丨活动说明集合地点：学院东门' in words
    assert '1) 乘车出发：13:00 学院东门集合' in words
    assert '2) 参观装配：4.9 14:00 进入装配线' in words
    assert '3) 乘车出发' not in words


def test_visit_fields_keep_ai_order_no_guessed_labels_or_extra_steps():
    _,doc=draft('qc1',{0:[entry('地点：保留此原句','集合要求'),entry('周五','出发日')],
                       1:[entry('11:30 出发。\n2) 保留补充说明。','出发')]})
    text=doc.get_text()
    assert '丨集合要求地点：保留此原句丨出发日周五' in text
    assert '丨活动说明' not in text and '丨参访时间' not in text
    assert '2) 保留补充说明。' in text
    assert not doc.find('strong',string='2) ')


def test_visit_timeline_bolds_step_label_and_exact_ai_spans_in_both_outputs():
    rows, doc = draft('qc1', {1:[
        entry('13:00 集合。', '集合出发'),
        entry('**14:30**—16:00 参观**电磁实验室**。', '实验室参观'),
        entry('16:00—17:30 和研究所交流。','座谈'),entry('18:00 晚餐。'),
    ]})
    cell = next(row for row in rows if 'col1' in row and '电磁实验室' in str(row))
    native_html = next(row['txt1']['text'] for row in cell['col1']['items'] if '电磁实验室' in str(row))
    for output in (doc, BeautifulSoup(native_html,'html.parser')):
        steps = [p for p in output.find_all('p') if re.match(r'\d+\) ',p.get_text())]
        assert [p.get_text() for p in steps] == [
            '1) 集合出发：13:00 集合。', '2) 实验室参观：14:30—16:00 参观电磁实验室。',
            '3) 座谈：16:00—17:30 和研究所交流。', '4) 18:00 晚餐。']
        assert [b.get_text() for p in steps for b in p.select('strong')] == [
            '1) 集合出发：','2) 实验室参观：','14:30','电磁实验室','3) 座谈：','4) ']


def test_missing_profile_keeps_the_schedule_and_one_actionable_notice():
    note = '未提供业务或设施资料，请补充单位简介。'
    result = dict(title='参访研究所', sections={'b1':[entry('14:00','出发')],'b2':[]},notices=[note])
    plan = native.prepare(dict(template='qc1',enabled=['b1','b2']),result,{},'14:00出发')
    assert plan['notices']==[note]
    assert not any(item['part']=='b2' for item in plan['flow'])
    assert any(item['part']=='b1' and item['text']=='14:00' for item in plan['flow'])


def test_review_gallery_and_links():
    gallery = [entry(image=f'P{n}',caption=f'图注{n}') for n in range(5)]
    quotes = [entry(f'提问{n}') for n in range(7)]
    for key,album,quote in [('yl2',5,6),('gz2',3,7)]:
        rows,doc = draft(key,{album:gallery,quote:quotes})
        for n in range(5):
            assert len(doc.select(f'img[data-asset="P{n}"]'))==1 and f'图注{n}' in doc.get_text()
        assert '提问6' in doc.get_text() and '微语录' in doc.get_text()
    rows,doc = draft('gz2',{8:[entry('往期',url=URL) for _ in range(12)]})
    assert str(rows).count(URL)==12 and '12' in doc.get_text()


def test_only_decorative_assets_in_stored_components():
    raw = json.dumps(SAMPLES,ensure_ascii=False)
    assert not re.search(r'http:|https:|weixin|showId|owner|"href"|"!"',raw)
    assert set(re.findall(r'/([a-f0-9]{8})[a-f0-9]{24}',raw))=={
        'c5e83d38','00190985','a9910972','471a8615','c1647f0c','b33e6f7b'}
    assert set(re.findall('[一-龥]+',raw))=={'图'}



def test_alumni_review_all_original_components():
    photos = [entry(image=f'G{i}') for i in range(4)] + [entry(image='odd',caption='总结照片')]
    rows,doc = draft('yl2',{
        0:[entry(image='A',caption='合影')],1:[entry('概况')],
        2:[entry(image='B',caption='现场')],3:[entry('开场\n经历\n观点','甲','C','分享')],
        4:[entry('互动'),entry('答疑'),entry('总结')],5:photos,6:[entry('摘录')]*5})
    sample = list(SAMPLES['yl2'])
    sample[25:29] = [sample[24]] * 4
    sample.pop(16)  # No extra gallery caption unless supplied by the AI.
    assert "互动问答" not in doc.get_text()
    assert list(map(shape,rows))==list(map(shape,sample))
    assert doc.get_text().index('开场') < doc.get_text().index('分享') < doc.get_text().index('经历')
    assert '阅・力|微语录' in doc.get_text()


def test_student_review_all_original_components():
    rows,doc = draft('gz2',{
        0:[entry(image='A',caption='现场')],1:[entry('概况')],
        2:[entry('讲解','甲','B','分享'),entry('案例','乙')],
        3:[entry('答疑' if i==0 else '',image=f'G{i}') for i in range(4)],
        4:[entry(image='C',caption='合照')],5:[entry('总结')],7:[entry('摘录')]*6,
        8:[entry('回顾',url=URL)]*11})
    from copy import deepcopy
    sample = deepcopy(SAMPLES['gz2'])
    sample[9]['col1']['items'] *= 6
    sample[6]['col1']['items'][1]['col1']['items'].pop(13)  # No invented gallery caption.
    sample[13:21] = [sample[12]] * 8
    assert list(map(shape,rows))==list(map(shape,sample))
    assert '“共振”沙龙·精彩回顾' in doc.get_text()


def test_visit_review_all_original_components():
    rows,doc = draft('qc2',{
        0:[entry('概况')],1:[entry(image='A',caption='合影')],2:[entry('参访')],
        3:[entry(image='B',caption='现场')],4:[entry('分享')]*3,
        5:[entry(image='C',caption='交流')],6:[entry('收获')]*2,8:[entry(image='QR')]})
    assert list(map(shape,rows))==list(map(shape,SAMPLES['qc2']))
    assert '收获' in doc.get_text()



def test_ordinary_with_optional_preface():
    from copy import deepcopy
    editions = deepcopy(author.templates)
    editions['pt1'].update(text='本期前言内容',note='前言')
    rows,doc = draft('pt1',{
        0:[entry('正文','开篇','P1','图注'),entry(heading='收尾')],
        2:[entry('结语')],3:[entry(image='QR')]},editions)
    assert list(map(shape,rows))==list(map(shape,SAMPLES['pt1']))
    assert '本期前言内容' in doc.get_text()


def test_guest_without_photo_keeps_text_and_disabled_registration_has_no_decorations():
    rows,doc = draft('gz1',{2:[entry('经历','甲'),entry('发言','乙'),entry('学习','丙')]})
    assert all(term in doc.get_text() for term in ('01','02','03','经历','发言','学习'))
    assert '活动报名' not in doc.get_text() and '00190985' not in str(rows)
    assert all(i.get('data-asset') for i in doc.find_all('img'))
    assert not any('src' in r and not r['src'] for r in rows)


def test_portrait_bio_and_numbered_topics_are_native():
    rows,doc = draft('yl1',{
        2:[entry('林甲，2011届力学专业毕业。历任**甲所研究员、组长，乙单位副主任**，现任**丙单位项目经理**。\n'
                 '从研发到管理，**一线经验如何影响决策**？','林甲','P')],
        3:[entry('从熟悉的**项目任务**谈起。','走近岗位'),
           entry('有哪些准备？','梳理准备'),entry('如何介绍项目？','交流提问')]},
        source='从熟悉的**项目任务**谈起。')
    assert doc.find('strong',string='一线经验如何影响决策')
    assert '林甲学长' not in doc.get_text()
    assert doc.get_text().count('嘉宾：林甲')==1
    assert 'width:92%' in doc.select_one('img[data-asset=P]')['style']
    job = doc.find('strong',string='甲所研究员、组长，乙单位副主任')
    assert job['style']==doc.find('strong',string='丙单位项目经理')['style']
    assert '#8c0000' in job['style']
    assert job.parent.get_text().startswith('\xa0 '*3+'林甲，2011届')
    for para in [job.parent, job.parent.find_next_sibling('p')]:
        assert para.get_text().startswith('\xa0 '*3)
        assert 'text-indent' not in para.get('style','')
    assert job.parent.parent['style'].endswith('line-height:2;letter-spacing:2px')
    for title in ('一、走近岗位','二、梳理准备','三、交流提问'):
        assert doc.get_text().count(title)==1
        assert 'text-align:center' in doc.find('strong',string=title).parent.parent['style']
    content = doc.find('strong',string='项目任务')
    assert content.parent['style']=='font-size:87.5%'
    assert content.parent.parent['style']=='text-indent:2em'
    assert '一、走近主题' in preview.skeleton('yl1')


@pytest.mark.parametrize('key,block',[('yl1',2),('gz1',2),('lf1',0),('yl2',3),('gz2',2)])
def test_person_labels_versus_scene_captions(key,block):
    caption='周乙在现场交流' if key in ('yl2','gz2') else ''
    _,doc = draft(key,{block:[entry('曾任**甲单位项目经理**。','林甲','P'),
                              entry('现任**乙单位工程师**。','周乙','Q',caption)]})
    text = doc.get_text()
    assert '林甲学长' not in text and '主讲人：' not in text
    assert ('周乙在现场交流' in text)==(key in ('yl2','gz2'))
    assert doc.find('strong',string='甲单位项目经理') and doc.find('strong',string='乙单位工程师')
    assert text.count('林甲')==1
    assert all(len(doc.select(f'img[data-asset={ref}]'))==1 for ref in ['P','Q'])


def test_indices_do_not_erase_content_or_repeat_numbers():
    from layouts import chinese_number
    assert [chinese_number(n) for n in (10,11,21,102,110,219)]==['十','十一','二十一','一百零二','一百一十','二百一十九']
    _,doc = draft('hj1',{0:[entry('实习')],1:[entry('2026年实习','实习'),entry('3.5 个月','实习')]})
    assert [li.get_text(strip=True) for li in doc.find_all('li')]==['2026年实习','3.5 个月']
    _,doc = draft('gz2',{7:[entry('原话甲'),entry('2026年毕业')]})
    assert '1、原话甲' not in doc.get_text() and '2026年毕业' in doc.get_text()
    _,doc = draft('yl1',{3:[entry('如何选择？','对比岗位'),entry('如何准备？','准备材料')]})
    assert doc.find('strong',string='一、对比岗位') and doc.find('strong',string='二、准备材料')
    assert doc.get_text().count('如何准备？')==1


@pytest.mark.parametrize('key',SAMPLES)
def test_writing_brief_for_each_edition_and_writer(key):
    import workbuddy
    spec = author.templates[key]
    fields = {i:v for i,v in author.sections(spec).items() if v[0]!='固定'}
    assert author.EDITORIAL[key].keys()<=fields.keys()
    for desktop in [False,True]:
        task = author.prompt(key,spec,fields,'测试材料',{},desktop=desktop)
        if desktop:
            task = workbuddy.instructions('1234ABCD',task,author.schema(fields,{}),[])
        assert '初稿和每次修订都默认使用陈述句' in task
        assert '仅在忠实呈现真实问答' in task
        assert all(stale not in task for stale in ('大胆设问','编辑设问','替同学追问','带着这些问题','？'))
        if key=='qc1':
            assert '只写可核对的事实' in task and '合理地推演' not in task
        elif key=='lf1':
            assert '以图片为主，文字极少' in task and '合理地推演' not in task
            assert '只交一张横版活动信息图' in task and '原生报名模块' in task
            assert '不生成嘉宾照' in task and '编辑设问' not in task
        else:
            assert '用事实推进叙述' in task and '不虚构场景' in task
        for code in author.EDITORIAL[key]:
            assert code+'「'+fields[code][1]+'」' in task
    if key=='yl1':
        task = author.prompt(key,spec,{'b3':fields['b3']},'分享主题',{})
        assert '每节一条' in task and '履历中的具体转折' not in task and '自动识别本期' not in task


@pytest.mark.parametrize('key,idx',[
    (key,idx) for key in SAMPLES for idx,(role,_,_) in enumerate(author.templates[key]['blocks'])
    if role=='选图'
])
def test_photo_caption_appears_only_once(key,idx):
    with pytest.raises(author.Problem,match='只能包含图片'):
        draft(key,{idx:[entry('本期场景','本期场景','P','本期场景')]})
    _,doc = draft(key,{idx:[entry('','','P','本期场景')]})
    assert doc.get_text().count('本期场景')==1
