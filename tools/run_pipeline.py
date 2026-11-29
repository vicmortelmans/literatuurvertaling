"""Draai de volledige pijplijn voor één of meer secties, met kostenrapport."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from common import LOGS_DIR, load_book, load_models, read_json, write_json

TOOLS = Path(__file__).resolve().parent


def count_log() -> int:
    path = LOGS_DIR / "api.jsonl"
    if not path.exists():
        return 0
    return sum(1 for _ in path.open(encoding="utf-8"))


def new_records(offset: int) -> list[dict]:
    path = LOGS_DIR / "api.jsonl"
    if not path.exists():
        return []
    records = []
    with path.open(encoding="utf-8") as fh:
        for i, line in enumerate(fh):
            if i < offset:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return records


def run(script: str, args: list[str]) -> int:
    cmd = [sys.executable, str(TOOLS / script)] + args
    print("\n$ " + " ".join(cmd[1:]))
    return subprocess.call(cmd)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bookdir")
    ap.add_argument("--section", action="append", required=True)
    ap.add_argument("--chunks", type=int, default=0)
    ap.add_argument("--start", type=int, default=1)
    ap.add_argument("--profile", default="default")
    ap.add_argument("--tag", default="")
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--no-build", action="store_true")
    args = ap.parse_args()

    bag = str(Path(args.bookdir).resolve())
    tag = args.tag or ("mock" if args.mock else ("" if args.profile == "default" else args.profile))
    common = [bag]
    for sid in args.section:
        common += ["--section", sid]
    if tag:
        common += ["--tag", tag]
    if args.profile != "default":
        common += ["--profile", args.profile]
    if args.mock:
        common += ["--mock"]
    if args.force:
        common += ["--force"]

    translate_common = list(common)
    if args.chunks:
        translate_common += ["--chunks", str(args.chunks)]
    if args.start > 1:
        translate_common += ["--start", str(args.start)]

    offset = count_log()
    for script, extra in (("translate.py", translate_common),
                          ("revise.py", common),
                          ("apply_revisions.py", common)):
        code = run(script, extra)
        if code != 0:
            print(f"{script} stopte met code {code}", file=sys.stderr)
            return code
    run("qa.py", [bag] + (["--tag", tag] if tag else []) +
        sum((["--section", s] for s in args.section), []))

    records = new_records(offset)
    by_stage: dict[str, dict] = {}
    total = 0.0
    for rec in records:
        stage = rec.get("stage", "?")
        entry = by_stage.setdefault(stage, {"calls": 0, "in": 0, "out": 0, "cost": 0.0})
        entry["calls"] += 1
        entry["in"] += rec.get("prompt_tokens", 0)
        entry["out"] += rec.get("completion_tokens", 0)
        entry["cost"] += rec.get("cost_usd", 0.0) or 0.0
        total += rec.get("cost_usd", 0.0) or 0.0
    print("\nKostenrapport")
    for stage, entry in by_stage.items():
        print(f"  {stage:10s} {entry['calls']:3d} calls  {entry['in']:7d} in  "
              f"{entry['out']:7d} out  ${entry['cost']:.4f}")
    print(f"  {'totaal':10s} {len(records):3d} calls  ${total:.4f}")

    bookdir, book = load_book(args.bookdir)
    report = {
        "profile": args.profile, "tag": tag, "mock": args.mock,
        "sections": args.section, "chunks": args.chunks,
        "stages": by_stage, "total_usd": round(total, 4),
    }
    write_json(bookdir / "output" / f"report-{tag or 'default'}.json", report)

    if not args.no_build:
        build_args = [bag] + (["--tag", tag] if tag else []) + \
            sum((["--section", s] for s in args.section), []) + ["--allow-incomplete"]
        run("build_epub.py", build_args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
