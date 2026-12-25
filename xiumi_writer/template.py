"""Expand a marked region of native Xiumi JSON without rebuilding its layout.

One shared layout holds all complete heading, text, image and caption rows.
The input is treated as data; no template expressions or document code run.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import re
from typing import Any, Iterator
from urllib.parse import urlsplit

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

JsonPath = tuple[str | int, ...]


class TemplateError(ValueError):
    """The template or article cannot be expanded without guessing."""


@dataclass(frozen=True)
class TemplateSpec:
    """Locations and complete native samples from one unambiguous body group."""

    group_path: JsonPath
    start_index: int
    end_index: int
    paragraph_sample: dict
    paragraph_path: JsonPath
    caption_sample: dict
    caption_path: JsonPath
    image_sample: dict
    image_path: JsonPath
    body_sample: dict
    body_items_path: JsonPath
    body_slot_indexes: tuple[int, ...]
    heading_sample: dict | None
    heading_path: JsonPath | None


@dataclass(frozen=True)
class RowTemplate:
    """A complete native row and the one content slot to fill inside it."""
    role: str
    component: dict
    slot_path: JsonPath
    index: int


def content_signature(data: dict) -> tuple[tuple[str, str], ...]:
    """Return ordered text, hyperlinks and image URLs from an article's cubes.

    Normalizes whitespace, HTML wrappers, and protocol-relative URLs for
    save/reload checks. Layout and emphasis need separate style validation.
    Metadata, appendix fragments and runtime render caches are excluded.
    """
    signature = []
    def resource(kind, url):
        if isinstance(url, str) and url:
            signature.append((kind, "https:" + url if url.startswith("//") else url))

    for _, value in _walk(data.get("cubes", [])):
        if not isinstance(value, dict):
            continue
        component = value.get("_comp")
        if isinstance(component, dict) and isinstance(component.get("link"), list):
            for jump in component["link"]:
                if isinstance(jump, dict):
                    resource("link", jump.get("href"))
        if value.get("type") == "text" and isinstance(value.get("text"), str):
            soup = BeautifulSoup(value["text"], "html.parser")
            for linebreak in soup.find_all("br"):
                linebreak.replace_with(" ")
            for block in soup.find_all(["p", "div", "section", "li"]):
                block.append(" ")
            signature.append(("text", re.sub(r"\s+", " ", soup.get_text()).strip()))
            for anchor in soup.find_all("a", href=True):
                resource("link", anchor["href"])
        elif value.get("type") == "image" and isinstance(value.get("src"), str):
            resource("image", value["src"])
    return tuple(signature)


def _runtime_key(key: str) -> bool:
    return key.startswith(("_$", "$$"))


def _clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _clean(child) for key, child in value.items() if not _runtime_key(key)}
    if isinstance(value, list):
        return [_clean(child) for child in value]
    return deepcopy(value)


def _walk(value: Any, path: JsonPath = ()) -> Iterator[tuple[JsonPath, Any]]:
    yield path, value
    if isinstance(value, dict):
        for key, child in value.items():
            # Component configuration, styles and runtime HTML are not content.
            if key not in {"_comp", "style", "constraint", "_viewport"} and not _runtime_key(key):
                yield from _walk(child, path + (key,))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _walk(child, path + (index,))


def _at(value: Any, path: JsonPath) -> Any:
    for key in path:
        value = value[key]
    return value


def _text(html: str) -> str:
    return BeautifulSoup(html, "html.parser").get_text().strip()


def _atoms(component: dict) -> list[tuple[JsonPath, dict]]:
    return [(path, value) for path, value in _walk(component)
            if isinstance(value, dict) and value.get("type") not in {None, "group", "container"}]


def _single_atom(component: dict, label: str) -> tuple[JsonPath, dict]:
    if not isinstance(component, dict):
        raise TemplateError(f"{label} 必须是原生组件。")
    atoms = _atoms(component)
    if len(atoms) != 1 or atoms[0][1].get("type") not in {"text", "image"}:
        raise TemplateError(f"{label} 包含多个内容或不支持的内容，无法安全复制。")
    for _, value in _walk(component):
        if isinstance(value, dict):
            groups = [child for child in value.values() if isinstance(child, dict)
                      and child.get("type") in {"group", "container"}]
            if len(groups) > 1:
                raise TemplateError(f"{label} 含有多列分组，无法确定替换范围。")
    return atoms[0]


def _shared_rows(component: dict) -> tuple[JsonPath, list]:
    """Find the row list inside a shared single-column layout, keeping its shell."""
    path: JsonPath = ()
    current = component
    while isinstance(current, dict):
        groups = [(key, value) for key, value in current.items()
                  if isinstance(value, dict) and value.get("type") in {"group", "container"}]
        if len(groups) != 1:
            break
        key, group = groups[0]
        children = group.get("items")
        # A shared frame must contain only that group, not extra content beside it.
        if not isinstance(children, list) or len(_atoms(current)) != len(_atoms(group)):
            break
        path += (key, "items")
        if len(children) != 1:
            return path, children
        path += (0,)
        current = children[0]
    raise TemplateError("共用布局框必须是单列，且框内分别包含正文、图片和图注样例。")


def _text_role(html: str) -> str | None:
    plain = _text(html)
    if plain.strip(' \t\r\n。.:：') == '标题':
        return 'heading'
    caption = '图注' in plain or bool(re.match(r'^图\s*\d+', plain))
    body = '正文' in plain
    if caption and body:
        raise TemplateError('同一个文字组件同时包含正文和图注标签，请分别放在不同的行中。')
    return 'caption' if caption else 'paragraph' if body else None


def _row_template(component: dict, index: int) -> RowTemplate | None:
    """Identify a semantic slot while retaining every column and ornament."""
    if not isinstance(component, dict):
        raise TemplateError(f'第 {index + 1} 行必须是原生组件。')
    atoms = _atoms(component)
    labelled = []
    for path, atom in atoms:
        if atom.get('type') != 'text':
            continue
        if not isinstance(atom.get('text'), str):
            raise TemplateError(f'第 {index + 1} 行的文字组件缺少 HTML 内容。')
        role = _text_role(atom['text'])
        if role:
            labelled.append((role, path, atom))
    if len(labelled) > 1:
        raise TemplateError(f'第 {index + 1} 行包含多个标题、正文或图注位置，请把各类样例分别放在独立行中。')
    if labelled:
        role, path, atom = labelled[0]
        if role in {'paragraph', 'caption'}:
            _text_chains(_html_root(atom['text']), role)
        return RowTemplate(role, _clean(component), path, index)
    images = [(path, atom) for path, atom in atoms if atom.get('type') == 'image']
    if len(images) > 1:
        raise TemplateError(f'第 {index + 1} 行有多张图片，无法确定要替换的图片位置。')
    if images:
        return RowTemplate('image', _clean(component), images[0][0], index)
    return None  # A fixed native row stays in the layout once.


def _template_rows(rows: list) -> dict[str, RowTemplate]:
    templates = {}
    for index, component in enumerate(rows):
        row = _row_template(component, index)
        if row is None:
            continue
        if row.role in templates:
            names = {'heading': '小标题', 'paragraph': '正文', 'image': '图片', 'caption': '图注'}
            raise TemplateError(f'模板包含多个{names[row.role]}行，无法确定要使用哪一个。')
        templates[row.role] = row
    missing = {'paragraph', 'image', 'caption'} - templates.keys()
    if missing:
        names = {'paragraph': '正文', 'image': '图片', 'caption': '图注'}
        raise TemplateError('正文标记之间缺少样例行：' + '、'.join(names[k] for k in sorted(missing)))
    return templates


def _neutral_frame() -> tuple[dict, JsonPath]:
    return ({
        "_comp": {"tplId": "paper-cp:card/001-cd1-base",
                  "constraint": {"pose": {"resize": "h"}, "opMenu": {"group-cell-merged": True}},
                  "pose": {"position": "static", "width": None, "height": None}, "style": {}},
        "col1": {"type": "group", "constraint": {"childLayout": "static"}, "style": {}, "items": []},
    }, ("col1", "items"))


def _paragraph_frame(sample: dict, atom_path: JsonPath) -> tuple[dict, JsonPath, dict, JsonPath]:
    """Promote a legacy paragraph's wrapper to a shared frame, exactly once."""
    positions = [index for index, key in enumerate(atom_path) if isinstance(key, int)]
    if positions:
        for index in positions:
            if atom_path[index - 1] != "items" or len(_at(sample, atom_path[:index])) != 1:
                raise TemplateError("正文外框含有额外布局组件，无法安全用作共用布局框。")
        index = positions[-1]
        return (sample, atom_path[:index], _at(sample, atom_path[:index + 1]),
                atom_path[index + 1:])
    # A plain text template has no frame to reuse. Use a neutral native group.
    frame, path = _neutral_frame()
    return frame, path, sample, atom_path


def _html_root(html: str) -> Tag:
    soup = BeautifulSoup(html, "html.parser")
    meaningful = [node for node in soup.contents if not isinstance(node, Comment)
                  and (isinstance(node, Tag) or str(node).strip())]
    if len(meaningful) != 1 or not isinstance(meaningful[0], Tag):
        raise TemplateError("文字样例必须只有一个 HTML 段落容器。")
    root = meaningful[0]
    if root.name not in {"p", "div", "section", "span"}:
        raise TemplateError("文字样例的 HTML 容器不受支持。")
    if root.find(["p", "div", "section", "table", "ul", "ol", "li", "img", "svg", "video", "iframe", "script", "style", "input"]):
        raise TemplateError("文字样例包含多个段落或其他内容，无法安全复制。")
    if not root.get_text().strip():
        raise TemplateError("文字样例为空。")
    return root


def _is_bold(node: NavigableString, root: Tag) -> bool:
    current = node.parent
    while current is not None:
        if current.name in {"strong", "b"}:
            return True
        weight = re.search(r"(?:^|;)\s*font-weight\s*:\s*([^;]+)", current.get("style", ""), re.I)
        if weight:
            value = weight.group(1).strip().lower()
            if value in {"bold", "bolder"} or (value.isdigit() and int(value) >= 600):
                return True
            if value in {"normal", "lighter"} or value.isdigit():
                return False
        if current is root:
            break
        current = current.parent
    return False


def _chain(node: NavigableString, root: Tag) -> list[Tag]:
    chain = []
    current = node.parent
    while current is not root:
        chain.append(current)
        current = current.parent
    return list(reversed(chain))


def _text_chains(root: Tag, kind: str) -> tuple[list[Tag], list[Tag] | None]:
    nodes = [node for node in root.descendants if isinstance(node, NavigableString)
             and not isinstance(node, Comment) and str(node).strip()]
    normal = [node for node in nodes if not _is_bold(node, root)]
    emphasis = [node for node in nodes if _is_bold(node, root)]
    if not normal:
        raise TemplateError("文字样例缺少普通文字样式，无法安全生成普通段落。")
    if kind == "paragraph" and (not any("正文" in str(node) for node in normal)
                                 or not any("重点" in str(node) for node in emphasis)):
        raise TemplateError("正文样例必须同时包含普通样式的“正文”和加粗样式的“重点”。")
    for candidates in (normal, emphasis):
        styles = [[(tag.name, tag.attrs) for tag in _chain(node, root)] for node in candidates]
        if styles and any(style != styles[0] for style in styles[1:]):
            raise TemplateError("同类文字样例具有多种不同的行内样式，无法确定应该继承哪一种。")
    normal_node = next((node for node in normal if "正文" in str(node)), normal[0]) if kind == "paragraph" else normal[0]
    bold_node = next((node for node in emphasis if "重点" in str(node)), emphasis[0] if emphasis else None)
    return _chain(normal_node, root), _chain(bold_node, root) if bold_node is not None else None


def analyze_template(data: dict, start_marker: str = "===正文开始===", end_marker: str = "===正文结束===") -> TemplateSpec:
    """Find unique standalone markers and all three sample kinds between them.

    Markers must occupy different items in the same logical group. Ancestor
    lists such as pages or columns never form a replaceable body region.
    """
    if not isinstance(data, dict):
        raise TemplateError("模板必须是 JSON 对象。")
    if not isinstance(start_marker, str) or not isinstance(end_marker, str) or not start_marker.strip() or not end_marker.strip() or start_marker == end_marker:
        raise TemplateError("开始和结束标记必须非空且不同。")
    found: dict[str, list[JsonPath]] = {start_marker: [], end_marker: []}
    for path, value in _walk(data):
        if not isinstance(value, dict) or value.get("type") != "text":
            continue
        html = value.get("text")
        if not isinstance(html, str):
            continue
        plain = _text(html)
        for marker in found:
            occurrences = plain.count(marker)
            if occurrences:
                if plain != marker:
                    raise TemplateError("正文标记必须独占一个文字组件，不能混有其他文字。")
                found[marker].extend([path] * occurrences)
    if any(len(paths) != 1 for paths in found.values()):
        raise TemplateError("模板必须包含唯一的正文开始标记和正文结束标记。")
    start_path, end_path = found[start_marker][0], found[end_marker][0]
    common_groups = []
    for path, value in _walk(data):
        if not isinstance(value, dict) or value.get("type") not in {"group", "container"} or not isinstance(value.get("items"), list):
            continue
        list_path = path + ("items",)
        depth = len(list_path)
        if (start_path[:depth] == end_path[:depth] == list_path
                and len(start_path) > depth and len(end_path) > depth
                and isinstance(start_path[depth], int) and isinstance(end_path[depth], int)
                and start_path[depth] != end_path[depth]):
            common_groups.append((list_path, start_path[depth], end_path[depth]))
    if not common_groups:
        raise TemplateError("正文标记必须位于同一个分组，不能跨页面或跨列。")
    group_path, start_index, end_index = max(common_groups, key=lambda entry: len(entry[0]))
    if start_index >= end_index:
        raise TemplateError("正文开始标记必须在结束标记之前。")
    group = _at(data, group_path)
    for index in (start_index, end_index):
        _, atom = _single_atom(group[index], "正文标记组件")
        if atom.get("type") != "text":
            raise TemplateError("正文标记必须是独立文字组件。")
        _html_root(atom["text"])
    region = group[start_index + 1:end_index]
    shared = len(region) == 1
    if shared:
        body_sample = _clean(region[0])
        body_items_path, region = _shared_rows(body_sample)
    rows = _template_rows(region)
    paragraph = rows['paragraph']
    # A pure single-column text wrapper is a shared body frame, rather than a
    # decorated row. Rows containing other atoms or columns are copied whole.
    promotion = None
    if len(_atoms(paragraph.component)) == 1:
        try:
            promotion = _paragraph_frame(paragraph.component, paragraph.slot_path)
        except TemplateError:
            pass
    if not shared:
        if promotion is None:
            body_sample, body_items_path = _neutral_frame()
            content_rows = _clean(region)
        else:
            body_sample, body_items_path, inner_sample, _ = promotion
            content_rows = _clean(region)
            content_rows[paragraph.index] = inner_sample
        _at(body_sample, body_items_path)[:] = content_rows
    elif promotion is not None and any(isinstance(key, int) for key in paragraph.slot_path):
        # Retain an existing inner single-column frame once, with the complete
        # body sequence inside it; surrounding fixed/title rows keep their place.
        positions = [row.index for row in rows.values()]
        first, last = min(positions), max(positions) + 1
        frame, inner_path, inner_sample, _ = promotion
        content_rows = _clean(region[first:last])
        content_rows[paragraph.index - first] = inner_sample
        _at(frame, inner_path)[:] = content_rows
        _at(body_sample, body_items_path)[first:last] = [frame]
        body_items_path += (first,) + inner_path
    rows = _template_rows(_at(body_sample, body_items_path))
    heading = rows.get('heading')
    return TemplateSpec(group_path, start_index, end_index,
                        rows['paragraph'].component, rows['paragraph'].slot_path,
                        rows['caption'].component, rows['caption'].slot_path,
                        rows['image'].component, rows['image'].slot_path,
                        body_sample, body_items_path,
                        tuple(sorted(row.index for row in rows.values())),
                        heading.component if heading else None, heading.slot_path if heading else None)


def _runs(block: dict) -> list[dict]:
    runs = block.get("runs")
    if runs is None or runs == []:
        runs = [{"text": block.get("text", ""), "bold": False}]
    if not isinstance(runs, list) or any(not isinstance(run, dict) or not isinstance(run.get("text"), str)
                                         or not isinstance(run.get("bold", False), bool) for run in runs):
        raise TemplateError("段落 runs 必须包含文字和布尔类型的 bold 属性。")
    if not "".join(run["text"] for run in runs).strip():
        raise TemplateError("正文包含空文字段落。")
    return runs


def _render_html(html: str, runs: list[dict], kind: str) -> str:
    root = _html_root(html)
    normal_chain, bold_chain = _text_chains(root, kind)
    output = deepcopy(root)
    output.clear()
    factory = BeautifulSoup("", "html.parser")
    for run in runs:
        if not run["text"]:
            continue
        bold = run.get("bold", False)
        chain = bold_chain if bold and bold_chain is not None else normal_chain
        leaf = output
        for prototype in chain:
            tag = factory.new_tag(prototype.name, attrs=deepcopy(prototype.attrs))
            leaf.append(tag)
            leaf = tag
        if bold and bold_chain is None:
            strong = factory.new_tag("strong")
            leaf.append(strong)
            leaf = strong
        lines = run["text"].replace("\r\n", "\n").replace("\r", "\n").split("\n")
        for index, line in enumerate(lines):
            if index:
                leaf.append(factory.new_tag("br"))
            leaf.append(NavigableString(line))
    return str(output)


def _render_heading(html: str, title: str) -> str:
    """Replace a section-heading label, keeping its complete HTML/style chain."""
    soup = BeautifulSoup(html, 'html.parser')
    nodes = [node for node in soup.descendants if isinstance(node, NavigableString)
             and not isinstance(node, Comment) and str(node).strip()]
    if not nodes:
        raise TemplateError('标题样例没有可替换的文字。')
    nodes[0].replace_with(NavigableString(title))
    for node in nodes[1:]:
        node.extract()
    return str(soup)


def _image_url(image_urls: dict[str, str], path: str) -> str:
    url = image_urls.get(path)
    if not isinstance(url, str) or not url.strip() or any(char.isspace() for char in url):
        raise TemplateError(f"图片缺少有效的上传地址：{path}")
    try:
        parts = urlsplit("https:" + url if url.startswith("//") else url)
        valid = parts.scheme in {"http", "https"} and bool(parts.hostname)
    except ValueError:
        valid = False
    if not valid:
        raise TemplateError(f"图片上传地址必须使用 HTTP(S)：{path}")
    return url


def build_article(template: dict, document: dict, image_urls: dict[str, str], *, keep_markers: bool = False,
                  start_marker: str = "===正文开始===", end_marker: str = "===正文结束===") -> dict:
    """Return a separate article JSON with all body blocks in one shared layout.

    Image dimensions belong to the uploaded resource; the sample's width,
    height and crop remain configured. The body's outer frame is reused once.
    """
    spec = analyze_template(template, start_marker, end_marker)
    if not isinstance(document, dict) or not isinstance(document.get("blocks"), list) or not document["blocks"]:
        raise TemplateError("Word 文档正文为空。")
    if not isinstance(document.get("title"), str) or not document["title"].strip():
        raise TemplateError("文章标题不能为空。")
    expanded = []
    for block in document["blocks"]:
        if not isinstance(block, dict):
            raise TemplateError("正文块必须是 JSON 对象。")
        kind = block.get("kind")
        if kind in {"paragraph", "caption"}:
            component = deepcopy(getattr(spec, kind + "_sample"))
            atom = _at(component, getattr(spec, kind + "_path"))
            atom["text"] = _render_html(atom["text"], _runs(block), kind)
        elif kind == 'heading':
            if spec.heading_sample is None:
                raise TemplateError('Word 文稿包含 H2/H3 等小标题，模板中需要一个文字为“标题”的小标题样例行。')
            component = deepcopy(spec.heading_sample)
            atom = _at(component, spec.heading_path)
            atom['text'] = _render_heading(atom['text'], ''.join(run['text'] for run in _runs(block)))
        elif kind == "image":
            path = block.get("path")
            if not isinstance(path, str) or not path:
                raise TemplateError("图片块缺少文件路径。")
            component = deepcopy(spec.image_sample)
            _at(component, spec.image_path)["src"] = _image_url(image_urls, path)
        else:
            raise TemplateError(f"不支持的正文块类型：{kind}")
        expanded.append(component)
    body = deepcopy(spec.body_sample)
    rows = _at(body, spec.body_items_path)
    slots = set(spec.body_slot_indexes)
    filled_rows = []
    for index, row in enumerate(rows):
        if index == spec.body_slot_indexes[0]:
            filled_rows.extend(expanded)
        if index not in slots:
            filled_rows.append(row)
    rows[:] = filled_rows
    article = _clean(template)
    article["title"] = document["title"]
    group = _at(article, spec.group_path)
    if keep_markers:
        group[spec.start_index + 1:spec.end_index] = [body]
    else:
        group[spec.start_index:spec.end_index + 1] = [body]
    return article
