# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).
"""A Word document (.docx) as Markdown: its headings, its lists and its tables.

Only what is read: no pictures, headers, footers, notes, cover nor index.
"""

import io
import re
import zipfile
import zlib
from xml.etree import ElementTree

# The text of a manual of a thousand pages is far from this.
MAX_SIZE = 60 * 1024 * 1024
TITLE = 0
INDEX = -1
# What is deleted with «Track Changes», and the copy of a drawing for older versions.
SKIPPED = ("del", "moveFrom", "Fallback")
BREAKS = {"tab": " ", "br": " ", "cr": " ", "noBreakHyphen": "-"}


def to_markdown(data):
    """The text of a Word document.

    :param data: the content of the file
    :raise ValueError: when it is not a Word document
    """
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            body = _find(_part(package, "document"), "body")
            styles = _styles(_part(package, "styles"))
    except (
        zipfile.BadZipFile,
        zlib.error,
        ElementTree.ParseError,
        KeyError,
        RuntimeError,
    ) as error:
        raise ValueError("this is not a Word document") from error
    blocks = list(_blocks(body if body is not None else (), styles))
    headings = [level for level, _text in blocks if level is not None]
    if headings:
        # The cover and the index are not an article.
        blocks = blocks[[level for level, _text in blocks].index(headings[0]) :]
        if TITLE not in headings and headings.count(min(headings)) == 1:
            level, text = blocks[0]
            blocks[0] = (TITLE if level == min(headings) else level, text)
    return _join(blocks)


def _read(package, name):
    info = package.getinfo(name)
    if info.file_size > MAX_SIZE:
        raise ValueError("this document is too long")
    return ElementTree.fromstring(package.read(info))


def _part(package, kind):
    """The «document» or the «styles» of the file, which can have other names."""
    for part in _read(package, "[Content_Types].xml"):
        content = part.get("ContentType", "")
        if re.search(rf"\b{kind}(\.macroEnabled)?(\.main)?\+xml$", content):
            return _read(package, part.get("PartName", "").lstrip("/"))
    if kind == "document":
        raise KeyError(kind)
    return ()


# ------------------------------------------------------------------------- the XML


def _name(tag):
    return tag.rpartition("}")[2]


def _find(element, *path):
    """The first element by this path of names, or nothing."""
    for name in path:
        element = next((child for child in element if _name(child.tag) == name), None)
        if element is None:
            return None
    return element


def _attribute(element, name):
    return next((value for key, value in element.items() if _name(key) == name), "")


def _value(element, *path):
    found = _find(element, *path)
    return "" if found is None else _attribute(found, "val")


# ----------------------------------------------------------------------- the styles


def _level(properties, name=""):
    """0 for the title, 1 for the first headings…; nothing for a normal paragraph."""
    heading = re.fullmatch(r"heading (\d)", name)
    outline = _value(properties, "outlineLvl")
    if name == "title":
        return TITLE
    if name.startswith("toc "):
        return INDEX
    if heading:
        return int(heading[1])
    # 9 is the level of the text.
    return int(outline) + 1 if outline.isdigit() and int(outline) < 9 else None


def _styles(styles):
    """``{style: (level, is a list)}``. A style has what the one it is based on has."""
    own, bases = {}, {}
    for style in styles:
        if _name(style.tag) != "style":
            continue
        key = _attribute(style, "styleId")
        properties = _find(style, "pPr")
        properties = () if properties is None else properties
        bases[key] = _value(style, "basedOn")
        own[key] = (
            _level(properties, _value(style, "name").lower()),
            _find(properties, "numPr") is not None,
        )
    result = {}
    for key, (level, is_list) in own.items():
        base, seen = bases[key], {key}
        while base in own and base not in seen:
            seen.add(base)
            level = own[base][0] if level is None else level
            is_list = is_list or own[base][1]
            base = bases[base]
        result[key] = (level, is_list)
    return result


# ------------------------------------------------------------------------- the text


def _blocks(parent, styles):
    """``(level, text)`` of each paragraph and each table, in their order."""
    for element in parent:
        name = _name(element.tag)
        if name == "p":
            yield from _paragraph(element, styles)
        elif name == "tbl":
            text = _table(element)
            if text:
                yield None, text
        elif name not in SKIPPED:
            yield from _blocks(element, styles)


def _paragraph(paragraph, styles):
    text = _text(paragraph)
    properties = _find(paragraph, "pPr")
    properties = () if properties is None else properties
    level, is_list = styles.get(_value(properties, "pStyle"), (None, False))
    own = _level(properties)
    level = level if own is None else own
    if not text or level == INDEX:
        return
    if level is not None:
        yield level, text.replace("**", "")
        return
    number = _find(properties, "numPr")
    if is_list if number is None else _value(number, "numId") != "0":
        text = f"- {text}"
    yield None, f"\\{text}" if text.startswith("#") else text


def _runs(element):
    """The pieces of text of a paragraph, also the ones of its links and boxes."""
    for child in element:
        name = _name(child.tag)
        if name in SKIPPED:
            continue
        if name == "r":
            yield child
        yield from _runs(child)


def _text(paragraph):
    """What a paragraph says, with its bold."""
    pieces = []
    for run in _runs(paragraph):
        text = "".join(
            (child.text or "") if _name(child.tag) == "t" else BREAKS[_name(child.tag)]
            for child in run
            if _name(child.tag) in ("t", *BREAKS)
        )
        bold = _find(run, "rPr", "b")
        strong = bold is not None and _attribute(bold, "val") not in ("0", "false")
        if pieces and (pieces[-1][0] == strong or not text.strip()):
            pieces[-1][1] += text
        elif text:
            pieces.append([strong, text])
    text = "".join(
        re.sub(r"^(\s*)(.*?)(\s*)$", r"\1**\2**\3", text, count=1, flags=re.DOTALL)
        if strong and text.strip()
        else text
        for strong, text in pieces
    )
    return re.sub(r"\s+", " ", text).strip()


def _paragraphs(element):
    for child in element:
        if _name(child.tag) == "p":
            yield child
        else:
            yield from _paragraphs(child)


def _table(table):
    """A table; a box, which has only one row or only one column, is its text."""
    rows = []
    for row in table:
        cells = [
            " ".join(filter(None, map(_text, _paragraphs(cell))))
            for cell in row
            if _name(cell.tag) == "tc"
        ]
        if any(cells):
            rows.append(cells)
    if len(rows) < 2 or max(map(len, rows)) == 1:
        return "\n\n".join(cell for row in rows for cell in row if cell)
    lines = [
        " | ".join(cell.replace("|", "/").replace("**", "") for cell in row)
        for row in rows
    ]
    return "\n".join(
        [f"| {lines[0]} |", "|" + " --- |" * len(rows[0])]
        + [f"| {line} |" for line in lines[1:]]
    )


def _join(blocks):
    """The Markdown: the items of a list go together."""
    text, last = "", ""
    for level, block in blocks:
        if level is not None:
            # Four levels are enough to find an article.
            block = f"{'#' * min(level + 1, 4)} {block}"
        together = block.startswith("- ") and last.startswith("- ")
        text += ("\n" if together else "\n\n") + block
        last = block
    return text.strip()
