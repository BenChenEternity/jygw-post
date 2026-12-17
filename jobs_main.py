"""Create a Xiumi draft from an employment information snapshot."""

from __future__ import annotations

import argparse
from datetime import datetime
from html import escape
import json
from pathlib import Path
import sys
import webbrowser

from main import write_json
from xiumi_writer.config import load_credentials, parse_template_url
from xiumi_writer.jobs import JOBS_ARTICLE_TITLE
from xiumi_writer.link_check import apply_link_result, check_links, collect_links, prepare_publication
from xiumi_writer.jobs_template import build_jobs_article, verify_jobs_content, verify_jobs_rendering
from xiumi_writer.verification import verify_saved


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
        sys.stderr.reconfigure(encoding='utf-8', line_buffering=True)
    parser = argparse.ArgumentParser(description='汇聚·就业信息汇总资讯填充')
    parser.add_argument('--snapshot', required=True)
    parser.add_argument('--template', required=True)
    parser.add_argument('--output')
    parser.add_argument('--headless', action='store_true')
    parser.add_argument('--no-open', action='store_true')
    args = parser.parse_args()
    output = Path(args.output or ('output/jobs_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))).resolve()
    credentials = browser = None
    try:
        output.mkdir(parents=True, exist_ok=True)
        document = json.loads(Path(args.snapshot).read_text(encoding='utf-8'))
        document['title'] = JOBS_ARTICLE_TITLE
        count = sum(len(s['items']) for s in document['sections'])
        if not count:
            raise ValueError('预览中没有可发布的信息。')
        source_id, _ = parse_template_url(args.template)
        pending = collect_links(document, pending_only=True)
        if pending:
            print(f'正在检测 {len(pending)} 个尚未检测的链接……')
            check_links(pending, lambda url, result: apply_link_result(document, url, result))
        document = prepare_publication(document)
        write_json(output / 'document.json', document)
        credentials = load_credentials()
        from xiumi_writer.browser import XiumiBrowser
        browser = XiumiBrowser(credentials, headless=args.headless)
        print(f"就业资讯：{document['title']}；{count} 条，已过滤 {document.get('filtered_count', 0)} 条。")
        if document['links_omitted_rows']:
            print(f"{document['links_omitted_rows']} 条链接异常信息仅发布文字，不附“点此前往”链接。")
        with browser:
            print('正在登录秀米……')
            browser.login()
            template = browser.load_template(args.template)
            write_json(output / 'template-backup.json', template)
            article = build_jobs_article(template, document)
            write_json(output / 'generated.json', article)
            print('已识别板块标题整行与信息样例行，正在保存新草稿……')
            saved, expected = browser.save_new_draft(article, source_id)
            write_json(output / 'saved-draft.json', {'url': browser.saved_url, 'show_id': saved['show_id'], 'verified': False})
            actual = browser.reload_saved(saved['show_id'])
            write_json(output / 'saved-data.json', actual)
            report = verify_saved(expected, actual)
            report.update(verify_jobs_content(actual, document))
            html = browser.preview_html()
            if not isinstance(html, str) or not html.strip():
                raise ValueError('保存后没有生成有效预览。')
            preview = ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
                       '<base href="https://xiumi.us/"><meta name="viewport" content="width=device-width,initial-scale=1">'
                       f'<title>{escape(document["title"])}</title>'
                       '<style>body{margin:0;background:#eee}main{width:415px;max-width:100%;margin:0 auto;background:white}</style>'
                       '</head><body><main>' + html + '</main></body></html>')
            (output / 'preview.html').write_text(preview, encoding='utf-8')
            report.update(verify_jobs_rendering(browser, preview, document))
            report.update(url=browser.saved_url, show_id=saved['show_id'], title=document['title'],
                          filtered_count=document.get('filtered_count', 0), source_template=args.template)
            report['links_omitted_rows'] = document['links_omitted_rows']
            report['checks'].extend(['就业信息与预览一致', '14px 字号与正文颜色', '点此前往链接与两个空格'])
            write_json(output / 'result.json', report)
            write_json(output / 'saved-draft.json', report)
        print(f'就业资讯已制作，保存后核验通过：{browser.saved_url}')
        print(f'验证报告与预览：{output}')
        if not args.no_open:
            webbrowser.open(browser.saved_url)
        return 0
    except Exception as exc:
        message = str(exc) or type(exc).__name__
        if credentials:
            for secret in (credentials.username, credentials.password):
                message = message.replace(secret, '[已隐藏]')
        failure = {'error': message, 'verified': False,
                   'stage': browser.stage if browser else '输入或解析',
                   'saved_url': browser.saved_url if browser else None}
        if output.is_dir():
            write_json(output / 'error.json', failure)
        print(f'未完成：{message}', file=sys.stderr)
        if failure['saved_url']:
            print(f"草稿已创建，尚未通过核验：{failure['saved_url']}", file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
