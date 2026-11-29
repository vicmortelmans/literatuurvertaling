"""Zet proefvertalingen van meerdere profielen naast elkaar."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from common import LOGS_DIR, load_book, read_json, word_count
from work import init_work


def profile_cost(tag: str, since: str = "") -> dict:
    path = LOGS_DIR / "api.jsonl"
    total = 0.0
    calls = 0
    if path.exists():
        for line in path.open(encoding="utf-8"):
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("tag") == tag and (not since or rec.get("ts", "") >= since):
                total += rec.get("cost_usd", 0.0) or 0.0
                calls += 1
    return {"cost": round(total, 4), "calls": calls}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bookdir")
    ap.add_argument("--profiles", nargs="+", default=["A", "B", "C"])
    ap.add_argument("--section", action="append", default=[])
    ap.add_argument("--limit", type=int, default=40, help="max. blokken per sectie")
    ap.add_argument("--since", default="", help="alleen API-calls vanaf dit ISO-tijdstip meetellen")
    args = ap.parse_args()

    bookdir, book = load_book(args.bookdir)
    data = read_json(bookdir / "source" / "chapters.json")
    sections = [s for s in data["sections"] if not args.section or s["id"] in args.section]

    lines = [f"# Proefvertaling — {book['title_nl']}\n",
             "Vergelijking van de profielen " + ", ".join(args.profiles) + ".\n"]
    summary = []
    works = {}
    for profile in args.profiles:
        stats = {"profile": profile, "blocks": 0, "applied": 0, "fixes": 0,
                 "unresolved": 0, "words": 0}
        per_section = {}
        for section in sections:
            work = init_work(bookdir, section, tag=profile)
            per_section[section["id"]] = work
            for b in work["blocks"]:
                if b["status"] == "skipped":
                    continue
                stats["blocks"] += 1
                stats["applied"] += b["status"] == "applied"
                stats["fixes"] += len(b.get("fixes", []))
                stats["unresolved"] += len(b.get("unresolved", []))
                stats["words"] += word_count(b.get("nl2") or b.get("nl1") or "")
        stats.update(profile_cost(profile, args.since))
        summary.append(stats)
        works[profile] = per_section

    lines.append("| profiel | blokken | verwerkt | correcties | niet verwerkt | woorden | calls | kosten |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for s in summary:
        lines.append(
            f"| {s['profile']} | {s['blocks']} | {s['applied']} | {s['fixes']} | "
            f"{s['unresolved']} | {s['words']} | {s['calls']} | ${s['cost']:.3f} |"
        )
    lines.append("")

    for section in sections:
        lines.append(f"## {section.get('title_nl') or section['id']}\n")
        base = works[args.profiles[0]].get(section["id"], {}).get("blocks", [])
        count = 0
        for block in base:
            if block["status"] == "skipped" or block["type"] == "dots":
                continue
            if count >= args.limit:
                break
            count += 1
            lines.append(f"### {block['id']}")
            lines.append(f"**Frans** — {block['fr']}\n")
            for profile in args.profiles:
                b = next((x for x in works[profile].get(section["id"], {}).get("blocks", [])
                          if x["id"] == block["id"]), None)
                text = (b or {}).get("nl2") or (b or {}).get("nl1")
                if not text:
                    lines.append(f"**{profile}** — (niet vertaald)\n")
                else:
                    lines.append(f"**{profile}** — {text}\n")
            if block.get("fixes"):
                lines.append("<details><summary>correcties " + block["id"] + "</summary>\n")
                for fix in block["fixes"]:
                    lines.append(f"- {fix['type']}: „{fix['quote']}” → {fix['suggestion']}  \n  ({fix['problem']})")
                lines.append("\n</details>\n")
        lines.append("")

    out = bookdir / "output" / "pilot-vergelijk.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"Vergelijking: {out}")
    for s in summary:
        print(f"  {s['profile']}: {s['applied']}/{s['blocks']} blokken, "
              f"{s['fixes']} correcties, ${s['cost']:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
