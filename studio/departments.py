"""Local department library. Only validated data travels from a pack into a draft."""
import base64
from contextlib import closing
from hashlib import sha256
from http.client import HTTPException
from io import BytesIO
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener

from PIL import Image
from author import Problem, catalog
from shared_text import unique

LIMIT = 8 * 1024 * 1024
ICONS = ('book', 'wave', 'compass', 'route', 'stack', 'gem', 'paper', 'cap', 'star', 'clock')
ID = re.compile(r'[a-zA-Z0-9_-]{1,48}')
DEFAULT = 'employment'


def default_pack():
    columns = []
    for c in catalog['columns']:
        editions = [dict(id=k, name=t['type'], preset=k)
                    for k, t in catalog['templates'].items() if k.startswith(c['key'])]
        columns.append(dict(id=c['key'], name=c['name'], desc=c['desc'], icon=c['icon'],
                            color=c['color'], templates=editions))
    return dict(format=1, name='就业工委', columns=columns)


def check(value, reason='部门配置格式错误，请检查 department.json。'):
    if not value:
        raise Problem(reason)


def string(s, size, required=False):
    check(isinstance(s, str) and len(s) <= size and not re.search(r'[\x00-\x08\x0b-\x1f\ud800-\udfff]', s)
          and (not required or s.strip()), f'请检查文字字段，必填项不能为空，限 {size} 字。')
    return s


def keys(item, allowed):
    check(isinstance(item, dict) and item.keys() <= set(allowed.split()),
          '存在不支持的配置字段，请对照导出的模板包。')


def image_bytes(value):
    match = re.fullmatch(r'data:image/(jpeg|png|webp);base64,([a-zA-Z0-9+/=]+)', value)
    check(match, '素材仅支持 PNG、JPEG、WebP 图片。')
    raw = base64.b64decode(match[2], validate=True)
    with Image.open(BytesIO(raw)) as im:
        check(im.format.lower() == match[1] and im.width * im.height <= 12000000
              and not getattr(im, 'is_animated', False), '素材须为 1200 万像素以内的静态图片。')
        im.verify()
    return raw


def validate(pack, *, presets=False):
    keys(pack, 'format name rules logo banner qr signature columns')
    check(pack['format'] == 1, '不支持该模板包版本。')
    string(pack['name'], 40, True)
    string(pack.get('rules', ''), 12000)
    string(pack.get('signature', ''), 1000)
    for prop in ('logo', 'banner', 'qr'):
        if prop in pack:
            image_bytes(pack[prop])
    cols = pack['columns']
    check(isinstance(cols, list) and 1 <= len(cols) <= 40, '每个部门需要 1 至 40 个栏目。')
    ids, column_ids = set(), set()
    for c in cols:
        keys(c, 'id name desc color icon templates')
        check(ID.fullmatch(c['id']) and c['id'] not in column_ids, '栏目 ID 无效或重复。')
        column_ids.add(c['id'])
        string(c['name'], 36, True)
        string(c.get('desc', ''), 80)
        check(c['icon'] in ICONS and re.fullmatch('#[0-9a-fA-F]{6}', c['color']), '请检查图标和主题色。')
        check(isinstance(c['templates'], list) and 1 <= len(c['templates']) <= 20, '每栏需要 1 至 20 套模板。')
        for t in c['templates']:
            check(ID.fullmatch(t['id']) and t['id'] not in ids, '同一部门内的模板 ID 不能重复。')
            ids.add(t['id'])
            string(t['name'], 30, True)
            if 'preset' in t:
                keys(t, 'id name preset')
                check(presets and t['preset'] == t['id'] and t['id'] in catalog['templates'],
                      '专用版式只可在就业工委原文件夹使用，请先转为通用模板。')
                continue
            keys(t, 'id name title rules preface credits blocks align fontSize heading color icon')
            check(t.get('icon', c['icon']) in ICONS and re.fullmatch('#[0-9a-fA-F]{6}', t.get('color', c['color'])),
                  '请检查模板图标和主题色。')
            string(t['title'], 150, True)
            string(t.get('preface', ''), 6000)
            string(t.get('rules', ''), 16000)
            check(t.get('align', 'justify') in ('justify', 'left', 'center'))
            check(t.get('heading', 'bar') in ('bar', 'center', 'plain', 'none'))
            check(type(t.get('fontSize', 16)) is int and 12 <= t.get('fontSize', 16) <= 24)
            check(isinstance(t['credits'], dict) and 1 <= len(t['credits']) <= 20, '请填写至少一个署名岗位。')
            for role, person in t['credits'].items():
                check(re.fullmatch(r'[\w· -]{1,16}', role) and role.strip() == role and role.strip(), '署名岗位无效。')
                string(person, 140)
            blocks = t['blocks']
            check(isinstance(blocks, list) and 1 <= len(blocks) <= 50, '模板需要 1 至 50 个模块。')
            for b in blocks:
                check(isinstance(b, list) and len(b) == 3 and b[0] in ('固定', '选图', '写稿', '核对'))
                string(b[1], 64, True)
                string(b[2], 6000, b[0] == '固定')
            check(any(b[0] != '固定' for b in blocks), '请至少保留一个非固定模块。')
    return pack


def encode(pack, presets=False):
    try:
        raw = json.dumps(pack, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
        check(len(raw) <= LIMIT, '单个模板包不能超过 8 MB，请压缩图片。')
        validate(pack, presets=presets)
        return raw
    except Problem:
        raise
    except (ValueError, OSError, KeyError, TypeError, RecursionError, Image.DecompressionBombError) as exc:
        raise Problem('模板包字段缺失或素材无效，请对照示例检查。') from exc


def parse(raw):
    check(len(raw) <= LIMIT, '模板包超过 8 MB。')
    try:
        return json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique)
    except (ValueError, RecursionError) as exc:
        raise Problem('请使用 UTF-8 JSON，检查语法和重复字段。') from exc


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(source):
    keys(source, 'kind path repo branch auto editable')
    check(type(source.get('auto', False)) is bool and type(source.get('editable', False)) is bool)
    path = string(source['path'], 500, True)
    try:
        if source['kind'] == 'local':
            root = Path(path)
            check(root.is_absolute() and not path.startswith(('\\', '//')), '请输入本机文件夹的绝对路径。')
            file = root / 'department.json'
            check(file.is_file() and file.resolve().parent == root.resolve(), '目录下找不到有效的 department.json。')
            with file.open('rb') as stream:
                return parse(stream.read(LIMIT + 1))
        check(source['kind'] == 'github')
        repo = string(source['repo'], 160).removeprefix('https://github.com/').rstrip('/').removesuffix('.git')
        branch = string(source['branch'], 128, True)
        check(re.fullmatch(r'[\w-]+/[\w.-]+', repo, re.ASCII), '请填写 GitHub 仓库，例如 owner/repo。')
        check(path.endswith('.json') and all(re.fullmatch(r'[\w. -]+', p) and p not in ('.', '..')
              for p in (repo+'/'+branch+'/'+path).split('/')), '请检查仓库、分支和 JSON 相对路径。')
        url = 'https://raw.githubusercontent.com/' + quote(f'{repo}/{branch}/{path}')
        req = Request(url+'?t='+str(time.time_ns()), headers={'User-Agent':'JYGW-Studio'})
        with build_opener(NoRedirect).open(req, timeout=10) as stream:
            return parse(stream.read(LIMIT + 1))
    except (HTTPException, OSError) as exc:
        raise Problem('读取失败，请检查目录、公开仓库、分支、配置路径和网络。原配置已保留。') from exc


def edition_key(folder, t):
    return t.get('preset', f"x.{folder}.{t['id']}")


class Library:
    def __init__(self, path=None):
        self.path = path or Path(os.environ.get('LOCALAPPDATA', Path.home()))/'JygwStudio'/'departments.sqlite'

    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.executescript("""
          CREATE TABLE IF NOT EXISTS folders(id TEXT PRIMARY KEY, position INTEGER, source TEXT, modified INTEGER);
          CREATE TABLE IF NOT EXISTS versions(seq INTEGER PRIMARY KEY, folder TEXT, revision TEXT, stamp TEXT, data BLOB);
          CREATE INDEX IF NOT EXISTS by_folder ON versions(folder,seq);
        """)
        db.execute('BEGIN IMMEDIATE')
        if not db.execute('SELECT 1 FROM folders LIMIT 1').fetchone():
            db.execute("INSERT INTO folders VALUES (?,0,'{}',0)", (DEFAULT,))
            self.record(db, DEFAULT, default_pack())
        return db

    @staticmethod
    def record(db, uid, pack):
        raw = encode(pack, uid == DEFAULT)
        rev = sha256(raw).hexdigest()[:16]
        last = db.execute('SELECT revision FROM versions WHERE folder=? ORDER BY seq DESC LIMIT 1', (uid,)).fetchone()
        if last and last[0] == rev:
            return
        db.execute("INSERT INTO versions VALUES(NULL,?,?,datetime('now','localtime'),?)", (uid, rev, raw))
        db.execute('DELETE FROM versions WHERE folder=? AND seq NOT IN '
                   '(SELECT seq FROM versions WHERE folder=? ORDER BY seq DESC LIMIT 10)', (uid, uid))

    @staticmethod
    def read(db, uid):
        folder = db.execute('SELECT * FROM folders WHERE id=?', (uid,)).fetchone()
        check(folder, '文件夹不存在，请重新打开工作台。')
        history = [dict(r) for r in db.execute('SELECT seq,revision,stamp FROM versions WHERE folder=? ORDER BY seq DESC', (uid,))]
        raw = db.execute('SELECT data FROM versions WHERE seq=?', (history[0]['seq'],)).fetchone()[0]
        return dict(id=uid, source=json.loads(folder['source']), modified=bool(folder['modified']),
                    history=history, revision=history[0]['revision'], pack=parse(raw))

    def config(self, key, revision):
        uid = key.split('.')[1]
        with closing(self.connect()) as db, db:
            item = self.read(db, uid)
        check(item['revision'] == revision, '模板已更新，请重新载入配置并核对后生成。')
        pack = item['pack']
        for c in pack['columns']:
            for spec in c['templates']:
                if key != edition_key(uid, spec):
                    continue
                t = dict(spec, department=pack['name'], column=c['name'], type=spec['name'],
                         text=spec.get('preface', ''), note='前言', color=spec.get('color', c['color']),
                         brand={k:pack[k] for k in ('logo','banner','qr','signature') if k in pack})
                return dict(templates={key:t}, revision=revision,
                            rules='\n'.join([pack.get('rules',''), spec.get('rules','')]))
        raise Problem('模板已移除。')

    def request(self, body):
        op, uid = body.get('op', 'list'), body.get('id')
        source = body.get('source', {})
        if op in ('sync', 'check'):
            with closing(self.connect()) as db, db:
                source = self.read(db, uid)['source']
        # Never hold a database lock during a GitHub fetch.
        if op in ('sync', 'check', 'link'):
            pack = fetch(source)
            raw = encode(pack)
            if op == 'check':
                return dict(revision=sha256(raw).hexdigest()[:16])
        elif op in ('import','inspect'):
            pack = parse(body['raw'].encode('utf-8'))
            encode(pack)
            if op == 'inspect':
                return dict(pack=pack)
        else:
            pack = body.get('pack')
        with closing(self.connect()) as db, db:
            order = [r[0] for r in db.execute('SELECT id FROM folders ORDER BY position')]
            if op == 'list':
                return dict(folders=[self.read(db, i) for i in order])
            if not uid:
                check(op in ('save','link','import') and len(order) < 30, '最多添加 30 个部门。')
                uid = secrets.token_hex(8)
                db.execute('INSERT INTO folders VALUES(?,?,?,0)', (uid, len(order), json.dumps(source if op=='link' else {})))
                self.record(db, uid, pack)
            else:
                old = self.read(db, uid)
                check(old['revision'] == body.get('revision'), '配置已更新，请重新打开工作台。')
                if op == 'delete':
                    check(len(order) > 1, '至少保留一个部门。')
                    db.execute('DELETE FROM versions WHERE folder=?', (uid,))
                    db.execute('DELETE FROM folders WHERE id=?', (uid,))
                    order.remove(uid)
                elif op == 'move':
                    i = order.index(uid)
                    order.insert(max(0, i + body['step']), order.pop(i))
                elif op in ('save','sync','link','rollback','reset','import'):
                    if op == 'rollback':
                        row = db.execute('SELECT data FROM versions WHERE folder=? AND seq=?', (uid, body['seq'])).fetchone()
                        check(row, '历史版本不存在。')
                        pack = parse(row[0])
                    elif op == 'reset':
                        check(uid == DEFAULT)
                        pack = default_pack()
                    elif op == 'save':
                        check(not old['source'] or old['source'].get('editable'), '该订阅为只读。')
                    if op in ('link','reset','import'):
                        db.execute('UPDATE folders SET source=? WHERE id=?', (json.dumps(source if op=='link' else {}),uid))
                    modified = op in ('save','rollback') and bool(old['source'])
                    db.execute('UPDATE folders SET modified=? WHERE id=?', (int(modified), uid))
                    self.record(db, uid, pack)
                else:
                    raise Problem('未知的模板操作。')
                if op in ('move','delete'):
                    db.executemany('UPDATE folders SET position=? WHERE id=?', enumerate(order))
                    return dict(order=order)
            return self.read(db, uid)
