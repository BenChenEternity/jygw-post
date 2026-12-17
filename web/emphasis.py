"""Inline emphasis from the supplied studio samples. Only style constants become CSS."""
from html import escape
import re

RED='#8c0000'
RUBY='#ac0c0c'
BLUE='#2758a9'
INK='#3e3e3e'
GOLD='#966a1b'
COLORS={'yl1':RED,'yl2':'#bd261d','gz1':RED,'gz2':BLUE,'yh1':RED,
        'qc1':'#087348','qc2':RUBY,'hj1':'#2f5e9e','lf1':GOLD,'pt1':RUBY}
# First match of each phrase within a particular fixed paragraph group.
MARKS={
 'yl1':{
 'intro':['「阅」','「力」','阅的广度与力的深度','「阅·力」','「阅历」','观测受力、调控形变、储存能量','内力'],
 'preface':['北京大学力学与工程科学学院','阅·力','行业领军者','学术大咖','无限可能']},
 'yl2':{'preface':[
 ('2026年是“十五五”规划开局之年，强国建设、民族复兴伟业迈入新征程，青年一代正迎来建功立业的黄金时代',RUBY),
 ('新时代呼唤青年挺膺担当，把论文写在祖国大地上，把才干用在实干一线，在基层磨砺中长本事、在国家急需处显担当。',RUBY)]},
 'gz1':{
 'intro':[(v,'#8b0012') for v in ['很小的周期振动便可产生很大的振动','学术、科研、生活、发展','我们与工学、与时代相互重叠、相互影响','共振沙龙']]+[('共振',RED,'一个又一个')],
 'preface':['“共振”生涯规划沙龙']},
 'gz2':{
 'preface':['党的“十五五”规划纲要指出，要一体推进教育科技人才发展，围绕创新需求加快建设国家战略人才力量。','在学习前人成长经验的过程中找寻自我认同、明确生涯规划，积累克服困难的勇气与动能。'],
 'closing':['很小的周期振动便可产生很大的振动','共振沙龙',('共振',BLUE,'一个又一个')]},
 'yh1':{
 'intro':['一次宣讲，是一次与行业的相遇','一次交流，是一次对未来的校准','以企业为窗，洞见行业前沿','以岗位为标，探寻职业方向','引航'],
 'preface':['“引航”企业宣讲系列活动']},
 'qc1':{'intro':['走近真实的项目，感受行业发展的活力；','聆听职场的故事，发现成长道路的多种可能。','启程'],
 'preface':['“启程”企业线下参访实践']},
 'qc2':{'closing':['守正创新，勇毅前行','力铸国器，工成寰宇']},
 'hj1':{'intro':['岗位、实习、政策、经验、机会','汇聚信息，也汇聚可能。',('汇聚','#2f5e9e','愿每一次')],
 'preface':['“汇聚”就业资讯求职动态速递']},
 'lf1':{'intro':['锋芒','磨砺','以实践为砺，打磨求职本领','以成长为锋，迎接职场挑战','砺锋'],
 'preface':['“砺锋”求职核心能力提升培训']},
}
MARK=re.compile(r'\*\*([^*\n]+)\*\*')
def css(color):
    return 'font-weight:700;color:'+color+';'

def spans(text,parts):
    result=[]
    cursor=0
    for start,stop,ink in sorted(parts):
        if start<cursor:continue
        if start>cursor:result.append({'text':text[cursor:start]})
        result.append({'text':text[start:stop],'style':css(ink)})
        cursor=stop
    if cursor<len(text):result.append({'text':text[cursor:]})
    return result

def fixed_runs(key,role,text):
    parts=[]
    for rule in MARKS.get(key,{}).get(role,[]):
        phrase,ink,*after=(rule,COLORS[key]) if isinstance(rule,str) else rule
        pos=text.find((after[0] if after else '')+phrase)
        if pos<0:continue
        pos+=len(after[0]) if after else 0
        parts.append((pos,pos+len(phrase),ink))
    if role=='org':parts.append((0,len('【主办单位】'),GOLD if key=='lf1' else RED))
    return spans(text,parts)

def presets(templates):
    result={}
    for key,t in templates.items():
        sections={'intro':t.get('intro'),'preface':t.get('text'),
                  'org':'【主办单位】\n'+t['org'] if t.get('org') else None,
                  'closing':next((r[2] for r in t['blocks'] if r[0]=='固定'),None)}
        result[key]={name:fixed_runs(key,name,value) for name,value in sections.items() if value}
    return result

def from_word(block):
    """Keep Word's local bold runs visible in the model input."""
    if not block.get('runs'):return block['text']
    pieces=[]
    for run in block['runs']:
        txt=run['text']
        if run.get('bold'):
            txt=re.sub(r'[^*\n]+',lambda m:'**'+m[0]+'**' if m[0].strip() else m[0],txt)
        pieces.append(txt)
    return ''.join(pieces)

_APPOINTMENT = re.compile(r'(?:先后担任|先后任|历任|曾任|现任|目前担任|担任)[：: \t]*')
_POSITION = re.compile(r'(?:长|员|师|经理|总监|主任|负责人|顾问|教授|董事|秘书|专家|主管|总裁|助理|干部|编辑|合伙人|创始人|CEO|CTO)(?:[（(][^（）()]{1,12}[）)])?$')


def career_spans(text):
    """Keep adjacent appointments together, stopping before the next role or narrative."""
    for match in _APPOINTMENT.finditer(text):
        start = stop = match.end()
        for clause in re.split(r'[，,]',re.split(r'[。；;\n？！!?]',text[start:],maxsplit=1)[0]):
            if (stop-start+len(clause)>90 or _APPOINTMENT.match(clause)
                    or not _POSITION.search(clause.rstrip())):
                break
            stop += len(clause)+1
        if stop>start:
            yield start,stop-1


def body_runs(key,text,terms=(),module=''):
    ink=COLORS[key]
    # Keep user emphasis when a phrase is quoted literally by the model.
    parts=[];start=0;plain=''
    for m in MARK.finditer(text):
        plain+=text[start:m.start()]
        parts.append((len(plain),len(plain)+len(m[1]),ink))
        plain+=m[1];start=m.end()
    plain+=text[start:]
    if module in ('活动信息','宣讲安排') and key in ('yl1','gz1','qc1','yh1'):
        label={'gz1':'#8b0012','qc1':'#164b3b','yh1':RUBY}.get(key,RED)
        parts=[]
        for m in re.finditer(r'[^\n]+',plain):
            prefix=re.match(r'^\s*(?:[丨|]|\d+[.、])?(?:分享主题|活动主题|活动嘉宾|活动时间|活动地点|活动说明|面向对象|参访时间|参访地点|宣讲时间|宣讲地点|主题|时间|地点|嘉宾|对象)(?:[：:]|$|\s)',m[0])
            if prefix:parts.append((m.start(),m.start()+prefix.end(),label))
            point=m.start()+(prefix.end() if prefix else 0)
            if point<m.end():parts.append((point,m.end(),INK))
        return spans(plain,parts)
    if module=='活动报名' and key=='qc1':return spans(plain,[(0,len(plain),INK)]) if plain else []
    if module=='活动流程' and key=='qc1':
        for m in re.finditer(r'(?m)^[^\n：:]{1,26}[：:]',plain):parts.append((m.start(),m.end(),ink))
    if module in ('嘉宾介绍','本期嘉宾'):
        for m in re.finditer(r'(?m)^(?:获得荣誉|分享内容|嘉宾介绍)[：:]',plain):parts.append((m.start(),m.end(),'#000000'))
    if module in ('招聘信息','活动信息','活动报名','宣讲安排','活动流程'):
        for m in re.finditer(r'(?m)^(?:招聘对象|岗位方向|招聘岗位|任职要求|报名截止时间|报名截止|投递截止|报名方式|时间|地点|面向对象)[：:]',plain):
            if not any(a<m.end() and b>m.start() for a,b,_ in parts):
                parts.append((m.start(),m.end(),ink))
    for phrase in terms:
        if phrase not in plain:continue
        for hit in re.finditer(re.escape(phrase),plain):
            if not any(hit.start()<b and hit.end()>a for a,b,_ in parts):
                parts.append((hit.start(),hit.end(),ink))
    if module in ('嘉宾介绍','本期嘉宾','院友分享','嘉宾分享','正文'):
        for start,end in career_spans(plain):
            # A partial Word highlight (e.g. the organization) should not truncate the full job.
            if any(a<start<b or a<end<b for a,b,_ in parts):
                continue
            parts=[(a,b,c) for a,b,c in parts if not (start<=a and b<=end)]
            parts.append((start,end,ink))
    return spans(plain,parts)

def styled(runs):
    return ''.join('<strong style="'+r['style']+'">'+escape(r['text'])+'</strong>' if r.get('style') else escape(r['text']) for r in runs)

def split_runs(runs):
    lines=[[]]
    for run in runs:
        for n,value in enumerate(run['text'].split('\n')):
            if n:lines.append([])
            if value:lines[-1].append(dict(run,text=value))
    return lines
