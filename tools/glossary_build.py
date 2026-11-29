"""Bouw een eerste glossary en kandidatenlijst uit de brontekst.

Heuristiek (geen NLP-afhankelijkheid):
- eigennamen: tokens die vrijwel altijd met hoofdletter voorkomen;
- cursiefmateriaal: titels, Latijn, nadruk;
- Latijnse woorden en uitdrukkingen op vorm;
- veelvoorkomende meerwoordige namen.

De uitvoer is een startpunt: `glossary.tsv` bevat alleen zekere, onvertaalde
namen (status `keep`); de rest staat in `candidates.tsv` ter beoordeling.
"""
from __future__ import annotations

import argparse
import collections
import re
import sys
from pathlib import Path

from common import load_book, read_json, strip_tags

WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'’\-]*", re.UNICODE)
CAP = re.compile(r"[A-ZÀ-ÖØ-Þ]")
STOP = {
    "Il", "Elle", "Ils", "Elles", "On", "Ce", "Cette", "Ces", "Cet", "Le", "La",
    "Les", "Un", "Une", "Des", "Du", "De", "Et", "Mais", "Or", "Car", "Donc",
    "En", "Au", "Aux", "Dans", "Pour", "Par", "Sur", "Sous", "Avec", "Sans",
    "Quand", "Comme", "Si", "Tout", "Tous", "Toute", "Toutes", "Plus", "Puis",
    "Enfin", "Alors", "Ainsi", "Même", "Autre", "Autres", "Quel", "Quelle",
    "Quoi", "Qui", "Que", "Dont", "Où", "Y", "A", "II", "III", "IV", "V", "VI",
}
LATIN_END = re.compile(r"(?:us|um|ae|am|is|em|ibus|orum|arum|ibus|que|ibus)$", re.I)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bookdir")
    args = ap.parse_args()
    bookdir, book = load_book(args.bookdir)
    data = read_json(bookdir / "source" / "chapters.json")

    total: collections.Counter[str] = collections.Counter()
    caps: collections.Counter[str] = collections.Counter()
    italic: collections.Counter[str] = collections.Counter()
    latin: collections.Counter[str] = collections.Counter()
    multiword: collections.Counter[str] = collections.Counter()

    for section in data["sections"]:
        for block in section["blocks"]:
            text = strip_tags(block["fr"])
            for m in WORD.finditer(text):
                w = m.group(0)
                total[w] += 1
                if CAP.match(w):
                    caps[w] += 1
                    before = text[max(0, m.start() - 1):m.start()]
                    if before in (".", "!", "?", "»", ";", ":") or m.start() == 0:
                        continue
            for m in re.finditer(r"<i>(.*?)</i>", block["fr"], flags=re.S):
                inner = strip_tags(m.group(1)).strip(" .,;:!?»«")
                if 1 <= len(inner.split()) <= 8 and len(inner) > 2:
                    italic[inner] += 1
                    if LATIN_END.search(inner.split()[-1]):
                        latin[inner] += 1
            for m in re.finditer(
                r"\b[A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ'’-]+(?:\s+(?:de|du|des|d’|la|le|les)\s+[A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ'’-]+)+",
                text,
            ):
                multiword[m.group(0)] += 1

    lower_words = {w.lower() for w in total if w[:1].islower()}
    proper = []
    for word, cap_count in caps.items():
        if word in STOP or len(word) < 3:
            continue
        if word.lower() in lower_words:
            continue
        if total[word] >= 2 and cap_count / total[word] >= 0.85:
            proper.append((word, total[word]))

    glossary_path = bookdir / "glossary" / "glossary.tsv"
    cand_path = bookdir / "glossary" / "candidates.tsv"
    overrides_path = bookdir / "glossary" / "overrides.tsv"
    (bookdir / "glossary").mkdir(parents=True, exist_ok=True)

    existing = {}
    if glossary_path.exists():
        for line in glossary_path.read_text(encoding="utf-8").splitlines()[1:]:
            parts = line.split("\t")
            if len(parts) >= 2:
                existing[parts[0]] = line

    lines = ["fr_term\tnl_term\tcategory\tstatus\tnote"]
    for term, _count in sorted(proper, key=lambda x: (-x[1], x[0])):
        if term in existing:
            lines.append(existing[term])
        else:
            lines.append(f"{term}\t{term}\tproprium\tkeep\t")
    for term in ("À rebours", "J.-K. Huysmans", "des Esseintes", "Fontenay-aux-Roses", "Lourps"):
        if not any(l.split("\t")[0] == term for l in lines[1:]):
            lines.append(f"{term}\t{term}\tproprium\tkeep\t")

    if overrides_path.exists():
        index = {l.split("\t")[0]: i for i, l in enumerate(lines[1:], start=1)}
        for row in overrides_path.read_text(encoding="utf-8").splitlines()[1:]:
            parts = row.split("\t")
            if len(parts) < 4 or not parts[0].strip():
                continue
            term, nl, category, status = parts[:4]
            note = parts[4] if len(parts) > 4 else ""
            if status == "drop":
                if term in index:
                    lines.pop(index[term])
                    index = {l.split("\t")[0]: i for i, l in enumerate(lines[1:], start=1)}
                continue
            new = f"{term}\t{nl}\t{category}\t{status}\t{note}"
            if term in index:
                lines[index[term]] = new
            else:
                lines.append(new)
                index[term] = len(lines) - 1

    glossary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    cand_lines = ["type\tterm\tcount\tvoorbeeld"]
    for term, count in italic.most_common(400):
        cand_lines.append(f"italic\t{term}\t{count}\t")
    for term, count in latin.most_common(200):
        cand_lines.append(f"latin\t{term}\t{count}\t")
    for term, count in multiword.most_common(200):
        cand_lines.append(f"naam\t{term}\t{count}\t")
    rest = [(w, c) for w, c in proper if w not in STOP][:400]
    for term, count in sorted(rest, key=lambda x: (-x[1], x[0])):
        cand_lines.append(f"proprium\t{term}\t{count}\t")
    cand_path.write_text("\n".join(cand_lines) + "\n", encoding="utf-8")

    print(f"glossary: {glossary_path} ({len(lines) - 1} termen)")
    print(f"kandidaten: {cand_path} ({len(cand_lines) - 1} regels)")
    print(f"eigennamen: {len(proper)}, cursief: {len(italic)}, Latijns: {len(latin)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
