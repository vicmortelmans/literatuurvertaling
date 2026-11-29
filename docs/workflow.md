# Workflow en ontwerp

## Fasen

1. **Bron** — `fetch_source.py` haalt de EPUB van Franse Wikisource op, legt
   URL, editie, datum en SHA-256 vast in `source/metadata.json`.
2. **Extractie** — `extract.py` zet elke sectie om naar blokken met stabiele
   ID's (`ch01.001`), behoudt cursief/vet/superscript en verzen, en verwijdert
   paginanummers, drop caps en lege alinea's.
3. **Terminologie** — `glossary_build.py` extraheert eigennamen, cursiefmateriaal
   (titels, Latijn) en meerwoordige namen. Handmatige correcties staan in
   `glossary/overrides.tsv`; de glossary wordt bij elke herbouw toegepast.
   De stijlrichtlijn staat in `prompts/style_v1.md`.
4. **Vertalen** — `translate.py`: chunks van ±1.400 woorden (max. 2.000), nooit
   midden in een alinea. Elke chunk krijgt relevante glossary-termen en de twee
   voorafgaande alinea's als context. Uitvoer wordt gevalideerd op ID's,
   volgorde, opmaakbalans en versregels; bij fouten volgt een herkansing met
   foutfeedback.
5. **Reviseren** — `revise.py`: Frans + Nederlands → correctielijst
   (`FIX id | type | citaat | probleem | correctie`). Geen herschrijving van
   goede alinea's; alleen concrete fouten.
6. **Verwerken** — `apply_revisions.py`: past de correcties toe en controleert
   per correctie of het citaat verdwenen of de correctie aanwezig is.
7. **QA** — `qa.py`: blokdekking, opmaak, lengteverhouding, getallen, namen,
   glossary, onvertaald Frans, bijna-identieke alinea's en niet-verwerkte
   correcties. Uitvoer per sectie in `qa/`.
8. **EPUB** — `build_epub.py`: titelpagina, epigraaf, inhoudsopgave, secties,
   colofon, omslag, EPUB 3 + NCX, metadata. Validatie met epubcheck 4.2.6.

## Statussen

`todo → translated → revised → applied`, plus `skipped` voor typografische
puntenlijnen. De status bepaalt welke fase een alinea oppakt, waardoor elke
run hervatbaar is en een nieuwe fase nooit werk overschrijft.

## Modellen en profielen

| profiel | vertalen | reviseren | verwerken |
|---|---|---|---|
| A | Gemini 3.1 Pro | Gemini 3.1 Pro | Gemini 3.1 Pro |
| B | Opus 5.5 | Opus 5.5 | Opus 5.5 |
| C | Gemini 3.1 Pro | **Opus 5.5** | Gemini 3.6 Flash |
| D | Gemini 3.6 Flash | **Opus 5.5** | Gemini 3.6 Flash |

Profiel C is de cross-model-opzet; D is de budgetvariant. Profiel B (alles Opus)
bleek in de proef het natuurlijkste Nederlands op te leveren. De prijzen staan
in `config/pricing.json` (snapshot 2026-11-28).

## Gemeten kosten

| profiel | proef (4.643 w.) | volledig boek |
|---|---|---|
| A (alles Gemini 3.1 Pro) | $0,82 | niet uitgevoerd |
| B (alles Opus 5.5) | $0,78 | **$11,85** (gemeten) |
| C (Gemini + Opus-revisie + Flash) | $0,62 | niet uitgevoerd |
| D (Flash + Opus-revisie + Flash) | $0,12 (1 chunk) | niet uitgevoerd |

De oorspronkelijke schatting ($5–7) was te laag omdat Gemini 3.1 Pro verplicht
redeneert (±7.000 verborgen tokens per chunk). Opus 5.5 bleek per saldo
betaalbaar en leverde het natuurlijkste Nederlands. Zie `docs/pilot.md`.

## Bewuste keuzes

- **Geen SDK**: `requests` volstaat; minder afhankelijkheden en volledige
  controle over logging en foutafhandeling.
- **Correctielijst i.p.v. volledige hervertaling** in stap 2: goedkoper,
  auditeerbaar en je kunt correcties individueel beoordelen.
- **Blok-ID's**: elke fout is herleidbaar tot één alinea in bron en vertaling.
- **Glossary als beleidsbestand**: terminologie is reproduceerbaar en per boek
  aanpasbaar zonder code te wijzigen.
- **Broneditie 1922 (Crès)**: volledig proefgelezen; de originele 1884-editie
  wijkt op details af. De "Notice"-splitsing is in `book.yaml` gecorrigeerd.
- **Geen gebruik van bestaande Nederlandse vertaling**: auteursrechtelijk
  bezwaarlijk en inhoudelijk niet nodig; de bron is publiek domein.
