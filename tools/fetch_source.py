"""Download de bron-EPUB en leg herkomst + checksum vast."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import requests

from common import ensure_dirs, load_book, now_iso, sha256_file, write_json


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bookdir")
    ap.add_argument("--force", action="store_true", help="opnieuw downloaden")
    args = ap.parse_args()

    bookdir, book = load_book(args.bookdir)
    ensure_dirs(bookdir)
    src = book.get("source") or {}
    url = src.get("url")
    if not url:
        print("Geen source.url in book.yaml", file=sys.stderr)
        return 2

    target = bookdir / "source" / f"{book['slug']}.epub"
    if target.exists() and not args.force:
        print(f"Bron bestaat al: {target} ({target.stat().st_size} bytes)")
    else:
        print(f"Downloaden: {url}")
        resp = requests.get(
            url,
            timeout=180,
            headers={"User-Agent": "literatuurvertaling/0.1 (eigen vertaalpijplijn)"},
        )
        resp.raise_for_status()
        if len(resp.content) < 10_000:
            print("Verdachte kleine download; afgebroken.", file=sys.stderr)
            return 3
        target.write_bytes(resp.content)
        print(f"Opgeslagen: {target} ({len(resp.content)} bytes)")

    digest = sha256_file(target)
    meta_path = bookdir / "source" / "metadata.json"
    old = {}
    if meta_path.exists():
        import json

        old = json.loads(meta_path.read_text(encoding="utf-8"))
    meta = {
        "url": url,
        "edition": src.get("edition"),
        "retrieved": src.get("retrieved") or now_iso(),
        "downloaded_at": now_iso(),
        "bytes": target.stat().st_size,
        "sha256": digest,
        "previously": old.get("sha256") if old else None,
    }
    write_json(meta_path, meta)
    print(f"sha256: {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
