"""Pas handmatige, beargumenteerde correcties toe op de werkbestanden."""
from __future__ import annotations

import argparse
import json
import sys

from common import load_book, now_iso
from work import init_work, save_work


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bookdir")
    ap.add_argument("--tag", default="")
    args = ap.parse_args()

    bookdir, book = load_book(args.bookdir)
    fixes = json.loads((bookdir / "manual_fixes.json").read_text(encoding="utf-8"))
    by_section: dict[str, list[dict]] = {}
    for fix in fixes:
        section = fix["id"].split(".")[0]
        by_section.setdefault(section, []).append(fix)

    applied = 0
    decisions = {}
    decisions_path = bookdir / "review_decisions.json"
    if decisions_path.exists():
        for entry in json.loads(decisions_path.read_text(encoding="utf-8")):
            decisions[entry["id"]] = entry

    reviewed_blocks = set()
    for section_id, section_fixes in by_section.items():
        work = init_work(bookdir, {"id": section_id, "blocks": []}, tag=args.tag)
        by_id = {b["id"]: b for b in work["blocks"]}
        for fix in section_fixes:
            block = by_id.get(fix["id"])
            if not block or not block.get("nl2"):
                print(f"  overslaan {fix['id']}: geen tekst", file=sys.stderr)
                continue
            if fix["old"] not in block["nl2"]:
                if fix["new"] in block["nl2"]:
                    continue  # al eerder toegepast
                print(f"  NIET GEVONDEN in {fix['id']}: {fix['old'][:60]}", file=sys.stderr)
                continue
            block["nl2"] = block["nl2"].replace(fix["old"], fix["new"], 1)
            block.setdefault("manual_fixes", []).append({
                "old": fix["old"], "new": fix["new"], "reason": fix["reason"],
                "applied": now_iso(),
            })
            reviewed_blocks.add(fix["id"])
            applied += 1
        save_work(bookdir, work, args.tag)

    # alle beoordeelde blokken krijgen een reviewed-markering; open punten verdwijnen
    for section_id in {bid.split(".")[0] for bid in decisions}:
        work = init_work(bookdir, {"id": section_id, "blocks": []}, tag=args.tag)
        changed = False
        for block in work["blocks"]:
            if block["id"] in decisions:
                entry = decisions[block["id"]]
                block.setdefault("review_log", []).append({
                    "decision": entry["decision"], "note": entry["note"],
                    "reviewed": now_iso(),
                })
                block["unresolved"] = []
                changed = True
        if changed:
            save_work(bookdir, work, args.tag)

    print(f"{applied} handmatige correcties toegepast; "
          f"{len(decisions)} correctiepunten beoordeeld")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
