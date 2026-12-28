"""Build the Word user manuals from the company manual template.

Usage (from the repository root):

    python tools/manuals/build_docx.py <template.docx> <module> [<module> ...]

The template is an existing manual: its cover, header, footer, styles, the
"RUTA" box, tables, lists and figure captions are reused, and its body is
replaced by the content of ``tools/manuals/content/<module>.py``. Screenshots
are read from ``docs/manuales/capturas/<module>/`` and the result is written
to ``docs/manuales/``. Open the file in Word and update the fields (F9) to
refresh the table of contents, or run ``word_export.ps1``.

A content with ``"quick_guide": True`` has no cover nor table of contents: it
starts with a title on the first page.
"""

import importlib.util
import os
import re
import struct
import sys
import tempfile
import zipfile
from datetime import date
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CONTENT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "content")
IMAGE_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
TEXT_WIDTH_EMU = 5943600  # 6.5 in: the text width of the template (9360 dxa)
MAX_HEIGHT_EMU = 6400800  # 7 in

BODY_RPR = (
    '<w:rPr><w:rFonts w:ascii="Calibri" w:cs="Calibri" w:eastAsia="Calibri" '
    'w:hAnsi="Calibri"/><w:b w:val="{b}"/><w:bCs w:val="{b}"/><w:color '
    'w:val="{color}"/><w:sz w:val="22"/><w:szCs w:val="22"/></w:rPr>'
)
CELL_RPR = (
    '<w:rPr>{bold}<w:color w:val="{color}"/><w:sz w:val="19"/>'
    '<w:szCs w:val="19"/></w:rPr>'
)
TEXT_COLOR = "2b3a48"
SPACER = (
    '<w:p><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/>'
    "<w:rPr/></w:pPr></w:p>"
)
TMP_DIR = os.path.join(tempfile.gettempdir(), "odoo_manuals")
LABEL_COLOR = "133453"


# ---------------------------------------------------------------- helpers
def runs(text, cell=False):
    """Return the runs of a text; **label** is a bold UI label."""
    out = []
    for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
        if not part:
            continue
        bold = i % 2 == 1
        if cell:
            rpr = CELL_RPR.format(
                bold='<w:b w:val="1"/><w:bCs w:val="1"/>' if bold else "",
                color=LABEL_COLOR if bold else "2b3a47",
            )
        else:
            rpr = BODY_RPR.format(
                b=1 if bold else 0, color=LABEL_COLOR if bold else TEXT_COLOR
            )
        out.append(f'<w:r>{rpr}<w:t xml:space="preserve">{escape(part)}</w:t></w:r>')
    return "".join(out)


def replace_runs(paragraph, new_runs):
    """Replace every run of a paragraph, keeping its properties."""
    start = paragraph.index("</w:pPr>") + len("</w:pPr>")
    end = paragraph.rindex("</w:p>")
    return paragraph[:start] + new_runs + paragraph[end:]


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    return struct.unpack(">II", head[16:24])


def trim_bottom(path, margin=24):
    """Return a copy of a screenshot without its empty bottom area.

    The rows at the bottom that only show the background colour of the page
    are cut, so a short list does not take half a page. Needs Pillow; without
    it the screenshot is used as is.
    """
    try:
        from PIL import Image
    except ImportError:
        return path
    image = Image.open(path).convert("RGB")
    width, height = image.size
    background = image.getpixel((width // 2, height - 1))
    pixels = image.load()
    bottom = height
    for y in range(height - 1, 0, -1):
        row = {pixels[x, y] for x in range(0, width, 4)}
        if any(
            sum(abs(a - b) for a, b in zip(px, background, strict=True)) > 12
            for px in row
        ):
            break
        bottom = y
    bottom = min(height, bottom + margin)
    if bottom >= height - margin:
        return path
    out = os.path.join(
        TMP_DIR, os.path.basename(os.path.dirname(path)) + "_" + os.path.basename(path)
    )
    os.makedirs(TMP_DIR, exist_ok=True)
    image.crop((0, 0, width, bottom)).save(out)
    return out


def split_body(document):
    body = document[document.index("<w:body>") + 8 : document.index("</w:body>")]
    elements = re.findall(
        r"(<w:p[ >].*?</w:p>|<w:p/>|<w:tbl>.*?</w:tbl>|<w:sectPr.*?</w:sectPr>)",
        body,
        re.S,
    )
    if "".join(elements) != body:
        raise ValueError("Unexpected structure in the template body")
    return elements


def text_of(element):
    return "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", element))


def load_content(module):
    spec = importlib.util.spec_from_file_location(
        module, os.path.join(CONTENT_DIR, f"{module}.py")
    )
    content = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(content)
    return content.MANUAL


# ---------------------------------------------------------------- builder
class Builder:
    def __init__(self, template_path, module):
        self.module = module
        self.manual = load_content(module)
        with zipfile.ZipFile(template_path) as z:
            self.files = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
        self.document = self.files["word/document.xml"].decode("utf-8")
        self.elements = split_body(self.document)
        self._find_examples()
        self.images = []  # (rel id, media name, source path)
        self.numbering = self.files["word/numbering.xml"].decode("utf-8")
        self.next_num_id = (
            max(map(int, re.findall(r'<w:num w:numId="(\d+)"', self.numbering))) + 1
        )
        self.h1 = 0
        self.figure = 0
        self.last_num_id = None

    def _find_examples(self):
        ex = {}
        for i, e in enumerate(self.elements):
            t = text_of(e)
            if "h1" not in ex and 'w:val="Heading1"' in e:
                ex["h1"] = e
            if "h2" not in ex and 'w:val="Heading2"' in e:
                ex["h2"] = e
            if "img" not in ex and "<w:drawing>" in e:
                ex["img"] = e
            if "caption" not in ex and t.startswith("Figura "):
                ex["caption"] = e
            if "ruta" not in ex and e.startswith("<w:tbl>") and t.startswith("RUTA"):
                ex["ruta"] = e
            if "bullet" not in ex and re.search(r'<w:numId w:val="13"/>', e):
                ex["bullet"] = e
            if "table" not in ex and e.startswith("<w:tbl>") and e.count("<w:tr>") > 2:
                ex["table"] = e
            if "toc_break" not in ex and '<w:br w:type="page"/>' in e:
                ex["toc_break"] = i
        missing = {
            "h1",
            "h2",
            "img",
            "caption",
            "ruta",
            "bullet",
            "table",
            "toc_break",
        } - set(ex)
        if missing:
            raise ValueError(f"Template elements not found: {missing}")
        self.ex = ex
        bullet_num = re.search(r'<w:numId w:val="(\d+)"/>', ex["bullet"]).group(1)
        self.bullet_num_id = bullet_num

    # ---------------------------------------------------- elements
    def paragraph(self, text):
        return f"<w:p><w:pPr><w:rPr/></w:pPr>{runs(text)}</w:p>"

    def heading1(self, title):
        self.h1 += 1
        return re.sub(
            r'(<w:t xml:space="preserve">)\d+\.  (</w:t></w:r><w:r><w:rPr/><w:t xml:space="preserve">)[^<]*',
            rf"\g<1>{self.h1}.  \g<2>{escape(title)}",
            self.ex["h1"],
            count=1,
        )

    def heading2(self, title):
        return replace_runs(
            self.ex["h2"],
            f'<w:r><w:rPr/><w:t xml:space="preserve">{escape(title)}</w:t></w:r>',
        )

    def list_items(self, items, numbered, options=None):
        if numbered and (options or {}).get("continue") and self.last_num_id:
            num_id = self.last_num_id
        elif numbered:
            num_id = str(self.next_num_id)
            self.next_num_id += 1
            abstract = re.search(
                rf'<w:num w:numId="{self.decimal_num_id()}"[^>]*><w:abstractNumId w:val="(\d+)"/>',
                self.numbering,
            ).group(1)
            self.numbering = self.numbering.replace(
                "</w:numbering>",
                f'<w:num w:numId="{num_id}"><w:abstractNumId w:val="{abstract}"/>'
                '<w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/>'
                "</w:lvlOverride></w:num></w:numbering>",
            )
        else:
            num_id = self.bullet_num_id
        if numbered:
            self.last_num_id = num_id
        out = []
        for item in items:
            p = re.sub(
                r'<w:numId w:val="\d+"/>',
                f'<w:numId w:val="{num_id}"/>',
                self.ex["bullet"],
            )
            out.append(replace_runs(p, runs(item)))
        return "".join(out)

    def decimal_num_id(self):
        for num_id, abstract in re.findall(
            r'<w:num w:numId="(\d+)"[^>]*><w:abstractNumId w:val="(\d+)"/>',
            self.numbering,
        ):
            block = re.search(
                rf'<w:abstractNum [^>]*w:abstractNumId="{abstract}".*?</w:abstractNum>',
                self.numbering,
                re.S,
            )
            if block and re.search(
                r'<w:lvl w:ilvl="0".*?numFmt w:val="decimal"', block.group(0), re.S
            ):
                return num_id
        raise ValueError("No decimal list in the template")

    def ruta(self, path):
        sep_rpr = (
            '<w:rPr><w:b w:val="1"/><w:bCs w:val="1"/><w:color w:val="1b8a94"/></w:rPr>'
        )
        part_rpr = (
            '<w:rPr><w:b w:val="1"/><w:bCs w:val="1"/><w:color w:val="133453"/></w:rPr>'
        )
        new = f'<w:r>{sep_rpr}<w:t xml:space="preserve">  ›  </w:t></w:r>'.join(
            f'<w:r>{part_rpr}<w:t xml:space="preserve">{escape(p)}</w:t></w:r>'
            for p in path
        )
        table = self.ex["ruta"]
        cells = list(re.finditer(r"<w:tc>.*?</w:tc>", table, re.S))
        cell = cells[1].group(0)
        para = re.search(r"<w:p[ >].*?</w:p>", cell, re.S).group(0)
        new_cell = cell.replace(para, replace_runs(para, new))
        return table[: cells[1].start()] + new_cell + table[cells[1].end() :] + SPACER

    def table(self, headers, rows, widths):
        if sum(widths) != 9360:
            raise ValueError(f"Table widths must add up to 9360: {widths}")
        tbl = self.ex["table"]
        trs = re.findall(r"<w:tr>.*?</w:tr>", tbl, re.S)
        head_tc = re.search(r"<w:tc>.*?</w:tc>", trs[0], re.S).group(0)
        body_tc = re.search(r"<w:tc>.*?</w:tc>", trs[1], re.S).group(0)
        head_tr_open = trs[0][: trs[0].index("<w:tc>")]
        body_tr_open = trs[1][: trs[1].index("<w:tc>")]

        def cell(template, width, text, header):
            c = re.sub(r'<w:tcW w:w="\d+"', f'<w:tcW w:w="{width}"', template)
            para = re.search(r"<w:p[ >].*?</w:p>", c, re.S).group(0)
            if header:
                new = (
                    '<w:r><w:rPr><w:b w:val="1"/><w:bCs w:val="1"/><w:color w:val="ffffff"/>'
                    '<w:sz w:val="18"/><w:szCs w:val="18"/></w:rPr><w:t xml:space="preserve">'
                    f"{escape(text)}</w:t></w:r>"
                )
            else:
                new = runs(text, cell=True)
            return c.replace(para, replace_runs(para, new))

        grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)
        head = tbl[: tbl.index("<w:tblGrid>")] + f"<w:tblGrid>{grid}</w:tblGrid>"
        out = [head, head_tr_open]
        out += [cell(head_tc, w, h, True) for w, h in zip(widths, headers, strict=True)]
        out.append("</w:tr>")
        for row in rows:
            out.append(body_tr_open)
            out += [
                cell(body_tc, w, t, False) for w, t in zip(widths, row, strict=True)
            ]
            out.append("</w:tr>")
        out.append("</w:tbl>")
        # An empty paragraph after a table, as in the template.
        return "".join(out) + SPACER

    def image(self, filename, caption, scale=1.0):
        path = trim_bottom(
            os.path.join(ROOT, "docs", "manuales", "capturas", self.module, filename)
        )
        width, height = png_size(path)
        cx = TEXT_WIDTH_EMU
        cy = int(cx * height / width)
        if cy > MAX_HEIGHT_EMU:
            cx, cy = int(MAX_HEIGHT_EMU * width / height), MAX_HEIGHT_EMU
        cx, cy = int(cx * scale), int(cy * scale)
        self.figure += 1
        rel_id = f"rIdManual{self.figure}"
        media = f"manual_{self.module}_{self.figure:02d}.png"
        self.images.append((rel_id, media, path))
        drawing = self.ex["img"]
        drawing = re.sub(
            r'<wp:extent cx="\d+" cy="\d+"/>',
            f'<wp:extent cx="{cx}" cy="{cy}"/>',
            drawing,
        )
        drawing = re.sub(
            r'<a:ext cx="\d+" cy="\d+"/>', f'<a:ext cx="{cx}" cy="{cy}"/>', drawing
        )
        drawing = re.sub(
            r'<wp:docPr id="\d+" name="[^"]*"/>',
            f'<wp:docPr id="{1000 + self.figure}" name="Figura {self.figure}"/>',
            drawing,
        )
        drawing = re.sub(
            r'<pic:cNvPr id="\d+" name="[^"]*"/>',
            f'<pic:cNvPr id="0" name="{media}"/>',
            drawing,
        )
        drawing = re.sub(r'r:embed="[^"]+"', f'r:embed="{rel_id}"', drawing)
        cap = self.ex["caption"]
        cap = re.sub(
            r'(<w:fldChar w:fldCharType="separate"/></w:r><w:r[^>]*><w:rPr>.*?</w:rPr><w:t xml:space="preserve">)\d+',
            rf"\g<1>{self.figure}",
            cap,
            count=1,
            flags=re.S,
        )
        cap = re.sub(
            r'(<w:i w:val="1"/>.*?<w:t xml:space="preserve">)[^<]*',
            lambda m: m.group(1) + escape(caption),
            cap,
            count=1,
            flags=re.S,
        )
        return drawing + cap

    def faq(self, question, answer):
        return (
            "<w:p><w:pPr><w:rPr/></w:pPr>"
            + runs(f"**{question}**")
            + runs(f" {answer}")
            + "</w:p>"
        )

    # ---------------------------------------------------- document
    def body(self):
        out = []
        for block in self.manual["blocks"]:
            kind, *args = block
            out.append(
                {
                    "h1": self.heading1,
                    "h2": self.heading2,
                    "p": self.paragraph,
                    "bullets": lambda items: self.list_items(items, False),
                    "steps": lambda items, options=None: self.list_items(
                        items, True, options
                    ),
                    "ruta": self.ruta,
                    "table": self.table,
                    "img": self.image,
                    "faq": self.faq,
                    "pagebreak": lambda: '<w:p><w:r><w:br w:type="page"/></w:r></w:p>',
                }[kind](*args)
            )
        return "".join(out)

    def quick_title(self):
        def line(text, size, color, after):
            rpr = (
                '<w:rPr><w:rFonts w:ascii="Calibri" w:cs="Calibri" w:hAnsi="Calibri"/>'
                f'<w:b w:val="1"/><w:color w:val="{color}"/><w:sz w:val="{size}"/></w:rPr>'
            )
            return (
                f'<w:p><w:pPr><w:spacing w:before="0" w:after="{after}"/></w:pPr>'
                f'<w:r>{rpr}<w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'
            )

        return line(self.manual["title"], 40, LABEL_COLOR, 0) + line(
            self.manual["subtitle"], 22, "1b8a94", 80
        )

    def cover(self):
        if self.manual.get("quick_guide"):
            return self.quick_title()
        cover = "".join(self.elements[: self.ex["toc_break"] + 1])
        texts = [text_of(e) for e in self.elements[:4]]
        title_old, subtitle_old = texts[2], texts[3]
        cover = cover.replace(
            f">{escape(title_old)}<", f">{escape(self.manual['title'].upper())}<", 1
        )
        cover = cover.replace(
            f">{escape(subtitle_old)}<", f">{escape(self.manual['subtitle'])}<", 1
        )
        cover = re.sub(
            r">\d{2}/\d{2}/\d{4}<", f">{date.today():%d/%m/%Y}<", cover, count=1
        )
        cover = re.sub(
            r"(VERSI.N</w:t>.*?<w:t xml:space=\"preserve\">)[^<]*",
            lambda m: m.group(1) + self.manual.get("version", "1.0"),
            cover,
            count=1,
            flags=re.S,
        )
        return cover

    def header(self):
        header = self.files["word/header1.xml"].decode("utf-8")
        # "MANUAL DE USUARIO   |   <number> · <title>": keep the first part.
        texts = re.findall(r'<w:t xml:space="preserve">([^<]*)</w:t>', header)
        target = [t for t in texts if "MANUAL" not in t and t.strip() not in ("", "|")]
        if not target:
            raise ValueError("Header title not found")
        new = self.manual["header"]
        header = header.replace(
            f'preserve">{target[-1]}<', f'preserve">{escape(new)}<', 1
        )
        for t in target[:-1]:
            header = header.replace(f'preserve">{t}<', 'preserve"><', 1)
        if self.manual.get("quick_guide"):
            header = header.replace(">MANUAL DE USUARIO<", ">GUÍA RÁPIDA<", 1)
        return header.encode("utf-8")

    def footer(self):
        footer = self.files["word/footer1.xml"].decode("utf-8")
        if self.manual.get("quick_guide"):
            footer = footer.replace("Manual de usuario", "Guía rápida", 1)
        return footer.encode("utf-8")

    def build(self, out_path):
        body = self.cover() + self.body() + self.elements[-1]
        doc = self.document
        doc = doc[: doc.index("<w:body>") + 8] + body + doc[doc.index("</w:body>") :]
        files = dict(self.files)
        files["word/document.xml"] = doc.encode("utf-8")
        files["word/header1.xml"] = self.header()
        files["word/footer1.xml"] = self.footer()
        files["word/numbering.xml"] = self.numbering.encode("utf-8")
        # Relationships: drop the template images of the body, add ours.
        rels = files["word/_rels/document.xml.rels"].decode("utf-8")
        old = re.findall(
            rf'<Relationship Id="[^"]+" Type="{IMAGE_REL}" Target="([^"]+)"/>', rels
        )
        rels = re.sub(
            rf'<Relationship Id="[^"]+" Type="{IMAGE_REL}" Target="[^"]+"/>', "", rels
        )
        header_media = set(
            re.findall(
                r'Target="(media/[^"]+)"',
                files.get("word/_rels/header1.xml.rels", b"").decode(),
            )
        )
        for target in old:
            if target not in header_media:
                files.pop(f"word/{target}", None)
        new_rels = "".join(
            f'<Relationship Id="{rid}" Type="{IMAGE_REL}" Target="media/{media}"/>'
            for rid, media, _p in self.images
        )
        rels = rels.replace("</Relationships>", new_rels + "</Relationships>")
        files["word/_rels/document.xml.rels"] = rels.encode("utf-8")
        for _rid, media, path in self.images:
            with open(path, "rb") as f:
                files[f"word/media/{media}"] = f.read()
        ctypes = files["[Content_Types].xml"].decode("utf-8")
        if 'Extension="png"' not in ctypes:
            ctypes = ctypes.replace(
                "<Default ",
                '<Default Extension="png" ContentType="image/png"/><Default ',
                1,
            )
            files["[Content_Types].xml"] = ctypes.encode("utf-8")
        # Document title in the properties.
        if "docProps/core.xml" in files:
            core = files["docProps/core.xml"].decode("utf-8")
            core = re.sub(
                r"<dc:title>[^<]*</dc:title>",
                f"<dc:title>{escape(self.manual['title'])}</dc:title>",
                core,
            )
            files["docProps/core.xml"] = core.encode("utf-8")
        order = ["[Content_Types].xml"] + [
            n for n in files if n != "[Content_Types].xml"
        ]
        with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
            for name in order:
                z.writestr(name, files[name])
        print("written", out_path, "figures:", self.figure, "sections:", self.h1)


def main():
    template, modules = sys.argv[1], sys.argv[2:]
    for module in modules:
        builder = Builder(template, module)
        out = os.path.join(ROOT, "docs", "manuales", builder.manual["filename"])
        builder.build(out)


if __name__ == "__main__":
    main()
