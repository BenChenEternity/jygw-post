"""Check the Agent's JSON offline. Only an explicit --save creates a new draft."""
import argparse
import base64
import json
import re
import sys
import tempfile
from copy import deepcopy
from pathlib import Path
from zipfile import ZipFile, BadZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from author import collect, selection, Problem
from native import article, fixed, prepare, save
from shared_text import CATALOG, names, read_block, single, unique

MB = 1024 * 1024


def check(condition, message='任务包或成稿格式有误。'):
    if not condition:
        raise Problem(message)


def snapshot(task):
    """Accept only text and credit values. All components and URLs come from the local catalog."""
    key, original, fields = selection(task, CATALOG['templates'])
    t = deepcopy(original)
    rows = task['layout']
    blocks = {r['role']: r['text'] for r in rows if r['kind'] == 'fixed'}
    runs = t['fixedRuns'] = {}
    t.setdefault('note', '前言' if key == 'pt1' else '编者按')

    def text(role):
        value, runs[role] = read_block(key, role, blocks[role].split('\n'))
        return value

    t['text'] = '' if key == 'pt1' and 'preface' not in blocks else text('preface')
    if 'intro' in t:
        t['intro'] = text('intro')
    if 'org' in t:
        heading, org = blocks['org'].split('\n', 1)
        check(heading == '**【主办单位】**')
        t['org'] = single(org, 240)
        check(t['org'])
    for row in t['blocks']:
        if row[0] == '固定':
            row[2] = text('closing')
    check([r['id'] for r in rows if r['kind'] == 'section'] == [k for k in fields if k != 'credit'])
    if 'credit' in fields:
        roles, = [r['roles'] for r in rows if r['kind'] == 'credit']
        t['credits'] = names(roles)
        check(t['credits'])
        t['credit'] = '、'.join(t['credits'])
        if all(t['credits'].values()):
            del fields['credit']
    return {key: t}, fields


def materials(z, task, root):
    check(len(task['sources']) <= 100 and len(task['notes']) <= 18000)
    docs, photos = [task['notes']], {}
    for n, item in enumerate(task['sources'], 1):
        code, path = f'S{n:03}', item['path']
        check(code == item['id'] and re.fullmatch(r'sources/' + code +
              r'\.(?:txt|md|csv|docx|pptx|pdf|png|jpe?g|bmp|gif|webp)', path))
        check(z.getinfo(path).file_size == item['size'] <= 40 * MB)
        check(Path(item['original']).suffix.lower() == Path(path).suffix)
        folder = root / code
        folder.mkdir()
        data = base64.b64encode(z.read(path)).decode('ascii')
        doc, pictures = collect({'template': task['template'], 'files': [
            {'name': item['original'], 'data': data}]}, folder)
        docs.append(doc)
        for i, picture in enumerate(pictures.values(), 1):
            photos[code + (f'#{i}' if path.endswith('.docx') else '')] = picture
        check(len(photos) <= 100, '图片过多，请将图片总数控制在 100 张以内。')
    return '\n'.join(docs), photos


def validate(archive, result_path, root):
    check(archive.stat().st_size <= 130 * MB and result_path.stat().st_size <= 2 * MB)
    result = json.loads(result_path.read_text('utf-8-sig'), object_pairs_hook=unique)
    with ZipFile(archive) as z:
        entries = z.infolist()
        check(len(entries) == len(set(z.namelist())) <= 110 and sum(f.file_size for f in entries) <= 130 * MB)
        check(z.getinfo('task.json').file_size <= MB)
        task = json.loads(z.read('task.json'), object_pairs_hook=unique)
        check(task['format'] == 'jygw-task/v1' and re.fullmatch(r'jygw-\d{8}-[0-9a-f]{12}', task['taskId']))
        check(task['taskId'] == result['taskId'], '成稿和任务包不匹配。')
        editions, fields = snapshot(task)
        check(set(result['sections']) == set(fields), '成稿模块与任务包中启用的模块不一致。')
        check(isinstance(result.get('notices', []), list))
        for key, rows in result['sections'].items():
            check(isinstance(rows, list) and len(rows) <= 350)
            for row in rows:
                for field in ('heading', 'text', 'caption', 'image', 'url'):
                    check(isinstance(row.setdefault(field, ''), str))
                if key == 'credit':
                    check(editions[task['template']]['credits'].get(row['heading']) == '', '署名岗位不匹配或已有固定姓名。')
        source, photos = materials(z, task, root)
    # Already exported v1 archives keep the layout chosen when they were made.
    plan = prepare({'template': task['template'], 'enabled': task['enabled']}, result, photos, source, editions,
                   include_credit='credit' in task['enabled'])
    article(plan, {k: 'https://img.xiumi.us/local-check' for k in photos if k not in fixed})
    return plan, photos


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('result', type=Path)
    parser.add_argument('--save', action='store_true', help='在本机配置的秀米账号中新建一份草稿')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='jygw_task_') as folder:
        try:
            plan, photos = validate(args.archive, args.result, Path(folder))
        except Problem as exc:
            parser.error(str(exc))
        except (BadZipFile, OSError, ValueError, AttributeError, TypeError, KeyError, IndexError, RuntimeError):
            parser.error('无法读取任务包或成稿，请检查文件和字段。')
        print('已核对原生排版', plan['title'])
        for item in plan['notices']:
            print('请核对', item)
        if not args.save:
            print('已完成本地检查，未连接秀米。')
            return
        from xiumi_writer.browser import XiumiBrowser
        from xiumi_writer.config import load_credentials
        client = XiumiBrowser(load_credentials(), headless=True, timeout=90, log=lambda msg: None)
        try:
            with client:
                link = save(plan, photos, lambda message, **info: print(message, info.get('saved', '')), client)
        except Exception:
            parser.error('未能完成保存与核验，请先到「我的秀米」确认是否已有新稿，避免重复创建。')
        print('已核验秀米新稿', link)


if __name__ == '__main__':
    main()
