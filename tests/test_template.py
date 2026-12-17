"""Native template expansion: preserve layout while replacing only the body."""

from copy import deepcopy

import pytest
from bs4 import BeautifulSoup

from xiumi_writer.template import TemplateError, analyze_template, build_article, content_signature


def text_component(html, **style):
    return {
        "_comp": {"tplId": "paper-cp:header/1-txt-normal", "pose": {}, "style": {}},
        "txt1": {"type": "text", "text": html, "style": style, "constraint": {}},
    }


def template_fixture():
    paragraph = {
        "_comp": {"tplId": "paper-cp:card/001-cd1-base", "style": {"margin": "0px 0% 0px 0%"},
                  "_viewport": {"WIDTH": 415, "_BACKVIEW": "native-setting"}},
        "col1": {"type": "group", "constraint": {"childLayout": "static"}, "style": {
            "paddingTop": "10px", "paddingRight": "20px", "paddingBottom": "10px",
            "paddingLeft": "20px", "borderLeftColor": "rgba(0,0,0,0)"}, "items": [
                text_component('<p style="text-indent: 31.9998px;"><font color="#ac0c0c"><strong>重点。</strong><span style="color: rgb(5, 8, 35);">正文。</span></font></p>',
                               textAlign="justify", fontSize="116.6667%", letterSpacing=None)
            ]},
    }
    picture = {"_comp": {"tplId": "paper-cp:image/img-autowidth", "style": {"textAlign": "center", "lineHeight": "0"}},
               "img1": {"type": "image", "src": "//img.xiumi.us/sample.png", "style": {"width": "88%", "height": "auto"},
                        "crop": {"left": 0.2, "right": 0.8}, "constraint": {}}}
    return {"version": 11, "title": "模板", "desc": "摘要保持", "cover": "cover.png", "owner": {"id": "private"},
            "cubes": [{"pages": [{"layers": [{"comps": {"type": "group", "items": [
                deepcopy(picture), text_component("<p>固定头部</p>"),
                text_component("<p>===正文开始===</p>"), paragraph, picture,
                text_component("<p>图1 图注</p>", textAlign="center", color="rgb(107,107,107)"),
                text_component("<p>===正文结束===</p>"), text_component("<p>固定落款</p>"),
            ]}}]}]}]}


def items(template):
    return template["cubes"][0]["pages"][0]["layers"][0]["comps"]["items"]


def document(*blocks):
    return {"title": "新文章", "blocks": list(blocks), "warnings": []}


def paragraph(text="新正文", **other):
    return {"kind": "paragraph", "text": text, "runs": [{"text": text, "bold": False}], **other}


def body_html(component):
    return component["col1"]["items"][0]["txt1"]["text"]


def test_expands_order_and_preserves_native_components_and_external_metadata():
    source = template_fixture()
    before = deepcopy(source)
    doc = document(paragraph(), {"kind": "image", "path": "E:/photo.png", "name": "photo.png", "width": 1200, "height": 600},
                   {"kind": "caption", "text": "图2 现场", "runs": [{"text": "图2 现场", "bold": False}]}, paragraph("第二段"))
    result = build_article(source, doc, {"E:/photo.png": "https://img.xiumi.us/new.png"})
    assert source == before
    assert result["title"] == "新文章"
    assert {k: v for k, v in result.items() if k not in {"title", "cubes"}} == {k: v for k, v in source.items() if k not in {"title", "cubes"}}
    assert items(result)[:2] == items(source)[:2]
    assert items(result)[-1] == items(source)[-1]
    assert len(items(result)) == 4
    frame = items(result)[2]
    children = frame["col1"]["items"]
    assert len(children) == 4
    assert frame["_comp"] == items(source)[3]["_comp"]
    assert frame["col1"]["style"] == items(source)[3]["col1"]["style"]
    expected_paragraph = deepcopy(items(source)[3]["col1"]["items"][0])
    expected_paragraph["txt1"]["text"] = children[0]["txt1"]["text"]
    assert children[0] == expected_paragraph
    expected_picture = deepcopy(items(source)[4])
    expected_picture["img1"]["src"] = "https://img.xiumi.us/new.png"
    assert children[1] == expected_picture
    assert BeautifulSoup(children[2]["txt1"]["text"], "html.parser").get_text() == "图2 现场"
    assert children[2]["txt1"]["style"] == items(source)[5]["txt1"]["style"]
    assert BeautifulSoup(children[3]["txt1"]["text"], "html.parser").get_text() == "第二段"
    assert all("col1" not in child for child in children)


@pytest.mark.parametrize("keep_markers", [False, True])
def test_samples_already_in_one_layout_expand_inside_that_layout(keep_markers):
    source = template_fixture()
    group = items(source)
    frame = group[3]
    frame["col1"]["items"].extend(group[4:6])
    frame["col1"]["style"]["borderLeftColor"] = "red"
    group[3:6] = [frame]
    before = deepcopy(source)
    result = build_article(source, document(paragraph("第一段"), {"kind": "image", "path": "p.jpg"},
        {"kind": "caption", "text": "图1 现场"}, paragraph("第二段")),
        {"p.jpg": "https://img.xiumi.us/p.jpg"}, keep_markers=keep_markers)
    assert source == before
    assert len(items(result)) == (6 if keep_markers else 4)
    body = items(result)[3 if keep_markers else 2]
    assert body["_comp"] == frame["_comp"]
    assert body["col1"]["style"] == frame["col1"]["style"]
    children = body["col1"]["items"]
    assert len(children) == 4
    assert all("col1" not in child for child in children)
    assert content_signature({"cubes": children}) == (
        ("text", "第一段"), ("image", "https://img.xiumi.us/p.jpg"),
        ("text", "图1 现场"), ("text", "第二段"))
    if keep_markers:
        assert items(result)[2] == before["cubes"][0]["pages"][0]["layers"][0]["comps"]["items"][2]
        assert items(result)[-2] == items(before)[-2]


def test_nested_paragraph_frame_chain_is_kept_once_for_all_content():
    source = template_fixture()
    original = items(source)[3]
    items(source)[3] = {"_comp": {"tplId": "outer-card"}, "col1": {
        "type": "group", "style": {"padding": "5px"}, "items": [original]}}
    result = build_article(source, document(paragraph(), paragraph("第二段"),
        {"kind": "image", "path": "p.jpg"}), {"p.jpg": "https://img.xiumi.us/p.jpg"})
    assert len(items(result)) == 4
    outer = items(result)[2]
    assert outer["col1"]["style"] == {"padding": "5px"}
    assert len(outer["col1"]["items"]) == 1
    children = outer["col1"]["items"][0]["col1"]["items"]
    assert len(children) == 3
    assert all("col1" not in child for child in children)


def test_shared_layout_never_repeats_an_inner_paragraph_frame():
    source = template_fixture()
    group = items(source)
    sample = deepcopy(group[3])
    outer = {"_comp": {"tplId": "outer-card"}, "col1": {
        "type": "group", "style": {"padding": "5px"}, "items": group[3:6]}}
    group[3:6] = [outer]
    result = build_article(source, document(paragraph(), {"kind": "image", "path": "p.jpg"},
        {"kind": "caption", "text": "图1 现场"}, paragraph("第二段")),
        {"p.jpg": "https://img.xiumi.us/p.jpg"})
    body = items(result)[2]
    assert body["_comp"] == outer["_comp"]
    assert body["col1"]["style"] == outer["col1"]["style"]
    assert len(body["col1"]["items"]) == 1
    inner = body["col1"]["items"][0]
    assert inner["_comp"] == sample["_comp"]
    assert inner["col1"]["style"] == sample["col1"]["style"]
    children = inner["col1"]["items"]
    assert len(children) == 4
    assert all("col1" not in child for child in children)


def test_shared_layout_can_have_a_single_outer_wrapper():
    source = template_fixture()
    group = items(source)
    frame = group[3]
    frame["col1"]["items"].extend(group[4:6])
    outer = {"_comp": {"tplId": "outer-card"}, "col1": {
        "type": "group", "style": {"padding": "5px"}, "items": [frame]}}
    group[3:6] = [outer]
    result = build_article(source, document(paragraph(), paragraph("第二段")), {})
    body = items(result)[2]
    assert body["col1"]["style"] == {"padding": "5px"}
    assert len(body["col1"]["items"]) == 1
    assert len(body["col1"]["items"][0]["col1"]["items"]) == 2


@pytest.mark.parametrize("extra", ["column", "text"])
def test_shared_layout_rejects_content_or_columns_outside_the_sample_group(extra):
    source = template_fixture()
    group = items(source)
    frame = group[3]
    frame["col1"]["items"].extend(group[4:6])
    group[3:6] = [frame]
    if extra == "column":
        frame["col2"] = {"type": "group", "items": []}
    else:
        frame["txt2"] = {"type": "text", "text": "<p>保留的额外内容</p>"}
    with pytest.raises(TemplateError):
        analyze_template(source)


def test_unwrapped_samples_receive_one_common_native_layout():
    source = template_fixture()
    items(source)[3] = items(source)[3]["col1"]["items"][0]
    result = build_article(source, document(paragraph(), paragraph("第二段")), {})
    assert len(items(result)) == 4
    frame = items(result)[2]
    assert frame["_comp"]["tplId"] == "paper-cp:card/001-cd1-base"
    assert len(frame["col1"]["items"]) == 2
    assert frame["col1"]["style"] == {}


def test_bold_and_normal_runs_inherit_distinct_complete_ancestor_styles():
    runs = [{"text": "普通<&>", "bold": False}, {"text": "重点A", "bold": True},
            {"text": "后文\n换行", "bold": False}, {"text": "重点B", "bold": True}]
    result = build_article(template_fixture(), document(paragraph(runs=runs)), {})
    soup = BeautifulSoup(body_html(items(result)[2]), "html.parser")
    assert soup.p["style"] == "text-indent: 31.9998px;"
    assert [x.get_text() for x in soup.find_all("strong")] == ["重点A", "重点B"]
    for node in soup.find_all("strong"):
        assert node.find_parent("font")["color"] == "#ac0c0c"
        assert node.find_parent("span") is None
    spans = soup.find_all("span")
    assert [s.get_text("\n") for s in spans] == ["普通<&>", "后文\n换行"]
    assert all(s["style"] == "color: rgb(5, 8, 35);" for s in spans)
    assert soup.find("br") is not None
    assert "正文。" not in soup.get_text() and "重点。" not in soup.get_text()


def test_nested_group_pair_replaces_deepest_group_and_can_keep_markers():
    source = template_fixture()
    original = items(source)
    nested = {"_comp": {"tplId": "card"}, "col1": {"type": "group", "items": deepcopy(original[2:7]), "style": {"padding": "20px"}}}
    original[2:7] = [nested]
    result = build_article(source, document(paragraph()), {}, keep_markers=True)
    assert items(result)[:2] == original[:2]
    assert items(result)[-1] == original[-1]
    inner = items(result)[2]["col1"]
    assert inner["style"] == {"padding": "20px"}
    assert len(inner["items"]) == 3
    assert inner["items"][0] == nested["col1"]["items"][0]
    assert inner["items"][-1] == nested["col1"]["items"][-1]


def test_removes_runtime_caches_without_removing_native_configuration():
    source = template_fixture()
    source["_$uuid"] = "runtime-root"
    source["$$hashKey"] = "old"
    sample = items(source)[3]
    sample["_$uuid"] = "runtime-sample"
    sample["_$raHTML"] = "<div>stale text</div>"
    sample["col1"]["items"][0]["txt1"]["$$cache"] = {"text": "obsolete"}
    result = build_article(source, document(paragraph(), paragraph("再次")), {})
    assert "_$uuid" not in result and "$$hashKey" not in result
    frame = items(result)[2]
    assert "_$uuid" not in frame and "_$raHTML" not in frame
    assert frame["_comp"]["_viewport"] == {"WIDTH": 415, "_BACKVIEW": "native-setting"}
    assert len(frame["col1"]["items"]) == 2
    for component in frame["col1"]["items"]:
        assert "$$cache" not in component["txt1"]


@pytest.mark.parametrize("mutation", ["missing_start", "missing_end", "duplicate", "reversed", "extra_marker_text", "cross_columns", "boundary_sibling"])
def test_rejects_missing_duplicate_or_ambiguous_marker_boundaries(mutation):
    source = template_fixture()
    group = items(source)
    if mutation == "missing_start":
        del group[2]
    elif mutation == "missing_end":
        del group[6]
    elif mutation == "duplicate":
        group.append(deepcopy(group[2]))
    elif mutation == "reversed":
        group[2], group[6] = group[6], group[2]
    elif mutation == "extra_marker_text":
        group[2]["txt1"]["text"] = "<p>前缀===正文开始===</p>"
    elif mutation == "cross_columns":
        group[2:7] = [{"_comp": {}, "col1": {"type": "group", "items": [group[2], group[3]]},
                       "col2": {"type": "group", "items": [group[4], group[5], group[6]]}}]
    elif mutation == "boundary_sibling":
        group[2] = {"_comp": {}, "col1": {"type": "group", "items": [group[2], text_component("<p>保留我</p>")]}}
    with pytest.raises(TemplateError):
        analyze_template(source)


@pytest.mark.parametrize("mutation", ["duplicate_paragraph", "missing_image", "multiple_html_paragraphs"])
def test_rejects_ambiguous_or_unsupported_samples(mutation):
    source = template_fixture()
    group = items(source)
    if mutation == "duplicate_paragraph":
        group.insert(4, deepcopy(group[3]))
    elif mutation == "missing_image":
        del group[4]
    elif mutation == "multiple_html_paragraphs":
        group[3]["col1"]["items"][0]["txt1"]["text"] += "<p>额外正文</p>"
    with pytest.raises(TemplateError):
        analyze_template(source)


def section_heading_row():
    shape = {'_comp': {'tplId': 'line'}, 'line1': {'type': 'shape', 'style': {'color': 'red'}}}
    return {'_comp': {'tplId': 'three-column-heading', 'style': {'border': 'red'}},
            'col1': {'type': 'group', 'items': [deepcopy(shape)], 'style': {'width': '30%'}},
            'col2': {'type': 'group', 'items': [text_component('<p style="text-align:center"><strong>标题</strong></p>', color='red')]},
            'col3': {'type': 'group', 'items': [deepcopy(shape)], 'style': {'width': '30%'}}}


@pytest.mark.parametrize('nested_paragraph', [False, True])
def test_section_headings_clone_complete_rows_in_document_order(nested_paragraph):
    source = template_fixture()
    group = items(source)
    heading = section_heading_row()
    body_row = group[3] if nested_paragraph else group[3]['col1']['items'][0]
    frame = {'_comp': {'tplId': 'shared-border'}, 'col1': {'type': 'group',
             'style': {'border': 'gray', 'padding': '10px'},
             'items': [heading, body_row, group[4], group[5]]}}
    group[3:6] = [frame]
    before = deepcopy(source)
    doc = document({'kind': 'heading', 'level': 2, 'text': '第一节 <现场>'}, paragraph('第一段'),
                   {'kind': 'image', 'path': 'p.jpg'}, {'kind': 'caption', 'text': '图1 现场'},
                   {'kind': 'heading', 'level': 3, 'text': '第二节'}, paragraph('第二段'))
    doc['title'] = '整篇推文的大标题'
    result = build_article(source, doc, {'p.jpg': 'https://img.xiumi.us/p.jpg'})
    assert source == before
    assert result['title'] == '整篇推文的大标题'
    body = items(result)[2]
    assert body['_comp'] == frame['_comp']
    assert body['col1']['style'] == frame['col1']['style']
    children = body['col1']['items']
    if nested_paragraph:
        assert len(children) == 1
        children = children[0]['col1']['items']
    assert len(children) == 6
    assert content_signature({'cubes': children}) == (
        ('text', '第一节 <现场>'), ('text', '第一段'), ('image', 'https://img.xiumi.us/p.jpg'),
        ('text', '图1 现场'), ('text', '第二节'), ('text', '第二段'))
    for index in (0, 4):
        row = deepcopy(children[index])
        slot = row['col2']['items'][0]['txt1']
        assert BeautifulSoup(slot['text'], 'html.parser').strong is not None
        slot['text'] = heading['col2']['items'][0]['txt1']['text']
        assert row == heading  # Every other column, shape and style is unchanged.
    assert '整篇推文的大标题' not in str(children)


def test_unused_section_heading_row_is_not_left_in_an_article():
    source = template_fixture()
    items(source).insert(3, section_heading_row())
    result = build_article(source, document(paragraph()), {})
    assert '标题' not in str(items(result)[2])
    assert content_signature({'cubes': items(result)[2]['col1']['items']}) == (('text', '新正文'),)


def test_heading_blocks_require_a_section_heading_template():
    with pytest.raises(TemplateError, match='小标题'):
        build_article(template_fixture(), document({'kind': 'heading', 'level': 2, 'text': '节标题'}), {})


@pytest.mark.parametrize('decoration', ['text', 'image'])
def test_body_rows_preserve_their_additional_content(decoration):
    source = template_fixture()
    sample = items(source)[3]
    extra = text_component('<p>行内固定说明</p>') if decoration == 'text' else deepcopy(items(source)[4])
    sample['col1']['items'].append(extra)
    result = build_article(source, document(paragraph('第一段'), paragraph('第二段')), {})
    children = items(result)[2]['col1']['items']
    assert len(children) == 2
    for row in children:
        assert row['_comp'] == sample['_comp']
        assert row['col1']['items'][1] == extra


def test_unlabelled_fixed_rows_are_preserved_once():
    source = template_fixture()
    fixed = text_component('<p>固定说明</p>')
    items(source).insert(4, fixed)
    result = build_article(source, document(paragraph(), paragraph('第二段')), {})
    children = items(result)[2]['col1']['items']
    assert children.count(fixed) == 1
    assert content_signature({'cubes': children}) == (('text', '新正文'), ('text', '第二段'), ('text', '固定说明'))


def test_multiple_semantic_slots_in_one_row_are_ambiguous():
    source = template_fixture()
    items(source)[3]['col1']['items'].append(text_component('<p>图注</p>'))
    with pytest.raises(TemplateError, match='独立行'):
        analyze_template(source)


def test_missing_upload_or_empty_body_fails_before_producing_an_article():
    with pytest.raises(TemplateError, match="图片|image"):
        build_article(template_fixture(), document({"kind": "image", "path": "E:/missing.png"}), {})
    for blocks in [[], [paragraph("")], [{"kind": "table", "text": "unsupported"}]]:
        with pytest.raises(TemplateError):
            build_article(template_fixture(), document(*blocks), {})


@pytest.mark.parametrize("uri", ["javascript:alert(1)", "data:image/png;base64,eA==", "file:///secret", "", "relative.png"])
def test_upload_url_must_be_an_http_image_resource(uri):
    with pytest.raises(TemplateError):
        build_article(template_fixture(), document({"kind": "image", "path": "E:/photo.png"}), {"E:/photo.png": uri})


def test_custom_markers_and_split_inline_marker_text_are_supported():
    source = template_fixture()
    items(source)[2]["txt1"]["text"] = "<p><span>BODY</span><strong>_START</strong></p>"
    items(source)[6]["txt1"]["text"] = "<p>BODY_END</p>"
    result = build_article(source, document(paragraph()), {}, start_marker="BODY_START", end_marker="BODY_END")
    assert len(items(result)) == 4


def test_plain_caption_bold_uses_existing_caption_style_without_paragraph_color():
    source = template_fixture()
    result = build_article(source, document({"kind": "caption", "runs": [{"text": "图3 加粗图注", "bold": True}]}), {})
    caption = items(result)[2]["col1"]["items"][0]["txt1"]
    soup = BeautifulSoup(caption["text"], "html.parser")
    assert soup.strong.get_text() == "图3 加粗图注"
    assert soup.find("font") is None
    assert caption["style"] == items(source)[5]["txt1"]["style"]


def test_content_signature_normalizes_html_and_urls_ignoring_metadata_and_runtime():
    source = template_fixture()
    source["cubes"][0]["pages"][0]["layers"][0]["comps"]["items"] = [
        text_component("<p>第一段&nbsp;文字<br/>下一行</p><p>下一段</p>"),
        {"_comp": {"_$raHTML": "cached"}, "img1": {"type": "image", "src": "//img.xiumi.us/a.png?x=1"}},
    ]
    source["$appendix"] = {"fragments": [text_component("<p>元数据</p>")]}
    assert content_signature(source) == (("text", "第一段 文字 下一行 下一段"), ("image", "https://img.xiumi.us/a.png?x=1"))
    changed_markup = deepcopy(source)
    items(changed_markup)[0]["txt1"]["text"] = "<p><span>第一段 文字</span><br>下一行</p><p>下一段</p>"
    items(changed_markup)[1]["img1"]["src"] = "https://img.xiumi.us/a.png?x=1"
    assert content_signature(changed_markup) == content_signature(source)
    items(changed_markup)[0]["txt1"]["text"] = "<p>丢失正文</p>"
    assert content_signature(changed_markup) != content_signature(source)


def test_rejects_duplicate_marker_occurrence_inside_same_text_component():
    source = template_fixture()
    items(source)[2]["txt1"]["text"] = "<p>===正文开始======正文开始===</p>"
    with pytest.raises(TemplateError):
        analyze_template(source)


def test_sample_with_unlabelled_conflicting_text_styles_is_rejected():
    source = template_fixture()
    items(source)[5]["txt1"]["text"] = '<p><span style="color: red;">图1</span><span style="color: blue;">图注</span></p>'
    with pytest.raises(TemplateError):
        analyze_template(source)


@pytest.mark.parametrize("html", [
    "<p>重点。正文。</p>",
    "<p><strong>加粗示例。</strong><span>正文。</span></p>",
    "<p><strong>重点。正文。</strong><span>普通。</span></p>",
])
def test_body_sample_requires_labelled_normal_and_emphasis_styles(html):
    source = template_fixture()
    items(source)[3]["col1"]["items"][0]["txt1"]["text"] = html
    with pytest.raises(TemplateError):
        analyze_template(source)
