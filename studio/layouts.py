"""Compose editable rows using the original zero-based row and column positions in layouts.json."""
import json
import re
from copy import deepcopy
from html import escape
from pathlib import Path
from emphasis import COLORS, split_runs, styled

HERE = Path(__file__).resolve().parent
SAMPLES = json.loads((HERE / 'layouts.json').read_text('utf-8'))
CATALOG = json.loads((HERE / 'catalog.json').read_text('utf-8'))


def children(row):
    return row['col1']['items']


def template(key, path):
    if isinstance(path, dict):
        return path
    index, *nested = path if isinstance(path, tuple) else (path,)
    row = SAMPLES[key][index]
    for i in nested:
        row = children(row)[i]
    return row


def cells(row):
    """Only fill empty text fields. Stars and spacing in the sample are preserved."""
    for name, value in row.items():
        if name.startswith('col'):
            for child in value['items']:
                yield from cells(child)
        elif name.startswith('txt') and value['text'] == '':
            yield value


def paragraph(html, style=''):
    attrs = f' style="{style}"' if style else ''
    return f'<p{attrs}>{html or "<br>"}</p>'


def chinese_number(n):
    # A section can contain up to 350 entries.
    digits = '零一二三四五六七八九'
    if n < 10:
        return digits[n]
    if n < 100:
        return (digits[n//10] if n>=20 else '') + '十' + (digits[n%10] if n%10 else '')
    rest = n%100
    if not rest:
        return digits[n//100]+'百'
    join = '零' if rest<10 else '一' if rest<20 else ''
    return digits[n//100]+'百'+join+chinese_number(rest)


def bold(value):
    return paragraph('<strong>' + escape(value) + '</strong>')


def link(url):
    return '<a target="_blank" href="' + escape(url, quote=True) + '">点此前往</a>'


def tag(rows, area, preview):
    if preview:
        for row in rows:
            row['_area'] = area
    return rows


INDENTS = {'body':'2em', 'indented':'2.2857em', 'student':'2.1429em', 'report':'31.9998px'}


def render_text(item, mode='body'):
    lines = split_runs(item['runs'])
    result = []
    for i, runs in enumerate(lines):
        html = styled(runs)
        style = ''
        if mode in INDENTS:
            style = 'text-indent:'+INDENTS[mode]
        elif mode == 'topic':
            # The original sets the indent on the 16px paragraph and the font size on its span.
            style = 'text-indent:2em'
            html = '<span style="font-size:87.5%">'+html+'</span>'
        elif mode == 'center':
            style = 'text-align:center'
        elif mode == 'org' and i:
            style = 'color:rgb(0,0,0)'
        elif mode == 'info':
            # Derive label/value without splitting tags or losing the author's emphasis.
            text = ''.join(r['text'] for r in runs)
            label = re.match(r'^([^：:\n]{1,12}[：:])\s*', text)
            if label and label.end() < len(text):
                offset = label.end()
                remaining = []
                for run in runs:
                    if offset < len(run['text']):
                        remaining.append(dict(run, text=run['text'][offset:]))
                    offset = max(0, offset - len(run['text']))
                if result:
                    result.append('<p><br/></p>')
                color = runs[0].get('style','color:#8c0000')
                result.append(paragraph('<strong style="'+color+'">' + escape(label[1].rstrip('：:')) + '</strong>', 'text-align:center'))
                html = styled(remaining)
            style = 'text-align:center;color:#3e3e3e;font-weight:bold'
        result.append(paragraph(html, style))
    return ''.join(result)


class Layout:
    def __init__(self, plan, urls, list_html, preview):
        self.key = plan['key']
        self.spec = CATALOG['templates'][self.key]
        self.urls = urls
        self.list_html = list_html
        self.preview = preview
        self.fixed = {}
        self.blocks = {}
        self.rows = []
        for item in plan['flow']:
            kind, part = item['kind'], item['part']
            if kind == 'image' and part in ('header', 'credit'):
                role = 'tail' if part == 'credit' else 'head' if item['ref'] == CATALOG['brand'] else 'theme'
                self.fixed[role] = item
            elif kind in ('poem', 'preface', 'end', 'credit'):
                self.fixed[item.get('role', kind)] = item
            else:
                self.blocks.setdefault(int(part[1:]), {}).setdefault(item['entry'], {})[kind] = item

    def entries(self, index):
        return list(self.blocks.get(index, {}).values())

    def copy(self, path):
        return deepcopy(template(self.key, path))

    def fill(self, path, *values):
        row = self.copy(path)
        for cell, value in zip(list(cells(row)), values, strict=True):
            cell['text'] = value
        return row

    def picture(self, path, item):
        row = self.copy(path)
        row['img1']['src'] = self.urls[item['ref']]
        return row

    def wrap(self, path, items):
        row = self.copy(path)
        children(row)[:] = items
        return row

    def add(self, area, rows, target=None):
        if isinstance(area, int):
            area = 'block' + str(area)
        (self.rows if target is None else target).extend(tag(rows, area, self.preview))

    def heading(self, path, index, value=None):
        label = value or self.spec['blocks'][index][1]
        return self.fill(path, bold(label))

    def fixed_text(self, role, mode):
        html = render_text(self.fixed[role], mode)
        if self.preview:
            html = f'<div data-fixed="{role}">{html}</div>'
        return html

    def opening(self):
        k = self.key
        self.add('head', [self.picture(0, self.fixed['head'])])
        if 'theme' in self.fixed:
            self.add('theme', [self.picture(1, self.fixed['theme'])])
        if k != 'gz2':
            self.add('ornament', [self.copy(1 if k in ('yl2', 'pt1') else 2)])
        if 'intro' in self.fixed:
            intro = self.fill(3, self.fixed_text('intro', 'center'))
            if k in ('yl1', 'gz1', 'yh1', 'qc1'):
                intro['txt1']['style']['fontSize'] = '87.5000%'
            if k in ('yl1', 'gz1', 'qc1'):
                intro['txt1']['text'] += '<p><br/></p>'
            self.add('intro', [intro])
        if 'preface' not in self.fixed:
            return
        title = bold(self.fixed['preface']['title'])
        body = self.fixed_text('preface', 'body')
        if k == 'yl2':
            body += '<p><br/></p>'
        if k in ('yl2', 'qc2', 'pt1'):
            i = 4 if k == 'qc2' else 3
            rows = [self.copy(i-1), self.fill(i, title, body)]
            if k in ('pt1', 'qc2'):
                rows += [self.copy(i+1), self.copy(i+2)]
        elif k == 'gz2':
            rows = [self.fill(2, title), self.fill(3, body), self.copy(4)]
        else:
            rows = [self.copy(4), self.fill(5, title), self.fill(6, body), self.copy(7)]
            if k in ('yl1', 'gz1'):
                rows[2]['txt1']['style']['fontSize'] = '87.5000%'
        self.add('preface', rows)

    def ending(self):
        k = self.key
        if k == 'pt1':
            self.add('end', [self.copy(12)])
        if 'end' in self.fixed:
            pos = {'yl2': 29, 'qc2': 12, 'gz2': 23, 'pt1': 13}[k]
            rows = [self.fill(pos, bold('END'))]
            if k == 'gz2':
                rows.append(self.copy(24))
            self.add('end', rows)
        if 'tail' in self.fixed:
            pos = {'yl1':32, 'gz1':30, 'yh1':16, 'qc1':14, 'lf1':19, 'yl2':30, 'qc2':13, 'pt1':14}[k]
            self.add('tail', [self.picture(pos, self.fixed['tail'])])
        if k == 'pt1':
            self.add(3, self.content(3, (7,0), 15, mode='center'))
        if k == 'qc2':
            self.add(8, self.content(8, (7,15), 14, mode='center'))
        if 'org' in self.fixed:
            pos = {'yl1':33, 'gz1':31, 'lf1':20}[k]
            rows = [self.fill(pos, self.fixed_text('org', 'org'))]
            if k != 'gz1':
                rows.append(self.copy(pos+1))
            self.add('org', rows)
        if 'credit' in self.fixed:
            credit = self.fill(-1, self.fixed_text('credit', 'plain'))
            credit['txt1']['style']['textAlign'] = 'left'
            self.add('credit', [credit])

    def photo(self, entry, image, caption=None):
        if 'image' not in entry:
            return []
        rows = [self.picture(image, entry['image'])]
        if 'caption' in entry:
            cap = caption if caption is not None else template('yl2', 9)
            html = render_text(entry['caption'], 'center')
            if self.key == 'gz2':
                html = paragraph('<strong>'+styled(entry['caption']['runs'])+'</strong>','color:#000;text-align:center')
            rows.append(self.fill(cap, html))
        return rows

    def entry_html(self, entry, mode='body', *, sub=True, links=True):
        html = ''
        if sub and 'sub' in entry:
            html += paragraph('<strong>' + escape(entry['sub']['text']) + '</strong>',
                              'text-align:center;color:' + COLORS[self.key])
        if 'body' in entry:
            html += render_text(entry['body'], mode)
        if links and 'link' in entry:
            html += paragraph(link(entry['link']['url']), 'text-align:center')
        return html

    def prose(self, entry, path, mode='body', *, sub=True, links=True):
        if mode == 'body':
            if self.key in ('yl2','yh1','qc1'):
                mode = 'indented'
            elif self.key in ('qc2','pt1'):
                mode = 'report'
            elif self.key=='gz2' and path==(6,1,10):
                mode = 'student'
        html = self.entry_html(entry,mode,sub=sub,links=links)
        if not html:
            return []
        if (self.key,path) in (('yl1',9),('yl1',17),('gz1',11),('qc1',(9,3)),('qc1',(9,6)),('gz2',(6,1,15))):
            html += '<p><br/></p>'
        if self.key == 'gz1' and path == (15,1,1):
            html = '<p><br/></p>' + html
        row = self.fill(path, html)
        if self.key=='qc1' and path==(9,3):
            row['txt1']['style']['fontSize'] = '87.5000%'
        return [row]

    def content(self, index, text, image=None, caption=None, mode='body', photo_first=False):
        rows = []
        for entry in self.entries(index):
            words = self.prose(entry, text, mode)
            photos = self.photo(entry, image if image is not None else template('yl1',14), caption)
            rows.extend(photos + words if photo_first else words + photos)
        return rows

    def sharing(self):
        """阅·力、共振预告 share the opening sequence, then have separate guest layouts."""
        yue = self.key == 'yl1'
        if self.entries(0):
            self.add(0, [self.heading(8,0), *self.content(0,9)])
        if self.entries(1):
            self.add(1, [self.copy(10), *self.content(1,11,mode='info'), self.copy(12)])
        guests = self.entries(2)
        if guests:
            rows = [self.heading(13,2)]
            for n, entry in enumerate(guests, 1):
                name = re.sub(r'^\d+\s{2}', '', entry.get('sub', {}).get('text',''))
                if yue:
                    if 'image' in entry:
                        portrait = self.picture(14,entry['image'])
                        portrait['img1']['style'].update(width='92%',maxWidth='100%',height='auto')
                        rows.append(portrait)
                    if name:
                        rows += [self.fill(15,bold('嘉宾：'+name)), self.copy(16)]
                    rows += self.prose(entry,17,'indented',sub=False)
                else:
                    rows.append(self.fill(14,bold(f'{n:02d}')))
                    inside = []
                    if 'image' in entry:
                        inside.append(self.wrap((15,0),self.photo(entry,(15,0,0))))
                    words = [self.fill((15,1,0),paragraph('<strong>'+escape(name)+'</strong>','text-align:center'))] if name else []
                    words += self.prose(entry,(15,1,1),'plain',sub=False)
                    if words:
                        inside.append(self.wrap((15,1),words))
                    rows += [self.wrap(15,inside), self.copy(16)]
            if not yue:
                rows += [self.copy(20), self.copy(21)]
            self.add(2,rows)
        if yue and self.entries(3):
            rows = [self.heading(18,3)]
            number = 0
            for entry in self.entries(3):
                if 'sub' in entry:
                    prefix = '' if number else '<p><br/></p>'
                    number += 1
                    title = entry['sub']['text']
                    label = chinese_number(number)
                    if not re.fullmatch(r'\d{1,3}|[一二三四五六七八九十百]{1,4}',title):
                        label += '、'+title
                    rows.append(self.fill(19,prefix+bold(label)))
                body = self.prose(entry,20,'topic',sub=False)
                if body:
                    body[0]['txt1']['text'] += '<p><br/></p>'
                rows += body + self.photo(entry,14)
            self.add(3,rows)
        sign = 4 if yue else 3
        if self.entries(sign):
            title, line, qr, instructions, last = (25,26,27,28,30) if yue else (22,23,24,26,28)
            rows = [self.heading(title,sign), self.copy(line)]
            for entry in self.entries(sign):
                rows += self.photo(entry,qr)
                if not yue and 'image' in entry:
                    rows.append(self.copy(25))
                rows += self.prose(entry,instructions,'center')
            rows += [self.copy(i) for i in (last-1,last,last+1)]
            self.add(sign,rows)


    def recruitment(self):
        inner = []
        schedule = self.entries(0)
        if schedule:
            name = schedule[0].get('sub',{}).get('text','')
            self.add(0, [self.heading(8,0,name)])
            details = []
            for n,entry in enumerate(schedule):
                icons = []
                if 'body' in entry:
                    for runs in split_runs(entry['body']['runs']):
                        plain = ''.join(r['text'] for r in runs)
                        if not plain.strip():
                            continue
                        location = re.search('地点|地址|会场|场地',plain[:8])
                        if location or re.search('时间|日期|时段',plain[:8]):
                            icons.append(self.fill((9,0,int(bool(location))), paragraph(styled(runs),'font-size:87.5%')))
                        else:
                            details.append(self.fill((9,2),paragraph(styled(runs))))
                if icons:
                    details.insert(0,self.wrap((9,0),icons))
                details += self.prose({k:v for k,v in entry.items() if k!='body'},(9,2),sub=bool(n))
                details += self.photo(entry,(9,3))
            if details:
                self.add(0,[*details,self.copy((9,1))],inner)
        if self.entries(1):
            self.add(1,[*self.content(1,(9,2),(9,3)),self.copy((9,4))],inner)
        if self.entries(2):
            self.add(2,[self.heading((9,5),2), *self.content(2,(9,6),(9,3))],inner)
        if self.entries(3):
            self.add(3,self.content(3,(9,6),(9,3)),inner)
        if inner:
            self.rows.append(self.wrap(9,inner))
        if self.entries(4):
            self.add(4,[*[self.copy(i) for i in range(10,15)],*self.content(4,15,mode='center')])

    def visit(self):
        inner = []
        if self.entries(0):
            self.add(0,[self.heading(8,0)])
            self.add(0,[*self.content(0,(9,0),mode='plain'),self.copy((9,1))],inner)
        if self.entries(1):
            self.add(1,[self.heading((9,2),1),*self.content(1,(9,3),mode='plain'),self.copy((9,4))],inner)
        if self.entries(2):
            self.add(2,[self.heading((9,5),2),*self.content(2,(9,6),(9,7))],inner)
        for n,entry in enumerate(self.entries(3)):
            self.add(3,self.prose(entry,(9,6))+self.photo(entry,(9,7+n%3)),inner)
        if self.entries(4):
            self.add(4,[self.heading((9,10),4),*self.content(4,(9,11),(9,12),mode='center')],inner)
        if inner:
            self.rows.append(self.wrap(9,inner))
            self.rows.extend(self.copy(i) for i in range(10,14))

    def training(self):
        for index, header, image in [(0,8,9),(1,10,11),(2,12,14)]:
            if self.entries(index):
                self.add(index,[self.heading(header,index), *self.content(index,13,image,mode='center',photo_first=index!=2)])
        if self.entries(3):
            self.add(3,[self.copy(15),self.copy(16),self.copy(17),*self.content(3,18,mode='center')])

    def jobs(self):
        for entry in self.entries(0):
            for field in ('sub','body'):
                if field in entry:
                    self.add(0,[self.fill(8,bold(entry[field]['text']))])
            self.add(0,self.photo(entry,template('yl1',14)))
        for entry in self.entries(1):
            if 'heading' in entry:
                self.add(0,[self.heading(8,0,entry['heading']['text'])])
            self.add(1,[self.fill(9,self.list_html(entry['list'])),self.copy(10)])

    def gallery(self, entries, grid, single, caption):
        """Fill pairs in the original columns. Render an odd last photo at its full width."""
        rows = []
        photos = [entry for entry in entries if 'image' in entry]
        pairs = []
        for i in range(0,len(photos)-1,2):
            pair = deepcopy(children(template(self.key,grid))[i//2 % 2])
            for name, entry in zip(('col1','col2'),photos[i:i+2]):
                group = pair[name]['items']
                group[:] = self.photo(entry,group[0],caption)
            pairs.append(pair)
        if pairs:
            rows.append(self.wrap(grid,pairs))
        if len(photos)%2:
            rows += self.photo(photos[-1],single,caption)
        return rows

    def quotes(self,index):
        entries = self.entries(index)
        if not entries:
            return
        yue = self.key=='yl2'
        rows = [self.fill(23,paragraph('@'),bold('阅・力|微语录'))] if yue else [self.heading(8,index)]
        quotes = []
        for i, entry in enumerate(entries,1):
            html = self.entry_html(entry,'plain')
            if yue:
                quotes.append(self.fill(24,paragraph(str(i)),html))
            else:
                quotes.extend([self.fill((9,0),bold(f'{i:02d}')),self.fill((9,1),html)])
            quotes += self.photo(entry,template('yl1',14))
        rows += quotes if yue else [self.wrap(9,quotes), self.copy(10)]
        self.add(index,rows)

    def alumni_review(self):
        if self.entries(0):
            self.add(0,[*self.content(0,(7,0),4,5,photo_first=True),self.copy(6)])
        if self.entries(1):
            self.add(1,[self.wrap(7,self.content(1,(7,0),8,9))])
        self.add(2,self.content(2,(7,0),8,9,photo_first=True))
        for entry in self.entries(3):
            # The original guest photo separates the opening paragraph from the rest of the talk.
            paragraphs = split_runs(entry.get('body',{}).get('runs',[]))
            lead = entry if len(paragraphs)==1 else dict(entry,body=dict(entry['body'],runs=paragraphs[0]))
            before = self.prose(lead,(10,0),links=len(paragraphs)==1)
            rows = [self.wrap(10,before)] if before else []
            rows += self.photo(entry,11,12)
            if len(paragraphs)>1:
                rest = [self.fill((13,min(n,1)),paragraph(styled(runs),'text-indent:2.2857em')) for n,runs in enumerate(paragraphs[1:]) if runs]
                if 'link' in entry:
                    rest += self.prose({'link':entry['link']},(13,1))
                if rest:
                    rows.append(self.wrap(13,rest))
            self.add(3,rows)
        interaction = self.entries(4)
        if interaction:
            self.add(4,[self.wrap(14,self.prose(interaction[0],(14,0))+[self.copy((14,1))]),
                        *self.photo(interaction[0],17,18)])
        gallery = self.entries(5)
        if gallery:
            count = len(gallery) - len(gallery)%2
            rows = self.gallery(gallery[:count],15,17,16)
            if count and not any('caption' in e for e in gallery[:count]):
                rows.append(self.fill(16,paragraph('互动问答')))
            for entry in gallery[count:]:
                rows += self.photo(entry,17,18 if count else 16)
            for entry in gallery:
                rows += self.prose(entry,(14,0))
            self.add(5,[*rows,self.copy(19)])
        for i,entry in enumerate(interaction[1:],1):
            last = i==len(interaction)-1
            rows = [self.copy(21)] if last else []
            rows += [self.wrap(22 if last else 20,self.prose(entry,(22,0) if last else (20,0)))]
            rows += self.photo(entry,17,18)
            self.add(4,rows)
        if len(interaction)==1:
            self.add(4,[self.copy(21)])
        self.quotes(6)

    def student_review(self):
        path = lambda n: (6,1,n)
        inner = []
        if self.entries(0):
            self.add(0,[self.heading(5,0)])
        for i,text,image,caption,space in [(1,0,2,3,1),(0,0,2,3,4),(2,5,7,8,9)]:
            for j,entry in enumerate(self.entries(i)):
                words = self.prose(entry,path(10 if i==2 and j else text))
                photos = self.photo(entry,path(image),path(caption))
                rows = words + ([self.copy(path(6))] if words and photos else []) + photos
                self.add(i,rows+[self.copy(path(11 if i==2 and j else space))],inner)
        discussion = self.entries(3)
        if discussion:
            rows = self.gallery(discussion,path(12),path(7),path(13))
            if rows:
                if not any('caption' in e for e in discussion):
                    rows.append(self.fill(path(13),bold('互动交流')))
                rows.append(self.copy(path(14)))
            for entry in discussion:
                rows += self.prose(entry,path(15))
            self.add(3,rows+[self.copy(path(16))],inner)
        for i,text,image,caption,space in [(4,15,17,18,19),(5,20,17,18,21)]:
            if self.entries(i):
                self.add(i,[*self.content(i,path(text),path(image),path(caption)),self.copy(path(space))],inner)
        if 'closing' in self.fixed:
            self.add(6,[self.fill(path(22),self.fixed_text('closing','center')),self.copy(path(23))],inner)
        if inner:
            self.rows.append(self.wrap(6,[self.copy((6,0)),self.wrap((6,1),inner)]))
        self.rows.append(self.copy(7))
        self.quotes(7)
        if self.entries(8):
            rows = [self.heading(11,8,'“共振”沙龙·精彩回顾')]
            for n,entry in enumerate(self.entries(8),1):
                html = self.entry_html(entry,'plain',links=False) or paragraph('点此前往')
                row = self.fill(12 if n<10 else 21,bold(str(n)),html)
                if 'link' in entry:
                    row['col3']['items'][0]['_comp']['link'] = [{'href':entry['link']['url']}]
                rows.append(row)
                rows += self.photo(entry,path(7),path(8))
            self.add(8,rows)

    def visit_review(self):
        inner = []
        for i,text,img,cap in [(0,0,1,2),(1,0,1,2),(2,4,5,6),(3,4,5,6),
                               (4,8,11,12),(5,8,11,12),(6,14,11,12)]:
            for n,entry in enumerate(self.entries(i)):
                pos = text + min(n,{4:2,6:1}.get(i,0))
                rows = self.prose(entry,(7,pos))+self.photo(entry,(7,img),(7,cap))
                if i in (1,3,5):
                    rows.append(self.copy((7,cap+1)))
                self.add(i,rows,inner)
        if inner:
            self.rows.append(self.wrap(7,inner))
        if 'closing' in self.fixed:
            self.add(7,[self.copy(8),self.copy(9),self.fill(10,self.fixed_text('closing','center')),self.copy(11)])

    def ordinary(self):
        for index in (0,1):
            for n,entry in enumerate(self.entries(index)):
                if 'sub' in entry:
                    self.add(index,[self.fill(8 if n else 6,bold(entry['sub']['text']))])
                items = self.prose(entry,(7,0),sub=False)+self.photo(entry,(7,1),(7,2))
                if items:
                    self.add(index,[self.wrap(7,items)])
        if self.entries(2):
            self.add(2,[self.copy(9),self.copy(10),*self.content(2,11,mode='center')])


def compose(plan, urls, list_html, *, preview=False):
    layout = Layout(plan, urls, list_html, preview)
    layout.opening()
    method = {
        'yl1':layout.sharing, 'gz1':layout.sharing, 'yh1':layout.recruitment,
        'qc1':layout.visit, 'lf1':layout.training, 'hj1':layout.jobs,
        'yl2':layout.alumni_review, 'gz2':layout.student_review,
        'qc2':layout.visit_review, 'pt1':layout.ordinary,
    }[layout.key]
    method()
    layout.ending()
    return layout.rows
