"""Fill complete section rows and information rows in native Xiumi templates."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
import re

from bs4 import BeautifulSoup

from .jobs import JOBS_ARTICLE_TITLE
from .link_check import publication_links
from .template import JsonPath, TemplateError, _at, _clean, _render_heading, _text, _walk


@dataclass(frozen=True)
class JobsTemplate:
    rows_path: JsonPath
    header_index: int
    information_index: int
    header_slot: JsonPath
    information_slot: JsonPath


def analyze_jobs_template(template: dict) -> JobsTemplate:
    headers, information = [], []
    for path, value in _walk(template.get('cubes', []), ('cubes',)):
        if '_qiBlock' in path or not isinstance(value, dict) or value.get('type') != 'text':
            continue
        plain = _text(value.get('text', ''))
        if plain == '板块名称':
            headers.append(path)
        elif re.search(r'(?:推文|就业)信息\s*\d+', plain):
            information.append(path)
    if len(headers) != 1 or len(information) != 1:
        raise TemplateError('就业资讯模板需要一个文字为“板块名称”的标题位置，以及紧随其后的“推文信息1”信息样例行；每种样例只保留一行。')
    header, info = headers[0], information[0]
    shared = []
    for end in range(1, min(len(header), len(info))):
        if header[:end] != info[:end]:
            break
        if header[end - 1] == 'items' and isinstance(_at(template, header[:end]), list):
            shared.append(header[:end])
    if not shared:
        raise TemplateError('板块标题和信息样例必须位于同一个布局中的两行。')
    rows = shared[-1]
    start, stop = header[len(rows)], info[len(rows)]
    if not isinstance(start, int) or stop != start + 1:
        raise TemplateError('“板块名称”标题行的下一行应是信息样例行。')
    # Keep fixed ornament/code/image slots, but reject ambiguous extra text that
    # would otherwise be replicated as if it were part of each job notice.
    for index, target in ((start, header), (stop, info)):
        other_text = [p for p, v in _walk(_at(template, rows + (index,)), rows + (index,))
                      if isinstance(v, dict) and v.get('type') == 'text' and p != target
                      and _text(v.get('text', '')) and '_qiBlock' not in p]
        if other_text:
            raise TemplateError('板块标题行或信息样例行包含多个非空文字位置，请每行只保留一个可填充的文字位置。')
    return JobsTemplate(rows, start, stop, header[len(rows) + 1:], info[len(rows) + 1:])


def information_html(item: dict) -> str:
    content = escape(item['text'])
    links = publication_links(item)
    if links:
        content += ('&nbsp;&nbsp;<a href="' + escape(links[0], quote=True)
                    + '" target="_blank" style="font-size:14px;color:rgb(0,128,255);text-decoration:underline;">点此前往</a>')
    return ('<p style="margin:0;padding:0;white-space:normal;font-size:14px;'
            'font-weight:normal;color:rgb(62,62,62);line-height:1.8;">' + content + '</p>')


def information_list_html(section: dict) -> str:
    """One editable native ordered list per section; numbering is managed by Xiumi."""
    items = ''.join('<li>' + information_html(item) + '</li>' for item in section['items'])
    return ('<ol class="list-paddingleft-1" style="list-style-type:decimal;font-size:14px;'
            'color:rgb(62,62,62);padding-left:2em;margin:0;">' + items + '</ol>')


def build_jobs_article(template: dict, document: dict) -> dict:
    spec = analyze_jobs_template(template)
    result = _clean(template)
    original = _at(template, spec.rows_path)
    expanded = []
    for section in document['sections']:
        if not section['items']:
            continue
        header = _clean(original[spec.header_index])
        slot = _at(header, spec.header_slot)
        slot['text'] = _render_heading(slot['text'], section['name'])
        expanded.append(header)
        row = _clean(original[spec.information_index])
        slot = _at(row, spec.information_slot)
        slot['text'] = information_list_html(section)
        # Xiumi drops its default color from component styles on save. The
        # paragraph explicitly carries the required color and survives reload.
        slot.setdefault('style', {}).update(fontSize='14px', textAlign='left')
        slot['style'].pop('color', None)
        expanded.append(row)
    if not expanded:
        raise ValueError('过滤后没有可发布的就业信息。')
    rows = _at(result, spec.rows_path)
    rows[spec.header_index:spec.information_index + 1] = expanded
    result['title'] = JOBS_ARTICLE_TITLE
    result.pop('showId', None)
    return result


def verify_jobs_content(article: dict, document: dict) -> dict:
    """Check section lists, automatic numbering, hyperlinks and text after reload."""
    expected = [section for section in document['sections'] if section['items']]
    found = []
    for path, value in _walk(article.get('cubes', [])):
        if '_qiBlock' in path or not isinstance(value, dict) or value.get('type') != 'text':
            continue
        soup = BeautifulSoup(value.get('text', ''), 'html.parser')
        ordered = soup.find('ol')
        if ordered:
            found.append(ordered)
    position = 0
    link_count = information_count = 0
    for section in expected:
        texts = [item['text'] + ('  点此前往' if publication_links(item) else '') for item in section['items']]
        matched = None
        while position < len(found):
            ordered = found[position]
            position += 1
            children = ordered.find_all('li', recursive=False)
            if [li.get_text().replace('\xa0', ' ') for li in children] == texts:
                matched = ordered
                break
        if matched is None:
            raise ValueError(f"保存后{section['name']}的自动编号列表缺失或内容被改动。")
        if matched.get('start', '1') != '1' or matched.has_attr('reversed'):
            raise ValueError('每个板块的自动编号必须从 1 开始。')
        for item, li in zip(section['items'], matched.find_all('li', recursive=False)):
            paragraph = li.find('p')
            style = paragraph.get('style', '').replace(' ', '') if paragraph else ''
            if li.has_attr('value') or 'font-size:14px' not in style or 'color:rgb(62,62,62)' not in style:
                raise ValueError('保存后就业信息的自动编号、字号或颜色不符。')
            links = li.find_all('a')
            expected_links = publication_links(item)
            if expected_links:
                if len(links) != 1 or links[0].get('href') != expected_links[0] or links[0].get_text() != '点此前往':
                    raise ValueError(f"保存后第 {item['number']} 条的“点此前往”链接不符。")
                link_count += 1
            elif links:
                raise ValueError('没有链接的条目保存后出现了链接。')
            information_count += 1
    return {'information_count': information_count, 'link_count': link_count, 'information_block_count': len(expected),
            'automatic_numbering': True}


def verify_jobs_rendering(browser, html: str, document: dict) -> dict:
    """Check actual browser layout styles without taking a screenshot."""
    page = browser.context.new_page()
    expected = [item['text'] + ('  点此前往' if publication_links(item) else '')
                for section in document['sections'] for item in section['items']]
    try:
        page.set_content(html, wait_until='domcontentloaded', timeout=browser.timeout_ms)
        styles = page.evaluate('''texts => texts.map(text => {
            const node = [...document.querySelectorAll('p')].find(
                p => p.textContent.replace(/\\u00a0/g, ' ') === text);
            if (!node) return null;
            const style = getComputedStyle(node);
            const list = node.closest('ol');
            return {fontSize:style.fontSize, color:style.color,
                automatic:list && getComputedStyle(list).listStyleType === 'decimal',
                linkFonts:[...node.querySelectorAll('a')].map(a => getComputedStyle(a).fontSize)};
        })''', expected)
        if any(not s or not s['automatic'] or s['fontSize'] != '14px' or s['color'] != 'rgb(62, 62, 62)'
               or any(font != '14px' for font in s['linkFonts']) for s in styles):
            raise ValueError('成稿预览中的就业信息字号或颜色与要求不符。')
        return {'rendered_information_count': len(styles), 'font_size': '14px', 'text_color': 'rgb(62,62,62)'}
    finally:
        page.close()
