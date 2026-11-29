"""Zelftest zonder netwerk: parsing, chunking, glossary en EPUB-sanitatie."""
from __future__ import annotations

import sys
from pathlib import Path

from lxml import etree

from build_epub import sanitize
from common import inline_balance_ok
from revise import parse_fixes
from work import chunk_blocks, parse_output


def test_parse_output() -> None:
    blocks = [
        {"id": "ch01.001", "type": "p", "fr": "Un", "lines": None},
        {"id": "ch01.002", "type": "verse", "fr": "Deux\nTrois", "lines": 2},
    ]
    raw = '<p id="ch01.001">Een <i>goede</i> tekst.</p>\n<verse id="ch01.002">Twee\nDrie</verse>'
    parsed, errors = parse_output(raw, blocks)
    assert not errors, errors
    assert parsed["ch01.001"] == "Een <i>goede</i> tekst."
    assert parsed["ch01.002"].count("\n") == 1

    parsed, errors = parse_output('<p id="ch01.001">Een</p>', blocks)
    assert errors and not parsed

    parsed, errors = parse_output(
        '<p id="ch01.001">Een <i>goede</i> tekst.</p>\n<verse id="ch01.002">Twee</verse>', blocks)
    assert any("versregels" in e for e in errors)


def test_parse_fixes() -> None:
    chunk = [{"id": "ch01.001", "nl1": "Hij ging naar de stad."}]
    raw = ("FIX ch01.001 | betekenis | naar de stad | verkeerde richting | de stad in\n"
           "FIX ch99.001 | stijl | x | y | z\n"
           "GLOSS spleen = spleen | literair | onvertaald\n"
           "EINDE")
    parsed, errors = parse_fixes(raw, chunk)
    assert len(parsed["fixes"]["ch01.001"]) == 1
    assert parsed["fixes"]["ch01.001"][0]["quote_ok"] is True
    assert parsed["gloss"][0]["nl"] == "spleen"
    assert any("ch99.001" in e for e in errors)


def test_chunking() -> None:
    blocks = [{"id": f"b{i}", "type": "p", "fr": " ".join(["woord"] * 400)} for i in range(10)]
    chunks = chunk_blocks(blocks, 1400, 2000)
    assert len(chunks) == 3, [len(c) for c in chunks]
    assert all(sum(len(b["fr"].split()) for b in c) <= 2000 for c in chunks)


def test_sanitize() -> None:
    assert sanitize("A & B") == "A &amp; B"
    assert sanitize("A&nbsp;B") == "A\u00a0B"
    assert sanitize("<i>cursief</i>") == "<i>cursief</i>"
    assert sanitize("<span>weg</span>") == "weg"
    xhtml = (f'<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml">'
             f"<body><p>{sanitize('A &amp; B <i>x</i>')}</p></body></html>")
    etree.fromstring(xhtml.encode())
    assert inline_balance_ok("<i>x</i> en <b>y</b>")


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for test in tests:
        try:
            test()
            print(f"ok   {test.__name__}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {test.__name__}: {exc}")
    print(f"{len(tests) - failed}/{len(tests)} tests geslaagd")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
