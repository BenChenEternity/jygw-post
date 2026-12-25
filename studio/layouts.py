"""Compose editable rows using the original zero-based row and column positions in layouts.json."""
import json
import re
from copy import deepcopy
from html import escape
from pathlib import Path
from emphasis import COLORS, GOLD, split_runs, styled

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


# Some source paragraphs use leading non-breaking spaces instead of CSS indentation.
PREFACE = {'yl1':'spaces6','gz1':'spaces5','yh1':'spaces4','lf1':'spaces4',
           'gz2':'spaces4','yl2':'spaces4','pt1':'spaces4','qc1':'indented',
           'hj1':'indented','qc2':'visit-preface'}
TEXT_MODE = {('yl1',17):'spaces6', ('gz1',9):'spaces4',
             ('yl2',(14,0)):'spaces4', ('yl2',(20,0)):'spaces4', ('yl2',(22,0)):'spaces4',
             ('gz2',(6,1,0)):'spaces4', ('gz2',(6,1,5)):'spaces3',
             ('gz2',(6,1,15)):'spaces4', ('gz2',(6,1,20)):'spaces6'}


def render_text(item, mode='body'):
    lines = split_runs(item['runs'])
    result = []
    for i, runs in enumerate(lines):
        html = styled(runs)
        style = ''
        if mode.startswith('spaces'):
            count = int(mode[-1])
            prefix = '&nbsp; '*3 if count==6 else '&nbsp;'*count
            html = prefix+html if html else ''
        elif mode == 'training-ending' and len(lines)>1:
            if i==1 and html:
                result.append(paragraph(''))
            style = 'text-align:center'
            if html:
                html = strong_html(escape(''.join(run['text'] for run in runs)),GOLD)
        elif mode == 'visit-preface':
            style = 'text-indent:2.2857em'
            html = '<span style="font-size:15px">'+html+'</span>'
        elif mode in INDENTS:
            style = 'text-indent:'+INDENTS[mode]
        elif mode == 'topic':
            # The original sets the indent on the 16px paragraph and the font size on its span.
            style = 'text-indent:2em'
            html = '<span style="font-size:87.5%">'+html+'</span>'
        elif mode == 'registration':
            style = 'text-align:center'
            html = strong_html(escape(''.join(run['text'] for run in runs)),'#3e3e3e')
        elif mode in ('center','training-ending','training-intro'):
            style = 'text-align:center'
            if mode=='training-intro' and i and lines[i-1] and ''.join(r['text'] for r in runs)=='砺锋':
                result.append(paragraph(''))
        elif mode == 'org' and i:
            style = 'color:rgb(0,0,0)'
        result.append(paragraph(html, style))
    return ''.join(result)


# Explicitly marked activity fields have fixed typography even if the AI marks
# emphasis within their values. Do not infer or insert missing fields.
_DATE_TIME = re.compile(
    r'^(?P<date>.*?(?:日|号|周[一二三四五六日天]|星期[一二三四五六日天]|'
    r'\d{1,2}[-./月]\d{1,2})[）)]?)\s*'
    r'(?P<hours>(?:上午|下午|中午|晚上|早上|晚)?\s*\d{1,2}[:：]\d{2}.*)$')


def field_values(entry, *, separate_time=False):
    text = entry.get('body', {}).get('text', '')
    lines = text.splitlines()
    if separate_time and len(lines) == 1:
        match = _DATE_TIME.fullmatch(text.strip())
        if match:
            lines = [match['date'], match['hours'].strip()]
    return [escape(line) for line in lines]


def strong_html(content, color):
    return '<strong style="color:'+color+'">'+content+'</strong>'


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
        if item.get('sign'):
            row['img1']['style']['width'] = '100%'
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
            html = f'<div data-fixed="{role}" data-mode="{mode}">{html}</div>'
        return html

    def opening(self):
        k = self.key
        head = self.picture(0, self.fixed['head'])
        # The shared banner is smaller than some archived source images.
        # Size it by the column width rather than its intrinsic pixel width.
        head['img1']['style']['width'] = '100%'
        self.add('head', [head])
        if 'theme' in self.fixed:
            self.add('theme', [self.picture(1, self.fixed['theme'])])
        if k != 'gz2':
            self.add('ornament', [self.copy(1 if k in ('yl2', 'pt1') else 2)])
        if 'intro' in self.fixed:
            intro = self.fill(3, self.fixed_text('intro', 'training-intro' if k=='lf1' else 'center'))
            if k in ('yl1', 'gz1', 'yh1', 'qc1'):
                intro['txt1']['style']['fontSize'] = '87.5000%'
            if k in ('yl1', 'gz1', 'qc1'):
                intro['txt1']['text'] += '<p><br/></p>'
            if k=='gz1':
                intro['txt1']['text'] = paragraph('')+intro['txt1']['text']
            self.add('intro', [intro])
        if 'preface' not in self.fixed:
            return
        title = bold(('\xa0 ' if k in ('yl2','qc2','pt1') else '') + self.fixed['preface']['title'])
        body = self.fixed_text('preface', PREFACE[k])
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
                ink = '#3e3e3e' if caption in ((6,1,3),(6,1,8)) else '#000'
                html = paragraph(strong_html(styled(entry['caption']['runs']),ink),'text-align:center')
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
        if not isinstance(path,dict):
            mode = TEXT_MODE.get((self.key,path),mode)
        html = self.entry_html(entry,mode,sub=sub,links=links)
        if not html:
            return []
        if (self.key,path) in (('yl1',9),('yl1',17),('gz1',11),('qc1',(9,6)),('gz2',(6,1,15))):
            html += '<p><br/></p>'
        return [self.fill(path, html)]

    def content(self, index, text, image=None, caption=None, mode='body', photo_first=False):
        rows = []
        for entry in self.entries(index):
            words = self.prose(entry, text, mode)
            photos = self.photo(entry, image if image is not None else template('yl1',14), caption)
            rows.extend(photos + words if photo_first else words + photos)
        return rows

    def sharing_details(self):
        """The source keeps the numbered fields in one cell with gaps only between fields."""
        rows, paragraphs = [], []
        number = 0
        yue = self.key == 'yl1'
        for entry in self.entries(1):
            heading = entry.get('sub', {}).get('text', '')
            if heading:
                if paragraphs:
                    paragraphs.append(paragraph(''))
                number += 1
                ink = '#8c0000' if yue or heading == '活动地点' else '#8b0012'
                paragraphs.append(paragraph(strong_html(f'{number}.'+escape(heading), ink), 'text-align:center'))
            for value in field_values(entry, separate_time=yue and heading in ('时间','活动时间','分享时间')):
                paragraphs.append(paragraph(strong_html(value,'#3e3e3e'), 'text-align:center'))
            if 'link' in entry:
                paragraphs.append(paragraph(link(entry['link']['url']), 'text-align:center'))
            if 'image' in entry:
                if paragraphs:
                    rows.append(self.fill(11,''.join(paragraphs)))
                    paragraphs.clear()
                rows.extend(self.photo(entry,template('yl1',14)))
        if paragraphs:
            if not yue:
                paragraphs.append(paragraph(''))
            rows.append(self.fill(11,''.join(paragraphs)))
        return rows

    def guest_bio(self,entry,number):
        """The two-column guest cards use 14px body text and small inline labels."""
        rows=[]
        for i,runs in enumerate(split_runs(entry.get('body',{}).get('runs',[]))):
            value=styled(runs)
            if not value:
                continue
            label=re.match(r'^(嘉宾介绍|获得荣誉|分享内容)[：:]',value)
            if label:
                value=strong_html(label[0], '#3e3e3e' if number==1 and i==0 else '#000')+value[label.end():]
            gray = number%2==0 and (i==0 or (label and label[1]=='分享内容'))
            color='#3e3e3e' if gray else '#000'
            style='font-size:14px;text-align:'+('left' if i==0 else 'justify')+';color:'+color
            rows.extend([paragraph('', 'font-size:14px'),paragraph(value,style)])
        if 'link' in entry:
            rows.append(paragraph(link(entry['link']['url']),'font-size:14px;text-align:center'))
        return [self.fill((15,1,1),''.join(rows))] if rows else []

    def sharing(self):
        """阅·力、共振预告 share the opening sequence, then have separate guest layouts."""
        yue = self.key == 'yl1'
        if self.entries(0):
            self.add(0, [self.heading(8,0), *self.content(0,9)])
        if self.entries(1):
            self.add(1, [self.copy(10), *self.sharing_details(), self.copy(12)])
        guests = self.entries(2)
        if guests:
            rows = [self.heading(13,2)]
            for n, entry in enumerate(guests, 1):
                name = entry.get('sub', {}).get('text','')
                if yue:
                    if 'image' in entry:
                        portrait = self.picture(14,entry['image'])
                        portrait['img1']['style'].update(width='92%',maxWidth='100%',height='auto')
                        rows.append(portrait)
                        if 'caption' in entry:
                            rows.append(self.fill(template('yl2',9),render_text(entry['caption'],'center')))
                    if name:
                        rows += [self.fill(15,bold('嘉宾：'+name)), self.copy(16)]
                    rows += self.prose(entry,17,'indented',sub=False)
                else:
                    rows.append(self.fill(14,bold(f'{n:02d}')))
                    inside = []
                    if 'image' in entry:
                        inside.append(self.wrap((15,0),self.photo(entry,(15,0,0))))
                    ink = '#000' if n%2 else '#3e3e3e'
                    words = [self.fill((15,1,0),paragraph(strong_html(escape(name),ink),'text-align:center'))] if name else []
                    words += self.guest_bio(entry,n)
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
                    label = chinese_number(number)+'、'+title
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
                        field = re.match(r'^(?:宣讲|活动)?(时间|地点)[：:]\s*(.+)$',plain.strip())
                        if field:
                            slot = int(field[1]=='地点')
                            label = strong_html('宣讲'+field[1]+'：','#ac0c0c')
                            value = strong_html(escape(field[2]),'#3e3e3e')
                            icons.append(self.fill((9,0,slot),paragraph(label+value,'font-size:87.5%;line-height:1.6')))
                        else:
                            if icons:
                                details.append(self.wrap((9,0),icons))
                                icons = []
                            details.append(self.fill((9,2),paragraph(styled(runs))))
                if icons:
                    details.append(self.wrap((9,0),icons))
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

    def visit_fields(self, index):
        """Render entries verbatim in AI order. Group adjacent text into the native cell."""
        path = (9,0 if index==0 else 3)
        rows, html = [], []
        number = 0
        for entry in self.entries(index):
            title = escape(entry['sub']['text']) if 'sub' in entry else ''
            lines = split_runs(entry['body']['runs']) if 'body' in entry else []
            if index==0:
                if title:
                    html.append(paragraph('<span style="font-size:16px;color:#164b3b"><strong>丨'+title+'</strong></span>'))
                values = field_values(entry, separate_time=title in ('参访时间','活动时间','时间'))
                html.extend(paragraph(strong_html(value,'#3e3e3e'),'text-indent:2.2857em') for value in values)
            elif title or lines:
                number += 1
                label = f'{number}) ' + (title+'：' if title else '')
                lead = '<strong style="color:#087348">'+label+'</strong>'
                for i,runs in enumerate(lines or [[]]):
                    html.append(paragraph((lead if i==0 else '')+styled(runs), 'font-size:87.5%'))
            if 'link' in entry:
                html.append(paragraph(link(entry['link']['url']), 'text-align:center'))
            if 'image' in entry:
                if html:
                    rows.append(self.fill(path,''.join(html)))
                    html.clear()
                rows.extend(self.photo(entry,template('yl1',14)))
        if html:
            rows.append(self.fill(path,''.join(html)+(paragraph('') if index==1 else '')))
        return rows

    def visit(self):
        inner = []
        if self.entries(0):
            self.add(0,[self.heading(8,0)])
            self.add(0,[*self.visit_fields(0),self.copy((9,1))],inner)
        if self.entries(1):
            self.add(1,[self.heading((9,2),1),*self.visit_fields(1),self.copy((9,4))],inner)
        if self.entries(2):
            self.add(2,[self.heading((9,5),2),*self.content(2,(9,6),(9,7))],inner)
        for n,entry in enumerate(self.entries(3)):
            self.add(3,self.prose(entry,(9,6))+self.photo(entry,(9,7+n%3)),inner)
        if self.entries(4):
            self.add(4,[self.heading((9,10),4),*self.content(4,(9,11),(9,12),mode='registration')],inner)
        if inner:
            self.rows.append(self.wrap(9,inner))
            self.rows.extend(self.copy(i) for i in range(10,14))

    def training(self):
        for index, header, image in [(0,8,9),(1,10,11),(2,12,14)]:
            if self.entries(index):
                self.add(index,[self.heading(header,index), *self.content(index,13,image,mode='center',photo_first=index!=2)])
        if self.entries(3):
            self.add(3,[self.copy(15),self.copy(16),self.copy(17),*self.content(3,18,mode='training-ending')])

    def jobs(self):
        for entry in self.entries(0):
            for field in ('sub','body'):
                if field in entry:
                    self.add(0,[self.fill(8,bold(entry[field]['text']))])
            self.add(0,self.photo(entry,template('yl1',14)))
        for entry in self.entries(1):
            if 'heading' in entry:
                self.add(0,[self.heading(8,0,entry['heading']['text'])])
            if 'list' in entry:
                self.add(1,[self.fill(9,self.list_html(entry['list'])),self.copy(10)])
            self.add(1,self.photo(entry,template('yl1',14)))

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
                rest = [self.fill((13,min(n,1)),render_text({'runs':runs},'spaces4'))
                        for n,runs in enumerate(paragraphs[1:]) if runs]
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
                html = self.entry_html(entry,'plain',links=False)
                if not html and 'link' in entry:
                    html = paragraph(link(entry['link']['url']))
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
                    self.add(index,[self.fill(8 if n else 6,paragraph(escape(entry['sub']['text'])))])
                items = self.prose(entry,(7,0),sub=False)+self.photo(entry,(7,1),(7,2))
                if items:
                    self.add(index,[self.wrap(7,items)])
        if self.entries(2):
            self.add(2,[self.copy(9),self.copy(10),*self.content(2,11,mode='center')])


def flexible_rows(plan, urls, preview):
    """Compose ordered modules from the same editable text and image cells as ordinary articles."""
    options = plan['layoutOptions']
    color = plan['color']
    rows = []
    for item in plan['flow']:
        kind = item['kind']
        if kind == 'image':
            row = deepcopy(template('pt1', (7,1)))
            row['img1']['src'] = urls[item['ref']]
            row['img1']['style']['width'] = {'logo':'34%', 'qr':'40%'}.get(item['ref'], '100%')
        else:
            row = deepcopy(template('pt1', 6))
            style = row['txt1']['style']
            style.update(fontSize=str(options.get('fontSize',16))+'px', lineHeight='1.85',
                         textAlign=options.get('align','justify'), color='#28333c')
            row['_comp']['style'].update(marginTop='10px', marginBottom='10px')
            if kind in ('heading','sub'):
                heading = options.get('heading','bar') if kind=='heading' else 'plain'
                style.update(color=color, fontSize='18px' if kind=='heading' else '16px',
                             textAlign='center' if heading=='center' else 'left')
                if heading == 'bar':
                    style.update(borderLeft='4px solid '+color, paddingLeft='10px')
                html = bold(item['text'])
            elif kind == 'link':
                style.update(color=color,textAlign='center')
                html = paragraph(link(item['url']))
            else:
                if kind in ('credit','caption'):
                    style.update(color='#697680', fontSize='13px', textAlign='right' if kind=='credit' else 'center')
                if kind=='poem':
                    style.update(color=color,textAlign='center')
                html = render_text(item, 'plain')
            row['txt1']['text'] = html
        rows.extend(tag([row],item['part'],preview))
    return rows


def compose(plan, urls, list_html, *, preview=False):
    if 'layoutOptions' in plan:
        return flexible_rows(plan, urls, preview)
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
