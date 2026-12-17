"""Playwright adapter for Xiumi v5. All website operations run in the browser."""

from copy import deepcopy
from pathlib import Path
import hashlib
import platform
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, Error as PlaywrightError, TimeoutError as PlaywrightTimeout

from .config import Credentials, parse_template_url
from .uploads import plan_uploads


EDITOR = 'https://xiumi.us/studio/v5#/paper/for/new/cube/0'
INJECTOR = "angular.element(document.body).injector()"


class AutomationError(RuntimeError):
    pass


class XiumiBrowser:
    def __init__(self, credentials: Credentials, *, headless=False, channel='auto',
                 timeout=90, log=print):
        self.credentials = credentials
        self.headless = headless
        self.channel = channel
        self.timeout_ms = int(timeout * 1000)
        self.log = log
        self.pw = self.browser = self.context = self.page = None
        self.saved_url = None
        self._logged_in = False
        self.failure_state = None
        self.stage = '启动浏览器'

    def redact(self, message):
        for value in (self.credentials.password, self.credentials.username):
            if value:
                message = message.replace(value, '[已隐藏]')
        return message

    def __enter__(self):
        self.pw = sync_playwright().start()
        candidates = (['msedge', 'chrome', None] if platform.system() == 'Windows' else [None])
        if self.channel != 'auto':
            candidates = [None if self.channel == 'chromium' else self.channel]
        for channel in candidates:
            try:
                self.browser = self.pw.chromium.launch(channel=channel, headless=self.headless)
                break
            except PlaywrightError:
                continue
        if self.browser is None:
            self.pw.stop()
            raise AutomationError('无法启动浏览器。请安装 Edge/Chrome，或运行 python -m playwright install chromium。')
        # Xiumi checks browser-family tokens; Edge headless otherwise advertises HeadlessChrome.
        version = self.browser.version
        user_agent = (f'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                      f'(KHTML, like Gecko) Chrome/{version} Safari/537.36'
                      + (f' Edg/{version}' if channel == 'msedge' else '')) if platform.system() == 'Windows' else None
        self.context = self.browser.new_context(
            viewport={'width': 1440, 'height': 1000}, locale='zh-CN',
            device_scale_factor=1, **({'user_agent': user_agent} if user_agent else {}))
        self.context.set_default_timeout(self.timeout_ms)
        self.page = self.context.new_page()
        return self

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
        if self.context:
            self.context.close()
        if self.browser:
            self.browser.close()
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

    def login(self):
        self.stage = '登录'
        self._go(EDITOR)
        self._service("return injector.get('tower').towerReady(() => true);")
        if self._service("return injector.get('authManager').isUserReady();"):
            self._logged_in = True
            return
        with self.page.expect_popup(timeout=self.timeout_ms) as popup:
            self.page.get_by_text('登录', exact=True).click()
        login = popup.value
        try:
            login.wait_for_url('https://xiumi.us/auth**', timeout=self.timeout_ms)
            if urlsplit(login.url).hostname != 'xiumi.us':
                raise AutomationError('登录页域名异常，已停止填写账号。')
            login.get_by_placeholder('请输入邮箱或手机号码').fill(self.credentials.username)
            login.get_by_placeholder('请输入密码', exact=True).fill(self.credentials.password)
            login.locator('input[type=checkbox]').check()
            login.get_by_role('button', name='登录', exact=True).click()
            self.page.wait_for_function(
                f"() => {INJECTOR}.get('authManager').isUserReady()", timeout=self.timeout_ms)
        except PlaywrightError:
            # Do not log Playwright's fill call arguments, HTML or password fields.
            text = ''
            if not login.is_closed():
                try:
                    text = login.locator('body').inner_text(timeout=3000)
                except PlaywrightError:
                    pass
            details = self.redact(text).strip()[:700]
            raise AutomationError('登录未完成。请检查账号密码；若秀米要求验证码或二次验证，纯脚本无法自动完成该验证。'
                                  + (f' 页面提示：{details}' if details else '')) from None
        self.log('登录成功。')
        self._logged_in = True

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
        self.stage = '新建草稿'
        # Import only into an empty new editor. The template tab is never edited.
        self.page = self.context.new_page()
        self._go(EDITOR)
        self.stage = '新建草稿：等待空白文稿'
        self._wait_loaded(None)
        data = deepcopy(article)
        for name in ('showId', 'owner'):
            data.pop(name, None)
        appendix = data.get('$appendix', {})
        for name in ('htmlForPreview', 'editingState'):
            appendix.pop(name, None)
        self.stage = '新建草稿：填充组件'
        self._service('''
            const t = injector.get('tower');
            if (t.require('showAgent').get()?.show_id) throw new Error('当前页面不是空白新草稿');
            const manager = t.require('editingManager');
            injector.get('$rootScope').$apply(() => manager.overwriteShowData(arg));
            const error = injector.get('showDataManager').checkShowDataValid();
            if (error) throw error;
            return true;
        ''', data)
        self.page.get_by_placeholder('请输入图文的标题').wait_for(state='visible')
        self.stage = '新建草稿：核对标题'
        self.page.wait_for_function(
            f"title => {INJECTOR}.get('showDataManager').data().title === title", arg=data['title'])
        self.stage = '保存草稿'
        result = self._service("return injector.get('tower').saveShow({forcedSaving:true});", timeout_ms=180000)
        if not result or not result.get('show_id') or result['show_id'] == source_id:
            raise AutomationError('秀米没有返回新的草稿编号，保存未确认。')
        self.saved_url = f"https://xiumi.us/studio/v5#/paper/for/{result['show_id']}/cube/0"
        self.log(f'已保存新草稿：{self.saved_url}')
        return result, data

    def reload_saved(self, show_id):
        self.stage = '重新打开核验'
        self.page = self.context.new_page()
        self._go(EDITOR)
        self._go(f'https://xiumi.us/studio/v5#/paper/for/{show_id}/cube/0')
        self._wait_loaded(show_id)
        return self.export_data()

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
            preview.set_content(html, wait_until='load', timeout=self.timeout_ms)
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
