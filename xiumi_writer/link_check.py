"""Open job links in an isolated browser and retain auditable per-link results."""

from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime
import platform
import re
from urllib.parse import urlsplit

def link_state(item: dict) -> tuple[str, str]:
    links = item.get('links', [])
    if not links:
        return 'none', ''
    checks = item.get('link_checks', {})
    failed = [checks[url] for url in links if url in checks and not checks[url].get('ok')]
    if failed:
        reasons = list(dict.fromkeys(result.get('reason', '无法打开') for result in failed))
        return 'failed', '；'.join(reasons)
    if all(url in checks and checks[url].get('ok') is True for url in links):
        return 'ok', ''
    return 'pending', '链接检测中…'


def publication_links(item: dict) -> list[str]:
    return [] if link_state(item)[0] == 'failed' else item.get('links', [])


def collect_links(document: dict, *, pending_only: bool = False) -> list[str]:
    urls = []
    for section in document['sections']:
        for item in section['items']:
            checks = item.get('link_checks', {})
            for url in item.get('links', []):
                if url not in urls and (not pending_only or url not in checks):
                    urls.append(url)
    return urls


def apply_link_result(document: dict, url: str, result: dict) -> list[str]:
    affected = []
    for section in document['sections']:
        for item in section['items']:
            if url in item.get('links', []):
                item.setdefault('link_checks', {})[url] = dict(result)
                if 'link_row_id' in item:
                    affected.append(item['link_row_id'])
    return affected


def prepare_publication(document: dict) -> dict:
    result = deepcopy(document)
    omitted_rows = 0
    for section in result['sections']:
        for item in section['items']:
            # A failed link does not excuse unfinished checks of the other URLs.
            if any(url not in item.get('link_checks', {}) for url in item.get('links', [])):
                raise ValueError('链接检测尚未完成，请等待检测完成后发布。')
            if link_state(item)[0] == 'failed':
                item['source_links'] = list(item['links'])
                item['links'] = []
                item['links_omitted'] = True
            omitted_rows += bool(item.get('links_omitted'))
    result['links_omitted_rows'] = omitted_rows
    return result


def page_problem(title: str, text: str, final_url: str) -> str | None:
    """Recognize explicit error/login screens, rather than words inside articles."""
    title = re.sub(r'\s+', ' ', title).strip()
    text = re.sub(r'\s+', ' ', text).strip()
    if re.search(r'(?i)^(?:error\s*)?(?:404|410)(?:\s|[|:：\-–—]|$)|page not found|^not found$|页面不存在|文章已删除', title):
        return '页面提示不存在或已删除'
    if len(text) < 1400 and re.search(
        r'原文已被发布者删除|该内容已被发布者删除|该内容无法查看|此内容因违规无法查看|'
        r'您访问的页面不存在|你访问的页面不存在|文章已被删除|该内容不存在|此链接已失效|此链接已过期|'
        r'停止访问该网页|^页面不存在[。！!\s]*$|'
        r'(?i:the requested URL was not found|this page (?:isn.t|is not) available)', text
    ):
        return '页面提示不存在或已删除'
    if (re.search(r'(?i)^just a moment|^access denied|^attention required|^访问受限|^安全验证|^环境异常', title)
            or (len(text) < 1400 and re.search(r'验证您是人类|请完成安全验证|当前环境异常.{0,40}完成验证|verify you are human|checking your browser', text, re.I))):
        return '页面要求安全验证'
    path = urlsplit(final_url).path
    if len(text) < 1800 and re.search(r'(?i)(?:^|/)(?:login|signin|sign-in|auth/login)(?:/|\.(?:aspx|html?|php)$|$)', path):
        return '页面要求登录'
    return None


def _result(ok: bool, reason: str, *, status=None, final_url='') -> dict:
    return {'ok': ok, 'reason': reason, 'status_code': status, 'final_url': final_url,
            'checked_at': datetime.now().isoformat(timespec='seconds')}


async def _open_link(context, url: str, timeout_ms: int) -> dict:
    from playwright.async_api import Error, TimeoutError as BrowserTimeout

    page = await context.new_page()
    try:
        response = await page.goto(url, wait_until='domcontentloaded', timeout=timeout_ms)
        status = response.status if response else None
        if status is None or not 200 <= status < 300:
            reason = f'HTTP {status}' if status is not None else '未获取到有效页面'
            if status in (401, 403, 429):
                reason = f'访问受限（HTTP {status}）'
            return _result(False, reason, status=status, final_url=page.url)
        # Give client-rendered pages a short opportunity to reveal their state.
        await page.wait_for_timeout(800)
        title = await page.title()
        text = await page.locator('body').inner_text(timeout=min(timeout_ms, 3000))
        problem = page_problem(title, text, page.url)
        return _result(problem is None, problem or '可正常打开', status=status, final_url=page.url)
    except BrowserTimeout:
        return _result(False, '连接或页面加载超时', final_url=url)
    except Error as exc:
        message = str(exc)
        if 'Download is starting' in message:
            # Downloadable PDFs/documents are useful job links too.
            try:
                response = await context.request.head(url, timeout=timeout_ms, max_redirects=8)
                if response.status == 405:
                    await response.dispose()
                    response = await context.request.get(url, timeout=timeout_ms, max_redirects=8)
                status, final_url = response.status, response.url
                await response.dispose()
                return _result(200 <= status < 300, '可下载打开' if 200 <= status < 300 else f'HTTP {status}',
                               status=status, final_url=final_url)
            except Error:
                return _result(False, '无法打开下载链接', final_url=url)
        if 'ERR_NAME_NOT_RESOLVED' in message:
            reason = '域名无法解析'
        elif 'ERR_CERT' in message or 'SSL' in message:
            reason = '证书或安全连接错误'
        else:
            reason = '网络连接或页面打开失败'
        return _result(False, reason, final_url=url)
    finally:
        await page.close()


async def _check_links(urls, on_result, cancel, timeout, concurrency):
    from playwright.async_api import async_playwright, Error

    async with async_playwright() as playwright:
        browser = None
        candidates = ['msedge', 'chrome', None] if platform.system() == 'Windows' else [None]
        for channel in candidates:
            if cancel is not None and cancel.is_set():
                return
            try:
                browser = await playwright.chromium.launch(channel=channel, headless=True)
                break
            except Error:
                continue
        if browser is None:
            raise RuntimeError('无法启动链接检测浏览器，请安装 Edge 或 Chrome 后重新预览。')
        version = browser.version
        user_agent = (f'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                      f'(KHTML, like Gecko) Chrome/{version} Safari/537.36'
                      + (f' Edg/{version}' if channel == 'msedge' else ''))
        context = await browser.new_context(locale='zh-CN', user_agent=user_agent, accept_downloads=False)
        semaphore = asyncio.Semaphore(concurrency)
        tasks = []

        async def one(url):
            async with semaphore:
                if cancel is not None and cancel.is_set():
                    return
                try:
                    result = await _open_link(context, url, int(timeout * 1000))
                except Exception:
                    result = _result(False, '页面检测失败', final_url=url)
                if cancel is None or not cancel.is_set():
                    on_result(url, result)

        async def watch_cancel():
            while True:
                await asyncio.sleep(.1)
                if cancel is not None and cancel.is_set():
                    for task in tasks:
                        task.cancel()
                    return

        try:
            tasks = [asyncio.create_task(one(url)) for url in urls]
            watcher = asyncio.create_task(watch_cancel())
            try:
                await asyncio.gather(*tasks)
            except asyncio.CancelledError:
                if cancel is None or not cancel.is_set():
                    raise
            finally:
                watcher.cancel()
                await asyncio.gather(watcher, return_exceptions=True)
        finally:
            await context.close()
            await browser.close()


def check_links(urls: list[str], on_result, *, cancel=None, timeout=12, concurrency=4):
    """Run in a worker thread; do not access Tk widgets from result callbacks."""
    if not urls:
        return
    if timeout <= 0 or concurrency < 1:
        raise ValueError('检测超时和并发数量必须大于零。')
    asyncio.run(_check_links(list(dict.fromkeys(urls)), on_result, cancel, timeout, concurrency))
