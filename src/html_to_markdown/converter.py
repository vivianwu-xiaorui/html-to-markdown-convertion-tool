from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union
from urllib.parse import unquote, quote, urlsplit, urlunsplit
from contextvars import ContextVar
import json
from html import escape
import re

from bs4 import BeautifulSoup, NavigableString, Tag
import html2text

_variables = ContextVar("variables", default={})
_remove_comments = ContextVar("remove_comments", default=True)

BLOCK_TAGS = {
    "p", "div", "table", "ul", "ol", "blockquote", "pre", "li",
    "h1", "h2", "h3", "h4", "h5", "h6", "section", "article",
    "figure", "figcaption", "td", "th", "tr", "thead", "tbody",
}

NOTE_ICON_MAP = {
    "Icon-Tools.png": "NOTE",
    "Icon-Caution.png": "CAUTION",
    "Icon-Light-Bulb.png": "WARNING",
    "Icon-Example.png": "TIP",
}

NOTE_ICON_IMAGES = list(NOTE_ICON_MAP.keys())

NOISE_ATTRS = [
    "style", "onclick", "onmouseover", "onmouseout", "onload",
    "onerror", "onfocus", "onblur", "lang", "xml:lang",
]



def clean_filename(html_file: Path) -> str:
    stem = re.sub(r"[\s\u00A0]+", "-", html_file.stem.strip())
    return stem + ".md"


def get_page_id(soup: BeautifulSoup) -> str:
    meta = soup.find("meta", attrs={"data-pageid": True})
    return meta.get("data-pageid", "000000") if meta else "000000"


def get_title(main: Optional[Tag], soup: BeautifulSoup) -> str:
    if main:
        for level in range(1, 7):
            for heading in main.find_all(f"h{level}"):
                title = heading.get_text(" ", strip=True)
                if title and title.casefold() != "untitled":
                    return title
    title = soup.find("title")
    if title and title.get_text(" ", strip=True):
        return title.get_text(" ", strip=True)
    return "Untitled"


def clean_flare_noise(soup: BeautifulSoup) -> None:
    for tag_name in ["script", "style", "nav", "aside", "form"]:
        for tag in soup.find_all(tag_name):
            tag.decompose()

    selectors = [
        ".toolbar", ".MCBreadcrumbsBox_0", ".breadcrumbs",
        ".topicToolbarProxy", ".sidenav-wrapper", ".navigation-wrapper",
        ".title-bar-container", ".off-canvas", ".search", ".nocontent",
        "#skin-heading",
    ]
    for selector in selectors:
        for tag in soup.select(selector):
            tag.decompose()

    if _remove_comments.get():
        for tag in list(soup.find_all(True)):
            attrs = tag.attrs or {}
            for attr, value in list(attrs.items()):
                if attr.lower().split("}", 1)[-1] in {"conditions", "madcap:conditions"}:
                    if "comments" in str(value).lower():
                        tag.decompose()
                        break

    for tag in soup.find_all(True):
        if not isinstance(tag.attrs, dict):
            continue
        for attr in NOISE_ATTRS:
            if attr in tag.attrs:
                del tag.attrs[attr]
        decomposed = False
        for attr, value in list(tag.attrs.items()):
            if attr.lower().endswith("conditions") and "comments" in str(value).lower():
                tag.decompose()
                decomposed = True
                break
        if decomposed or not isinstance(tag.attrs, dict):
            continue
        if tag.has_attr("class") and not tag["class"]:
            del tag.attrs["class"]
        if tag.has_attr("style") and not tag["style"]:
            del tag.attrs["style"]


def update_madcap_variables_from_soup(soup: BeautifulSoup) -> None:
    for tag in soup.find_all(True):
        if not isinstance(tag, Tag):
            continue
        name = tag.name.lower()
        if not name.endswith("variable"):
            continue
        var_name = tag.get("name")
        if not var_name:
            continue
        text = tag.get_text(" ", strip=True)
        if text:
            _variables.get().setdefault(var_name, text)


def resolve_madcap_variable(tag: Tag) -> str:
    if not isinstance(tag, Tag):
        return ""
    var_name = tag.get("name")
    if var_name and var_name in _variables.get():
        return _variables.get()[var_name]
    if var_name:
        return var_name.split(".")[-1]
    return tag.get_text(" ", strip=True)


def html_to_md(fragment: Union[str, Tag]) -> str:
    converter = html2text.HTML2Text()
    converter.body_width = 0
    converter.ignore_images = False
    converter.ignore_links = False
    converter.ignore_emphasis = False
    return converter.handle(str(fragment)).strip()


def protect_literal_html_tags(text: str) -> str:
    if not text:
        return text
    if re.fullmatch(r'\s*<a\s+id="[^"]+"></a>\s*', text):
        return text
    tag_names = r"style|script|link|br|p|pre|code|table|tr|td|th|ul|ol|li"

    def replace_match(match: re.Match) -> str:
        original = match.group(1)
        return "`" + original.replace("<", "&lt;").replace(">", "&gt;") + "`"

    return re.sub(
        rf'(?<!`)(</?(?:{tag_names})(?:\s[^<>]*)?>)(?!`)',
        replace_match,
        text,
        flags=re.IGNORECASE,
    )


def normalize_inline_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t\r\n]+", " ", text)
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    text = re.sub(r"([\(\[\{])\s+", r"\1", text)
    text = re.sub(r"\s+([\)\]\}])", r"\1", text)
    return protect_literal_html_tags(text.strip())


def local_url(value: str, *, topic: bool = False) -> str:
    """Preserve external URLs; map only local HTML filenames to Markdown."""
    parts = urlsplit(value.replace("\\", "/"))
    if parts.scheme or parts.netloc:
        return value
    path = unquote(parts.path)
    if topic and Path(path).suffix.lower() in {".htm", ".html"}:
        parent, _, name = path.rpartition("/")
        path = (parent + "/" if parent else "") + clean_filename(Path(name))
    return urlunsplit(parts._replace(path=quote(path, safe="/:@-._~!$&'()*+,;=")))


def fix_image_path(src: str) -> str:
    return local_url(src) if src else src


def convert_link(element: Tag) -> str:
    href = element.get("href", "")
    text = convert_children_inline(element) if element.find(True) else element.get_text(" ", strip=True)
    text = normalize_inline_text(text) or href.lstrip("#") or "link"
    return f"[{text}]({local_url(href, topic=True)})"


def convert_children_inline(parent: Tag) -> str:
    parts: List[str] = []
    for child in parent.children:
        if isinstance(child, NavigableString):
            parts.append(str(child))
            continue
        if not isinstance(child, Tag):
            continue
        name = child.name.lower()
        if name.endswith("variable"):
            parts.append(resolve_madcap_variable(child))
        elif name == "a" and child.get("href"):
            parts.append(convert_link(child))
        elif name.endswith("xref"):
            parts.append(convert_link(child))
        elif name == "a" and child.get("name"):
            parts.append(f'<a id="{child.get("name")}"></a>')
        elif name == "a" and child.get("id"):
            parts.append(f'<a id="{child.get("id")}"></a>')
        elif name in ["b", "strong"]:
            text = normalize_inline_text(convert_children_inline(child))
            if text:
                parts.append(f"**{text}**")
        elif name in ["i", "em"]:
            text = normalize_inline_text(convert_children_inline(child))
            if text:
                parts.append(f"*{text}*")
        elif name == "code":
            text = child.get_text(" ", strip=True)
            if text:
                parts.append(f"`{text}`")
        elif name == "br":
            parts.append("__MD_BR_PLACEHOLDER__")
        elif name == "img":
            src = fix_image_path(child.get("src", ""))
            alt = child.get("alt", "")
            if any(icon in src for icon in NOTE_ICON_IMAGES):
                continue
            if src:
                parts.append(f"![{alt}]({src})")
        elif name == "span":
            parts.append(convert_children_inline(child))
        elif is_block_tag(child):
            sub_text = convert_children_inline(child)
            if sub_text:
                parts.append("  \n" + sub_text + "  \n")
        else:
            parts.append(convert_children_inline(child))

    raw_text = "".join(parts)
    normalized_text = normalize_inline_text(raw_text)
    return normalized_text.replace("__MD_BR_PLACEHOLDER__", "  \n")


def is_block_tag(tag: Union[Tag, str]) -> bool:
    if isinstance(tag, str):
        return tag.lower() in BLOCK_TAGS
    return isinstance(tag, Tag) and tag.name and tag.name.lower() in BLOCK_TAGS


def is_direct_inline_tag(name: str) -> bool:
    return name in ["a", "b", "strong", "i", "em", "code", "span"] or name.endswith("xref") or name.endswith("variable")


def get_cli_level(tag: Tag) -> Optional[int]:
    if not isinstance(tag, Tag) or not tag.name or tag.name.lower() != "p":
        return None
    for cls in tag.get("class", []):
        match = re.fullmatch(r"CLI_([0-8])", cls)
        if match:
            return int(match.group(1))
    return None


def is_cli_line(tag: Tag) -> bool:
    return get_cli_level(tag) is not None


def get_cli_text(tag: Tag) -> str:
    text = tag.get_text("", strip=False)
    text = text.replace("\xa0", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text.strip("\n")


def convert_cli_group(cli_tags: List[Tag], language: str = "") -> str:
    lines: List[str] = []
    for tag in cli_tags:
        level = get_cli_level(tag)
        if level is None:
            continue
        text = get_cli_text(tag)
        lines.append("" if text.strip() == "" else ("    " * level) + text)
    while lines and lines[-1] == "":
        lines.pop()
    if not lines:
        return ""
    fence = f"```{language}".rstrip()
    return fence + "\n" + "\n".join(lines) + "\n```"


def get_pre_text(pre: Tag) -> str:
    text = pre.get_text("", strip=False)
    text = text.replace("\xa0", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text.strip("\n")


def convert_pre_group(pre_tags: List[Tag], language: str = "") -> str:
    lines: List[str] = []
    for pre in pre_tags:
        text = get_pre_text(pre)
        if text.strip() == "":
            lines.append("")
        else:
            lines.extend(text.splitlines())
    while lines and lines[-1] == "":
        lines.pop()
    if not lines:
        return ""
    fence = f"```{language}".rstrip()
    return fence + "\n" + "\n".join(lines) + "\n```"


def convert_code_block_tag(tag: Tag, language: str = "") -> str:
    text = tag.get_text("", strip=False).replace("\xa0", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    if not text:
        return ""
    fence = f"```{language}".rstrip()
    return fence + "\n" + text.rstrip() + "\n```"


def should_convert_code_tag_to_block(tag: Tag) -> bool:
    text = tag.get_text("", strip=False).strip()
    return "\n" in text or len(text) > 120 or text.startswith(("POST ", "GET ", "PUT ", "DELETE ", "{", "["))


def convert_table_cell_for_pipe(cell: Tag) -> str:
    parts: List[str] = []
    inline: List[str] = []

    def flush_inline(paragraph_break: bool = False) -> None:
        if not inline:
            return
        text = normalize_inline_text("".join(inline))
        inline.clear()
        if text:
            parts.append(text)
            if paragraph_break:
                parts.append("<br><br>")

    for child in cell.children:
        if isinstance(child, NavigableString):
            inline.append(str(child).replace("\n", " ").replace("\r", " "))
            continue
        if not isinstance(child, Tag):
            continue
        name = child.name.lower()
        if name.endswith("variable"):
            inline.append(resolve_madcap_variable(child))
        elif name == "a" and child.get("name"):
            inline.append(f'<a id="{child.get("name")}"></a>')
        elif name == "a" and child.get("id"):
            inline.append(f'<a id="{child.get("id")}"></a>')
        elif name == "a" and child.get("href"):
            inline.append(convert_link(child))
        elif name == "br":
            flush_inline()
            parts.append("<br>")
        elif name == "p":
            flush_inline()
            text = convert_children_inline(child)
            if text:
                parts.append(normalize_table_cell_text(text))
                parts.append("<br><br>")
        elif name in ["ul", "ol"]:
            flush_inline()
            list_md = convert_table_list_for_cell(child, ordered=(name == "ol"))
            if list_md:
                parts.append(list_md)
        elif name == "table":
            flush_inline()
            nested = convert_table(child)
            if nested:
                parts.append(nested.replace("\n", "<br>"))
        elif is_block_tag(child):
            flush_inline()
            sub = convert_table_cell_for_pipe(child)
            if sub:
                parts.append(sub)
        else:
            inline.append(convert_children_inline(child))

    flush_inline()
    text = "".join(parts)
    text = re.sub(r"(<br>){3,}", "<br><br>", text)
    text = re.sub(r"(<br><br>)+$", "", text)
    return normalize_table_cell_text(text)


def escape_markdown_table_cell(text: str) -> str:
    return re.sub(r"\\*\|", lambda match: r"\|", text)


def normalize_table_cell_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("  \n", "<br>")
    text = text.replace("\n\n", "<br><br>")
    text = text.replace("\n", "<br>")
    text = re.sub(r"\s*<br>\s*", "<br>", text)
    text = re.sub(r"\s*<br><br>\s*", "<br><br>", text)
    return escape_markdown_table_cell(text.strip())


def convert_table_list_item_for_cell(li: Tag, ordered: bool, index: int) -> str:
    text_parts: List[str] = []
    nested_parts: List[str] = []
    for child in li.children:
        if isinstance(child, NavigableString):
            text = normalize_inline_text(str(child))
            if text:
                text_parts.append(text)
        elif isinstance(child, Tag):
            name = child.name.lower()
            if name in ["ul", "ol"]:
                nested = convert_table_list_for_cell(child, ordered=(name == "ol"))
                if nested:
                    nested_parts.append(nested)
            elif is_block_tag(child) and name not in ["p"]:
                nested_parts.append(convert_table_cell_for_pipe(child))
            else:
                text = convert_children_inline(child)
                if text:
                    text_parts.append(text)
    marker = f"{index}. " if ordered else "- "
    line = marker + normalize_table_cell_text(" ".join(text_parts))
    if nested_parts:
        line += "<br>" + "<br>".join(nested_parts)
    return line


def convert_table_list_for_cell(list_tag: Tag, ordered: bool = False) -> str:
    items: List[str] = []
    index = 1
    for child in list_tag.children:
        if isinstance(child, Tag) and child.name.lower() == "li":
            items.append(convert_table_list_item_for_cell(child, ordered, index))
            index += 1
    return "<br>".join(item for item in items if item.strip())


def row_is_empty(cells: List[Tag]) -> bool:
    return all(not convert_table_cell_for_pipe(cell).strip() for cell in cells)


def convert_table(table: Tag) -> str:
    rows: List[List[str]] = []
    raw_rows = table.find_all("tr")
    for tr in raw_rows:
        cells = tr.find_all(["th", "td"], recursive=False)
        if not cells:
            cells = tr.find_all(["th", "td"])
        if not cells or row_is_empty(cells):
            continue
        rows.append([convert_table_cell_for_pipe(cell) for cell in cells])

    if not rows:
        return ""

    has_thead = table.find("thead") is not None
    first_tr = next((tr for tr in raw_rows if tr.find_all(["th", "td"])), None)
    first_has_th = bool(first_tr and first_tr.find("th"))
    has_header = has_thead or first_has_th

    max_cols = max(len(row) for row in rows)
    rows = [row + [""] * (max_cols - len(row)) for row in rows]

    if has_header:
        header = rows[0]
        body = rows[1:]
    else:
        if max_cols == 2:
            header = ["Setting", "Description"]
        else:
            header = [""] * max_cols
        body = rows

    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * max_cols) + " |",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in body)
    return "\n".join(lines)


def is_note_table(table: Tag) -> bool:
    classes = " ".join(table.get("class", [])).lower()
    return "tablestyle-notestable" in classes or "note" in classes


def get_note_type_from_icon(table: Tag) -> str:
    for img in table.find_all("img"):
        src = img.get("src", "").lower()
        for icon_name, note_type in NOTE_ICON_MAP.items():
            if icon_name.lower() in src:
                return note_type
    return "NOTE"


def convert_note_table(table: Tag) -> str:
    note_type = get_note_type_from_icon(table)
    content_parts: List[str] = []
    for tr in table.find_all("tr"):
        cells = tr.find_all(["th", "td"])
        target = cells[1] if len(cells) >= 2 else (cells[0] if cells else None)
        if target:
            content = convert_table_cell_for_pipe(target).replace("<br><br>", "\n\n").replace("<br>", "\n")
            if content.strip():
                content_parts.append(content.strip())
    if not content_parts:
        return ""
    body = "\n\n".join(content_parts)
    lines = [f"> [!{note_type}]"]
    for line in body.splitlines():
        lines.append("> " + line if line.strip() else ">")
    return "\n".join(lines)


def convert_list_item(li: Tag) -> Tuple[str, List[str]]:
    children = list(li.children)
    first_line_parts: List[str] = []
    block_parts: List[str] = []
    for child in children:
        if isinstance(child, NavigableString):
            text = normalize_inline_text(str(child))
            if text:
                first_line_parts.append(text)
            continue
        if not isinstance(child, Tag):
            continue
        name = child.name.lower()
        if name in ["ul", "ol", "table", "pre"] or is_cli_line(child):
            block = convert_element(child)
            if block:
                block_parts.append(block)
        elif name == "p" and not first_line_parts:
            text = convert_children_inline(child)
            if text:
                first_line_parts.append(text)
        elif is_block_tag(child) and name != "p":
            block = convert_element(child)
            if block:
                block_parts.append(block)
        else:
            text = convert_children_inline(child)
            if text:
                first_line_parts.append(text)
    return normalize_inline_text(" ".join(first_line_parts)), block_parts


def is_markdown_table_block(text: str) -> bool:
    lines = [line for line in text.splitlines() if line.strip()]
    return bool(lines) and all(line.lstrip().startswith("|") for line in lines)


def is_markdown_callout_block(text: str) -> bool:
    lines = [line for line in text.splitlines() if line.strip()]
    return bool(lines) and all(line.lstrip().startswith(">") for line in lines)


def is_unindented_markdown_block(text: str) -> bool:
    return is_markdown_table_block(text) or is_markdown_callout_block(text)


def unindent_markdown_block(text: str) -> str:
    return "\n".join(line.lstrip() for line in text.strip().splitlines())


def _build_list_item_lines(first_line: str, block_parts: List[str], base_indent: str, list_marker: str, index: int = 0) -> List[str]:
    marker = f"{index}. {first_line}" if index > 0 and first_line else (f"{index}." if index > 0 else f"- {first_line}" if first_line else "-")
    lines = [f"{base_indent}{marker}"]
    for block in block_parts:
        if not block.strip():
            continue
        if is_unindented_markdown_block(block):
            lines.append("")
            lines.extend(unindent_markdown_block(block).splitlines())
            continue
        for line in block.splitlines():
            lines.append(base_indent + "   " + line if line.strip() else base_indent + "   ")
    return lines


def _append_orphan_list_child(output: List[str], block: str, base_indent: str) -> None:
    """Preserve Flare blocks that appear directly under a list.

    Flare sometimes serializes procedure content as:

        <ol>
          <li>Configure these settings:</li>
          <table>...</table>
          <li>Click OK.</li>
        </ol>

    HTML allows only <li> children in lists, but browsers and BeautifulSoup keep
    these orphan blocks as direct children of the list. If list conversion only
    visits <li> elements, tables and nested lists between steps are silently
    dropped. Attach those blocks to the previous list item in Markdown.
    """
    if not block.strip():
        return
    if is_unindented_markdown_block(block):
        output.append("")
        output.extend(unindent_markdown_block(block).splitlines())
        return
    for line in block.splitlines():
        output.append(base_indent + "   " + line if line.strip() else base_indent + "   ")


def convert_unordered_list(ul: Tag, indent_level: int = 0) -> str:
    output: List[str] = []
    base_indent = " " * indent_level
    for child in ul.children:
        if isinstance(child, Tag) and child.name.lower() == "li":
            first_line, block_parts = convert_list_item(child)
            output.extend(_build_list_item_lines(first_line, block_parts, base_indent, "-"))
        elif isinstance(child, Tag):
            block = convert_element(child)
            _append_orphan_list_child(output, block, base_indent)
    return "\n".join(output)


def convert_ordered_list(ol: Tag, indent_level: int = 0) -> str:
    output: List[str] = []
    base_indent = " " * indent_level
    start = ol.get("start")
    index = int(start) if start and str(start).isdigit() else 1
    for child in ol.children:
        if isinstance(child, Tag) and child.name.lower() == "li":
            first_line, block_parts = convert_list_item(child)
            output.extend(_build_list_item_lines(first_line, block_parts, base_indent, f"{index}.", index=index))
            index += 1
        elif isinstance(child, Tag):
            block = convert_element(child)
            _append_orphan_list_child(output, block, base_indent)
    return "\n".join(output)


def convert_note_tag(tag: Tag) -> str:
    note_type = detect_note_type(tag) or "NOTE"
    body = convert_children(tag).strip()
    if not body:
        return ""
    lines = [f"> [!{note_type}]"]
    for line in body.splitlines():
        lines.append("> " + line if line.strip() else ">")
    return "\n".join(lines)


def detect_note_type(tag: Tag) -> Optional[str]:
    classes = " ".join(tag.get("class", [])).lower()
    for key, value in {
        "important": "IMPORTANT", "warning": "WARNING", "caution": "CAUTION",
        "tip": "TIP", "note": "NOTE",
    }.items():
        if key in classes:
            return value
    return None


def get_anchor_from_heading(heading: Tag) -> str:
    if heading.get('id'):
        return heading['id']
    child = heading.find('a', attrs={'name': True}) or heading.find('a', attrs={'id': True})
    if child:
        return child.get('id') or child.get('name') or ''
    for sibling in heading.previous_siblings:
        if isinstance(sibling, NavigableString) and not sibling.strip():
            continue
        if isinstance(sibling, Tag) and sibling.name.lower() == "a":
            return sibling.get("id") or sibling.get("name") or ""
        break
    return ""


def convert_element(element: Union[Tag, NavigableString]) -> str:
    if isinstance(element, NavigableString):
        return normalize_inline_text(str(element))
    if not isinstance(element, Tag):
        return ""
    name = element.name.lower()

    if name.endswith("variable"):
        return resolve_madcap_variable(element)
    if is_cli_line(element):
        return convert_cli_group([element])
    if name == "pre":
        return convert_pre_group([element])
    if name == "code" and should_convert_code_tag_to_block(element):
        return convert_code_block_tag(element)
    if name == "table":
        return convert_note_table(element) if is_note_table(element) else convert_table(element)
    if name in ["ul"]:
        return convert_unordered_list(element)
    if name in ["ol"]:
        return convert_ordered_list(element)
    if name == "li":
        first, blocks = convert_list_item(element)
        return "\n".join(_build_list_item_lines(first, blocks, "", "-"))
    if name in ["h1", "h2", "h3", "h4", "h5", "h6"]:
        level = int(name[1])
        text = convert_children_inline(element)
        anchor = get_anchor_from_heading(element)
        prefix = f'<a id="{escape(anchor, quote=True)}"></a>\n' if anchor else ""
        return f"{prefix}{'#' * level} {text}".strip()
    if name == "p":
        return convert_children_inline(element)
    if name == "img":
        src = fix_image_path(element.get("src", ""))
        alt = element.get("alt", "")
        return f"![{alt}]({src})" if src else ""
    if name in ["div", "section", "article"]:
        note_type = detect_note_type(element)
        if note_type:
            return convert_note_tag(element)
        return convert_children(element)
    if is_direct_inline_tag(name):
        return convert_children_inline(element)
    return convert_children(element)


def convert_children(parent: Tag) -> str:
    parts: List[str] = []
    children = list(parent.children)
    i = 0
    while i < len(children):
        child = children[i]
        if isinstance(child, NavigableString):
            text = normalize_inline_text(str(child))
            if text:
                parts.append(text)
            i += 1
            continue
        if not isinstance(child, Tag):
            i += 1
            continue
        if is_cli_line(child):
            group: List[Tag] = []
            while i < len(children) and isinstance(children[i], Tag) and is_cli_line(children[i]):
                group.append(children[i])
                i += 1
            block = convert_cli_group(group)
            if block:
                parts.append(block)
            continue
        if child.name and child.name.lower() == "pre":
            group = []
            while i < len(children) and isinstance(children[i], Tag) and children[i].name.lower() == "pre":
                group.append(children[i])
                i += 1
            block = convert_pre_group(group)
            if block:
                parts.append(block)
            continue
        converted = convert_element(child)
        if converted:
            parts.append(converted)
        i += 1
    return "\n\n".join(part.strip() for part in parts if part.strip())


def strip_markdown_bold(text: str) -> str:
    text = text.strip()
    match = re.match(r"^\*\*(.+)\*\*$", text)
    return match.group(1).strip() if match else text


def add_header_dividers(text: str) -> str:
    from .heading_dividers import repair_heading_dividers

    return repair_heading_dividers(text, add_missing_second_level=True)


def is_table_separator_line(line: str) -> bool:
    stripped = line.strip()
    if not stripped.startswith("|") or not stripped.endswith("|"):
        return False
    cells = stripped.strip("|").split("|")
    return bool(cells) and all(re.sub(r"[\s:-]", "", cell) == "" for cell in cells)


def unindent_tables_and_note_callouts(text: str) -> str:
    fixed: List[str] = []
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("|") or is_table_separator_line(stripped) or stripped.startswith("> [!"):
            fixed.append(stripped)
        else:
            fixed.append(line)
    return "\n".join(fixed)


def convert_html(html: str, *, metadata: bool = False, heading_dividers: bool = False,
                 variables: Optional[Dict[str, str]] = None, remove_comments: bool = True) -> str:
    """Convert a local HTML document without reading files or fetching URLs."""
    variable_token = _variables.set(dict(variables or {}))
    comment_token = _remove_comments.set(remove_comments)
    try:
        soup = BeautifulSoup(html, "html.parser")
        update_madcap_variables_from_soup(soup)
        clean_flare_noise(soup)
        main = soup.find(id="mc-main-content") or soup.find("main") or soup.find("body") or soup
        title = get_title(main, soup)
        body = convert_children(main).strip()
        if heading_dividers:
            body = add_header_dividers(body)
        body = unindent_tables_and_note_callouts(body)
        if metadata:
            fields = ["---", "title: " + json.dumps(title, ensure_ascii=False)]
            page = soup.find("meta", attrs={"data-pageid": True})
            if page and page.get("data-pageid"):
                fields.append("id: " + json.dumps(page["data-pageid"]))
            body = "\n".join(fields + ["---", "", body])
        return body.rstrip() + "\n"
    finally:
        _variables.reset(variable_token)
        _remove_comments.reset(comment_token)
