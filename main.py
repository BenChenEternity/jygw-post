from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
from html import escape
import json
from pathlib import Path
import sys
import webbrowser

from xiumi_writer.config import load_credentials, parse_template_url
from xiumi_writer.document import parse_docx
from xiumi_writer.template import analyze_template, build_article
from xiumi_writer.verification import verify_saved


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def arguments():
    parser = argparse.ArgumentParser(description='Word → 秀米自动排版（无需大模型）')
    parser.add_argument('--docx', help='Word 文稿路径；省略则交互输入')
    parser.add_argument('--template', help='秀米模板编辑链接；省略则交互输入')
    parser.add_argument('--title', help='覆盖 Word 文档中识别出的文章标题')
    parser.add_argument('--output', help='结果目录（默认 output/运行时间）')
    parser.add_argument('--headless', action='store_true', help='后台运行浏览器')
    parser.add_argument('--browser', choices=('auto', 'msedge', 'chrome', 'chromium'), default='auto')
    parser.add_argument('--timeout', type=int, default=90, help='页面等待秒数，默认 90')
    parser.add_argument('--keep-markers', action='store_true', help='在成稿中保留开始、结束标记')
    parser.add_argument('--start-marker', default='===正文开始===')
    parser.add_argument('--end-marker', default='===正文结束===')
    parser.add_argument('--parse-only', action='store_true', help='仅离线解析 Word，不读取账号或访问秀米')
    parser.add_argument('--no-open', action='store_true', help='完成后不使用默认浏览器打开新草稿')
    return parser.parse_args()


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
        sys.stderr.reconfigure(encoding='utf-8', line_buffering=True)
    args = arguments()
    output = None
    credentials = None
    browser = None
    try:
        path = (args.docx or input('请输入 docx 路径：')).strip().strip('\"').strip("'")
        if args.timeout <= 0:
            raise ValueError('--timeout 必须大于 0')
        output = Path(args.output or ('output/' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))).resolve()
        output.mkdir(parents=True, exist_ok=True)
        document = parse_docx(Path(path).expanduser().resolve(), output / 'images')
        if args.title is not None:
            document['title'] = args.title.strip()
            if not document['title']:
                raise ValueError('文章标题不能为空。')
        elif not document['title']:
            document['title'] = Path(path).stem
        write_json(output / 'document.json', document)
        counts = dict(Counter(b['kind'] for b in document['blocks']))
        print(f"文稿：{document['title']}")
        print(f"小标题 {counts.get('heading', 0)} 段，正文 {counts.get('paragraph', 0)} 段，图片 {counts.get('image', 0)} 张，图注 {counts.get('caption', 0)} 段。")
        for warning in document.get('warnings', []):
            print(f'提示：{warning}')
        if args.parse_only:
            print(f'离线解析完成：{output}')
            return 0
        template_url = (args.template or input('请输入秀米模板推文链接：')).strip()
        source_id, _ = parse_template_url(template_url)
        credentials = load_credentials()
        from xiumi_writer.browser import XiumiBrowser
        browser = XiumiBrowser(credentials, headless=args.headless, channel=args.browser, timeout=args.timeout)
        with browser:
            print('正在登录秀米……')
            browser.login()
            template = browser.load_template(template_url)
            write_json(output / 'template-backup.json', template)
            spec = analyze_template(template, start_marker=args.start_marker, end_marker=args.end_marker)
            if counts.get('heading', 0) and spec.heading_sample is None:
                raise ValueError('Word 文稿包含 H2/H3 等小标题，模板中需要一个文字为“标题”的小标题样例行。')
            print(f"模板：{template.get('title') or '无标题'}；已识别完整的正文、图片、图注样例行。")
            if spec.heading_sample is not None:
                print('已识别小标题样例行：用于填充 Word 的 H2/H3 等小标题。')
            image_urls = browser.upload_images(document)
            write_json(output / 'document.json', document)
            write_json(output / 'uploaded-images.json', image_urls)
            article = build_article(template, document, image_urls, keep_markers=args.keep_markers,
                                    start_marker=args.start_marker, end_marker=args.end_marker)
            write_json(output / 'generated.json', article)
            print('正在创建并保存新草稿……')
            saved, expected = browser.save_new_draft(article, source_id)
            # Record the resulting URL immediately, even if later verification fails.
            write_json(output / 'saved-draft.json', {'url': browser.saved_url, 'show_id': saved['show_id'], 'verified': False})
            actual = browser.reload_saved(saved['show_id'])
            write_json(output / 'saved-data.json', actual)
            report = verify_saved(expected, actual)
            html = browser.preview_html()
            if not isinstance(html, str) or not html.strip():
                raise ValueError('保存后未生成有效的预览 HTML，不能确认排版完成。')
            preview = ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
                       '<base href="https://xiumi.us/"><meta name="viewport" content="width=device-width,initial-scale=1">'
                       f'<title>{escape(document["title"])}</title>'
                       '<style>body{margin:0;background:#eee}main{width:415px;max-width:100%;margin:0 auto;background:white}</style>'
                       '</head><body><main>' + html + '</main></body></html>')
            (output / 'preview.html').write_text(preview, encoding='utf-8')
            report['rendered_images'] = browser.render_preview(preview, output / 'preview.png')
            report['checks'].append('预览中的全部图片加载成功')
            browser.screenshot(output / 'editor.png')
            report.update({'url': browser.saved_url, 'show_id': saved['show_id'], 'title': document['title'],
                           'counts': counts, 'source_template': template_url,
                           'warnings': document.get('warnings', [])})
            write_json(output / 'result.json', report)
            write_json(output / 'saved-draft.json', report)
        print(f'排版完成，保存后核验通过：{browser.saved_url}')
        print(f'验证报告与预览：{output}')
        if not args.no_open:
            webbrowser.open(browser.saved_url)
        return 0
    except KeyboardInterrupt:
        print('\n已中止。')
        return 130
    except Exception as exc:
        message = str(exc) or f'{type(exc).__name__}：操作未完成'
        if credentials:
            for secret in (credentials.password, credentials.username):
                message = message.replace(secret, '[已隐藏]')
        failure = {'verified': False, 'stage': browser.stage if browser else '输入或解析',
                   'error': message, 'saved_url': browser.saved_url if browser else None,
                   'diagnostics': browser.failure_state if browser else None}
        if output:
            write_json(output / 'error.json', failure)
        print(f'未完成：{message}', file=sys.stderr)
        if failure['saved_url']:
            print(f"草稿已创建，但未通过完整核验：{failure['saved_url']}", file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
