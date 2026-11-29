"""Automatische kwaliteitscontrole per sectie."""
from __future__ import annotations

import argparse
import json
import re
from difflib import SequenceMatcher
from pathlib import Path

from common import inline_balance_ok, load_book, read_json, word_count, write_json
from work import init_work, load_glossary

FR_STOP = {"le", "la", "les", "des", "une", "est", "dans", "pour", "que", "qui",
           "avec", "sur", "pas", "plus", "au", "aux", "du", "il", "elle", "nous",
           "vous", "ils", "elles", "ce", "cette", "ces", "son", "sa", "ses"}
NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")


def plain(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text or "")
    return re.sub(r"\s+", " ", text).strip()


def check_block(block: dict, glossary: list[dict]) -> list[str]:
    issues: list[str] = []
    fr, nl = block.get("fr", ""), block.get("nl2") or block.get("nl1") or ""
    if not nl:
        return []
    if not inline_balance_ok(nl):
        issues.append("opmaak niet gebalanceerd")
    fw, nw = word_count(fr), word_count(nl)
    if fw >= 8:
        ratio = nw / fw
        if ratio < 0.55 or ratio > 1.65:
            issues.append(f"lengteverhouding {ratio:.2f}")
    if block["type"] == "verse" and block.get("lines"):
        n = len([ln for ln in nl.splitlines() if ln.strip()])
        if n != block["lines"]:
            issues.append(f"versregels {n}/{block['lines']}")
    for num in NUM_RE.findall(plain(fr)):
        if num not in plain(nl):
            issues.append(f"getal ontbreekt: {num}")
    frp, nlp = plain(fr), plain(nl)
    hits = {w for w in re.findall(r"[A-Za-zÀ-ÿ]+", nlp.lower()) if w in FR_STOP}
    if len(hits) >= 4 and len(nlp) > 120:
        issues.append("mogelijk onvertaald Frans: " + ", ".join(sorted(hits)[:5]))
    if len(frp) > 80:
        ratio = SequenceMatcher(None, frp.lower(), nlp.lower()).ratio()
        if ratio > 0.9:
            issues.append(f"bijna identiek aan bron ({ratio:.2f})")
    for entry in glossary:
        if entry["status"] != "fixed" or not entry["nl"]:
            continue
        pattern = re.escape(entry["fr"]).replace(r"\ ", r"\s+")
        if re.search(rf"(?<![\w-]){pattern}(?![\w-])", frp, flags=re.I) and \
                entry["nl"].lower() not in nlp.lower():
            issues.append(f"glossary-term niet gevolgd: {entry['fr']} → {entry['nl']}")
    for fix in block.get("unresolved", []):
        issues.append(f"correctie niet verwerkt: {fix['type']} ({fix['quote'][:40]})")
    return issues


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bookdir")
    ap.add_argument("--section", action="append", default=[])
    ap.add_argument("--tag", default="")
    args = ap.parse_args()

    bookdir, book = load_book(args.bookdir)
    data = read_json(bookdir / "source" / "chapters.json")
    glossary = load_glossary(bookdir)
    ignore_path = bookdir / "qa_ignore.json"
    ignore = json.loads(ignore_path.read_text(encoding="utf-8")) if ignore_path.exists() else {}
    sections = [s for s in data["sections"] if not args.section or s["id"] in args.section]

    summary = {}
    for section in sections:
        work = init_work(bookdir, section, tag=args.tag)
        blocks = work["blocks"]
        stats = {
            "section": section["id"],
            "blocks": len(blocks),
            "covered": sum(1 for b in blocks if b["type"] != "dots" and (b.get("nl2") or b.get("nl1"))),
            "status": {},
            "words_fr": sum(word_count(b["fr"]) for b in blocks),
            "words_nl": sum(word_count(b.get("nl2") or b.get("nl1") or "") for b in blocks),
            "fixes": sum(len(b.get("fixes", [])) for b in blocks),
            "unresolved": sum(len(b.get("unresolved", [])) for b in blocks),
            "issues": [],
        }
        for b in blocks:
            stats["status"][b["status"]] = stats["status"].get(b["status"], 0) + 1
            issues = check_block(b, glossary)
            if b["id"] in ignore:
                issues = [i for i in issues
                          if not (i.startswith("glossary-term") or i.startswith("mogelijk onvertaald"))]
                stats.setdefault("accepted", []).append({"id": b["id"], "reason": ignore[b["id"]]})
            for issue in issues:
                stats["issues"].append({"id": b["id"], "issue": issue})
        summary[section["id"]] = stats
        out = bookdir / "qa" / (f"{section['id']}.{args.tag}.json" if args.tag else f"{section['id']}.json")
        write_json(out, stats)
        print(f"{section['id']:8s} {stats['covered']:3d}/{len(blocks):3d} blokken  "
              f"{stats['words_fr']:6d}→{stats['words_nl']:6d} woorden  "
              f"{stats['fixes']:4d} correcties  {len(stats['issues']):3d} aandachtspunten")
        for issue in stats["issues"][:8]:
            print(f"   {issue['id']}: {issue['issue']}")

    total_issues = sum(len(s["issues"]) for s in summary.values())
    print(f"Totaal aandachtspunten: {total_issues}")
    return 0 if total_issues == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
