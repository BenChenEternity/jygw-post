"""Build editable Xiumi components from sanitized JYGW samples, never update an existing paper."""
import json,re
from collections import Counter
from html import escape
from copy import deepcopy
from urllib.parse import urlsplit
from bs4 import BeautifulSoup
from emphasis import COLORS, MARK, body_runs, fixed_runs, split_runs, styled

from xiumi_writer.template import _walk, _render_html, _render_heading
from xiumi_writer.jobs_template import information_list_html
from xiumi_writer.verification import verify_saved
from author import HERE, Problem, catalog, guest_titles, sections, selection

native=json.loads((HERE/'native.json').read_text('utf-8'))
fixed=json.loads((HERE/'images.json').read_text('utf-8'))
old_ids={str(t['ref']) for t in catalog['templates'].values() if 'ref' in t}|{'724511023'}

def lines(value):
    return [s.strip() for s in value.splitlines() if s.strip()]

def prepare(payload, result, photos, source,editions=None):
    key,t,fields=selection(payload,editions)
    col=next(c for c in catalog['columns'] if key.startswith(c['key']))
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
    def put(kind,text='',**extra):
        if kind in ('body','caption','credit','poem','preface'):
            role=extra.pop('role',kind)
            if kind=='poem' or (kind=='preface' and text==t.get('text')):
                runs=t.get('fixedRuns',{}).get(role) or fixed_runs(key,role,text)
            else:
                runs=body_runs(key,text,terms if kind=='body' else (),extra.get('module',''))
            extra['runs']=runs
            text=''.join(r['text'] for r in runs)
        plan.append({'kind':kind,'text':text,**extra})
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
        if id=='credit':
            if t.get('org'):put('poem','【主办单位】\n'+t['org'],role='org')
            if t['type']=='回顾':put('end','END')
            if t.get('tail'):pic(t['tail'])
        if role=='固定':
            put('poem',desc,role='closing');continue
        if id not in fields:continue
        entries=result.get('sections',{}).get(id,[])
        if not isinstance(entries,list) or len(entries)>350:raise Problem(f'{block} 的返回格式异常。')
        if id=='credit':
            names=dict(t.get('credits') or dict.fromkeys(desc.split('、'),''))
            for row in entries:
                label=row['heading'].strip()
                person=row['text'].strip()
                if label in names and not names[label] and person and '\n' not in person and len(person)<=140:
                    names[label]=person
            byline='\n'.join(f'{role}  |  {name}' for role,name in names.items() if name)
            if byline:put('credit',byline)
            missing=[label for label,name in names.items() if not name]
            if missing:
                if len(missing)==len(names):
                    missing_notice('署名','未提供署名，已略去'+'、'.join(missing)+'。')
                else:
                    notices.append('署名中缺少'+'、'.join(missing)+'，已略去。')
            continue
        is_guest=block in guest_titles
        if is_guest:
            # A shared image is ambiguous even for the first person in the list.
            counts=Counter(row['image'].strip() for row in entries)
            names={MARK.sub(r'\1',row['heading']).strip() for row in entries}
        valid=[]
        for row in entries:
            e={k:row[k].strip() for k in ('heading','text','image','caption','url')}
            e['heading']=MARK.sub(r'\1',e['heading']).strip()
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
            missing_notice(block,'未填入「'+block+'」，请核对本期材料。');continue
        if key=='hj1' and id=='b0' and 'b1' in fields:continue
        if id!='credit':any_content=True
        if key=='hj1' and id=='b1':
            groups={}
            for e in valid:
                name=e['heading'] if 'b0' in fields else ''
                runs=body_runs(key,e['text'] or e['url'],terms)
                groups.setdefault(name,[]).append({'text':''.join(r['text'] for r in runs),'runs':runs,'links':[e['url']] if e['url'] else []})
            for name,items in groups.items():
                if name:put('heading',name)
                put('list',items=items)
            continue
        if (role!='选图' and t['type'] not in ('回顾','通用') and key!='hj1') or block in ('阅·力微语录','共振·微语录','精彩回顾'):
            put('heading',block)
        for i,e in enumerate(valid):
            if is_guest and len(valid)>1 and e['heading']:put('sub',f'{i+1:02d}  '+e['heading'])
            elif e['heading'] and e['heading']!=block:put('sub',e['heading'])
            if e['image']:
                pic(e['image'])
                if e['caption']:put('caption',e['caption'])
            if e['text']:put('body',e['text'],module=block)
            if e['url']:put('link','点此前往',url=e['url'])
    if not any_content:raise Problem('本期正文没有可填内容。请补充活动信息或启用正文模块。')
    return {'title':title,'summary':MARK.sub(r'\1',result.get('summary','').strip())[:120],'flow':plan,'color':COLORS[key],
            'notices':list(dict.fromkeys(notices)),'key':key}

def text_row(html,size=14,align='justify',space=2):
    row=deepcopy(native['body']['col1']['items'][0])
    row['txt1']['text']=html
    row['txt1']['style'].update(textAlign=align,fontSize=f'{size}px',letterSpacing=f'{space}px',lineHeight='2')
    row['_comp']['style'].update(marginTop='6px',marginBottom='6px')
    return row

def normal(runs,color):
    prototype=native['body']['col1']['items'][0]['txt1']['text']
    proto=prototype.replace('#ac0c0c',color).replace('rgb(172, 12, 12)',color)
    body=BeautifulSoup(_render_html(proto,[{'text':r['text'],'bold':bool(r.get('style'))} for r in runs],'paragraph'),'html.parser')
    for tag,run in zip(body.find_all('strong'),(r for r in runs if r.get('style')),strict=True):
        tag['style']=run['style']
    return str(body)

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
    color=plan['color']
    data['$appendix']={name:{} for name in ('yzkFontFaces','formulas','fragments','autoCompose')}
    data.update(title=plan['title'],desc=plan['summary'],cover=fixed[catalog['brand']])
    rows=data['cubes'][0]['pages'][0]['layers'][0]['comps']['items']
    card=deepcopy(native['body'])
    inner=card['col1']['items'];inner.clear()
    def flush():
        if inner:
            rows.append(deepcopy(card));inner.clear()
    for index,item in enumerate(plan['flow']):
        kind=item['kind'];s=item['text']
        if kind in ('preface','end','credit','poem'):flush()
        if kind=='image':
            ref=item['ref']
            img=deepcopy(native['head'] if index==0 else native['tail'] if ref in fixed else native['body']['col1']['items'][1])
            src=fixed[ref] if ref in fixed else urls.get(ref,'')
            if not src or not src.startswith(('https://','//')):raise Problem('缺少有效的秀米图片地址，未保存。')
            img['img1']['src']=src
            if ref in fixed:flush();rows.append(img)
            else:inner.append(img)
        elif kind=='preface':
            pref=deepcopy(native['preface'])
            cells=[a for _,a in _walk(pref) if isinstance(a,dict) and a.get('type')=='text']
            cells[0]['text']=_render_heading(cells[0]['text'],item['title'])
            cells[0]['style']['color']='#ac0c0c' if plan['key']=='yl2' else color
            # Keep the paragraph color explicit when the editor drops a default component color.
            ink='#6b6b6b' if plan['key'] in ('yl2','qc2') else '#3e3e3e'
            cells[1]['style'].pop('color',None)
            cells[1]['text']=''.join(f'<p style="text-indent:2em;color:{ink};">'+(styled(q) or '<br>')+'</p>' for q in split_runs(item['runs']))
            rows.append(pref)
        elif kind=='end':rows.append(deepcopy(native['end']))
        elif kind=='poem':
            rows.append(text_row(''.join('<p>'+ (styled(q) or '<br>')+'</p>' for q in split_runs(item['runs'])),14,'center',1))
        elif kind=='credit':
            r=deepcopy(native['credit'])
            r['txt1']['text']=''.join('<p>'+styled(q)+'</p>' for q in split_runs(item['runs']) if q)
            rows.append(r)
        elif kind in ('heading','sub'):
            html='<p><strong style="color:'+color+'">'+escape(s)+'</strong></p>'
            inner.append(text_row(html,16 if kind=='heading' else 14,'center',1))
        elif kind=='body':
            for q in split_runs(item['runs']):
                if any(run['text'].strip() for run in q):inner.append(text_row(normal(q,color)))
        elif kind=='caption':
            caption=deepcopy(native['body']['col1']['items'][2])
            caption['txt1']['text']='<p>'+styled(item['runs'])+'</p>'
            inner.append(caption)
        elif kind=='list':inner.append(text_row(native_list(item),14,'left',0))
        elif kind=='link':inner.append(text_row('<p><a href="'+escape(item['url'],quote=True)+'" target="_blank">点此前往</a></p>',14,'center',0))
        else:raise Problem('遇到未知内容模块，停止保存。')
    flush()
    return data

def save(plan,photos,notify,client,*,verify_content=True):
    selected=list(dict.fromkeys(i['ref'] for i in plan['flow'] if i['kind']=='image' and i['ref'] not in fixed))
    doc={'blocks':[deepcopy(photos[k]) for k in selected]}
    notify('正在登录秀米并核对图库容量')
    client.login()
    mapping=client.upload_images(doc)
    links={k:mapping[b['path']] for k,b in zip(selected,doc['blocks'])}
    data=article(plan,links)
    assert not any(k in data for k in ('showId','owner'))
    notify('正在新建秀米图文并保存')
    result,expected=client.save_new_draft(data,int(templates_ref(plan)))
    ident=str(result.get('show_id',''))
    if not re.fullmatch(r'[1-9]\d*',ident) or ident in old_ids:raise Problem('没有获得独立的新稿编号。')
    url=f'https://xiumi.us/studio/v5#/paper/for/{ident}/cube/0'
    if not verify_content:
        return url
    notify('新稿已保存，正在重新打开核验',saved=url)
    actual=client.reload_saved(result['show_id'])
    verify_saved(expected,actual)
    return url

def templates_ref(plan):
    return catalog['templates'][plan['key']].get('ref',724511023)
