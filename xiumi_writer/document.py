"""Read visible Word content in XML order, including floating pictures."""

from io import BytesIO
from pathlib import Path
import re
from uuid import uuid4

from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from docx.text.run import Run
from PIL import Image, ImageOps, UnidentifiedImageError


def normalize_image(data, *, max_bytes=10 * 1024 * 1024, max_dimension=8192):
    """Validate by content and return the same image bytes for preview and publication."""
    if max_bytes < 256 or max_dimension < 1:
        raise ValueError('图片大小限制无效')
    try:
        original = Image.open(BytesIO(data))
        original.load()
        fmt = original.format
        if fmt not in {'JPEG', 'MPO', 'PNG', 'GIF', 'TIFF', 'BMP', 'WEBP'}:
            raise ValueError('图片不是支持的栅格格式')
        orientation = original.getexif().get(274, 1)
        unchanged = (fmt in {'JPEG', 'MPO', 'PNG', 'GIF'} and orientation == 1
                     and len(data) <= max_bytes and max(original.size) <= max_dimension)
        if unchanged:
            payload, size = data, original.size
            ext = {'JPEG': '.jpg', 'MPO': '.jpg', 'PNG': '.png', 'GIF': '.gif'}[fmt]
        else:
            if getattr(original, 'is_animated', False) and fmt != 'MPO':
                raise ValueError('动图超过上传大小或尺寸限制，请先缩小动图，不能自动丢弃动画帧')
            image = ImageOps.exif_transpose(original)
            image.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
            transparent = image.mode in ('RGBA', 'LA') or (image.mode == 'P' and 'transparency' in image.info)
            image = image.convert('RGBA' if transparent else 'RGB')
            ext = '.png' if transparent or fmt == 'PNG' else '.jpg'
            for _ in range(24):
                encoded = BytesIO()
                if ext == '.png':
                    image.save(encoded, format='PNG', optimize=True)
                else:
                    image.save(encoded, format='JPEG', quality=92, optimize=True)
                payload = encoded.getvalue()
                if len(payload) <= max_bytes:
                    break
                w, h = image.size
                if min(w, h) <= 16:
                    raise ValueError('图片无法在合理尺寸内满足上传大小限制')
                image = image.resize((max(1, int(w * .8)), max(1, int(h * .8))), Image.Resampling.LANCZOS)
            else:
                raise ValueError('图片压缩失败')
            size = image.size
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError('图片内容损坏或不是支持的栅格图片') from exc
    return payload, ext, size


def prepare_image(data, output_dir, *, name='image', max_bytes=10 * 1024 * 1024, max_dimension=8192):
    payload, ext, size = normalize_image(data, max_bytes=max_bytes, max_dimension=max_dimension)
    directory = Path(output_dir).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    stem = Path(name.replace('\\', '/')).stem
    stem = re.sub(r'[^\w-]', '_', stem)[:60] or 'image'
    output = directory / f'{stem}_{uuid4().hex[:12]}{ext}'
    with output.open('xb') as stream:
        stream.write(payload)
    return {'kind': 'image', 'path': str(output), 'name': output.name,
            'width': size[0], 'height': size[1]}


def _style_bold(style):
    seen = set()
    while style is not None and style.style_id not in seen:
        seen.add(style.style_id)
        if style.font.bold is not None:
            return style.font.bold
        style = style.base_style
    return None


def _bold(element, paragraph):
    run = Run(element, paragraph)
    if run.bold is not None:
        return run.bold
    rpr = element.find(qn('w:rPr'))
    if rpr is not None and rpr.find(qn('w:rStyle')) is not None:
        value = _style_bold(run.style)
        if value is not None:
            return value
    value = _style_bold(paragraph.style)
    if value is not None:
        return value
    defaults = paragraph.part.document.styles.element.find(qn('w:docDefaults'))
    if defaults is not None:
        flag = defaults.find('.//' + qn('w:b'))
        if flag is not None:
            return flag.get(qn('w:val'), '1').lower() not in {'0', 'false', 'off'}
    return False


def _visible_children(element):
    for child in element:
        local = child.tag.rsplit('}', 1)[-1]
        if local in {'del', 'moveFrom'}:
            continue
        if local == 'AlternateContent':
            options = list(child)
            choice = next((c for c in options if c.tag.endswith('}Choice')), None)
            if choice is None:
                choice = next((c for c in options if c.tag.endswith('}Fallback')), None)
            if choice is not None:
                yield from _visible_children(choice)
            continue
        yield child


def material_runs(document, image_label):
    """Read writing sources in place without applying finished-article layout rules."""
    runs = []

    def add(text, bold=False):
        if not text:
            return
        if runs and runs[-1]['bold'] == bold:
            runs[-1]['text'] += text
        else:
            runs.append({'text': text, 'bold': bold})

    def walk(node, paragraph=None, bold=False):
        tag = node.tag
        local = tag.rsplit('}', 1)[-1]
        if tag in {qn('w:pPr'), qn('w:rPr'), qn('w:instrText'), qn('w:delText')}:
            return
        if tag == qn('w:p'):
            paragraph = Paragraph(node, document._body)
            bold = False
        elif tag == qn('w:r') and paragraph is not None:
            bold = _bold(node, paragraph)
        elif local == 't':
            add(node.text, bold)
            return
        elif local in {'br', 'cr', 'tab', 'noBreakHyphen', 'softHyphen'}:
            add({'br': '\n', 'cr': '\n', 'tab': '\t', 'noBreakHyphen': '\u2011',
                 'softHyphen': '\u00ad'}[local], bold)
            return
        elif local in {'blip', 'imagedata'}:
            rid = node.get(qn('r:embed')) or node.get(qn('r:id'))
            rel = document.part.rels.get(rid)
            if rel and not rel.is_external and rel.reltype.endswith('/image'):
                add(image_label(rel.target_part.blob))
            return
        elif tag == qn('w:tbl'):
            add('\n【表格】\n')
        elif tag == qn('w:tr'):
            # Visit actual cells once. Word repeats merged cells in row.cells.
            add('| ')

        for child in _visible_children(node):
            walk(child, paragraph, bold)

        if tag == qn('w:hyperlink'):
            rel = document.part.rels.get(node.get(qn('r:id')))
            if rel and rel.is_external and rel.target_ref.startswith(('https://', 'http://')):
                add(' ' + rel.target_ref + ' ')
        elif tag == qn('w:tc'):
            if runs:
                runs[-1]['text'] = runs[-1]['text'].rstrip('\n')
            add(' | ')
        elif tag in {qn('w:p'), qn('w:tr')}:
            add('\n')
        elif tag == qn('w:tbl'):
            add('【表格结束】\n')

    walk(document.element.body)
    return runs


def _paragraph_elements(element):
    for child in _visible_children(element):
        if child.tag.rsplit('}', 1)[-1] in {'oMath', 'oMathPara'}:
            raise ValueError('文稿包含公式，请先将公式转为图片')
        if child.tag == qn('w:tbl'):
            raise ValueError('文稿包含表格，目前不能无损套用四类样式，请先将表格转为图片或普通段落')
        if child.tag == qn('w:altChunk'):
            raise ValueError('文稿包含未展开的外部内容，请在 Word 中另存为标准 DOCX 后重试')
        if child.tag == qn('w:p'):
            yield child
        else:
            yield from _paragraph_elements(child)


def _run_elements(element):
    for child in _visible_children(element):
        if child.tag.rsplit('}', 1)[-1] in {'oMath', 'oMathPara'}:
            raise ValueError('文稿包含公式，请先将公式转为图片')
        if child.tag == qn('w:r'):
            yield child
        elif child.tag != qn('w:pPr'):
            yield from _run_elements(child)


def _tokens(element):
    for child in _visible_children(element):
        local = child.tag.rsplit('}', 1)[-1]
        if child.tag in {qn('w:rPr'), qn('w:instrText')}:
            continue
        if child.tag == qn('w:t'):
            yield 'text', child.text or ''
        elif child.tag == qn('w:tab'):
            yield 'text', '\t'
        elif child.tag == qn('w:noBreakHyphen'):
            yield 'text', '\u2011'
        elif child.tag == qn('w:softHyphen'):
            yield 'text', '\u00ad'
        elif child.tag in {qn('w:br'), qn('w:cr')}:
            yield 'text', '\n'
        elif local in {'blip', 'imagedata'}:
            yield 'image', child
        elif local in {'object', 'oMath', 'oMathPara', 'txbxContent'}:
            raise ValueError('文稿包含不支持的对象、公式或文本框，请先转为图片或普通段落')
        else:
            if local == 'graphicData' and not any(e.tag.endswith('}blip') for e in child.iter()):
                raise ValueError('文稿包含图表或 SmartArt 等非栅格图片，请先转为图片')
            yield from _tokens(child)


def _heading_level(paragraph) -> int | None:
    """Resolve Word outline levels, built-in names and inherited styles."""
    def outline_level(properties):
        outline = properties.find(qn('w:outlineLvl')) if properties is not None else None
        if outline is None:
            return False, None
        value = outline.get(qn('w:val'), '')
        return True, int(value) + 1 if value.isdigit() and 0 <= int(value) <= 8 else None

    found, level = outline_level(paragraph._p.pPr)
    if found:
        return level
    style, seen = paragraph.style, set()
    while style is not None and style.style_id not in seen:
        seen.add(style.style_id)
        found, level = outline_level(style.element.find(qn('w:pPr')))
        if found:
            return level
        for value in (style.name or '', style.style_id):
            match = re.fullmatch(r'(?:heading|标题|h)([1-9])', re.sub(r'\s+', '', value).casefold())
            if match:
                return int(match[1])
        style = style.base_style
    return None


def extract_h1_title(path) -> str:
    """Read the first nonempty Word level-one heading without extracting images."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f'找不到 Word 文件：{path}')
    if path.suffix.lower() != '.docx':
        raise ValueError('请选择 .docx 文件')
    try:
        document = Document(path)
    except Exception as exc:
        raise ValueError(f'Word 文件无法读取或已损坏：{path.name}') from exc

    for paragraph in document.paragraphs:
        if _heading_level(paragraph) == 1 and paragraph.text.strip():
            return paragraph.text.strip()
    return ''


def parse_docx(path, output_dir):
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f'找不到 Word 文件：{path}')
    if path.suffix.lower() != '.docx':
        raise ValueError('请选择 .docx 文件，旧版 .doc 请在 Word 中另存为 .docx')
    try:
        document = Document(path)
    except Exception as exc:
        raise ValueError(f'Word 文件无法读取或已损坏：{path.name}') from exc
    paragraphs = list(_paragraph_elements(document.element.body))
    blocks, warnings = [], []
    first_paragraph = True
    title = ''
    title_from_h1 = False
    image_count = 0
    for element in paragraphs:
        paragraph = Paragraph(element, document._body)
        style = (paragraph.style.name or '').lower()
        level = _heading_level(paragraph)
        kind = 'heading' if level is not None and level >= 2 else 'caption' if style in {'caption', '图注', '题注'} else 'paragraph'
        paragraph_blocks, runs = [], []

        def flush():
            nonlocal runs
            text = ''.join(r['text'] for r in runs)
            if text.strip():
                if kind == 'heading':
                    paragraph_blocks.append({'kind': 'heading', 'level': level, 'text': text, 'runs': runs})
                else:
                    caption = kind == 'caption' or bool(re.match(r'^\s*图\s*\d+', text))
                    paragraph_blocks.append({'kind': 'caption' if caption else 'paragraph', 'text': text, 'runs': runs})
            runs = []

        for run_element in _run_elements(element):
            bold = _bold(run_element, paragraph)
            for token, value in _tokens(run_element):
                if token == 'text':
                    if not value:
                        continue
                    if runs and runs[-1]['bold'] == bold:
                        runs[-1]['text'] += value
                    else:
                        runs.append({'text': value, 'bold': bold})
                    continue
                flush()
                if value.get(qn('r:link')):
                    raise ValueError('文稿包含外部链接图片，请在 Word 中嵌入图片后重试')
                rid = value.get(qn('r:embed')) or value.get(qn('r:id'))
                if not rid or rid not in document.part.rels:
                    raise ValueError('文稿图片引用缺失或损坏')
                relation = document.part.rels[rid]
                if relation.is_external:
                    raise ValueError('文稿包含外部图片，程序不会自动下载外部链接')
                image_count += 1
                image = prepare_image(relation.target_part.blob, output_dir, name=f'image_{image_count:03d}')
                paragraph_blocks.append(image)
        flush()
        if not paragraph_blocks:
            continue
        if level == 1 and not title_from_h1 and len(paragraph_blocks) == 1 and paragraph_blocks[0]['kind'] == 'paragraph':
            title = paragraph_blocks[0]['text'].strip()
            title_from_h1 = True
            first_paragraph = False
            continue
        if first_paragraph:
            first_paragraph = False
            if len(paragraph_blocks) == 1 and paragraph_blocks[0]['kind'] == 'paragraph':
                block = paragraph_blocks[0]
                explicit_title = style in {'title', 'heading 1', '标题', '标题 1'}
                short_bold = len(block['text'].strip()) <= 100 and all(r['bold'] for r in block['runs'] if r['text'].strip())
                if explicit_title or short_bold:
                    title = block['text'].strip()
                    continue
        blocks.extend(paragraph_blocks)
    if not blocks:
        raise ValueError('Word 文稿正文为空')
    if not title:
        warnings.append('未识别到整篇文章的独立大标题；正文内容已保留。')
    return {'title': title, 'blocks': blocks, 'warnings': warnings}
