"""Read numbered job information by literal section labels, independently of Word styles."""

from __future__ import annotations

from copy import deepcopy
from datetime import date
from pathlib import Path
import re
from urllib.parse import urlsplit

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from .config import normalize_job_filter_keywords


JOBS_ARTICLE_TITLE = '汇聚 | 就业信息汇总 第x期'

NUMBER = re.compile(r'^\s*(?:[（(](\d+)[）)]|([0-9０-９]+)[.．、)）])\s*(.*)$')
# An ASCII URL ends before Chinese prose/punctuation. Bare domains are common in job notices.
URL = re.compile(r'(?<![a-zA-Z0-9_@])(?:https?://|www\.|(?=[a-zA-Z0-9.-]+\.(?:com|cn|org|net)(?![a-zA-Z0-9]))[a-zA-Z0-9.-]+\.)'
                 r'[a-zA-Z0-9:/?#\[\]@!$&*+%=._~;-]+', re.I)
EMAIL = re.compile(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}')
DATE = re.compile(r'(?:(?P<y>20\d{2})\s*(?:年|[./-])\s*)?'
                  r'(?P<m>\d{1,2})\s*(?:月|[./-])\s*(?P<d>\d{1,2})\s*日?')
TIME = re.compile(r'^\s*(?:[（(][^）)]{0,12}[）)])?\s*(上午|下午|晚上|中午)?\s*'
                  r'(\d{1,2})\s*(?:[:：点时])\s*(\d{1,2})?\s*分?')
EVENT = re.compile(r'宣讲(?:会|时间)?|双选会|招聘会|面试|笔试|(?:^|[：:;；|｜（( ])时间\s*[:：]')
DEADLINE = re.compile(r'报名|网申|投递|截止|申请|开放|招聘时间')


def _url(value: str) -> str | None:
    value = value.strip().rstrip('.,;:!）)】]、，。；')
    # Word may accidentally include an adjacent prose label in its hyperlink
    # target. Trim this specific suffix, preserving genuine URL parameters.
    value = re.sub(r'[;；](?:内推|链接|详情|网申|报名)$', '', value)
    if not value.lower().startswith(('https://', 'http://')):
        if not re.match(r'^[a-zA-Z0-9][a-zA-Z0-9.-]*\.[a-zA-Z]{2,}(?:[/:?#]|$)', value):
            return None
        value = 'https://' + value
    try:
        parsed = urlsplit(value)
        return value if parsed.scheme in ('http', 'https') and parsed.hostname else None
    except ValueError:
        return None


def _plain_url_matches(text: str):
    emails = [(match.start(), match.end()) for match in EMAIL.finditer(text)]
    return [match for match in URL.finditer(text)
            if not any(start <= match.start() < end for start, end in emails)]


def _paragraph_lines(paragraph: Paragraph):
    """Read direct hyperlinks and complex/split HYPERLINK fields in document order."""
    lines = [{'text': '', 'links': []}]
    fields = []

    def walk(node, href=None):
        tag = node.tag
        if tag == qn('w:hyperlink'):
            relation = paragraph.part.rels.get(node.get(qn('r:id')))
            href = _url(relation.target_ref) if relation and relation.is_external else None
        if tag == qn('w:fldSimple'):
            match = re.search(r'HYPERLINK\s+(?:"([^"]+)"|(\S+))', node.get(qn('w:instr'), ''), re.I)
            href = _url(match[1] or match[2]) if match else None
        if tag == qn('w:fldChar'):
            kind = node.get(qn('w:fldCharType'))
            if kind == 'begin':
                fields.append({'instruction': '', 'href': None, 'result': False})
            elif kind == 'separate' and fields:
                match = re.search(r'HYPERLINK\s+(?:"([^"]+)"|(\S+))', fields[-1]['instruction'], re.I)
                fields[-1].update(result=True, href=_url(match[1] or match[2]) if match else None)
            elif kind == 'end' and fields:
                fields.pop()
        elif tag == qn('w:instrText') and fields:
            fields[-1]['instruction'] += node.text or ''
        elif tag in (qn('w:br'), qn('w:cr')):
            lines.append({'text': '', 'links': []})
        elif tag in (qn('w:t'), qn('w:tab')):
            lines[-1]['text'] += node.text or (' ' if tag == qn('w:tab') else '')
            link = href or next((f['href'] for f in reversed(fields) if f['result'] and f['href']), None)
            if link and link not in lines[-1]['links']:
                lines[-1]['links'].append(link)
        for child in node:
            walk(child, href)

    walk(paragraph._p)
    return lines


def _paragraphs(container):
    for block in container.iter_inner_content():
        if isinstance(block, Paragraph):
            yield block
        elif isinstance(block, Table):
            seen = set()
            for row in block.rows:
                for cell in row.cells:
                    if cell._tc not in seen:
                        seen.add(cell._tc)
                        yield from _paragraphs(cell)


def extract_time(text: str, today: date | None = None) -> dict:
    """Prefer an event date; registration periods expire on their end, not their start.

    Missing years use the parsing year (with December/January rollover), never a
    cohort year such as '2027届'. Undated notices remain undated.
    """
    today = today or date.today()
    candidates = []
    inherited_year = None
    for match in DATE.finditer(text):
        # A decimal number/URL fragment is not a calendar date.
        if match.start() and text[match.start() - 1].isdigit():
            continue
        month, day = int(match['m']), int(match['d'])
        year = int(match['y']) if match['y'] else inherited_year or today.year
        if not match['y'] and inherited_year is None:
            if today.month == 12 and month == 1:
                year += 1
            elif today.month == 1 and month == 12:
                year -= 1
        try:
            value = date(year, month, day)
        except ValueError:
            continue
        if match['y']:
            inherited_year = year
        tm = TIME.match(text[match.end():])
        clock = ''
        if tm:
            hour, minute = int(tm[2]), int(tm[3] or '0')
            if tm[1] in ('下午', '晚上') and hour < 12:
                hour += 12
            if hour < 24 and minute < 60:
                clock = f' {hour:02d}:{minute:02d}'
        # Context starts after the previous date. Nearby labels outrank earlier labels.
        previous = candidates[-1]['end'] if candidates else 0
        context = text[previous:match.start()]
        events, deadlines = list(EVENT.finditer(context)), list(DEADLINE.finditer(context))
        kind = 'event' if events and (not deadlines or events[-1].start() > deadlines[-1].start()) else 'deadline' if deadlines else None
        bridge = context.strip()
        if (kind is None and candidates and re.search(r'至|到|[-—~～]', bridge)
                and re.fullmatch(r'[\d\s:：点时分秒（）()星期一二三四五六日天上午下午晚上至到—~～-]+', bridge)):
            kind = candidates[-1]['kind']
            if kind is None:
                kind = 'deadline'
                candidates[-1]['kind'] = kind
        candidates.append({'date': value, 'clock': clock, 'kind': kind, 'end': match.end()})
    if not candidates:
        return {'display_time': '未提取到', 'expires_on': None, 'time_kind': None}
    events = [c for c in candidates if c['kind'] == 'event']
    deadlines = [c for c in candidates if c['kind'] == 'deadline']
    chosen = events[0] if events else max(deadlines, key=lambda c: c['date']) if deadlines else candidates[0]
    prefix = '截止 ' if chosen['kind'] == 'deadline' else ''
    return {'display_time': prefix + chosen['date'].isoformat() + chosen['clock'],
            'expires_on': chosen['date'].isoformat(), 'time_kind': chosen['kind'] or 'date'}


def parse_jobs(path: str | Path, today: date | None = None) -> dict:
    path = Path(path)
    sections, warnings = [], []
    section, current = None, None

    def finish():
        nonlocal current
        if current is None:
            return
        text = ' '.join(current.pop('lines'))
        links = current['links']
        matches = _plain_url_matches(text)
        for match in matches:
            link = _url(match[0])
            if link and link not in links:
                links.append(link)
        # Remove matched ranges, never global domain strings: a company URL can
        # also occur inside the contact email, which must remain intact.
        for match in reversed(matches):
            text = text[:match.start()] + text[match.end():]
        text = re.sub(r'\s+', ' ', text).strip()
        current.update(text=text, **extract_time(text, today))
        if text:
            section['items'].append(current)
        else:
            warnings.append(f"{section['name']}第 {current['number']} 条没有链接以外的文字，已跳过。")
        current = None

    for paragraph in _paragraphs(Document(path)):
        for line in _paragraph_lines(paragraph):
            text = line['text'].strip()
            if not text:
                continue
            if text.endswith('板块') and not any(c.isdigit() for c in text):
                finish()
                section = {'name': text, 'items': []}
                sections.append(section)
                continue
            numbered = NUMBER.match(text)
            if numbered and section is not None:
                finish()
                number = int(numbered[1] or numbered[2])
                current = {'number': number, 'source_number': number, 'lines': [numbered[3]], 'links': list(line['links'])}
            elif current is not None:
                current['lines'].append(text)
                current['links'].extend(link for link in line['links'] if link not in current['links'])
            elif section is not None:
                warnings.append(f"{section['name']}中忽略了未带序号的段落：{text[:35]}")
    finish()
    if not sections:
        raise ValueError('没有找到板块标题：标题行应以“板块”结尾，并且整行不含数字。')
    if not any(s['items'] for s in sections):
        raise ValueError('板块下没有找到带序号的就业信息。支持 1.、1、及（1）等序号。')
    return {'title': JOBS_ARTICLE_TITLE, 'source': str(path.resolve()), 'sections': sections, 'warnings': warnings,
            'parsed_on': (today or date.today()).isoformat()}


def filter_jobs(document: dict, cutoff_date: date | None = None,
                keywords: list[str] | tuple[str, ...] = ()) -> dict:
    """Hide dates before the selected day and text containing any literal keyword.

    Count overlapping matches once, under dates. Keep undated items unless their
    content matches a keyword, and leave the source document untouched.
    """
    result = deepcopy(document)
    keywords = normalize_job_filter_keywords(keywords)
    folded_keywords = [keyword.casefold() for keyword in keywords]
    date_removed = keyword_removed = 0
    for section in result['sections']:
        kept = []
        for item in section['items']:
            if cutoff_date and item.get('expires_on') and date.fromisoformat(item['expires_on']) < cutoff_date:
                date_removed += 1
            elif any(keyword in item.get('text', '').casefold() for keyword in folded_keywords):
                keyword_removed += 1
            else:
                kept.append(item)
        section['items'] = kept
        for number, item in enumerate(kept, 1):
            item['source_number'] = item.get('source_number', item['number'])
            item['number'] = number
    result.update(filtered_count=date_removed + keyword_removed, date_filtered_count=date_removed,
                  keyword_filtered_count=keyword_removed,
                  cutoff_date=cutoff_date.isoformat() if cutoff_date else None, filter_keywords=keywords)
    return result
