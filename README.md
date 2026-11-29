# Literatuurvertaling — pijplijn voor literaire vertalingen FR → NL

Deze werkmap bevat een herbruikbare pijplijn om negentiende-eeuwse (en andere)
Franse literatuur in het Nederlands te vertalen met een geavanceerd taalmodel,
in drie stappen:

1. **Vertalen** — chunkgewijs, met glossary en stijlrichtlijnen.
2. **Reviseren** — het model vergelijkt Frans en Nederlands en levert een
   gestructureerde correctielijst (betekenis, weglating, terminologie, register).
3. **Verwerken** — de correcties worden toegepast en mechanisch gecontroleerd.

Daarna volgen automatische QA, menselijke steekproef en assemblage tot EPUB 3.

## Eerste boek: *À rebours* (J.-K. Huysmans, 1884)

Bron: Franse Wikisource, editie G. Crès et Cie, 1922 (proefgelezen, 100%).
Werkmap: `books/a-rebours/`. Werkmap van de vertaling: `Tegen de keer`.

## Status

- [x] Bron vastgezet (69.580 woorden, 17 secties) met checksum.
- [x] Extractie naar blokken met stabiele ID's en opmaak (cursief, verzen).
- [x] Glossary met 192 termen + kandidatenlijst en override-mechanisme.
- [x] Drie-stappenpijplijn, QA en EPUB-bouw.
- [x] Proefvertaling A/B/C/D met kosten- en kwaliteitsvergelijking.
- [x] Volledige vertaling met profiel B (alles Claude Opus 5.5):
      1.002 tekstblokken, 17 secties.
- [x] Eindredactie: 13 onopgeloste correctiepunten beoordeeld, 11 handmatige
      correcties doorgevoerd, 12 QA-valspositieven gedocumenteerd.
- [x] EPUB 3 gebouwd en gevalideerd (epubcheck 4.2.6: 0 fouten, 0 waarschuwingen).
- [ ] Menselijke eindredactie op papier/scherm (aanbevolen; restfouten mogelijk).

**Definitieve bestanden:**
`books/a-rebours/output/tegen-de-keer.epub` (240 KB) en
`books/a-rebours/output/tegen-de-keer.md` (leeseditie).

Kosten volledige B-run: **$11,85** (59 vertaal-, 62 revisie- en 23
verwerkingscalls). Projectledger inclusief proeven: **$14,37**.

Zie `docs/pilot.md` voor de proefopzet en de resultaten.

## Snelstart

```bash
cd /home/vic/literatuurvertaling
cp .env.example .env && chmod 600 .env   # OPENROUTER_API_KEY invullen
python3 tools/fetch_source.py books/a-rebours
python3 tools/extract.py books/a-rebours
python3 tools/glossary_build.py books/a-rebours
python3 tools/preflight.py                # controleert key, modellen en bron

# droogloop zonder API-kosten
python3 tools/run_pipeline.py books/a-rebours --section ch01 --chunks 1 --mock

# echte proef (profielen A = Gemini, B = Opus, C = Gemini + Opus-revisie, D = Flash + Opus)
tools/pilot.sh

# volledige run
python3 tools/run_pipeline.py books/a-rebours --profile B
python3 tools/build_epub.py books/a-rebours
```

## EPUB-validatie

`epubcheck` zit niet in de Ubuntu-repositories van deze machine (en sudo vraagt
een wachtwoord). De jar staat daarom lokaal in
`tools/epubcheck-4.2.6/epubcheck.jar` (niet in git); `build_epub.py` gebruikt
hem automatisch via Java. Opnieuw downloaden:

```bash
curl -L -o /tmp/epubcheck.zip \
  https://github.com/w3c/epubcheck/releases/download/v4.2.6/epubcheck-4.2.6.zip
unzip -q /tmp/epubcheck.zip -d tools/
```

## Uitgangspunten

- **Herkomst vastgelegd**: bronbestand + SHA-256 in `source/metadata.json`.
- **Hervatbaar**: elke alinea heeft een stabiele ID en een status; een
  onderbroken run gaat verder waar hij was.
- **Auditeerbaar**: elke API-call wordt gelogd (model, tokens, kosten, latentie),
  elke correctie is een aparte regel in de revisielijst.
- **Scheiding van beleid en techniek**: prompts, glossary en stijlrichtlijnen
  staan per boek in tekstbestanden; de tools zijn boekonafhankelijk.
- **Geen SDK-afhankelijkheid**: alleen `requests`, `beautifulsoup4`, `lxml`,
  `PyYAML` (allemaal aanwezig).

## Mappen

```
config/          modelkeuze per fase, prijssnapshot
prompts/         versiebeheer van alle prompts en de stijlrichtlijn
tools/           de pijplijn (Python 3.12)
logs/            api.jsonl (tokens, kosten) — niet in git
books/<slug>/    één map per boek
  book.yaml      metadata, secties, vertaalopties
  source/        bron-epub, chapters.json, metadata.json
  glossary/      glossary.tsv, eigennamen.tsv, decisions.md
  work/          per sectie: fr, nl1, fixes, nl2, status
  qa/            QA-rapporten per sectie
  output/        definitieve xhtml + epub
```

## Statussen per alinea

`todo → translated → revised → applied → checked`

## Volgend boek toevoegen

```bash
python3 tools/new_book.py "Nieuwe titel" --author "Auteur" --url "<epub-url>" --sections bestand1.xhtml,bestand2.xhtml
```

Daarna `book.yaml` aanvullen (titel, secties, register) en dezelfde stappen
doorlopen. De glossary en stijlrichtlijn zijn per boek, de code is gedeeld.
