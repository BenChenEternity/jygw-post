"""Exercise the desktop GPT and Xiumi pipeline with synthetic editorial inputs."""

import argparse
import base64
from collections import Counter, defaultdict
import io
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

from PIL import Image, ImageDraw
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from desktop import main
from author import sections, templates
from layouts import SAMPLES
from native import article
from xiumi_writer.template import content_signature
from xiumi_writer.verification import check_preview, verify_saved


FIXTURES = Path(__file__).with_name('editorial_scenarios.json')
DEFAULT_OUTPUT = ROOT / '.local' / 'editorial-audit'
QR_FIXTURE = Path(__file__).with_name('assets') / 'editorial-test-qr.png'
PICTURE_SIZES = {'wide': (800, 450), 'portrait': (600, 750),
                 'poster': (600, 850), 'map': (800, 450)}
SHARED_PICTURES = {
    'wide': (('yl2', 0), ('yl2', 1), ('yl2', 3), ('yl2', 4)),
    'portrait': (('yl1', 0), ('yl2', 2)),
    'poster': (('yh1', 0),),
}


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf8')


def attachment(case, position, name, kind):
    if kind == 'square':
        return {'name': name + '.png',
                'data': base64.b64encode(QR_FIXTURE.read_bytes()).decode('ascii')}
    width, height = PICTURE_SIZES[kind]
    color = ('#174765', '#638e83', '#674877', '#8c704e')[position % 4]
    im = Image.new('RGB', (width, height), color)
    draw = ImageDraw.Draw(im)
    draw.rectangle((35, 35, width - 35, height - 35), outline='white', width=3)
    if kind == 'map':
        draw.text((60, 55), 'TEST FLOOR PLAN - SECOND FLOOR', fill='white', font_size=28)
        for x, number in ((80, 209), (285, 211), (490, 213)):
            fill = '#ad672d' if number == 211 else '#174765'
            draw.rectangle((x, 120, x + 190, 255), fill=fill, outline='white', width=4)
            draw.text((x + 25, 167), f'ROOM {number}', fill='white', font_size=28)
        draw.rectangle((80, 255, 680, 330), outline='white', width=4)
        draw.text((95, 272), 'STAIRS    >    PICKUP, ROOM 211', fill='white', font_size=26)
    else:
        draw.text((60, height // 2 - 20), f'TEST IMAGE {case.upper()}-{position + 1}',
                  fill='white', font_size=32)
    data = io.BytesIO()
    im.save(data, 'PNG')
    return {'name': name + '.png', 'data': base64.b64encode(data.getvalue()).decode('ascii')}


def payload(case):
    key = case['id']
    edition = main.drafting.TEXTS.default['templates'][key]
    enabled = [code for code, (role, _, _) in sections(edition).items() if role != '固定']
    if key == 'pt1':
        enabled.remove('b3')
    positions = Counter()
    files = []
    for name, spec in case.get('images', {}).items():
        kind = spec['kind']
        i = positions[kind]
        positions[kind] += 1
        pool = SHARED_PICTURES.get(kind)
        owner, position = pool[i] if pool else (key, i)
        files.append(attachment(owner, position, name, kind))
    notes = case['notes']
    if files and key != 'pt1':
        notes += '\n本次是排版演练，TEST IMAGE 只用于辨认测试图片，按本期附件文件名及通知明确对应的位置排版。'
    data = dict(agent='codex', template=key, enabled=enabled, notes=notes, files=files,
                rules=(ROOT / 'config' / 'writing-rules.md').read_text('utf8'))
    if 'preface' in case:
        data['preface'] = case['preface']
    return data


def editorial_findings(case, result):
    soup = BeautifulSoup(result['layout'], 'html.parser')
    plan = result['plan']
    text = plan['title'] + '\n' + soup.get_text()
    compact = re.sub(r'\s+', '', text)
    mock_urls = {ref: f'https://img.xiumi.us/audit/{ref}' for ref in result['previews']}
    links = [value for kind, value in content_signature(article(plan, mock_urls)) if kind == 'link']
    findings = [f'缺少事实：{fact}' for fact in case['facts'] if fact not in compact]
    findings += [f'出现禁用表述：{word}' for word in case.get('reject', []) if word in compact]
    entry_text = defaultdict(list)
    photos = defaultdict(list)
    linked_text = defaultdict(list)
    for item in plan['flow']:
        kind = item['kind']
        slot = item['part'], item['entry']
        if kind in ('sub', 'body'):
            entry_text[slot].append(item['text'])
        elif kind == 'image':
            photos[item['ref']].append(slot)
        elif kind == 'link':
            linked_text[item['url']].append(entry_text[slot])
        elif kind == 'list':
            for listing in item['items']:
                for url in listing['links']:
                    linked_text[url].append([listing['text']])
    for part, expected in case.get('module_facts', {}).items():
        body = ''.join(item['text'] for item in plan['flow']
                       if item['part'] == part and item['kind']=='body')
        for fact in expected:
            if fact not in re.sub(r'\s+', '', body):
                findings.append(f'{part} 正文缺少事实：{fact}')
    for part, blocked in case.get('module_reject', {}).items():
        section = ''.join(item['text'] for item in plan['flow'] if item['part']==part)
        for term in blocked:
            if term in section:
                findings.append(f'{part} 出现不适用表述：{term}')
    for url, label in case.get('links', {}).items():
        if links.count(url) != 1 or not any(label in ''.join(text) for text in linked_text[url]):
            findings.append(f'链接需要恰好出现一次并对应「{label}」：{url}')
    for i, (name, spec) in enumerate(case.get('images', {}).items(), 1):
        ref = f'P{i}'
        count = len(soup.select(f'img[data-asset="{ref}"]'))
        if spec.get('exclude'):
            if count or photos[ref]:
                findings.append(f'{name} 不含正式单位标识，应略过')
            continue
        if count != 1:
            findings.append(f'{name} 出现 {count} 次，期望一次')
            continue
        slots = photos[ref]
        if len(slots) != 1 or slots[0][0] != spec['module']:
            findings.append(f'{name} 应放在模块 {spec["module"]}')
        elif 'subject' in spec and spec['subject'] not in ''.join(entry_text[slots[0]]):
            findings.append(f'{name} 未与「{spec["subject"]}」的文字放在同一条目')
    if case['id'] == 'pt1' and plan['title'].count('通知') > 1:
        findings.append('通知标题重复使用“通知”')
    return findings


def page(paper):
    return paper['cubes'][0]['pages'][0]


def component_types(rows):
    found = set()
    for row in rows:
        if not row:
            continue
        found.add(row['_comp']['tplId'])
        for name, cell in row.items():
            if name.startswith('col') and isinstance(cell, dict):
                found.update(component_types(cell.get('items', [])))
    return found


def compare_reference(key, client, draft, folder):
    original_url = f"https://xiumi.us/studio/v5#/paper/for/{templates[key]['ref']}/cube/0"
    baseline = DEFAULT_OUTPUT / 'references' / (key + '.json')
    draft_page = page(draft)
    reference = '秀米原稿'
    if baseline.is_file():
        cached = json.loads(baseline.read_text('utf8'))
        original = page(cached)
        reference = cached.get('_audit_reference_source', reference)
    else:
        try:
            original = page(client.load_template(original_url))
        except main.AutomationError:
            reference = '仓库内存档的原稿版式'
            original = {'_comp': {'style': templates[key]['pageStyle']},
                        'layers': [{'comps': {'items': SAMPLES[key]}}]}
    original_style = original['_comp']['style']
    original_types = component_types(original['layers'][0]['comps']['items'])
    actual_types = component_types(draft_page['layers'][0]['comps']['items'])
    comparison = {'reference': reference, 'reference_url': original_url,
                  'page_style_matches': draft_page['_comp']['style'] == original_style,
                  'shared_component_types': sorted(actual_types & original_types),
                  'additional_component_types': sorted(actual_types - original_types)}
    write_json(folder / 'style.json', comparison)
    return comparison


def audit_case(case, output, publish):
    key = case['id']
    folder = output / key
    folder.mkdir(parents=True, exist_ok=True)
    receipt = folder / 'publication.json'
    if receipt.exists():
        raise ValueError('该目录已有发布记录，请先核对现有秀米编号。')
    data = payload(case)
    write_json(folder / 'scenario.json', case)
    real_writer = main.drafting.write

    def record_writer(temp, request, shape, sheets):
        (folder / 'prompt.txt').write_text(request, encoding='utf8')
        write_json(folder / 'schema.json', shape)
        reply = real_writer(temp, request, shape, sheets)
        write_json(folder / 'gpt.json', reply)
        return reply

    def notify(message, **extra):
        print(f'[{key}] {message}', flush=True)
        if extra.get('checking'):
            write_json(receipt, {'checking': extra['checking']})

    try:
        with patch.object(main.drafting, 'write', record_writer):
            result = main.dispatch('generate', data, notify)
        plan = result['plan']
        write_json(folder / 'plan.json', plan)
        (folder / 'preview.html').write_text(result['layout'], encoding='utf8')
        findings = editorial_findings(case, result)
        write_json(folder / 'editorial.json', {'findings': findings, 'notices': plan['notices']})
        for line in findings + plan['notices']:
            print(f'[{key}] {line}', flush=True)
        if findings or not publish:
            return not findings
        body = {'template': key, 'key': result['key'], 'version': result['version']}
        write_json(receipt, {'status': 'attempted'})
        real_save = main.XiumiBrowser.save_new_draft

        def record_save(client, paper, source_id):
            write_json(folder / 'submitted.json', paper)
            return real_save(client, paper, source_id)

        with patch.object(main.XiumiBrowser, 'save_new_draft', record_save):
            saved = main.dispatch('publish', body, notify)
        write_json(receipt, saved)
        if not saved.get('verified'):
            return False
        with main.XiumiBrowser(headless=True, timeout=25, log=notify) as client:
            client.login()
            doc = client.load_template(saved['saved'])
            write_json(folder / 'xiumi.json', doc)
            html = client.preview_html()
            submitted = json.loads((folder / 'submitted.json').read_text('utf8'))
            check_preview(submitted, html)
            (folder / 'xiumi.html').write_text(html, encoding='utf8')
            client.render_preview(html, folder / 'xiumi.png')
            compare = compare_reference(key, client, doc, folder)
            verify_saved({name: submitted[name] for name in ('title', 'desc', 'cover', 'cubes')},
                         doc)
            compare['saved_components_match_submission'] = True
            write_json(folder / 'style.json', compare)
        return compare['page_style_matches']
    finally:
        main.workspace.close()


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    cases = {case['id']: case for case in json.loads(FIXTURES.read_text('utf8'))}
    parser.add_argument('cases', nargs='*', metavar='CASE')
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT / 'run')
    parser.add_argument('--publish', action='store_true',
                        help='Save passing scenarios as new drafts in the logged-in Xiumi account.')
    args = parser.parse_args()
    unknown = set(args.cases) - cases.keys()
    if unknown:
        parser.error('unknown scenarios: ' + ', '.join(sorted(unknown)))
    results = {}
    for key in args.cases or cases:
        try:
            results[key] = audit_case(cases[key], args.output, args.publish)
        except Exception as exc:
            print(f'[{key}] {type(exc).__name__}: {exc}', flush=True)
            target = args.output / key
            target.mkdir(parents=True, exist_ok=True)
            write_json(target / 'error.json', {'error': str(exc), 'type': type(exc).__name__})
            results[key] = False
    write_json(args.output / 'summary.json', results)
    return 0 if all(results.values()) else 1


if __name__ == '__main__':
    sys.exit(cli())
