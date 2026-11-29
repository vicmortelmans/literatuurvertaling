"""Zet de bron-EPUB om naar chapters.json met stabiele blok-ID's en opmaak.

Opruimregels (gebaseerd op de Wikisource-export):
- paginanummers (span.pagenum) en drop caps (span.lettrine) verwijderen;
- lege alinea's, koppen, inhoudsopgave, figuren en referentielijsten overslaan;
- cursief (<i>), vet (<b>), superscript en small caps (<sc>) behouden;
- verzen (div.poem, div.center) als apart blok met regelstructuur.
"""
from __future__ import annotations

import argparse
import html
import re
import sys
import unicodedata
import zipfile
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString, Tag

from common import ensure_dirs, load_book, read_json, word_count, write_json

DROP_SELECTORS = [
    "span.pagenum", "span.ws-pagenum", "span.lettrine", "span.mw-empty-elt",
    "span.cite-bracket", "sup.mw-ref", "ol.references", "figure", "table",
    "nav", "style", "link", "meta", "h1", "h2", "h3", "h4", "h5", "h6",
    "div.ws-summary", "hr",
]


def classes(el: Tag) -> set[str]:
    cls = el.get("class") or []
    if isinstance(cls, str):
        cls = cls.split()
    return set(cls)


def inline_serialize(el: Tag, newline_br: bool = False) -> str:
    buf: list[str] = []
    for child in el.children:
        if isinstance(child, NavigableString):
            buf.append(html.escape(str(child), quote=False))
        elif isinstance(child, Tag):
            name = child.name.lower()
            cls = classes(child)
            if name in ("script", "style"):
                continue
            if name == "br":
                buf.append("\n" if newline_br else " ")
            elif name in ("i", "em"):
                buf.append("<i>" + inline_serialize(child, newline_br) + "</i>")
            elif name in ("b", "strong"):
                buf.append("<b>" + inline_serialize(child, newline_br) + "</b>")
            elif name == "sup":
                buf.append("<sup>" + inline_serialize(child, newline_br) + "</sup>")
            else:
                buf.append(inline_serialize(child, newline_br))
    return "".join(buf)


def clean_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    for ch in ("\u00ad", "\u200b", "\u200c", "\u200d", "\ufeff"):
        text = text.replace(ch, "")
    text = text.replace("\u00a0", " ").replace("\u202f", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return text.strip()


def is_empty(text: str) -> bool:
    return not re.sub(r"<[^>]+>|\s", "", text)


def poem_lines(poem: Tag) -> list[str]:
    lines = []
    for span in poem.find_all("span"):
        if "mw-poem-indented" in classes(span):
            lines.append(inline_serialize(span))
    if not lines:
        raw = inline_serialize(poem, newline_br=True)
        lines = [ln for ln in raw.splitlines() if ln.strip()]
    return [ln for ln in lines if clean_text(ln)]


def parse_file(path: Path) -> list[dict]:
    soup = BeautifulSoup(path.read_bytes(), "xml")
    body = soup.body
    if body is None:
        return []
    for sel in DROP_SELECTORS:
        for el in body.select(sel):
            el.decompose()
    for el in body.select("div.prp-pages-output"):
        el.unwrap()
    for el in body.select("span.lettrine-lettre, span.sc"):
        el.unwrap()

    blocks: list[dict] = []

    def add(kind: str, text: str, lines: list[str] | None = None):
        text = clean_text(text)
        if kind == "verse":
            lines = [clean_text(ln) for ln in (lines or []) if clean_text(ln)]
            if not lines:
                return
            blocks.append({"type": "verse", "fr": "\n".join(lines), "lines": len(lines)})
            return
        if is_empty(text):
            return
        plain = re.sub(r"<[^>]+>", "", text)
        if re.fullmatch(r"[\s.·]+", plain) and plain.count(".") >= 3:
            blocks.append({"type": "dots", "fr": text})
            return
        blocks.append({"type": kind, "fr": text})

    for el in body.find_all(["p", "div"]):
        cls = classes(el)
        if el.name == "div" and "poem" in cls:
            lines = poem_lines(el)
            add("verse", "\n".join(lines), lines)
            continue
        if el.find_parent("div", class_="poem"):
            continue
        if el.name == "div" and "prp-pages-output" in cls:
            continue
        if el.name == "div" and "center" in cls:
            txt = inline_serialize(el)
            add("verse", txt, [txt])
            continue
        if el.name == "div" and "alinea" in cls:
            add("p", inline_serialize(el))
            continue
        if el.name == "p":
            if el.find_parent("div", class_="alinea"):
                continue
            add("p", inline_serialize(el))

    filtered = []
    for b in blocks:
        txt = re.sub(r"<[^>]+>", "", b["fr"]).strip()
        if re.fullmatch(r"A\s*REBOURS", txt, flags=re.I):
            continue
        if re.fullmatch(r"[IVXLC]+", txt):
            continue
        filtered.append(b)
    return filtered




def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bookdir")
    args = ap.parse_args()
    bookdir, book = load_book(args.bookdir)
    ensure_dirs(bookdir)

    epub = bookdir / "source" / f"{book['slug']}.epub"
    if not epub.exists():
        print(f"Bron ontbreekt: {epub}; draai eerst fetch_source.py", file=sys.stderr)
        return 2

    out_sections = []
    total_words = 0
    with zipfile.ZipFile(epub) as zf:
        names = set(zf.namelist())
        for sec in book["sections"]:
            blocks: list[dict] = []
            for fname in sec["files"]:
                if fname not in names:
                    print(f"Bestand niet in epub: {fname}", file=sys.stderr)
                    return 3
                tmp = bookdir / "source" / "_tmp.xhtml"
                tmp.write_bytes(zf.read(fname))
                try:
                    blocks.extend(parse_file(tmp))
                finally:
                    tmp.unlink(missing_ok=True)
            for i, b in enumerate(blocks, start=1):
                b["id"] = f"{sec['id']}.{i:03d}"
                b["position"] = i
            words = sum(word_count(b["fr"]) for b in blocks)
            total_words += words
            out_sections.append({
                "id": sec["id"],
                "kind": sec.get("kind", "chapter"),
                "title_fr": sec.get("title_fr"),
                "title_nl": sec.get("title_nl"),
                "words": words,
                "blocks": blocks,
            })
            verses = sum(1 for b in blocks if b["type"] == "verse")
            print(f"{sec['id']:8s} {words:6d} woorden  {len(blocks):4d} blokken  {verses:3d} versblokken")

    payload = {
        "book": book["slug"],
        "source": read_json(bookdir / "source" / "metadata.json"),
        "sections": out_sections,
    }
    write_json(bookdir / "source" / "chapters.json", payload)
    print(f"Totaal: {total_words} woorden in {len(out_sections)} secties")
    print(f"Geschreven: {bookdir / 'source' / 'chapters.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
