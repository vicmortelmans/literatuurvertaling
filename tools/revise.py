"""Stap 2: revisie. Levert een gestructureerde correctielijst per alinea.

Uitvoerformaat (van het model):
  FIX <id> | <type> | <citaat NL> | <probleem> | <correctie>
  GLOSS <fr> = <nl> | <categorie> | <toelichting>
  EINDE   of   OK
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from common import load_book, load_models, now_iso, read_json, stage_max_tokens
from llm_client import LLMClient, LLMError, MockClient
from work import (
    chunk_blocks, init_work, load_glossary, relevant_glossary, render_blocks,
    save_work, work_path,
)

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"
FIX_RE = re.compile(r"^FIX\s+(\S+)\s*\|\s*([^|]+?)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*$")
GLOSS_RE = re.compile(r"^GLOSS\s+(.+?)\s*=\s*(.+?)\s*\|\s*([^|]*)\s*\|\s*(.*)$")


def load_prompt(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8")


def build_prompt(chunk: list[dict], glossary: list[dict], feedback: str = "") -> str:
    parts = [
        "<bron>\n" + render_blocks(chunk, "fr") + "\n</bron>",
        "<vertaling>\n" + render_blocks(chunk, "nl1") + "\n</vertaling>",
    ]
    if glossary:
        lines = [f'{e["fr"]} => {e["nl"]} ({e["category"]}, {e["status"]})' for e in glossary]
        parts.append("<glossary>\n" + "\n".join(lines) + "\n</glossary>")
    if feedback:
        parts.append("<correctie>\n" + feedback + "\n</correctie>")
    parts.append("Geef uitsluitend de FIX-regels (en eventueel GLOSS-regels), afgesloten met EINDE.")
    return "\n\n".join(parts)


def parse_fixes(raw: str, chunk: list[dict]) -> tuple[dict, list[str]]:
    ids = {b["id"] for b in chunk}
    by_id = {b["id"]: b for b in chunk}
    fixes: dict[str, list[dict]] = {b["id"]: [] for b in chunk}
    gloss: list[dict] = []
    errors: list[str] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line in ("EINDE", "OK"):
            continue
        m = FIX_RE.match(line)
        if m:
            bid, kind, quote, problem, suggestion = [x.strip() for x in m.groups()]
            if bid not in ids:
                errors.append(f"Onbekend blok-ID in FIX-regel: {bid}")
                continue
            nl = by_id[bid].get("nl1") or ""
            quote_ok = quote.lower() in nl.lower()
            fixes[bid].append({
                "type": kind, "quote": quote, "problem": problem,
                "suggestion": suggestion, "quote_ok": quote_ok,
            })
            continue
        m = GLOSS_RE.match(line)
        if m:
            gloss.append({
                "fr": m.group(1).strip(), "nl": m.group(2).strip(),
                "category": m.group(3).strip() or "algemeen",
                "note": m.group(4).strip(),
            })
            continue
        if line.startswith(("FIX", "GLOSS")):
            errors.append(f"Onleesbare regel: {line[:80]}")
    return {"fixes": fixes, "gloss": gloss}, errors


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bookdir")
    ap.add_argument("--section", action="append", default=[])
    ap.add_argument("--chunks", type=int, default=0)
    ap.add_argument("--start", type=int, default=1)
    ap.add_argument("--tag", default="")
    ap.add_argument("--profile", default="default")
    ap.add_argument("--model", default="")
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    bookdir, book = load_book(args.bookdir)
    cfg = load_models()
    profile = cfg.get("profiles", {}).get(args.profile) or cfg["default"]
    model = args.model or profile["revise"]
    if args.mock and not args.tag:
        args.tag = "mock"

    system = load_prompt("revise_v1.md") + "\n\n" + load_prompt("style_v1.md")
    data = read_json(bookdir / "source" / "chapters.json")
    glossary = load_glossary(bookdir)

    if args.mock:
        client = MockClient()
    else:
        client = LLMClient(
            model, base_url=cfg.get("base_url"),
            temperature=cfg.get("temperature", 0.3),
            max_tokens=stage_max_tokens(cfg, "revise"),
            timeout=cfg.get("timeout_seconds", 600),
            max_retries=cfg.get("max_retries", 6), stage="revise", tag=args.tag,
            reasoning=(cfg.get("reasoning") or {}).get("revise"),
            request_delay=cfg.get("request_delay_seconds", 0),
            cost_limit=cfg.get("cost_limit_usd", 0),
        )

    sections = [s for s in data["sections"] if not args.section or s["id"] in args.section]
    total_cost = 0.0
    total_fixes = 0
    for section in sections:
        work = init_work(bookdir, section, tag=args.tag)
        client.section = section["id"]
        todo = [b for b in work["blocks"] if b["status"] == "translated"]
        if args.force:
            todo = [b for b in work["blocks"] if b.get("nl1") and b["status"] != "skipped"]
        chunks = chunk_blocks(todo, cfg["chunk"]["target_words"], cfg["chunk"]["max_words"])
        chunks = chunks[max(0, args.start - 1):]
        if args.chunks:
            chunks = chunks[: args.chunks]
        print(f"[{section['id']}] {len(todo)} alinea's te reviseren, {len(chunks)} chunks, model {model}")
        for ci, chunk in enumerate(chunks, start=1):
            terms = relevant_glossary("\n".join(b["fr"] for b in chunk), glossary, 40)
            feedback = ""
            parsed: dict = {"fixes": {}, "gloss": []}
            ok = False
            for attempt in range(1, 4):
                try:
                    raw = client.chat(system, build_prompt(chunk, terms, feedback))
                except LLMError as exc:
                    print(f"  API-fout: {exc}", file=sys.stderr)
                    save_work(bookdir, work, args.tag)
                    return 3
                parsed, errors = parse_fixes(raw, chunk)
                if not errors:
                    ok = True
                    break
                feedback = "Vorige poging voldeed niet: " + " ".join(errors)
                print(f"  chunk {ci}: poging {attempt} afgekeurd ({len(errors)} fouten)")
            if not ok:
                print(f"  chunk {ci}: revisie mislukt; werk opgeslagen.", file=sys.stderr)
                save_work(bookdir, work, args.tag)
                return 5
            if not parsed["fixes"]:
                print(f"  chunk {ci}: geen bruikbare correcties; opnieuw proberen later.", file=sys.stderr)
                save_work(bookdir, work, args.tag)
                return 4
            for block in chunk:
                block["fixes"] = parsed["fixes"].get(block["id"], [])
                block["status"] = "revised"
                total_fixes += len(block["fixes"])
            if parsed["gloss"]:
                proposals = work.setdefault("meta", {}).setdefault("glossary_proposals", [])
                for prop in parsed["gloss"]:
                    if prop not in proposals:
                        proposals.append(prop)
            work.setdefault("meta", {})["revise"] = {
                "model": model, "profile": args.profile, "updated": now_iso(),
            }
            save_work(bookdir, work, args.tag)
            total_cost += float(getattr(client, "last_cost", 0.0) or 0.0)
            usage = getattr(client, "last_usage", {}) or {}
            n_fix = sum(len(v) for v in parsed["fixes"].values())
            print(
                f"  chunk {ci}/{len(chunks)}: {n_fix} correcties, "
                f"{usage.get('prompt_tokens', 0)}+{usage.get('completion_tokens', 0)} tokens, "
                f"${getattr(client, 'last_cost', 0.0):.4f} (totaal ${total_cost:.3f})"
            )

    print(f"Klaar: {total_fixes} correcties; geschatte kosten ${total_cost:.3f}")
    print(f"Werkbestand: {work_path(bookdir, sections[0]['id'], args.tag)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

