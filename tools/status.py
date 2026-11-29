"""Toon de voortgang van een boek zonder lange wachttijden."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from common import ROOT, load_book, read_json, total_spent_usd


def process_alive(pattern: str) -> bool:
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            cmd = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode()
        except OSError:
            continue
        if pattern in cmd and "status.py" not in cmd:
            return True
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bookdir")
    ap.add_argument("--tag", default="")
    args = ap.parse_args()

    bookdir, book = load_book(args.bookdir)
    data = read_json(bookdir / "source" / "chapters.json")
    active = any(process_alive(script) for script in
                 ("translate.py", "revise.py", "apply_revisions.py", "build_epub.py"))
    print(f"{book['title_nl']} — tag {args.tag or '(standaard)'}")
    print(f"vertaalproces actief: {'ja' if active else 'nee'}")

    totals = {"todo": 0, "translated": 0, "revised": 0, "applied": 0, "skipped": 0}
    print(f"{'sectie':10s} {'klaar':>7s} {'totaal':>7s}  status")
    for section in data["sections"]:
        name = f"{section['id']}.{args.tag}.json" if args.tag else f"{section['id']}.json"
        path = bookdir / "work" / name
        if not path.exists():
            print(f"{section['id']:10s} {'-':>7s} {len(section['blocks']):7d}  nog niet gestart")
            continue
        work = json.loads(path.read_text(encoding="utf-8"))
        counts: dict[str, int] = {}
        for b in work["blocks"]:
            counts[b["status"]] = counts.get(b["status"], 0) + 1
            totals[b["status"]] = totals.get(b["status"], 0) + 1
        total = sum(v for k, v in counts.items() if k != "skipped")
        done = counts.get("applied", 0)
        detail = ", ".join(f"{k}={v}" for k, v in sorted(counts.items()) if k != "skipped")
        print(f"{section['id']:10s} {done:7d} {total:7d}  {detail}")

    print(f"\ntotaal: {totals}")
    print(f"kosten tot nu toe: ${total_spent_usd():.2f}")
    log = ROOT / "logs" / "api.jsonl"
    if log.exists():
        last = log.read_text(encoding="utf-8").strip().splitlines()
        if last:
            rec = json.loads(last[-1])
            print(f"laatste call: {rec.get('ts')} {rec.get('stage')} {rec.get('section')} "
                  f"({rec.get('completion_tokens', 0)} tokens, ${rec.get('cost_usd', 0):.3f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
