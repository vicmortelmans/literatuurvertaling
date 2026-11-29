"""Maak een lege boekmap met book.yaml aan."""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import yaml


def slugify(text: str) -> str:
    text = text.lower().replace("à", "a").replace("é", "e").replace("è", "e")
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("title")
    ap.add_argument("--author", required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--files", required=True, help="komma-gescheiden xhtml-bestanden in de epub")
    ap.add_argument("--edition", default="")
    args = ap.parse_args()

    slug = slugify(args.title)
    root = Path(__file__).resolve().parent.parent
    bookdir = root / "books" / slug
    for sub in ("source", "glossary", "work", "qa", "output"):
        (bookdir / sub).mkdir(parents=True, exist_ok=True)

    sections = []
    for i, fname in enumerate([f.strip() for f in args.files.split(",") if f.strip()], start=1):
        sid = f"ch{i:02d}"
        sections.append({
            "id": sid, "kind": "chapter", "files": [fname],
            "title_fr": f"Chapitre {i}", "title_nl": f"Hoofdstuk {i}",
        })
    book = {
        "slug": slug,
        "title_fr": args.title,
        "title_nl": args.title,
        "author": args.author,
        "language_from": "fr",
        "language_to": "nl",
        "source": {"kind": "epub", "url": args.url, "edition": args.edition},
        "sections": sections,
        "translation": {"register": "", "verse": "translate", "latin": "keep"},
        "output": {"css": "book.css", "cover": True},
    }
    (bookdir / "book.yaml").write_text(
        yaml.safe_dump(book, allow_unicode=True, sort_keys=False), encoding="utf-8")
    css = root / "books" / "a-rebours" / "book.css"
    if css.exists():
        (bookdir / "book.css").write_text(css.read_text(encoding="utf-8"), encoding="utf-8")
    (bookdir / "notes.md").write_text("# Vertaalnotities\n\n", encoding="utf-8")
    print(f"Aangemaakt: {bookdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
