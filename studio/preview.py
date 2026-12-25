"""Render the same component tree for the static workbench and for the local draft preview."""
from html import escape
import re
from layouts import CATALOG, compose

DECOR = ('c5e83d38.png', '00190985.gif', 'a9910972.gif', 'b33e6f7b.gif')


def styles(*maps):
    values = {}
    for attrs in maps:
        values.update(attrs or {})
    css = []
    for key, value in values.items():
        if value is None or value == '' or key.startswith(('tn','baseView')) or key == 'backgroundImage':
            continue
        prop = re.sub('[A-Z]', lambda m: '-' + m[0].lower(), key)
        css.append(f'{prop}:{value}')
    result = ' style="' + escape(';'.join(css),quote=True) + '"' if css else ''
    if 'b33e6f7b' in str(values.get('backgroundImage','')):
        result += ' data-background="b33e6f7b"'
    return result


def render_rows(rows, refs, *, sample=False, base_size=16):
    """All template styles and snippets are local. Draft text is escaped by the composer."""
    def render(row):
        comp = row['_comp']
        typ = comp['tplId'].split(':')[-1]
        area = ' data-area="'+row['_area']+'"' if '_area' in row else ''
        outer = styles(comp.get('pose'), comp.get('style'))
        parts = []
        if typ.startswith('header/tb-'):
            clock = typ == 'header/tb-200-003-icon'
            shape = ('<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 3"/>' if clock else
                     '<path d="M12 22S4 14 4 9a8 8 0 1 1 16 0c0 5-8 13-8 13Z"/><circle cx="12" cy="9" r="3"/>')
            parts.append('<svg class="scheduleIcon" viewBox="0 0 24 24">'+shape+'</svg>')
        for name, cell in row.items():
            if name.startswith('_'):
                continue
            style = cell.get('style') or {}
            size = style.get('fontSize')
            # Xiumi rounds component percentages to whole pixels, unlike browser spans.
            if name == 'txt1' and isinstance(size,str) and re.fullmatch(r'[0-9]+(?:\.[0-9]+)?%',size):
                parent = comp.get('style',{}).get('fontSize','100%')
                em = base_size*float(parent[:-1])/100 if parent.endswith('%') else base_size
                px = int(em*float(size[:-1])/100 + .5)
                style = dict(style,fontSize=f'{px}px')
            css = styles(style)
            if name.startswith('col'):
                content = ''.join(render(child) for child in cell['items'])
                parts.append('<section'+css+'>'+content+'</section>')
            elif name == 'txt1':
                parts.append('<section'+css+'>'+cell['text']+'</section>')
            elif name == 'line1':
                ink = comp['aux']['bgc1']['value']
                parts.append('<section'+styles(cell['style'],{'backgroundColor':ink})+'></section>')
            elif name == 'img1':
                src = cell['src']
                ref = refs.get(src, src.rsplit('/',1)[-1][:8])
                if sample and ref.startswith('slot'):
                    parts.append('<div class="photoSlot" data-img-slot="'+escape(ref[4:])+'"></div>')
                else:
                    parts.append('<img alt="" data-asset="'+escape(ref)+'"'+css+'>')
            elif name == 'codeSnippetModule':
                parts.append(cell['codeSnippet'])
        return '<section data-component="'+typ+'"'+area+outer+'>'+''.join(parts)+'</section>'
    return ''.join(render(row) for row in rows)


def skeleton(key):
    """Compile placeholders once. The browser injects the active GitHub text and local overrides."""
    spec = CATALOG['templates'][key]
    col = next(c for c in CATALOG['columns'] if key.startswith(c['key']))
    flow = []
    def add(kind, part='header', **data):
        flow.append(dict(kind=kind, part=part, entry=0, **data))
    def constant(kind, role):
        add(kind, role=role, runs=[], title=spec.get('note','前言' if key=='pt1' else '编者按'))
    add('image',ref=CATALOG['brand'])
    if col['theme'] and not spec.get('noTheme'):
        add('image',ref=col['theme'])
    if spec.get('intro'):
        constant('poem','intro')
    constant('preface','preface')
    for n,(role,label,desc) in enumerate(spec['blocks']):
        part = f'b{n}'
        if role == '固定':
            constant('poem','closing')
        elif key == 'hj1':
            if n==0:
                add('heading','b1',text=label)
            else:
                add('list',part)
        elif key in ('yl1','gz1') and n==2:
            add('image',part,ref=f'slot{n}')
            add('sub',part,text='院友姓名' if key=='yl1' else '嘉宾姓名')
            add('body',part,runs=[{'text':'介绍专业背景、主要经历与现职。\n结合个人经历，引出同学关心的选择。'}])
        elif key=='yl1' and n==3:
            add('sub',part,text='走近主题，分享经历')
            add('body',part,runs=[{'text':desc}])
        elif role == '选图' or (key,n) in {('yl1',4),('gz1',3),('lf1',0),('lf1',1),('lf1',2),('qc1',4),('qc2',8),('yh1',3)}:
            add('image',part,ref=f'slot{n}')
        else:
            message = desc if key.endswith('1') and key!='pt1' else label+' · '+desc
            if key=='yh1' and n==0:
                add('sub',part,text='宣讲单位')
                message = '宣讲时间\n宣讲地点'
            add('body',part,runs=[{'text':message}])
    if spec['type'] in ('回顾','通用'):
        add('end','credit')
    if spec.get('tail'):
        add('image','credit',ref=spec['tail'])
    if spec.get('org'):
        constant('poem','org')
    constant('credit','credit')
    refs = {item['ref']:item['ref'] for item in flow if item['kind']=='image'}
    rows = compose({'key':key, 'flow':flow},refs,lambda item:'<ol><li>推文信息 · 点此前往</li></ol>',preview=True)
    style = spec['pageStyle']
    return page_html(style,render_rows(rows,refs,sample=True,base_size=base_size(style)),key)


def base_size(style):
    size=style.get('fontSize','100%')
    return float(size[:-1])*.16 if size.endswith('%') else float(size.removesuffix('px'))


def page_html(style, html, key):
    # Unset values inherit the published article defaults, not the editor's UI.
    inherited = {'textAlign':'justify','lineHeight':'1.75','color':'#3e3e3e'}
    if key in ('yl1','yl2','qc1','qc2','hj1'):
        inherited['textAutospace'] = 'normal'
    inherited.update({k:v for k,v in style.items() if k in ('lineHeight','letterSpacing','fontSize')})
    for side in ('paddingLeft','paddingRight'):
        if side in style:
            inherited[side] = style[side].split()[-1]
    return '<div class="xiumi-page"'+styles(inherited)+'>'+html+'</div>'


def draft_preview(article, refs, key=None):
    rows = article['cubes'][0]['pages'][0]['layers'][0]['comps']['items']
    style = article['cubes'][0]['pages'][0]['_comp']['style']
    return page_html(style,render_rows(rows,{url:ref for ref,url in refs.items()},base_size=base_size(style)),key)
