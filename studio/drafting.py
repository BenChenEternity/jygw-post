"""Generate and revise locally. Only an explicit publish of a previewed revision uses Xiumi."""
import base64
from contextlib import ExitStack
import io
from pathlib import Path
import secrets
import tempfile
import threading

from PIL import Image
from xiumi_writer.browser import XiumiBrowser, AutomationError
from xiumi_writer.verification import check_emphasis, ContentMismatch
from author import Problem, EditorialProblem, check_factual_sections, selection, collect, contacts, write, schema, prompt
from ai_contract import checked
import codex_session
import author
from native import prepare, save, article, fixed, confirm_saved
from preview import draft_preview
from shared_text import TextStore
import workbuddy
import profiles
import branding
import artwork
import generation
from departments import image_bytes
from xiumi_writer.document import prepare_image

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
    if plan.get('cover'):
        local_urls[plan['cover']] = 'https://img.xiumi.us/local-check/' + plan['cover']
    data = article(plan, local_urls)
    layout = draft_preview(data, {**fixed, **local_urls}, plan['key'])
    try:
        check_emphasis(data, layout)
    except ContentMismatch as exc:
        raise Problem(str(exc)) from None
    previews = {}
    for k in used:
        generation.check()
        with Image.open(photos[k]['path']) as im:
            im.thumbnail((650, 820))
            buf = io.BytesIO()
            branding.on_white(im).save(buf, 'JPEG', quality=85)
            previews[k] = 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode('ascii')
    return dict(plan=plan, layout=layout, previews=previews)


class Draft:
    """The window owns the originals and the exchange until discard, replacement or publication."""
    def __init__(self):
        self.resources = ExitStack()
        self.key = secrets.token_urlsafe(24)
        self.version = 0
        self.digest = None
        self.rejected = None
        self.reply = None
        self.saved = None
        self.pending = {}
        self.plan = None
        self.unit_images = None
        self.session = None
        self.web_cache = {}

    def close(self):
        self.resources.close()

    def generate(self, data, notify, config=None, writer=None):
        agent = selected_agent(data)
        self.config = config or TEXTS.default
        self.editions = self.config['templates']
        key, t, fields = selection(data, self.editions)
        self.fields = fields
        self.data = {k: data[k] for k in ('enabled', 'template', 'preface') if k in data}
        notify('正在读取本期材料和内嵌图片')
        folder = Path(self.resources.enter_context(tempfile.TemporaryDirectory(prefix='jygw_')))
        self.folder = folder
        self.source, self.photos = collect(data, folder)
        supplement=data.get('supplement','')
        if not isinstance(supplement,str) or len(supplement)>18000:
            raise Problem('补充资料最多 18000 字。')
        self.has_attachments = bool(self.photos)
        visible = agent=='codex' and data.get('conversation') is True
        if branding.enabled(key,fields):
            self.unit_images = branding.UnitImages(folder,self.photos)
        sheets = contacts(folder, self.photos)
        if key=='lf1' and 'b1' in fields:
            sheets.append(artwork.EXAMPLE)
        self.shape = schema(fields, self.photos, template=key,brand=t.get('brand'))
        request = prompt(key, t, fields, self.source, self.photos,
                         self.config.get('rules', ''), desktop=visible or agent=='workbuddy',supplement=supplement)
        photo_count = len(self.photos)
        if 'brand' in t:
            # Fixed artwork never enters the model's photo choices or contact sheets.
            for role in ('logo','banner','qr'):
                if role in t['brand']:
                    self.photos[role] = prepare_image(image_bytes(t['brand'][role]),folder/'brand',name=role)
        notify(f'已整理 {photo_count} 张图片，正在调用 {AGENTS[agent]}')
        if (visible or agent=='workbuddy') and writer is None:
            self.code, self.reply = self.resources.enter_context(workbuddy.exchange(request, self.shape, sheets))
            if visible:
                exe=author.codex_path()
                if not exe:
                    raise Problem('未检测到 Codex，请检查本机安装。')
                notify('正在打开本篇稿件的 Codex 会话…')
                self.session=codex_session.Session(exe,self.reply.parent)
                self.resources.callback(self.session.close)
                desktop=self.session.start(self.code)
                return dict(key=self.key,desktop=desktop)
            notify('正在复制本次写稿指令并打开 WorkBuddy…')
            return dict(key=self.key, desktop=self.copy_instruction())
        if profiles.enabled(key,fields):
            notify('正在核对单位公开资料，按学院公众号风格撰写单位介绍…')
        if self.unit_images:
            notify('正在等待 AI 选定并核实单位配图…')
        result = (writer or write)(folder, request, self.shape, sheets)
        output = self._render(result, None)
        return dict(key=self.key, **output)

    def copy_instruction(self):
        if self.session or not self.reply or self.version or self.saved:
            raise Problem('这份稿件已经回传，请在原会话继续修改。')
        if not (self.reply.parent / 'request.md').is_file():
            raise Problem('本次写稿材料已失效，请重新生成。')
        return workbuddy.handoff(self.code, self.reply, lookup='sources' in self.shape['properties'],
                                 marks=self.unit_images is not None)

    def _render(self, result, digest):
        generation.check()
        key = self.data['template']
        checked(result, self.shape)
        check_factual_sections(key, result)
        material = self.source
        photos = {k:v for k,v in self.photos.items() if not k.startswith('W')}
        attribution = None
        if self.unit_images:
            photos, attribution = self.unit_images.apply(result, material)
        photos = artwork.attach(result, photos, self.reply.parent if self.reply else self.folder,
                                self.folder, key, self.fields)
        photos, references = branding.research_assets(result,photos,self.folder,self.web_cache)
        if result.get('cover')=='cover' and 'cover' not in photos:
            buf = io.BytesIO()
            Image.new('RGB',(900,383),self.editions[key]['color']).save(buf, 'PNG')
            photos=dict(photos,cover=prepare_image(buf.getvalue(),self.folder/'brand',name='cover'))
        plan = prepare(self.data, result, photos, material, self.editions)
        if profiles.enabled(key,self.data['enabled']):
            body = '\n'.join(row['text'] for row in plan['flow']
                             if row['part']==profiles.BLOCKS[key] and row['kind']=='body')
            try:
                sources = profiles.validate_sources(result.get('sources',[]), self.source, body,
                                                    has_photos=self.has_attachments)
            except ValueError as exc:
                raise EditorialProblem(str(exc)) from None
            if sources:
                if key!='qc2':
                    paragraphs = [line for line in body.splitlines() if line.strip()]
                    if body.count('。')<2 or len(paragraphs)>2:
                        raise EditorialProblem('请用一至两段、至少两句完整陈述介绍单位业务和技术特色，不能只列行程或设施。')
                if any(ref['url'] in item.get('text','') for ref in sources for item in plan['flow']):
                    raise EditorialProblem('请把公开资料网址只放在 sources 中，移除正文里的检索网址。')
                plan['sources'] = sources
            elif result['sections'][profiles.BLOCKS[key]]:
                raise EditorialProblem('AI 未提供可核对的单位公开资料。请补充资料或关闭单位介绍模块。')
        if attribution:
            plan.setdefault('sources',[]).append(attribution)
        if references:
            plan.setdefault('sources',[]).extend(references)
        if self.config.get('error'):
            plan['notices'].insert(0, self.config['error'] + '，本稿采用' + self.config['source'] + '文案，请核对前言。')
        output = preview(plan, photos)
        # Commit the new revision only once its full layout is renderable.
        self.plan, self.digest, self.photos = plan, digest, photos
        self.version += 1
        if self.session:
            self.session.rename(plan['title'])
        return dict(version=self.version, **output)

    def refresh(self, seen):
        if self.reply is not None and not self.saved and not self.pending:
            raw = workbuddy.read_reply(self.reply, self.code)
            if raw is None:
                if self.version:
                    raise Problem('正在等待修改后的完整稿件，暂不能发布。')
                return {}
            digest = artwork.revision(raw,self.reply.parent)
            if digest != self.digest:
                # Polling must not re-run an unsuccessful asset transfer on every tick.
                if self.rejected and self.rejected[0]==digest:
                    raise Problem(self.rejected[1])
                try:
                    result = workbuddy.decode_reply(raw, self.code, self.shape)
                    view = self._render(result, digest)
                except Problem as exc:
                    self.rejected = (digest,str(exc))
                    raise
                self.rejected = None
                return view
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
                        if not raw or artwork.revision(raw,self.reply.parent) != self.digest:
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
            # Work in isolation. Only the swap competes with publishing or refreshing.
            with LOCK:
                job = generation.current.get()
                if job:
                    job.finish()
                previous = self.drafts.get(data['template'])
                self.drafts[data['template']] = current
        except BaseException:
            current.close()
            raise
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
        if action == 'openConversation':
            if item.saved or not item.reply:
                raise Problem('本稿会话已结束。')
            if item.session:
                if not item.session.open():
                    raise Problem('请在 Codex 桌面版中打开本篇稿件。')
            else:
                workbuddy.launch()
            return {}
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
