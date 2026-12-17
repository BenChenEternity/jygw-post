"""Behavioral coverage for Word article extraction; fixtures are real DOCX files."""

from io import BytesIO
from pathlib import Path
import json
import zipfile

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from PIL import Image
import pytest

from xiumi_writer.document import extract_h1_title, parse_docx, prepare_image


def save_doc(document, tmp_path):
    path = tmp_path / "article.docx"
    document.save(path)
    return path


def raster_bytes(size=(20, 10), format="PNG", **kwargs):
    stream = BytesIO()
    Image.new("RGB", size, "red").save(stream, format=format, **kwargs)
    return stream.getvalue()


def text_run(text, bold=None):
    run = OxmlElement("w:r")
    if bold is not None:
        properties = OxmlElement("w:rPr")
        node = OxmlElement("w:b")
        node.set(qn("w:val"), "1" if bold else "0")
        properties.append(node)
        run.append(properties)
    node = OxmlElement("w:t")
    node.text = text
    run.append(node)
    return run


def test_title_caption_and_exact_text_with_mixed_bold(tmp_path):
    document = Document()
    document.add_paragraph("")
    document.add_paragraph("交流新闻", "Title")
    paragraph = document.add_paragraph()
    paragraph.add_run("  普通").bold = False
    paragraph.add_run("重点").bold = True
    paragraph.add_run("\t结尾\n第二行  ").bold = False
    document.add_paragraph("照片说明", "Caption")
    document.add_paragraph("图 12　现场")
    document.add_paragraph("这段话描述图12中的交流。")

    result = parse_docx(save_doc(document, tmp_path), tmp_path / "images")

    assert result["title"] == "交流新闻"
    assert [b["kind"] for b in result["blocks"]] == ["paragraph", "caption", "caption", "paragraph"]
    assert result["blocks"][0]["text"] == "  普通重点\t结尾\n第二行  "
    assert result["blocks"][0]["runs"] == [
        {"text": "  普通", "bold": False},
        {"text": "重点", "bold": True},
        {"text": "\t结尾\n第二行  ", "bold": False},
    ]
    json.dumps(result, ensure_ascii=False)


def test_short_bold_title_and_explicit_heading_title(tmp_path):
    for style in [None, "Heading 1"]:
        document = Document()
        paragraph = document.add_paragraph("标题", style)
        if style is None:
            paragraph.runs[0].bold = True
        document.add_paragraph("正文")
        result = parse_docx(save_doc(document, tmp_path), tmp_path / "images")
        assert result["title"] == "标题"
        assert [b["text"] for b in result["blocks"]] == ["正文"]


def test_unstyled_first_paragraph_remains_body(tmp_path):
    document = Document()
    document.add_paragraph("普通开头，保留在正文。")
    result = parse_docx(save_doc(document, tmp_path), tmp_path / "images")
    assert result["title"] == ""
    assert result["blocks"][0]["text"] == "普通开头，保留在正文。"
    assert result["warnings"]


def test_h1_is_article_title_while_h2_h3_stay_in_body_order(tmp_path):
    doc = Document()
    doc.add_heading('整篇文章标题', 1)
    doc.add_heading('第一节', 2)
    doc.add_paragraph('节内正文')
    doc.add_heading('子小节', 3)
    doc.add_paragraph('子小节正文')
    path = save_doc(doc, tmp_path)
    assert extract_h1_title(path) == '整篇文章标题'
    result = parse_docx(path, tmp_path / 'images')
    assert result['title'] == '整篇文章标题'
    assert [(b['kind'], b.get('level'), b['text']) for b in result['blocks']] == [
        ('heading', 2, '第一节'), ('paragraph', None, '节内正文'),
        ('heading', 3, '子小节'), ('paragraph', None, '子小节正文')]


def test_first_h2_is_not_mistaken_for_the_article_title(tmp_path):
    doc = Document()
    doc.add_heading('第一节', 2)
    doc.add_paragraph('正文')
    result = parse_docx(save_doc(doc, tmp_path), tmp_path / 'images')
    assert result['title'] == ''
    assert result['blocks'][0]['kind'] == 'heading'
    assert result['blocks'][0]['text'] == '第一节'


def test_inherited_and_direct_heading_levels(tmp_path):
    doc = Document()
    doc.add_heading('主标题', 1)
    custom = doc.styles.add_style('CustomH2', WD_STYLE_TYPE.PARAGRAPH)
    custom.base_style = doc.styles['Heading 2']
    doc.add_paragraph('继承的 H2', custom)
    p = doc.add_paragraph('直接设置 H3')
    outline = OxmlElement('w:outlineLvl')
    outline.set(qn('w:val'), '2')
    p._p.get_or_add_pPr().append(outline)
    normal = doc.add_paragraph('关闭大纲级别', custom)
    outline = OxmlElement('w:outlineLvl')
    outline.set(qn('w:val'), '9')
    normal._p.get_or_add_pPr().append(outline)
    result = parse_docx(save_doc(doc, tmp_path), tmp_path / 'images')
    assert [(b['kind'], b.get('level')) for b in result['blocks']] == [('heading', 2), ('heading', 3), ('paragraph', None)]


def test_inherited_bold_and_direct_false(tmp_path):
    document = Document()
    document.add_paragraph("标题", "Title")
    base = document.styles.add_style("BoldBase", WD_STYLE_TYPE.PARAGRAPH)
    base.font.bold = True
    child = document.styles.add_style("BoldChild", WD_STYLE_TYPE.PARAGRAPH)
    child.base_style = base
    paragraph = document.add_paragraph(style=child)
    paragraph.add_run("继承")
    paragraph.add_run("关闭").bold = False
    paragraph.add_run("开启").bold = True
    character = document.styles.add_style("CustomStrong", WD_STYLE_TYPE.CHARACTER)
    character.font.bold = True
    normal = document.add_paragraph()
    normal.add_run("字符样式").style = character
    normal.add_run("普通")
    result = parse_docx(save_doc(document, tmp_path), tmp_path / "images")
    assert result["blocks"][0]["runs"] == [
        {"text": "继承", "bold": True}, {"text": "关闭", "bold": False}, {"text": "开启", "bold": True}
    ]
    assert result["blocks"][1]["runs"] == [
        {"text": "字符样式", "bold": True}, {"text": "普通", "bold": False}
    ]


def test_hyperlinks_insertions_and_deletions_follow_visible_order(tmp_path):
    document = Document()
    document.add_paragraph("标题", "Title")
    paragraph = document.add_paragraph("开始")
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), document.part.relate_to("https://example.com", RT.HYPERLINK, is_external=True))
    hyperlink.append(text_run("链接", True))
    paragraph._p.append(hyperlink)
    inserted = OxmlElement("w:ins")
    inserted.append(text_run("新增", False))
    paragraph._p.append(inserted)
    deleted = OxmlElement("w:del")
    deleted.append(text_run("删除", True))
    paragraph._p.append(deleted)
    paragraph.add_run("结尾")
    result = parse_docx(save_doc(document, tmp_path), tmp_path / "images")
    assert result["blocks"][0]["text"] == "开始链接新增结尾"
    assert result["blocks"][0]["runs"] == [
        {"text": "开始", "bold": False}, {"text": "链接", "bold": True}, {"text": "新增结尾", "bold": False}
    ]


def test_images_split_text_in_run_order_and_anchors_are_included(tmp_path):
    document = Document()
    document.add_paragraph("标题", "Title")
    paragraph = document.add_paragraph()
    run = paragraph.add_run("前")
    run.bold = True
    run.add_picture(BytesIO(raster_bytes()))
    run.add_text("中")
    anchored = run.add_picture(BytesIO(raster_bytes((30, 12))))
    anchored._inline.tag = qn("wp:anchor")
    run.add_text("后")
    result = parse_docx(save_doc(document, tmp_path), tmp_path / "images")
    assert [b["kind"] for b in result["blocks"]] == ["paragraph", "image", "paragraph", "image", "paragraph"]
    assert [b.get("text") for b in result["blocks"] if b["kind"] != "image"] == ["前", "中", "后"]
    assert all(b["runs"][0]["bold"] for b in result["blocks"] if b["kind"] != "image")
    images = [b for b in result["blocks"] if b["kind"] == "image"]
    assert [(b["width"], b["height"]) for b in images] == [(20, 10), (30, 12)]
    assert all(Path(b["path"]).is_absolute() and Path(b["path"]).is_file() for b in images)


def test_repeated_image_occurrences_and_repeated_runs_never_overwrite(tmp_path):
    document = Document()
    document.add_paragraph("标题", "Title")
    for _ in range(2):
        document.add_picture(BytesIO(raster_bytes()))
    source = save_doc(document, tmp_path)
    first = parse_docx(source, tmp_path / "images")
    first_paths = {b["path"] for b in first["blocks"]}
    second = parse_docx(source, tmp_path / "images")
    second_paths = {b["path"] for b in second["blocks"]}
    assert len(first_paths) == len(second_paths) == 2
    assert first_paths.isdisjoint(second_paths)
    assert all(Path(path).read_bytes() == raster_bytes() for path in first_paths | second_paths)


def test_tables_raise_instead_of_disappearing(tmp_path):
    document = Document()
    document.add_paragraph("正文")
    document.add_table(rows=1, cols=1).cell(0, 0).text = "重要表格内容"
    with pytest.raises(ValueError, match="表格|table"):
        parse_docx(save_doc(document, tmp_path), tmp_path / "images")


def test_external_image_raises_without_downloading(tmp_path):
    document = Document()
    picture = document.add_picture(BytesIO(raster_bytes()))
    blip = picture._inline.xpath(".//a:blip")[0]
    del blip.attrib[qn("r:embed")]
    blip.set(qn("r:link"), document.part.relate_to("https://example.com/photo.png", RT.IMAGE, is_external=True))
    with pytest.raises(ValueError, match="外部|external"):
        parse_docx(save_doc(document, tmp_path), tmp_path / "images")


def test_unsupported_image_payload_raises(tmp_path):
    document = Document()
    document.add_picture(BytesIO(raster_bytes()))
    path = save_doc(document, tmp_path)
    with zipfile.ZipFile(path) as archive:
        entries = {name: archive.read(name) for name in archive.namelist()}
    name = next(name for name in entries if name.startswith("word/media/"))
    entries[name] = b'<svg xmlns="http://www.w3.org/2000/svg"/>'
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    with pytest.raises(ValueError, match="图片|image|raster"):
        parse_docx(path, tmp_path / "images")


@pytest.mark.parametrize("kind", ["missing", "empty_file", "corrupt", "empty_document"])
def test_invalid_or_empty_input_is_clear(tmp_path, kind):
    path = tmp_path / "invalid.docx"
    if kind == "empty_file":
        path.write_bytes(b"")
    elif kind == "corrupt":
        path.write_bytes(b"not a zip document")
    elif kind == "empty_document":
        Document().save(path)
    with pytest.raises((FileNotFoundError, ValueError), match=".+"):
        parse_docx(path, tmp_path / "images")


def test_prepare_image_preserves_supported_original_and_sanitizes_name(tmp_path):
    payload = raster_bytes()
    result = prepare_image(payload, tmp_path / "images", name="../../outside.png")
    assert Path(result["path"]).parent == (tmp_path / "images").resolve()
    assert Path(result["path"]).read_bytes() == payload
    assert (result["width"], result["height"]) == (20, 10)
    assert not (tmp_path / "outside.png").exists()


def test_prepare_image_applies_exif_orientation(tmp_path):
    exif = Image.Exif()
    exif[274] = 6
    payload = raster_bytes((40, 10), "JPEG", exif=exif)
    result = prepare_image(payload, tmp_path / "images")
    assert (result["width"], result["height"]) == (10, 40)
    with Image.open(result["path"]) as image:
        assert image.size == (10, 40)
        assert image.getexif().get(274, 1) == 1


def test_prepare_image_shrinks_oversize_and_converts_tiff(tmp_path):
    result = prepare_image(raster_bytes((800, 400), "TIFF"), tmp_path / "images", max_dimension=200, max_bytes=20_000)
    assert (result["width"], result["height"]) == (200, 100)
    assert Path(result["path"]).stat().st_size <= 20_000
    assert Path(result["path"]).suffix.lower() in {".png", ".jpg", ".jpeg"}


def test_sample_document_retains_all_five_anchored_images(tmp_path):
    document = Document()
    document.add_paragraph("就业交流会", "Title")
    for number, count in enumerate([2, 1, 2, 1, 3], start=1):
        for offset in range(count):
            document.add_paragraph(f"第{number}节的第{offset+1}段")
        image = document.add_picture(BytesIO(raster_bytes((30 + number, 12))))
        image._inline.tag = qn("wp:anchor")
        document.add_paragraph(f"图{number} 活动现场", "Caption")
    result = parse_docx(save_doc(document, tmp_path), tmp_path / "images")
    assert result["title"] == "就业交流会"
    assert sum(b["kind"] == "image" for b in result["blocks"]) == 5
    assert sum(b["kind"] == "caption" for b in result["blocks"]) == 5
    assert sum(b["kind"] == "paragraph" for b in result["blocks"]) == 9
    assert [b["kind"] for b in result["blocks"]] == [
        "paragraph", "paragraph", "image", "caption", "paragraph", "image", "caption",
        "paragraph", "paragraph", "image", "caption", "paragraph", "image", "caption",
        "paragraph", "paragraph", "paragraph", "image", "caption",
    ]


def test_standard_word_math_is_rejected_instead_of_lost(tmp_path):
    document = Document()
    document.add_paragraph('标题', 'Title')
    paragraph = document.add_paragraph('公式：')
    math = OxmlElement('m:oMath')
    run = OxmlElement('m:r')
    text = OxmlElement('m:t')
    text.text = 'x=1'
    run.append(text)
    math.append(run)
    paragraph._p.append(math)
    with pytest.raises(ValueError, match='公式'):
        parse_docx(save_doc(document, tmp_path), tmp_path / 'images')


def test_word_nonbreaking_hyphen_is_preserved(tmp_path):
    document = Document()
    document.add_paragraph('标题', 'Title')
    paragraph = document.add_paragraph()
    run = paragraph.add_run('A')
    run._r.append(OxmlElement('w:noBreakHyphen'))
    run.add_text('B')
    result = parse_docx(save_doc(document, tmp_path), tmp_path / 'images')
    assert result['blocks'][0]['text'] == 'A\u2011B'
