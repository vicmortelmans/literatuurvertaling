"""Werkbestanden, chunking, promptopbouw en uitvoerparsing."""
from __future__ import annotations

import re
from pathlib import Path

from common import inline_balance_ok, read_json, word_count, write_json

TAG_RE = re.compile(r"<[^>]+>")


def work_path(bookdir: Path, section_id: str, tag: str = "") -> Path:
    name = f"{section_id}.{tag}.json" if tag else f"{section_id}.json"
    return bookdir / "work" / name


def init_work(bookdir: Path, section: dict, force: bool = False, tag: str = "") -> dict:
    path = work_path(bookdir, section["id"], tag)
    if path.exists() and not force:
        return read_json(path)
    blocks = []
    for b in section["blocks"]:
        status = "skipped" if b["type"] == "dots" else "todo"
        blocks.append({
            "id": b["id"],
            "type": b["type"],
            "fr": b["fr"],
            "lines": b.get("lines"),
            "status": status,
            "nl1": b["fr"] if status == "skipped" else None,
            "fixes": [],
            "nl2": b["fr"] if status == "skipped" else None,
        })
    work = {
        "section": section["id"],
        "kind": section.get("kind"),
        "title_fr": section.get("title_fr"),
        "title_nl": section.get("title_nl"),
        "blocks": blocks,
    }
    save_work(bookdir, work, tag)
    return work


def save_work(bookdir: Path, work: dict, tag: str = "") -> None:
    write_json(work_path(bookdir, work["section"], tag), work)


def load_glossary(bookdir: Path) -> list[dict]:
    path = bookdir / "glossary" / "glossary.tsv"
    entries = []
    if not path.exists():
        return entries
    lines = path.read_text(encoding="utf-8").splitlines()[1:]
    for line in lines:
        parts = line.split("\t")
        if len(parts) < 4:
            continue
        entries.append({
            "fr": parts[0], "nl": parts[1], "category": parts[2],
            "status": parts[3], "note": parts[4] if len(parts) > 4 else "",
        })
    return entries


def relevant_glossary(text: str, glossary: list[dict], limit: int = 60) -> list[dict]:
    plain = TAG_RE.sub(" ", text)
    found = []
    for entry in glossary:
        if not entry["nl"] or entry["status"] not in ("keep", "fixed"):
            continue
        pattern = re.escape(entry["fr"]).replace(r"\ ", r"\s+")
        if re.search(rf"(?<![\w-]){pattern}(?![\w-])", plain, flags=re.I):
            found.append(entry)
        if len(found) >= limit:
            break
    return found


def chunk_blocks(blocks: list[dict], target: int = 1400, maximum: int = 2000) -> list[list[dict]]:
    chunks: list[list[dict]] = []
    current: list[dict] = []
    words = 0
    for block in blocks:
        bw = word_count(block["fr"])
        if current and words + bw > maximum:
            chunks.append(current)
            current, words = [], 0
        current.append(block)
        words += bw
        if words >= target:
            chunks.append(current)
            current, words = [], 0
    if current:
        chunks.append(current)
    return [c for c in chunks if any(b["type"] != "dots" for b in c)]


def render_blocks(blocks: list[dict], key: str) -> str:
    out = []
    for b in blocks:
        text = b.get(key) or ""
        if b["type"] == "verse":
            out.append(f'<verse id="{b["id"]}">{text}</verse>')
        else:
            out.append(f'<p id="{b["id"]}">{text}</p>')
    return "\n".join(out)


BLOCK_RE = re.compile(r'<(p|verse) id="([^"]+)">(.*?)</\1>', re.S)


def parse_output(raw: str, expected: list[dict]) -> tuple[dict, list[str]]:
    errors: list[str] = []
    text = raw.strip()
    text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
    text = re.sub(r"\n?```$", "", text)
    found = BLOCK_RE.findall(text)
    got_ids = [f[1] for f in found]
    want_ids = [b["id"] for b in expected]
    if got_ids != want_ids:
        missing = [i for i in want_ids if i not in got_ids]
        extra = [i for i in got_ids if i not in want_ids]
        errors.append(
            f"Blok-ID's kloppen niet. Ontbrekend: {missing[:6]}. Onverwacht: {extra[:6]}."
        )
        return {}, errors
    result = {}
    for tag, bid, body in found:
        body = body.strip()
        if not body:
            errors.append(f"{bid}: leeg.")
            continue
        if not inline_balance_ok(body):
            errors.append(f"{bid}: opmaak (cursief/vet/sup) is niet gebalanceerd.")
        block = next(b for b in expected if b["id"] == bid)
        if tag == "verse" and block.get("lines"):
            n = len([ln for ln in body.splitlines() if ln.strip()])
            if n != block["lines"]:
                errors.append(f"{bid}: {n} versregels in plaats van {block['lines']}.")
        if tag == "p" and "\n" in body:
            body = re.sub(r"\s*\n\s*", " ", body)
        result[bid] = body
    return result, errors


def context_before(all_blocks: list[dict], chunk: list[dict], key: str, n: int = 2) -> list[dict]:
    first = all_blocks.index(chunk[0])
    ctx = []
    for b in reversed(all_blocks[:first]):
        if b["status"] == "skipped" or not b.get(key):
            continue
        ctx.append(b)
        if len(ctx) >= n:
            break
    return list(reversed(ctx))


def build_user_prompt(chunk: list[dict], key: str = "fr", glossary: list[dict] | None = None,
                      context: list[dict] | None = None, feedback: str = "") -> str:
    parts = []
    if context:
        ctx = "\n".join(render_blocks(context, key))
        parts.append("<context>\n" + ctx + "\n</context>")
    if glossary:
        lines = [f'{e["fr"]} => {e["nl"]}  ({e["category"]}, {e["status"]})' for e in glossary]
        parts.append("<glossary>\n" + "\n".join(lines) + "\n</glossary>")
    parts.append("<source>\n" + render_blocks(chunk, key) + "\n</source>")
    if feedback:
        parts.append("<correctie>\n" + feedback + "\n</correctie>")
    parts.append("Geef nu uitsluitend de vertaalde blokken terug, met dezelfde blok-ID's en in dezelfde volgorde.")
    return "\n\n".join(parts)


def chunk_cost(client) -> float:
    return float(getattr(client, "last_cost", 0.0) or 0.0)

