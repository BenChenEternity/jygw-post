"""Build editable Xiumi components from sanitized JYGW samples, never update an existing paper."""
import json,re
import time
from copy import deepcopy
from urllib.parse import urlsplit
from bs4 import BeautifulSoup
from emphasis import COLORS, MARK, manual_runs, fixed_runs, styled

from layouts import compose
from xiumi_writer.jobs_template import information_list_html
from xiumi_writer.verification import check_paper, ContentMismatch
from xiumi_writer.browser import AutomationError
from author import HERE, Problem, catalog, sections, selection, guest_titles

native=json.loads((HERE/'native.json').read_text('utf-8'))
fixed=json.loads((HERE/'images.json').read_text('utf-8'))
old_ids={str(t['ref']) for t in catalog['templates'].values() if 'ref' in t}|{'724511023'}

def column_for(key):
    return next(c for c in catalog['columns'] if key.startswith(c['key']))


def prepare(payload, result, photos, source,editions=None,*,include_credit=True):
    key,t,fields=selection(payload,editions)
    custom='department' in t
    color=t['color'] if custom else COLORS[key]
    brand=t.get('brand',{})
    title=result['title']
    if not title.strip() or len(title)>150 or '**' in title or len(result.get('summary',''))>100:
        raise Problem('标题须为 1 至 150 字纯文本，摘要最多 100 字。')
    notices=list(result.get('notices',[]))
    plan=[]
    part,entry='header',0
    def put(kind,text='',**extra):
        if kind in ('body','caption','credit','poem','preface'):
            role=extra.get('role',kind)
            if custom and kind in ('poem','preface'):
                runs=manual_runs(key,text,color=color)
            elif kind=='poem' or (kind=='preface' and text==t.get('text')):
                runs=t.get('fixedRuns',{}).get(role) or fixed_runs(key,role,text)
            elif kind=='preface':
                runs=manual_runs(key,text)
            else:
                runs=manual_runs(key,text,color=color)
            extra['runs']=runs
            text=''.join(r['text'] for r in runs)
        plan.append({'kind':kind,'text':text,'part':part,'entry':entry,**extra})
    def pic(ref):
        if photos.get(ref,{}).get('unit_mark')=='sign':
            put('image',ref=ref,sign=True)
        else:
            put('image',ref=ref)
    if custom:
        for role in ('logo','banner'):
            if role in brand:pic(role)
    else:
        col=column_for(key)
        pic(catalog['brand'])
        if col['theme'] and not t.get('noTheme'):pic(col['theme'])
    if t.get('intro'):put('poem',t['intro'],role='intro')
    if t.get('text'):
        value=payload.get('preface',t['text']) if custom or t['type']=='回顾' else t['text']
        if not isinstance(value,str) or not value.strip() or len(value)>6000:raise Problem('前言内容无效。')
        put('preface',value,title=t.get('note','编者按'))
    used=set()
    any_content=False
    for id,(role,block,desc) in sections(t).items():
        part,entry=id,0
        if id=='credit':
            if custom:
                if brand.get('signature'):put('poem',brand['signature'],role='signature')
                if 'qr' in brand:pic('qr')
            elif t['type'] in ('回顾','通用'):put('end','END')
            if t.get('tail'):pic(t['tail'])
            if t.get('org'):put('poem','【主办单位】\n'+t['org'],role='org')
            if include_credit:
                # Only the ordered role labels belong to the template. Names are filled in Xiumi.
                roles=t.get('credits') or desc.split('、')
                put('credit','\n'.join(f'{label}  |  \u3000\u3000' for label in roles))
            continue
        if role=='固定':
            put('poem',desc,role='closing');continue
        if id not in fields:continue
        valid=result['sections'][id]
        if not valid:
            continue
        for e in valid:
            if not any(e[k].strip() for k in ('text','image','heading','url')):
                raise Problem(f'{block} 含空条目，请让 AI 明确返回内容或空数组。')
            if '**' in e['heading'] or any('**' in MARK.sub('',e[k]) for k in ('text','caption')):
                raise Problem(f'{block} 的加粗标注不完整或出现在标题中。')
            if role=='选图' and (not e['image'] or e['heading'] or e['text'] or e['url']):
                raise Problem(f'{block} 只能包含图片和图注。')
            if e['caption'] and not e['image']:
                raise Problem(f'{block} 的图注没有匹配图片。')
            if e['image']:
                if e['image'].startswith(('W','G')) and ('二维码' in block or block=='活动报名'):
                    raise Problem('报名和二维码只能使用本期原图。')
                if e['image'] not in photos or (custom and not e['image'].startswith(('P','W','G'))):
                    raise Problem('配图编号无效，已停止。')
                if e['image'] in used:
                    raise Problem(f'{block} 重复使用图片 {e["image"]}，已停止。')
                if block in guest_titles:
                    label=photos[e['image']]['label']
                    if not label.endswith(' 内嵌图片') and any(
                            len(other['heading'])>=2 and other['heading'] in label and other['heading'] not in e['heading']
                            for other in valid):
                        raise Problem(f'{block} 的图片文件名与嘉宾不符，请核对配图编号。')
                used.add(e['image'])
            if e['url']:
                try:
                    url=urlsplit(e['url'])
                    if (url.scheme not in ('https','http') or not url.hostname or url.username is not None or
                            re.search(r'[\s\\]',e['url']) or e['url'] not in source):
                        raise ValueError()
                except ValueError:
                    raise Problem(f'{block} 的链接无效或缺少原文依据，已停止。') from None
        if key=='hj1' and id=='b0' and 'b1' in fields:continue
        any_content=True
        if key=='hj1' and id=='b1':
            groups=[]
            for e in valid:
                name=e['heading'] if 'b0' in fields else ''
                if not e['text'].strip() and (not e['image'] or e['url']):
                    raise Problem('汇聚清单链接需要对应的条目文字。')
                if not groups or groups[-1][0]!=name or groups[-1][2]:
                    groups.append([name,[],None])
                if e['image']:
                    groups[-1][2]=e
                if not e['text'].strip():
                    continue
                runs=manual_runs(key,e['text'],color=color)
                groups[-1][1].append({'text':''.join(r['text'] for r in runs),'runs':runs,'links':[e['url']] if e['url'] else []})
            for entry,(name,items,illustration) in enumerate(groups):
                if name:put('heading',name)
                if items:put('list',items=items)
                if illustration:
                    pic(illustration['image'])
                    if illustration['caption']:put('caption',illustration['caption'])
            continue
        if custom:
            if t.get('heading')!='none':put('heading',block)
        elif (role!='选图' and t['type'] not in ('回顾','通用') and key!='hj1') or block in ('阅·力微语录','共振·微语录','精彩回顾'):
            put('heading',block)
        for i,e in enumerate(valid):
            entry=i
            if e['heading']:put('sub',e['heading'])
            if e['image']:
                pic(e['image'])
                if e['caption']:put('caption',e['caption'])
            if e['text']:put('body',e['text'],module=block)
            if e['url']:put('link','点此前往',url=e['url'])
    if not any_content:raise Problem('本期正文没有可填内容。请补充活动信息或启用正文模块。')
    output={'title':title,'summary':result.get('summary',''),'flow':plan,'color':color,
            'notices':notices,'key':key}
    if custom:
        output['layoutOptions']={k:t[k] for k in ('align','heading','fontSize') if k in t}
        output['cover']=result['cover']
        if output['cover'] not in photos:
            raise Problem('AI 未指定可用的封面，已停止。')
    return output

def native_list(item):
    soup=BeautifulSoup(information_list_html(item),'html.parser')
    soup.ol['style']='list-style-type:decimal;padding-left:20px;list-style-position:outside;text-align:justify'
    for p,row in zip(soup.select('li > p'),item['items'],strict=True):
        p.attrs.pop('style',None)
        link=p.find('a')
        if link:link.extract()
        p.clear()
        p.extend(list(BeautifulSoup(styled(row['runs']),'html.parser').contents))
        if link:
            link['style']='font-size:inherit;color:inherit;text-decoration:none'
            p.append('\xa0\xa0')
            p.append(link)
    return str(soup)

def article(plan,urls):
    data=deepcopy(native['shell'])
    data['$appendix']={name:{} for name in ('yzkFontFaces','formulas','fragments','autoCompose')}
    # noTheme controls only the body. A review still uses its column's cover in My Xiumi.
    if 'layoutOptions' in plan:
        cover_url=urls.get(plan['cover'],'')
        if not cover_url.startswith(('https://','//')):raise Problem('缺少有效的秀米封面。')
    else:
        cover_url=fixed[column_for(plan['key'])['theme'] or catalog['brand']]
    data.update(title=plan['title'],desc=plan['summary'],cover=cover_url)
    page=data['cubes'][0]['pages'][0]
    page['_comp']['style']=deepcopy(catalog['templates']['pt1' if 'layoutOptions' in plan else plan['key']]['pageStyle'])
    rows=page['layers'][0]['comps']['items']
    for item in plan['flow']:
        if item['kind']=='image' and not (fixed.get(item['ref']) or urls.get(item['ref'],'')).startswith(('https://','//')):
            raise Problem('缺少有效的秀米图片地址，未保存。')
    rows.extend(compose(plan, {**urls, **fixed}, native_list))
    return data

def save(plan, photos, notify, client, *, before_create=None, pending=None):
    selected=list(dict.fromkeys(i['ref'] for i in plan['flow'] if i['kind']=='image' and i['ref'] not in fixed))
    if plan.get('cover') and plan['cover'] not in selected:
        selected.append(plan['cover'])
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
    if 'layoutOptions' in plan:return catalog['templates']['pt1']['ref']
    return catalog['templates'][plan['key']].get('ref',724511023)
