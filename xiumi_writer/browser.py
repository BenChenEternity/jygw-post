"""Playwright adapter for Xiumi v5. All website operations run in the browser."""

from copy import deepcopy
from pathlib import Path
import hashlib
import platform
import time
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, Error as PlaywrightError, TimeoutError as PlaywrightTimeout

from .config import parse_template_url
from . import session
from .uploads import plan_uploads


EDITOR = 'https://xiumi.us/studio/v5#/paper/for/new/cube/0'
INJECTOR = "angular.element(document.body).injector()"


class AutomationError(RuntimeError):
    pass


class XiumiBrowser:
    def __init__(self, *, headless=False, channel='auto',
                 timeout=90, log=print):
        self.headless = headless
        self.channel = channel
        self.timeout_ms = int(timeout * 1000)
        self.log = log
        self.pw = self.browser = self.context = self.page = None
        self.saved_url = None
        self.before_commit = None
        self._logged_in = False
        self.session_saved = False
        self.failure_state = None
        self.stage = '启动浏览器'

    def __enter__(self):
        self.pw = sync_playwright().start()
        return self

    def _close_browser(self):
        if self.browser:
            try:
                self.browser.close()
            except PlaywrightError:
                pass
        self.browser = self.context = self.page = None

    def __exit__(self, exc_type, exc, tb):
        if exc is not None and self.page and self.stage != '登录':
            try:
                self.failure_state = self.page.evaluate('''() => {
                    const t = angular.element(document.body).injector().get('tower');
                    const s = t.status().show;
                    return {url:location.href, authenticated:t.require('authManager').isUserReady(),
                        showId:t.require('showAgent').get()?.show_id, initializing:s.initializing,
                        loadingData:s.loadingData, title:t.require('showDataManager').data().title,
                        dialogs:[...document.querySelectorAll('.modal')].map(e=>e.innerText)};
                }''')
            except PlaywrightError:
                self.failure_state = {'url': self.page.url}
        self._close_browser()
        if self.pw:
            self.pw.stop()

    def _service(self, body, arg=None, timeout_ms=None):
        """Bridge to the editor's own services, with a bounded asynchronous wait."""
        script = '''async payload => {
            const injector = angular.element(document.body).injector();
            const arg = payload.arg;
            let timer;
            try {
                return await Promise.race([
                    (async () => { BODY })(),
                    new Promise((_, reject) => { timer = setTimeout(() => reject(new Error('秀米页面操作超时')), payload.timeout); })
                ]);
            } finally { clearTimeout(timer); }
        }'''.replace('BODY', body)
        return self.page.evaluate(script, {'arg': arg, 'timeout': timeout_ms or self.timeout_ms})

    def _go(self, url):
        self.page.goto(url, wait_until='domcontentloaded', timeout=self.timeout_ms)
        self.page.wait_for_function("""() => {
            try { return !!angular.element(document.body).injector().get('tower'); }
            catch (_) { return false; }
        }""", timeout=self.timeout_ms)
        # The Angular injector exists before startup's /auth/me request finishes.
        # New editor tabs must await startup as well as document data readiness.
        self._service("return injector.get('tower').towerReady(() => true);")
        if self._logged_in:
            # New tabs can retain an anonymous client-side auth state even though
            # the shared session is valid. Confirm the session through /auth/me.
            self._service("return injector.get('authManager').loadUser().then(() => true);")

    def _wait_loaded(self, show_id):
        self.page.wait_for_function('''id => {
            const t = angular.element(document.body).injector().get('tower');
            const s = t.status().show;
            const info = t.require('showAgent').get();
            return !s.initializing && !s.loadingData &&
                (id === null ? !info?.show_id : Number(info?.show_id) === id);
        }''', arg=show_id, timeout=self.timeout_ms)
        self._service("return injector.get('tower').showDataReady(() => true);")

    def _start_editor(self, cookies, *, visible):
        """Only launch a private context owned by this workbench, never the user's profile."""
        self._close_browser()
        self._logged_in = False
        self.stage = '启动浏览器'
        candidates = ['msedge', 'chrome', None] if platform.system() == 'Windows' else [None]
        if self.channel != 'auto':
            candidates = [None if self.channel == 'chromium' else self.channel]
        for channel in candidates:
            try:
                self.browser = self.pw.chromium.launch(channel=channel, headless=not visible)
                break
            except PlaywrightError:
                continue
        if self.browser is None:
            raise AutomationError('无法启动浏览器。请安装 Edge 或 Chrome。')
        self.stage = '登录'
        version = self.browser.version
        user_agent = (f'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                      f'(KHTML, like Gecko) Chrome/{version} Safari/537.36'
                      + (f' Edg/{version}' if channel == 'msedge' else '')) if platform.system() == 'Windows' else None
        self.context = self.browser.new_context(
            viewport={'width': 1280, 'height': 800} if visible else {'width': 1440, 'height': 1000},
            locale='zh-CN', device_scale_factor=1, accept_downloads=False,
            **({'user_agent': user_agent} if user_agent else {}))
        if cookies:
            self.context.add_cookies(cookies)
        self.context.set_default_timeout(self.timeout_ms)
        self.page = self.context.new_page()
        self._go(EDITOR)
        self._check_editor()

    def _check_editor(self):
        url = urlsplit(self.page.url)
        if url.scheme != 'https' or url.netloc != 'xiumi.us' or not url.path.startswith('/studio/'):
            raise AutomationError('秀米编辑器已离开官方页面，请关闭窗口并重新登录。')

    def _ready(self, *, refresh=False):
        self._check_editor()
        if refresh:
            return self._service('''
                const auth = injector.get('authManager');
                return auth.loadUser().then(() => auth.isUserReady(), error => {
                    if (error?.status === 401 || error?.status === 403) return false;
                    throw new Error('秀米暂时无法检查登录状态');
                });
            ''') is True
        return self._service("return injector.get('authManager').isUserReady();") is True

    def _cookies(self):
        return session.editor_cookies(self.context.cookies([
            'https://xiumi.us/', 'https://xiumi.us/auth/me', 'https://xiumi.us/studio/v5'
        ]))

    def _interactive_login(self):
        # The popup, its sign-in choices, agreements and any verification belong to Xiumi.
        with self.page.expect_popup(timeout=20000) as popup:
            self.page.get_by_text('登录', exact=True).click(timeout=20000)
        login = popup.value
        login.wait_for_url('https://xiumi.us/auth**', wait_until='commit', timeout=20000)
        target = urlsplit(login.url)
        if target.scheme != 'https' or target.netloc != 'xiumi.us' or not target.path.startswith('/auth'):
            raise AutomationError('未打开秀米官方登录页，已停止。')
        login.bring_to_front()
        self.log('请在弹出的秀米官方窗口扫码或登录。登录成功后自动继续，关闭登录窗口可取消。')
        start = time.monotonic()
        next_refresh = start + 8
        next_notice = start + 20
        closed_at = None
        while time.monotonic() - start < 300:
            if self.page.is_closed():
                raise AutomationError('秀米登录窗口已关闭，本次操作已取消。')
            now = time.monotonic()
            if self._ready():
                return
            if login.is_closed() and closed_at is None:
                # OAuth can close the popup before the editor receives the success message.
                closed_at = now
            if now >= next_refresh or (closed_at is not None and now - closed_at >= 2):
                try:
                    if self._ready(refresh=True):
                        return
                except PlaywrightError:
                    # While the user scans, an anonymous refresh may reject. Keep the popup open.
                    if closed_at is not None:
                        raise AutomationError('未完成秀米登录。请重新打开官方登录窗口。') from None
                if closed_at is not None:
                    raise AutomationError('已取消秀米登录。需要时请重新点击发布。')
                next_refresh = now + 8
            if now >= next_notice:
                self.log('正在等待秀米官方登录，请在弹出的窗口中完成扫码或登录。')
                next_notice = now + 20
            self.page.wait_for_timeout(500)
        raise AutomationError('等待秀米登录超过 5 分钟，已停止。请重新点击发布。')

    def login(self, *, fresh=False):
        """Validate a saved session in the editor. A missing or expired session opens official UI."""
        self.stage = '登录'
        try:
            if self._logged_in and not fresh:
                # Writing can take minutes. Recheck before the first upload, never retry a save.
                if self._ready(refresh=True):
                    self._remember()
                    return
                self._logged_in = False
            elif not fresh:
                cached = session.load()
                if cached:
                    self.log('正在检查本机秀米登录状态…')
                    self._start_editor(cached, visible=not self.headless)
                    # Fresh editor instances can start with an anonymous in-memory
                    # user even when their cookies already authenticate /auth/me.
                    if self._ready(refresh=True):
                        self._logged_in = True
                        self._remember()
                        self.log('已复用本机秀米登录。')
                        return
            self.log('正在打开秀米官方登录页…')
            self._start_editor([], visible=True)
            if not self._ready():
                self._interactive_login()
            if self.headless:
                # Confirm the login works in a new context before replacing the previous session.
                cookies = self._cookies()
                if not cookies:
                    raise AutomationError('秀米未返回可复用的登录状态，请允许秀米使用 Cookie 后重试。')
                self._start_editor(cookies, visible=False)
                if not self._ready(refresh=True):
                    raise AutomationError('秀米未确认新的登录状态，请在官方页面重新登录。')
            self._logged_in = True
            self._remember()
            self.log('秀米登录成功。' if self.session_saved else '本次秀米登录成功，未在本机保存。')
        except PlaywrightError:
            if not self.browser or not self.browser.is_connected() or (self.page and self.page.is_closed()):
                raise AutomationError('登录窗口已关闭，本次操作已取消。') from None
            # Auth redirects can contain sensitive values. Never forward popup text or browser traces.
            raise AutomationError('秀米登录页未能完成加载。请检查网络，重新打开官方登录窗口。') from None

    def _remember(self):
        self.session_saved = False
        try:
            if session.remember(self._cookies()):
                self.session_saved = True
                return
        except (OSError, ValueError, RuntimeError, PlaywrightError):
            pass
        self.log('本次秀米登录有效，但未能保存到本机。下次使用需要重新登录。')


    def load_template(self, url):
        self.stage = '读取模板'
        show_id, _ = parse_template_url(url)
        self._go(url)
        try:
            self._wait_loaded(show_id)
        except PlaywrightError:
            messages = self.page.locator('.modal').all_inner_texts()
            raise AutomationError('模板无法打开，请检查链接及账号访问权限。' + ' '.join(messages)[:500]) from None
        return self.export_data()

    def export_data(self):
        return self._service('''
            const m = injector.get('showDataManager');
            const data = m.export(); data.$appendix = m.exportAppendix();
            return data;
        ''')

    def upload_images(self, document):
        self.stage = '上传图片'
        blocks = [b for b in document['blocks'] if b['kind'] == 'image']
        urls, hashes = {}, {}
        if not blocks:
            return urls
        limit = self._service("return injector.get('assetsManager').getImageMaxSize();")
        maximum = self._service("return injector.get('assetsManager').getImageMaxCount();")
        used = self._service("return injector.get('imageAPI').totalImagesCount();")
        library = []
        offset = 0
        while True:
            batch = self._service('return injector.get("imageAPI").getImages(500,arg);', offset)
            if not isinstance(batch, list):
                raise AutomationError('无法读取图库列表，秀米接口可能已更新。')
            library.extend(batch)
            offset += len(batch)
            if not batch or offset >= used:
                break
        # A changed plan never uploads more than the available capacity.
        for block in blocks:
            path = Path(block['path'])
            if path.stat().st_size > limit:
                from .document import prepare_image
                optimized = prepare_image(path.read_bytes(), path.parent, name=path.name, max_bytes=limit)
                block.update(optimized)
                self.log(f'图片已按账号大小限制优化：{path.name}')
        urls, pending = plan_uploads(blocks, library, used=used, maximum=maximum)
        for block in blocks:
            if block['path'] in urls:
                hashes[hashlib.sha256(Path(block['path']).read_bytes()).hexdigest()] = urls[block['path']]
        if urls:
            self.log(f'复用图库中已有的 {len(urls)} 张图片；还需上传 {len(pending)} 张。')
        for index, block in enumerate(blocks, 1):
            path = Path(block['path'])
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest in hashes:
                urls[str(path)] = hashes[digest]
                continue
            self.log(f'上传图片 {index}/{len(blocks)}：{path.name}')
            selector = '#imageFileUploadInput'
            self._service('''
                const m = injector.get('tower').require('messageCenter');
                if (!window.__xiumiWriterMessages) {
                    window.__xiumiWriterMessages = [];
                    const push = m.pushMessage;
                    m.pushMessage = function(...args) {
                        window.__xiumiWriterMessages.push(String(args[0]));
                        return push.apply(this, args);
                    };
                }
                window.__xiumiWriterMessages.length = 0;
                return true;
            ''')
            self.page.locator(selector).set_input_files([])
            self.page.locator(selector).set_input_files(str(path))
            try:
                self.page.wait_for_function('''name => {
                    const e = document.querySelector('#imageFileUploadInput');
                    const s = angular.element(e).scope();
                    const u = s.inner.uploaded;
                    const failed = (window.__xiumiWriterMessages || []).some(m => /上传失败|不能上传|不支持|不能超过|权限|非法|容量/.test(m));
                    return failed || (!u.uploading && !s.processing && u.assets.length === 1 &&
                        u.images.length === 1 && u.images[0].name === name);
                }''', arg=path.name, timeout=max(self.timeout_ms, 180000))
            except PlaywrightTimeout:
                raise AutomationError(f'图片上传未确认成功：{path.name}。请检查网络、图片格式及图库容量。') from None
            asset = self.page.locator(selector).evaluate(
                "e => angular.element(e).scope().inner.uploaded.assets[0] || null")
            if not asset:
                messages = self.page.evaluate('() => window.__xiumiWriterMessages || []')
                raise AutomationError('图片上传失败：' + '；'.join(messages))
            src = asset.get('target_uri', '')
            if src.startswith('//'):
                src = 'https:' + src
            if not src.startswith('https://') or not asset.get('asset_id'):
                raise AutomationError(f'图片 {path.name} 未返回有效的秀米素材地址。')
            urls[str(path)] = hashes[digest] = src
        return urls

    def save_new_draft(self, article, source_id):
        """Create once from a checked snapshot, independent of later changes to the page."""
        from .verification import ContentMismatch, paper_content
        data = deepcopy(article)
        for name in ('showId', 'show_id', 'owner', 'authorAppendix'):
            data.pop(name, None)
        appendix = data.setdefault('$appendix', {})
        for name in ('htmlForPreview', 'editingState'):
            appendix.pop(name, None)
        try:
            paper_content(data)
        except ContentMismatch as exc:
            raise AutomationError(f'未提交秀米，{exc}。') from None
        if self.saved_url:
            raise AutomationError('这个窗口已创建过一篇草稿，已阻止重复提交。')
        self._check_editor()
        # The login/upload tab already points at /new. Do not open a second empty document.
        self.stage = '等待新建编辑器'
        try:
            if not urlsplit(self.page.url).fragment.startswith('/paper/for/new/cube/'):
                raise AutomationError('当前页面不是新建编辑器，已停止以保护原稿。')
            self._wait_loaded(None)
            self.page.get_by_placeholder('请输入图文的标题').wait_for(state='visible')
            self.stage = '写入原生组件'
            self._service('''
                const tower = injector.get('tower');
                if (tower.require('showAgent').get()?.show_id || tower.status().isSavingShowData)
                    throw new Error('not a fresh editor');
                const edit = tower.require('editingManager');
                injector.get('$rootScope').$apply(() => edit.overwriteShowData(arg));
                return true;
            ''', data)
            self.stage = '等待图文渲染'
            rows = data['cubes'][0]['pages'][0]['layers'][0]['comps']['items']
            self.page.wait_for_function('''expected => {
                const t = angular.element(document.body).injector().get('tower');
                const state = t.status(), doc = t.require('showDataManager').data();
                const items = doc?.cubes?.[0]?.pages?.[0]?.layers?.[0]?.comps?.items;
                const root = document.querySelector('.tn-paper-document-root');
                return !state.show.initializing && !state.show.loadingData && !state.isSavingShowData &&
                    doc?.title === expected.title && items?.length === expected.count &&
                    root && root.childElementCount > 0 && !!(root.textContent.trim() || root.querySelector('img'));
            }''', arg={'title': data['title'], 'count': len(rows)}, timeout=self.timeout_ms)
            self.stage = '核对秀米编辑器中的文稿'
            appendix['htmlForPreview'] = self._checked_reader_preview(data)
        except ContentMismatch as exc:
            raise AutomationError(f'未提交秀米，{exc}。请保留本机预览。') from None
        except PlaywrightError:
            raise AutomationError(f'{self.stage}未完成，工作台未发起保存。请保留预览。') from None

        if self.before_commit:
            self.before_commit()
        self.stage = '保存草稿'
        try:
            # Pass showData explicitly. Otherwise saveShow re-exports mutable editor state
            # after its async pre-save hooks, which can differ from the checked snapshot.
            result = self._service('''
                const t = injector.get('tower'), agent = t.require('showAgent');
                const model = injector.get('showDataManager');
                const rows = x => x?.cubes?.[0]?.pages?.[0]?.layers?.[0]?.comps?.items;
                if (agent.get()?.show_id || !agent.shouldSaveAs() || t.status().isSavingShowData ||
                    !arg.title?.trim() || !rows(arg)?.length || model.data().title !== arg.title ||
                    rows(model.data())?.length !== rows(arg).length || !arg.$appendix?.htmlForPreview ||
                    model.checkShowDataValid(arg, 'paper')) return {blocked:true};
                const result = await t.saveShow({forcedSaving:true, refreshState:false,
                                                showType:'paper', showData:arg});
                return {show_id:result?.show_id};
            ''', data, timeout_ms=180000)
        except PlaywrightError:
            raise AutomationError('秀米保存响应中断，结果未知。请先查看「我的秀米」，不要重复提交。') from None
        if result and result.get('blocked'):
            raise AutomationError('编辑器内容或保存状态已变化，未提交。请保留本地预览。')
        ident = str((result or {}).get('show_id', ''))
        if not ident.isascii() or not ident.isdecimal() or ident.startswith('0') or ident == str(source_id):
            raise AutomationError('秀米没有返回有效的新稿编号，保存未确认。请先查看「我的秀米」。')
        self.saved_url = f'https://xiumi.us/studio/v5#/paper/for/{ident}/cube/0'
        return result, data

    def _checked_reader_preview(self, data):
        from .verification import ContentMismatch, check_paper, check_preview

        # Xiumi attaches some headings and decorations to the reader DOM
        # asynchronously, after its editable model has already loaded.
        deadline = time.monotonic() + self.timeout_ms / 1000
        while True:
            remaining_ms = max(1, int((deadline - time.monotonic()) * 1000))
            rendered = self._service('''
                const model = injector.get('showDataManager');
                const html = await injector.get('paperHtmlConverter')
                    .transferContentToHTML('.tn-paper-document-root', 'xiumi');
                model.propValue('cover', arg);
                return {paper:model.export(), html};
            ''', data['cover'], timeout_ms=remaining_ms)
            try:
                check_paper(data, rendered['paper'])
                check_preview(data, rendered.get('html'))
            except ContentMismatch:
                if (deadline - time.monotonic()) * 1000 < 250:
                    raise
                self.page.wait_for_timeout(250)
            else:
                return rendered['html']

    def reload_saved(self, show_id):
        """Read the server copy by its returned ID, never the open tab's working copy."""
        from .verification import ContentMismatch, check_preview

        self.stage = '回读秀米草稿'
        self._check_editor()
        try:
            actual = self._service('''
                const agent = injector.get('tower').require('showAgent');
                const info = await agent.getShowInfo(arg);
                if (!info || String(info.show_id) !== String(arg)) return null;
                const url = info.editing_show_data_url || info.show_data_url;
                if (!url) return null;
                const paper = await agent.getShowData(url);
                if (!paper?.cubes) return null;
                const saved = {title:paper.title, desc:paper.desc, cover:paper.cover,
                               cubes:paper.cubes, previewHtml:paper.$appendix?.htmlForPreview};
                if ('title' in info) saved.cardTitle = info.title;
                if ('cover' in info) saved.cardCover = info.cover;
                return saved;
            ''', int(show_id), timeout_ms=20000)
        except PlaywrightError:
            raise AutomationError('暂时无法读取秀米服务端稿件') from None
        if not actual:
            raise AutomationError('秀米暂未返回这个编号的图文数据')
        try:
            check_preview(actual, actual.pop('previewHtml', None))
        except ContentMismatch as exc:
            raise AutomationError(str(exc)) from None
        return actual

    def screenshot(self, path):
        self.page.wait_for_function('''() => {
            const root = document.querySelector('.tn-paper-document-root');
            return root && root.childElementCount > 0 &&
                Array.from(root.querySelectorAll('img')).every(i => i.complete && i.naturalWidth > 0);
        }''', timeout=self.timeout_ms)
        self.page.screenshot(path=str(path), full_page=True, timeout=self.timeout_ms)

    def render_preview(self, html, path):
        """Verify actual image rendering from the HTML saved by Xiumi."""
        self.stage = '核验预览图片'
        preview = self.context.new_page()
        try:
            preview.set_viewport_size({'width': 515, 'height': 1100})
            # Exported previews contain protocol-relative assets (including CSS
            # backgrounds). Resolve them as Xiumi does on its HTTPS editor.
            preview.set_content('<base href="https://xiumi.us/">' + html,
                                wait_until='load', timeout=self.timeout_ms)
            preview.wait_for_function(
                '() => Array.from(document.images).every(i => i.complete && i.naturalWidth > 0)',
                timeout=self.timeout_ms)
            count = preview.locator('img').count()
            preview.screenshot(path=str(path), full_page=True, timeout=self.timeout_ms)
            return count
        except PlaywrightTimeout:
            raise AutomationError('草稿已保存，但预览中有图片未加载成功，请检查网络或模板图片链接。') from None
        finally:
            preview.close()

    def preview_html(self):
        return self._service("return injector.get('showDataManager').exportAppendix().htmlForPreview || null;")
