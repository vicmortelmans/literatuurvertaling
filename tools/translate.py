"""Stap 1: eerste vertaling, chunkgewijs en hervatbaar.

Gebruik:
  python3 tools/translate.py books/a-rebours --section ch01 --chunks 2 --profile C
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from common import load_book, load_models, now_iso, read_json, stage_max_tokens
from llm_client import LLMClient, LLMError, MockClient
from work import (
    build_user_prompt, chunk_blocks, context_before, init_work,
    load_glossary, parse_output, relevant_glossary, save_work, work_path,
)

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"


def load_prompt(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bookdir")
    ap.add_argument("--section", action="append", default=[])
    ap.add_argument("--chunks", type=int, default=0, help="max. chunks per sectie (0 = alles)")
    ap.add_argument("--start", type=int, default=1, help="begin bij chunk N (1-gebaseerd)")
    ap.add_argument("--tag", default="", help="naam voor het werkbestand (meestal het profiel)")
    ap.add_argument("--profile", default="default")
    ap.add_argument("--model", default="")
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    bookdir, book = load_book(args.bookdir)
    cfg = load_models()
    profile = cfg.get("profiles", {}).get(args.profile) or cfg["default"]
    model = args.model or profile["translate"]
    if args.mock and not args.tag:
        args.tag = "mock"

    system = load_prompt("translate_v1.md") + "\n\n" + load_prompt("style_v1.md")
    data = read_json(bookdir / "source" / "chapters.json")
    glossary = load_glossary(bookdir)

    if args.mock:
        client = MockClient()
    else:
        client = LLMClient(
            model,
            base_url=cfg.get("base_url"),
            temperature=cfg.get("temperature", 0.3),
            max_tokens=stage_max_tokens(cfg, "translate"),
            timeout=cfg.get("timeout_seconds", 600),
            max_retries=cfg.get("max_retries", 6),
            stage="translate", tag=args.tag,
            reasoning=(cfg.get("reasoning") or {}).get("translate"),
            request_delay=cfg.get("request_delay_seconds", 0),
            cost_limit=cfg.get("cost_limit_usd", 0),
        )

    sections = [s for s in data["sections"] if not args.section or s["id"] in args.section]
    if not sections:
        print("Geen secties gevonden.", file=sys.stderr)
        return 2

    total_cost = 0.0
    done = 0
    for section in sections:
        work = init_work(bookdir, section, force=args.force, tag=args.tag)
        client.section = section["id"]
        todo = [b for b in work["blocks"] if b["status"] == "todo"]
        chunks = chunk_blocks(todo, cfg["chunk"]["target_words"], cfg["chunk"]["max_words"])
        chunks = chunks[max(0, args.start - 1):]
        if args.chunks:
            chunks = chunks[: args.chunks]
        print(f"[{section['id']}] {len(todo)} blokken open; {len(chunks)} chunks vanaf chunk {args.start}; model {model}")
        for ci, chunk in enumerate(chunks, start=1):
            chunk = [b for b in chunk if b["status"] != "skipped"]
            if not chunk:
                continue
            terms = relevant_glossary("\n".join(b["fr"] for b in chunk), glossary)
            context = context_before(work["blocks"], chunk, "fr", 2)
            feedback = ""
            parsed: dict = {}
            for attempt in range(1, 4):
                prompt = build_user_prompt(chunk, "fr", terms, context, feedback)
                try:
                    raw = client.chat(system, prompt)
                except LLMError as exc:
                    print(f"  API-fout: {exc}", file=sys.stderr)
                    save_work(bookdir, work, args.tag)
                    return 3
                parsed, errors = parse_output(raw, chunk)
                if not errors and len(parsed) == len(chunk):
                    break
                feedback = "Vorige poging voldeed niet: " + " ".join(errors)
                print(f"  chunk {ci}: poging {attempt} afgekeurd ({len(errors)} fouten)")
            if len(parsed) != len(chunk):
                print(f"  chunk {ci} definitief mislukt; werk opgeslagen, later hervatten.", file=sys.stderr)
                save_work(bookdir, work, args.tag)
                return 4
            for block in chunk:
                block["nl1"] = parsed[block["id"]]
                block["status"] = "translated"
            work.setdefault("meta", {})["translate"] = {
                "model": model, "profile": args.profile, "updated": now_iso(),
            }
            save_work(bookdir, work, args.tag)
            total_cost += float(getattr(client, "last_cost", 0.0) or 0.0)
            done += len(chunk)
            usage = getattr(client, "last_usage", {}) or {}
            print(
                f"  chunk {ci}/{len(chunks)}: {len(chunk)} blokken, "
                f"{usage.get('prompt_tokens', 0)}+{usage.get('completion_tokens', 0)} tokens, "
                f"${getattr(client, 'last_cost', 0.0):.4f} (totaal ${total_cost:.3f})"
            )

    print(f"Klaar: {done} blokken vertaald; geschatte kosten ${total_cost:.3f}")
    print(f"Werkbestand: {work_path(bookdir, sections[0]['id'], args.tag)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
