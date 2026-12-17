"""Build editable Xiumi components from sanitized JYGW samples, never update an existing paper."""
import json,re
import time
from collections import Counter
from copy import deepcopy
from urllib.parse import urlsplit
from bs4 import BeautifulSoup
from emphasis import COLORS, MARK, body_runs, fixed_runs, styled

from layouts import compose
from xiumi_writer.jobs_template import information_list_html
from xiumi_writer.verification import check_paper, ContentMismatch
from xiumi_writer.browser import AutomationError
from author import HERE, Problem, catalog, guest_titles, sections, selection

native=json.loads((HERE/'native.json').read_text('utf-8'))
fixed=json.loads((HERE/'images.json').read_text('utf-8'))
old_ids={str(t['ref']) for t in catalog['templates'].values() if 'ref' in t}|{'724511023'}

# Numbering is owned by the native component, never inferred from a date or job code.
_ORDINAL = re.compile(
    r'^\s*(?:[（(][一二三四五六七八九十百零〇两0-9]{1,5}[)）]|'
    r'(?:[一二三四五六七八九十百零〇两]{1,5}|\d{1,3})(?:、|[.．](?!\d))|'
    r'\d{1,2}\s*[|｜]\s*|0[1-9]\s+)\s*'
)


def plain(value):
    return MARK.sub(r'\1',value).strip()


def display_name(value):
    value = _ORDINAL.sub('',plain(value))
    value = re.sub(r'^(?:分享嘉宾|主讲嘉宾|嘉宾|主讲人|分享人)\s*[：:]\s*','',value)
    return re.sub(r'(?<=\S)(?:学长|学姐)$','',value).strip()


def split_topics(row):
    """Some writers put several numbered headings and their paragraphs in a single entry."""
    lines = row['text'].strip().splitlines()
    starts = [i for i,line in enumerate(lines) if len(line)<=48 and _ORDINAL.match(plain(line))
              and not re.search(r'[。！？；：]$',plain(line))]
    if (not starts or starts[0]!=0 or len(starts)<2 or row['image'] or row['url']
            or plain(row['heading']) not in ('','内容预告',plain(lines[0]))):
        return [row]
    groups = [lines[a:b] for a,b in zip(starts,starts[1:]+[len(lines)])]
    if any(not ''.join(group[1:]).strip() for group in groups):
        return [row]
    return [dict(row,heading=group[0],text='\n'.join(group[1:])) for group in groups]


def normalize_entry(row, key, role, block):
    """Drop duplicate labels before the preview and the editable draft diverge."""
    e = {k:row[k].strip() for k in ('heading','text','image','caption','url')}
    title = plain(e['heading'])
    caption = plain(e['caption'])
    if title == block:
        title = ''
    if block in guest_titles:
        title = display_name(title)
        if title and display_name(caption) == title:
            e['caption'] = ''
        if title and block in ('嘉宾介绍','本期嘉宾'):
            # Official portrait layouts have one name component, with no grey caption below the image.
            e['caption'] = ''
        if key == 'yl1' and block=='嘉宾介绍' and title and re.match(r'^(?:\*\*)?(?:19|20)\d{2}\s*届',e['text']):
            e['text'] = title+'，'+e['text']
    elif role == '选图':
        # Preserve the descriptive caption without rendering a second heading or a repeated paragraph.
        if e['image'] and not e['caption'] and title:
            e['caption'] = title
        if e['caption'] and plain(e['text'])==plain(e['caption']):
            e['text'] = ''
        if title in (block,plain(e['caption'])):
            title = ''
    if block in ('内容预告','共振·微语录','阅·力微语录','精彩回顾') or key=='hj1':
        title = _ORDINAL.sub('',title)
        if block!='内容预告':
            e['text'] = _ORDINAL.sub('',e['text'])
        if re.fullmatch(r'[0-9]{1,3}|[一二三四五六七八九十百]{1,4}',title):
            title = ''
    if block=='内容预告' and not title:
        first,sep,rest = e['text'].partition('\n')
        if sep and rest.strip() and len(first)<48 and (_ORDINAL.match(plain(first)) or
                (MARK.fullmatch(first) and not re.search(r'[。！？]',first))):
            title = _ORDINAL.sub('',plain(first))
            e['text'] = rest.strip()
        elif re.fullmatch(r'\d{1,3}|[一二三四五六七八九十百]{1,4}',plain(e['heading'])):
            # A bare number supplied by the agent is a title slot, not title text.
            title = plain(e['heading'])
    first,sep,rest = e['text'].partition('\n')
    if sep and rest.strip() and _ORDINAL.sub('',plain(first)).rstrip('：:') in {title,block}:
        e['text'] = rest.strip()
    if title and e['caption'] and plain(e['caption'])==title:
        e['caption'] = ''
    if e['image'] and e['caption'] and plain(e['text'])==plain(e['caption']):
        e['caption'] = ''
    if e['text'] and title and plain(e['text'])==title:
        if block in guest_titles:
            e['text'] = ''
        else:
            title = ''
    e['heading'] = title
    return e


def column_for(key):
    return next(c for c in catalog['columns'] if key.startswith(c['key']))


def prepare(payload, result, photos, source,editions=None,*,include_credit=True):
    key,t,fields=selection(payload,editions)
    col=column_for(key)
    title=MARK.sub(r'\1',result.get('title','').strip())
    if not title or len(title)>150:raise Problem('标题缺失或过长，未写入秀米。')
    notices=[str(s)[:300] for s in result.get('notices',[])][:40]
    def missing_notice(block, message):
        # Keep the writer's more specific explanation when it already covers the omission.
        if not any(block in note and re.search(r'未提供|未列明|未给出|留空|缺少|缺失|未填|未明确|暂缺',note)
                   for note in notices):
            notices.append(message)
    plan=[]
    terms=sorted({m[1].strip() for m in MARK.finditer(source) if 2<=len(m[1].strip())<=150},key=len,reverse=True)[:400]
    part,entry='header',0
    def put(kind,text='',**extra):
        if kind in ('body','caption','credit','poem','preface'):
            role=extra.get('role',kind)
            if kind=='poem' or (kind=='preface' and text==t.get('text')):
                runs=t.get('fixedRuns',{}).get(role) or fixed_runs(key,role,text)
            else:
                runs=body_runs(key,text,terms if kind=='body' else (),extra.get('module',''))
            extra['runs']=runs
            text=''.join(r['text'] for r in runs)
        plan.append({'kind':kind,'text':text,'part':part,'entry':entry,**extra})
    def pic(ref):put('image',ref=ref)
    pic(catalog['brand'])
    if col['theme'] and not t.get('noTheme'):pic(col['theme'])
    if t.get('intro'):put('poem',t['intro'],role='intro')
    if t.get('text'):
        value=payload.get('preface',t['text'])
        if not isinstance(value,str) or not value.strip() or len(value)>6000:raise Problem('前言内容无效。')
        put('preface',value,title=t.get('note','编者按'))
    used=set()
    any_content=False
    for id,(role,block,desc) in sections(t).items():
        part,entry=id,0
        if id=='credit':
            if t['type'] in ('回顾','通用'):put('end','END')
            if t.get('tail'):pic(t['tail'])
            if t.get('org'):put('poem','【主办单位】\n'+t['org'],role='org')
        if role=='固定':
            put('poem',desc,role='closing');continue
        if id=='credit':
            if not include_credit:continue
        elif id not in fields:continue
        entries=result.get('sections',{}).get(id,[]) if id in fields else []
        if not isinstance(entries,list) or len(entries)>350:raise Problem(f'{block} 的返回格式异常。')
        if id=='credit':
            names=dict(t.get('credits') or dict.fromkeys(desc.split('、'),''))
            for row in entries:
                label=row['heading'].strip()
                person=row['text'].strip()
                if re.fullmatch(r'(?:未提供|未注明|未署名|待定|待补充|待填写|暂无|无|空白|[-—_]+)',person):continue
                if label in names and not names[label] and person and '\n' not in person and len(person)<=140:
                    names[label]=person
            blank='\u3000\u3000'
            put('credit','\n'.join(f'{role}  |  {name or blank}' for role,name in names.items()))
            continue
        if block=='内容预告':
            entries=[topic for row in entries for topic in split_topics(row)]
            if len(entries)>350:raise Problem('内容预告的条目过多。')
        entries=[normalize_entry(row,key,role,block) for row in entries]
        is_guest=block in guest_titles
        if is_guest:
            # A shared image is ambiguous even for the first person in the list.
            counts=Counter(row['image'].strip() for row in entries)
            names={row['heading'] for row in entries}
        valid=[]
        for e in entries:
            if e['image'] and e['image'] not in photos:raise Problem('配图编号无效，已停止。')
            if is_guest and e['image']:
                ref=e['image']
                label=photos[ref]['label']
                other_name=any(len(n)>=2 and n in label and n not in e['heading'] for n in names)
                if counts[ref]>1 or (other_name and not label.endswith(' 内嵌图片')):
                    notices.append('无法确认'+(e['heading'] or '嘉宾')+'的照片归属，已略去配图。')
                    e['image']=''
            if e['image'] and e['image'] in used:
                notices.append(block+' 的重复图片已略去。');e['image']=''
            if e['image']:used.add(e['image'])
            if e['url'] and (urlsplit(e['url']).scheme not in ['https','http'] or not urlsplit(e['url']).netloc or e['url'] not in source):
                notices.append(block+' 有未在原材料找到的链接，已略去。');e['url']=''
            if role=='选图' and not e['image']:continue
            if any(e[k] for k in ('text','image','heading','url')):valid.append(e)
        if not valid:
            if key=='pt1' and id in ('b2','b3'):continue
            missing_notice(block,'未填入「'+block+'」，请核对本期材料。');continue
        if key=='hj1' and id=='b0' and 'b1' in fields:continue
        if id!='credit':any_content=True
        if key=='hj1' and id=='b1':
            groups={}
            for e in valid:
                name=e['heading'] if 'b0' in fields else ''
                runs=body_runs(key,e['text'] or e['url'],terms)
                groups.setdefault(name,[]).append({'text':''.join(r['text'] for r in runs),'runs':runs,'links':[e['url']] if e['url'] else []})
            for entry,(name,items) in enumerate(groups.items()):
                if name:put('heading',name)
                put('list',items=items)
            continue
        if (role!='选图' and t['type'] not in ('回顾','通用') and key!='hj1') or block in ('阅·力微语录','共振·微语录','精彩回顾'):
            put('heading',block)
        for i,e in enumerate(valid):
            entry=i
            if is_guest and key in ('yl1','gz1') and len(valid)>1 and e['heading']:put('sub',f'{i+1:02d}  '+e['heading'])
            elif e['heading'] and e['heading']!=block:put('sub',e['heading'])
            if e['image']:
                pic(e['image'])
                if e['caption']:put('caption',e['caption'])
            if e['text']:put('body',e['text'],module=block)
            if e['url']:put('link','点此前往',url=e['url'])
    if not any_content:raise Problem('本期正文没有可填内容。请补充活动信息或启用正文模块。')
    return {'title':title,'summary':MARK.sub(r'\1',result.get('summary','').strip())[:120],'flow':plan,'color':COLORS[key],
            'notices':list(dict.fromkeys(notices)),'key':key}

def native_list(item):
    soup=BeautifulSoup(information_list_html(item),'html.parser')
    for p,row in zip(soup.select('li > p'),item['items'],strict=True):
        link=p.find('a')
        if link:link.extract()
        p.clear()
        p.extend(list(BeautifulSoup(styled(row['runs']),'html.parser').contents))
        if link:p.append('\xa0\xa0');p.append(link)
    return str(soup)

def article(plan,urls):
    data=deepcopy(native['shell'])
    data['$appendix']={name:{} for name in ('yzkFontFaces','formulas','fragments','autoCompose')}
    # noTheme controls only the body. A review still uses its column's cover in My Xiumi.
    cover = column_for(plan['key'])['theme'] or catalog['brand']
    data.update(title=plan['title'],desc=plan['summary'],cover=fixed[cover])
    page=data['cubes'][0]['pages'][0]
    page['_comp']['style']=deepcopy(catalog['templates'][plan['key']]['pageStyle'])
    rows=page['layers'][0]['comps']['items']
    for item in plan['flow']:
        if item['kind']=='image' and not (fixed.get(item['ref']) or urls.get(item['ref'],'')).startswith(('https://','//')):
            raise Problem('缺少有效的秀米图片地址，未保存。')
    rows.extend(compose(plan, {**urls, **fixed}, native_list))
    return data

def save(plan, photos, notify, client, *, before_create=None, pending=None):
    selected=list(dict.fromkeys(i['ref'] for i in plan['flow'] if i['kind']=='image' and i['ref'] not in fixed))
    doc={'blocks':[deepcopy(photos[k]) for k in selected]}
    notify('正在检查秀米会话和图库容量')
    if before_create is None:
        client.login()
    mapping=client.upload_images(doc)
    links={k:mapping[b['path']] for k,b in zip(selected,doc['blocks'])}
    data=article(plan,links)
    assert not any(k in data for k in ('showId','owner'))
    if before_create:
        before_create()
    notify('正在新建秀米图文并保存')
    result,_=client.save_new_draft(data,int(templates_ref(plan)))
    ident=str(result.get('show_id',''))
    if not re.fullmatch(r'[1-9]\d*',ident) or ident in old_ids:raise Problem('没有获得独立的新稿编号。')
    url=f'https://xiumi.us/studio/v5#/paper/for/{ident}/cube/0'
    receipt = dict(url=url, ident=ident, expected=data)
    if pending is not None:
        pending.update(receipt)
    return confirm_saved(receipt, notify, client)


def confirm_saved(receipt, notify, client):
    # Only repeat reads. Never retry create or update inside a verification loop.
    notify('秀米已返回编号，正在回读标题、正文、配图和封面…', checking=receipt['url'])
    error = ''
    for delay in (0, 1, 3):
        if delay:
            time.sleep(delay)
        try:
            actual = client.reload_saved(int(receipt['ident']))
            check_paper(receipt['expected'], actual)
            return receipt['url']
        except (ContentMismatch, AutomationError) as exc:
            error = str(exc)
    raise Problem('保存后核验失败，' + error + '。本地预览已保留，重新核对不会创建新稿。')


def templates_ref(plan):
    return catalog['templates'][plan['key']].get('ref',724511023)
