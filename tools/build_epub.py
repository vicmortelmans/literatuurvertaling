"""Bouw EPUB 3 (en een Markdown-leeseditie) uit de werkbestanden."""
from __future__ import annotations

import argparse
import html
import re
import shutil
import subprocess
import uuid
import zipfile
from datetime import date
from pathlib import Path

from lxml import etree

from common import load_book, read_json, write_json
from work import init_work

TOOLS_DIR = Path(__file__).resolve().parent

XHTML_HEAD = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="nl" lang="nl">
<head>
<meta charset="utf-8"/>
<title>{title}</title>
<link rel="stylesheet" type="text/css" href="book.css"/>
</head>
<body>
{body}
</body>
</html>
"""


def sanitize(text: str) -> str:
    text = text or ""
    text = re.sub(r"<(?!/?(?:i|b|sup)\b)[^>]*>", "", text)
    text = html.unescape(text)
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    for tag in ("i", "b", "sup"):
        text = text.replace(f"&lt;{tag}&gt;", f"<{tag}>").replace(f"&lt;/{tag}&gt;", f"</{tag}>")
    return text.strip()


def block_xhtml(block: dict, first: bool = False) -> str:
    text = sanitize(block.get("nl2") or block.get("nl1") or block["fr"])
    if block["type"] == "dots":
        return f'<p class="dots">{html.escape(text)}</p>'
    if block["type"] == "verse":
        lines = [ln for ln in text.splitlines() if ln.strip()]
        inner = "\n".join(f"<p>{ln}</p>" for ln in lines)
        return f'<div class="verse">\n{inner}\n</div>'
    cls = ' class="first"' if first else ""
    return f"<p{cls}>{text}</p>"


def section_xhtml(section: dict, work: dict) -> str:
    body = [f"<h2>{html.escape(section.get('title_nl') or section['id'])}</h2>"]
    first = True
    for block in work["blocks"]:
        if block["status"] == "skipped" and block["type"] != "dots":
            continue
        if not (block.get("nl2") or block.get("nl1")):
            continue
        body.append(block_xhtml(block, first))
        first = False
    return XHTML_HEAD.format(title=html.escape(section.get("title_nl") or section["id"]),
                             body="\n".join(body))


def section_markdown(section: dict, work: dict) -> str:
    out = [f"## {section.get('title_nl') or section['id']}\n"]
    for block in work["blocks"]:
        text = block.get("nl2") or block.get("nl1")
        if not text:
            continue
        text = re.sub(r"<i>(.*?)</i>", r"*\1*", text)
        text = re.sub(r"<b>(.*?)</b>", r"**\1**", text)
        text = re.sub(r"<sup>(.*?)</sup>", r"^\1", text)
        out.append(text + "\n")
    return "\n".join(out)


def titlepage(book: dict) -> str:
    epi = book.get("epigraph") or {}
    body = [
        '<div class="titlepage">',
        f'<p class="author">{html.escape(book["author"])}</p>',
        f'<p class="title">{html.escape(book["title_nl"])}</p>',
        f'<p class="subtitle">Naar <i>{html.escape(book["title_fr"])}</i> ({book.get("year", "")})</p>',
        '<p class="imprint">Vertaling uit het Frans</p>',
        "</div>",
    ]
    if epi.get("text_fr"):
        body += [
            '<div class="epigraph">',
            f'<p>{html.escape(epi.get("text_nl") or epi["text_fr"])}</p>',
            f'<p class="attribution">{html.escape(epi.get("attribution_nl") or epi.get("attribution_fr", ""))}</p>',
            "</div>",
        ]
    return XHTML_HEAD.format(title="Titelpagina", body="\n".join(body))


def colophon(book: dict, models: str) -> str:
    src = book.get("source") or {}
    body = [
        '<div class="colophon">',
        "<h2>Verantwoording</h2>",
        f"<p>Deze vertaling is gemaakt uit het Franse origineel <i>{html.escape(book['title_fr'])}</i> "
        f"van {html.escape(book['author'])} ({book.get('year', '')}).</p>",
        f"<p>Gebruikte brontekst: {html.escape(src.get('edition', 'Wikisource'))}, "
        f"Franse Wikisource. De brontekst is in het publieke domein.</p>",
        f"<p>Vertaling volgens een driefasig proces (eerste vertaling, revisie, verwerking) "
        f"met de volgende modellen: {html.escape(models)}. "
        f"De tekst is automatisch gecontroleerd op weglatingen, opmaak, getallen en terminologie; "
        f"een menselijke eindredactie wordt aanbevolen.</p>",
        f"<p>De epigraaf is van Ruusbroec; de bron drukt haar in Franse vertaling af.</p>",
        f"<p>Deze uitgave: {date.today().isoformat()}.</p>",
        "</div>",
    ]
    return XHTML_HEAD.format(title="Verantwoording", body="\n".join(body))


def nav_xhtml(book: dict, sections: list[dict]) -> str:
    items = "\n".join(
        f'<li><a href="{s["file"]}">{html.escape(s.get("title_nl") or s["id"])}</a></li>'
        for s in sections
    )
    body = (
        '<nav epub:type="toc" id="toc"><h1>Inhoud</h1>\n<ol>\n'
        '<li><a href="titlepage.xhtml">Titelpagina</a></li>\n'
        + items
        + '\n<li><a href="colophon.xhtml">Verantwoording</a></li>\n</ol></nav>'
    )
    return XHTML_HEAD.format(title="Inhoud", body=body)


def ncx(book: dict, sections: list[dict]) -> str:
    points = []
    for i, s in enumerate(sections, start=1):
        points.append(
            f'<navPoint id="n{i}" playOrder="{i}"><navLabel><text>'
            f'{html.escape(s.get("title_nl") or s["id"])}</text></navLabel>'
            f'<content src="{s["file"]}"/></navPoint>'
        )
    return f"""<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
<head><meta name="dtb:uid" content="{book['identifier']}"/></head>
<docTitle><text>{html.escape(book['title_nl'])}</text></docTitle>
<navMap>{''.join(points)}</navMap>
</ncx>
"""


def cover_png(book: dict, target: Path) -> bool:
    if shutil.which("convert") is None:
        return False
    title = book["title_nl"]
    author = book["author"]
    cmd = [
        "convert", "-size", "1200x1800", "xc:#141414",
        "-fill", "#e8e2d4", "-font", "DejaVu-Serif", "-pointsize", "120",
        "-gravity", "center", "-annotate", "+0-180", title,
        "-pointsize", "48", "-fill", "#b9b0a0", "-annotate", "+0+120", author,
        "-pointsize", "28", "-annotate", "+0+760", "VERTALING",
        str(target),
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=60)
        return target.exists()
    except Exception:
        return False



def opf(book: dict, sections: list[dict], has_cover: bool) -> str:
    items = [
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        '<item id="css" href="book.css" media-type="text/css"/>',
        '<item id="titlepage" href="titlepage.xhtml" media-type="application/xhtml+xml"/>',
        '<item id="colophon" href="colophon.xhtml" media-type="application/xhtml+xml"/>',
    ]
    if has_cover:
        items.append('<item id="cover-image" href="cover.png" media-type="image/png" properties="cover-image"/>')
    for s in sections:
        items.append(f'<item id="{s["id"]}" href="{s["file"]}" media-type="application/xhtml+xml"/>')
    spine = ['<itemref idref="titlepage"/>'] + [f'<itemref idref="{s["id"]}"/>' for s in sections]
    spine.append('<itemref idref="colophon"/>')
    modified = date.today().isoformat() + "T00:00:00Z"
    return f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" xml:lang="nl">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="bookid">{book['identifier']}</dc:identifier>
<dc:title>{html.escape(book['title_nl'])}</dc:title>
<dc:creator id="author">{html.escape(book['author'])}</dc:creator>
<meta refines="#author" property="role" scheme="marc:relators">aut</meta>
<dc:language>nl</dc:language>
<dc:source>{html.escape((book.get('source') or {}).get('url', ''))}</dc:source>
<dc:rights>{html.escape(book.get('rights_source', ''))}</dc:rights>
<dc:date>{date.today().isoformat()}</dc:date>
<meta property="dcterms:modified">{modified}</meta>
</metadata>
<manifest>
{chr(10).join(items)}
</manifest>
<spine toc="ncx">
{chr(10).join(spine)}
</spine>
</package>
"""



def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bookdir")
    ap.add_argument("--tag", default="")
    ap.add_argument("--section", action="append", default=[])
    ap.add_argument("--no-cover", action="store_true")
    ap.add_argument("--allow-incomplete", action="store_true")
    args = ap.parse_args()

    bookdir, book = load_book(args.bookdir)
    data = read_json(bookdir / "source" / "chapters.json")
    outdir = bookdir / "output"
    builddir = outdir / "build"
    if builddir.exists():
        shutil.rmtree(builddir)
    builddir.mkdir(parents=True)

    selected = []
    models = set()
    for section in data["sections"]:
        if args.section and section["id"] not in args.section:
            continue
        work = init_work(bookdir, section, tag=args.tag)
        applied = [b for b in work["blocks"] if b["status"] == "applied"]
        if not applied:
            print(f"  overslaan {section['id']}: nog geen vertaling")
            continue
        expected = len([b for b in work["blocks"] if b["type"] != "dots"])
        if len(applied) != expected and not args.allow_incomplete:
            print(f"  waarschuwing: {section['id']} is niet volledig vertaald ({len(applied)}/{expected})")
        meta = work.get("meta", {})
        for stage in ("translate", "revise", "apply"):
            if meta.get(stage, {}).get("model"):
                models.add(meta[stage]["model"])
        fname = f"{section['id']}.xhtml"
        content = section_xhtml(section, work)
        etree.fromstring(content.encode("utf-8"))
        (builddir / fname).write_text(content, encoding="utf-8")
        selected.append({"id": section["id"], "file": fname,
                         "title_nl": section.get("title_nl")})

    if not selected:
        print("Niets te bouwen.", file=sys.stderr)
        return 2

    identifier = "urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, f"literatuurvertaling:{book['slug']}"))
    book["identifier"] = identifier

    css_name = book.get("output", {}).get("css") or "book.css"
    shutil.copy(bookdir / css_name, builddir / "book.css")
    (builddir / "titlepage.xhtml").write_text(titlepage(book), encoding="utf-8")
    (builddir / "colophon.xhtml").write_text(
        colophon(book, ", ".join(sorted(models)) or "onbekend"), encoding="utf-8")
    (builddir / "nav.xhtml").write_text(nav_xhtml(book, selected), encoding="utf-8")
    (builddir / "toc.ncx").write_text(ncx(book, selected), encoding="utf-8")

    has_cover = False
    if book.get("output", {}).get("cover", True) and not args.no_cover:
        has_cover = cover_png(book, builddir / "cover.png")

    (builddir / "content.opf").write_text(opf(book, selected, has_cover), encoding="utf-8")
    (builddir / "META-INF").mkdir()
    (builddir / "META-INF" / "container.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
        '<rootfiles><rootfile full-path="content.opf" '
        'media-type="application/oebps-package+xml"/></rootfiles></container>\n',
        encoding="utf-8")
    for xhtml in builddir.glob("*.xhtml"):
        etree.fromstring(xhtml.read_bytes())

    suffix = f"-{args.tag}" if args.tag else ""
    target = outdir / f"{book['slug']}-nl{suffix}.epub"
    if target.exists():
        target.unlink()
    with zipfile.ZipFile(target, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        for path in sorted(builddir.rglob("*")):
            if path.is_file():
                arc = path.relative_to(builddir).as_posix()
                zf.write(path, arc, compress_type=zipfile.ZIP_DEFLATED)
    print(f"EPUB: {target} ({target.stat().st_size} bytes, {len(selected)} secties)")

    md = [f"# {book['title_nl']}\n", f"{book['author']} — naar *{book['title_fr']}*\n"]
    if (book.get("epigraph") or {}).get("text_fr"):
        md.append(f"> {book['epigraph'].get('text_nl') or book['epigraph']['text_fr']}\n")
    ids = {s["id"] for s in selected}
    for section in data["sections"]:
        if section["id"] not in ids:
            continue
        work = init_work(bookdir, section, tag=args.tag)
        md.append(section_markdown(section, work))
    mdpath = outdir / f"{book['slug']}-nl{suffix}.md"
    mdpath.write_text("\n".join(md), encoding="utf-8")
    print(f"Markdown: {mdpath}")

    jar = TOOLS_DIR / "epubcheck-4.2.6" / "epubcheck.jar"
    if shutil.which("epubcheck"):
        result = subprocess.run(["epubcheck", str(target)], capture_output=True, text=True)
    elif jar.exists() and shutil.which("java"):
        result = subprocess.run(["java", "-jar", str(jar), str(target)], capture_output=True, text=True)
    else:
        result = None
    if result is not None:
        print(result.stdout[-3000:])
        if result.returncode != 0:
            print(result.stderr[-1000:])
    else:
        print("epubcheck niet gevonden; XML-structuur is wel gevalideerd.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

