"""Generate and revise locally. Only an explicit publish of a previewed revision uses Xiumi."""
import base64
from contextlib import ExitStack
from hashlib import sha256
import io
from pathlib import Path
import secrets
import tempfile
import threading

from PIL import Image
from xiumi_writer.browser import XiumiBrowser, AutomationError
from author import Problem, selection, collect, contacts, write, schema, prompt
from native import prepare, save, article, fixed, confirm_saved
from preview import draft_preview
from shared_text import TextStore
import workbuddy

TEXTS = TextStore()
LOCK = threading.Lock()
AGENTS = {'codex': 'Codex', 'workbuddy': 'WorkBuddy 桌面版'}


def selected_agent(data):
    agent = data.get('agent', 'codex')
    if not isinstance(agent, str) or agent not in AGENTS:
        raise Problem('请选择 Codex 或 WorkBuddy。')
    return agent


def preview(plan, photos):
    used = {e['ref'] for e in plan['flow'] if e['kind'] == 'image' and e['ref'] not in fixed}
    local_urls = {k: 'https://img.xiumi.us/local-check/' + k for k in used}
    layout = draft_preview(article(plan, local_urls), {**fixed, **local_urls})
    previews = {}
    for k in used:
        with Image.open(photos[k]['path']) as im:
            im.thumbnail((650, 820))
            buf = io.BytesIO()
            im.convert('RGB').save(buf, 'JPEG', quality=85)
            previews[k] = 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode('ascii')
    return dict(plan=plan, layout=layout, previews=previews)


class Draft:
    """The window owns the originals and the exchange until discard, replacement or publication."""
    def __init__(self):
        self.resources = ExitStack()
        self.key = secrets.token_urlsafe(24)
        self.version = 0
        self.digest = None
        self.reply = None
        self.saved = None
        self.pending = {}
        self.plan = None

    def close(self):
        self.resources.close()

    def generate(self, data, notify, config=None, writer=None):
        agent = selected_agent(data)
        self.config = config or TEXTS.default
        self.editions = self.config['templates']
        key, t, fields = selection(data, self.editions)
        if set(fields) == {'credit'}:
            raise Problem('请至少勾选一个正文模块。')
        self.data = {k: data[k] for k in ('enabled', 'template', 'preface') if k in data}
        if 'credit' in fields:
            missing = [label for label, person in t['credits'].items() if not person]
            if missing:
                fields['credit'][2] = '、'.join(missing)
            else:
                del fields['credit']
        notify('正在读取本期材料和内嵌图片')
        folder = Path(self.resources.enter_context(tempfile.TemporaryDirectory(prefix='jygw_')))
        self.source, self.photos = collect(data, folder)
        sheets = contacts(folder, self.photos)
        self.shape = schema(fields, self.photos)
        request = prompt(key, t, fields, self.source, self.photos,
                         self.config.get('rules', ''), desktop=agent == 'workbuddy')
        notify(f'已整理 {len(self.photos)} 张图片，正在调用 {AGENTS[agent]}')
        if agent == 'workbuddy' and writer is None:
            self.code, self.reply = self.resources.enter_context(workbuddy.exchange(request, self.shape, sheets))
            notify('正在复制本次写稿指令并打开 WorkBuddy…')
            return dict(key=self.key, desktop=self.copy_instruction())
        result = (writer or write)(folder, request, self.shape, sheets)
        return dict(key=self.key, **self._render(result, None))

    def copy_instruction(self):
        if not self.reply or self.version or self.saved:
            raise Problem('这份稿件已经回传，请在原会话继续修改。')
        if not (self.reply.parent / 'request.md').is_file():
            raise Problem('本次写稿材料已失效，请重新生成。')
        phrase = workbuddy.instruction(self.code, self.reply)
        return dict(code=self.code, **workbuddy.start(phrase))

    def _render(self, result, digest):
        plan = prepare(self.data, result, self.photos, self.source, self.editions)
        if self.config.get('error'):
            plan['notices'].insert(0, self.config['error'] + '，本稿采用' + self.config['source'] + '文案，请核对前言和署名。')
        output = preview(plan, self.photos)
        # Commit the new revision only once its full layout is renderable.
        self.plan, self.digest = plan, digest
        self.version += 1
        return dict(version=self.version, **output)

    def refresh(self, seen):
        if self.reply is not None and not self.saved and not self.pending:
            raw = workbuddy.read_reply(self.reply, self.code)
            if raw is None:
                if self.version:
                    raise Problem('正在等待修改后的完整稿件，暂不能发布。')
                return {}
            digest = sha256(raw).digest()
            if digest != self.digest:
                result = workbuddy.decode_reply(raw, self.code, self.shape)
                return self._render(result, digest)
        if self.version and seen != self.version:
            return dict(version=self.version, **preview(self.plan, self.photos))
        return {}

    def publish(self, seen, notify, client_factory=None):
        if self.saved:
            return dict(saved=self.saved, verified=True)
        if not self.version or seen != self.version:
            raise Problem('请先查看当前版本的完整预览。')
        updated = self.refresh(seen)
        if updated:
            return updated
        try:
            with (client_factory or XiumiBrowser)(headless=True, timeout=90, log=notify) as client:
                # Login can take minutes. Re-check before even uploading images.
                notify('正在确认秀米登录状态…')
                client.login()
                if self.pending:
                    self.saved = confirm_saved(self.pending, notify, client)
                    return dict(saved=self.saved, verified=True)
                updated = self.refresh(seen)
                if updated:
                    return updated

                def check_revision():
                    if self.reply is not None:
                        raw = workbuddy.read_reply(self.reply, self.code)
                        if not raw or sha256(raw).digest() != self.digest:
                            raise Problem('上传期间收到修改，未新建草稿。请确认最新预览后再发布。')

                client.before_commit = check_revision
                self.saved = save(self.plan, self.photos, notify, client,
                                  before_create=check_revision, pending=self.pending)
        except AutomationError as exc:
            raise Problem(str(exc)) from None
        return dict(saved=self.saved, verified=True)


class Workspace:
    def __init__(self):
        self.drafts = {}

    def generate(self, data, notify, config):
        current = Draft()
        try:
            result = current.generate(data, notify, config)
        except BaseException:
            current.close()
            raise
        previous = self.drafts.get(data['template'])
        self.drafts[data['template']] = current
        if previous:
            previous.close()
        return result

    def action(self, action, body, notify):
        template = body.get('template')
        item = self.drafts.get(template)
        if not item or item.key != body.get('key'):
            if action == 'discard':
                return {}
            raise Problem('当前稿件已失效，请重新生成。')
        if action == 'discard':
            self.drafts.pop(template).close()
            return {}
        if action == 'refresh':
            return item.refresh(body.get('version'))
        if action == 'recopy':
            updated = item.refresh(body.get('version'))
            if updated:
                return updated
            return dict(desktop=item.copy_instruction())
        if action == 'publish':
            try:
                result = item.publish(body.get('version'), notify)
            except Exception as exc:
                if not item.pending:
                    raise
                reason = str(exc) if isinstance(exc, Problem) else '暂时无法核对秀米稿件，已保留本地预览。'
                return dict(verified=False, checking=item.pending['url'], message=reason)
            if item.saved:
                item.close()
            return result
        raise Problem('未知操作。')

    def close(self):
        for draft in self.drafts.values():
            draft.close()
        self.drafts.clear()
