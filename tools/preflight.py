"""Controleer of alles klaar is voor de (proef)vertaling."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import requests

from common import ROOT, load_book, load_env, load_models, read_json
from work import load_glossary


def main() -> int:
    load_env()
    bookdir, book = load_book(ROOT / "books" / "a-rebours")
    data = read_json(bookdir / "source" / "chapters.json")
    cfg = load_models()
    ok = True

    print("Bron en structuur")
    total = sum(s["words"] for s in data["sections"])
    print(f"  {len(data['sections'])} secties, {total} woorden")
    print(f"  sha256 {data['source']['sha256'][:16]}…")

    print("Glossary")
    glossary = load_glossary(bookdir)
    fixed = sum(1 for g in glossary if g["status"] == "fixed")
    print(f"  {len(glossary)} termen ({fixed} vast, {len(glossary) - fixed} keep/review)")

    print("Modellen")
    for profile, models in {**{"default": cfg["default"]}, **cfg.get("profiles", {})}.items():
        print(f"  {profile}: " + ", ".join(f"{k}={v}" for k, v in models.items()))

    print("API-toegang")
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if key:
        print(f"  OPENROUTER_API_KEY aanwezig ({len(key)} tekens)")
        try:
            resp = requests.get("https://openrouter.ai/api/v1/models", timeout=20)
            available = {m["id"] for m in resp.json().get("data", [])}
            for model in {v for models in cfg.get("profiles", {}).values() for v in models.values()}:
                status = "ok" if model in available else "NIET GEVONDEN"
                print(f"  {model}: {status}")
                ok = ok and model in available
        except Exception as exc:
            print(f"  kon modellenlijst niet ophalen: {exc}")
    else:
        print("  OPENROUTER_API_KEY ontbreekt — zet hem in .env (chmod 600)")
        ok = False

    print("EPUB-validatie")
    jar = ROOT / "tools" / "epubcheck-4.2.6" / "epubcheck.jar"
    print(f"  epubcheck: {'aanwezig' if jar.exists() else 'ontbreekt'}")
    print(f"  java: {'aanwezig' if shutil.which('java') else 'ontbreekt'}")

    print("Voortgang")
    for section in data["sections"]:
        path = bookdir / "work" / f"{section['id']}.json"
        if not path.exists():
            continue
        work = read_json(path)
        done = sum(1 for b in work["blocks"] if b["status"] == "applied")
        total_b = sum(1 for b in work["blocks"] if b["type"] != "dots")
        print(f"  {section['id']}: {done}/{total_b}")

    print("\nKlaar voor de proef." if ok else "\nNog niet klaar: zie de meldingen hierboven.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
