# Proefvertaling draaien

## Voorbereiding (eenmalig)

1. Zet de OpenRouter-key in `.env`:

   ```bash
   cd /home/vic/literatuurvertaling
   printf 'OPENROUTER_API_KEY=%s\n' 'sk-or-...' > .env
   chmod 600 .env
   ```

   De key wordt alleen door `tools/llm_client.py` uit `.env` gelezen en komt
   nooit in de logs of in git.

2. Controleer de ingestelde modellen in `config/models.yaml`. De profielen:

   | profiel | vertalen | reviseren | verwerken |
   |---|---|---|---|
   | A | Gemini 3.1 Pro | Gemini 3.1 Pro | Gemini 3.1 Pro |
   | B | Opus 5.5 | Opus 5.5 | Opus 5.5 |
   | C | Gemini 3.1 Pro | **Opus 5.5** | Gemini 3.1 Pro |

3. (Optioneel) test de pijplijn gratis met een nepmodel:

   ```bash
   python3 tools/preflight.py
   python3 tools/run_pipeline.py books/a-rebours --section ch01 --chunks 1 --mock
   ```

## Proef

```bash
tools/pilot.sh
```

Dat draait voor A, B en C:

- hoofdstuk I, de eerste twee chunks (±2.800 woorden);
- hoofdstuk XIV vanaf chunk 3 (±1.500 woorden, inclusief de Verlaine-verzen
  in blok 41–47);
- QA, een EPUB per profiel en de vergelijkingstabel.

Geschatte kosten: **A ± $0,82, B ± $0,78, C ± $0,62** (gemeten; samen ± $2,20). De
werkelijke tokens en kosten staan na afloop in `logs/api.jsonl` en in
`books/a-rebours/output/report-*.json`.

## Wat je krijgt

| Bestand | Inhoud |
|---|---|
| `books/a-rebours/output/pilot-vergelijk.md` | Frans en de drie vertalingen per alinea, plus de correctielijst per blok |
| `books/a-rebours/output/a-rebours-nl-A.epub` (enz.) | leesbare proef-EPUB per profiel |
| `books/a-rebours/work/ch01.A.json` | volledige administratie: nl1, correcties, nl2, status per alinea |
| `books/a-rebours/qa/ch01.A.json` | automatische controles (weglatingen, lengte, getallen, namen) |
| `books/a-rebours/output/report-A.json` | tokens en kosten per fase |

## Beoordelen

Lees in `pilot-vergelijk.md` dezelfde alinea in A, B en C en let op:

1. **Betekenis** — is er iets verschoven, verzacht of versterkt?
2. **Weglatingen/toevoegingen** — ontbreekt een bijzin of opsomming?
3. **Register** — literair, precies, niet archaïsch, niet vertaald-Nederlands?
4. **Terminologie** — namen, Latijn, titels,kerkelijke termen, juwelen/bloemen.
5. **Leesbaarheid** — zou je dit als lezer willen doorlezen?

Noteer je oordeel per profiel en per criterium; dat bepaalt het modelpad voor de
volledige 16 hoofdstukken.

## Resultaten proef (29 november 2026)

Zelfde passage (hoofdstuk I, chunk 1–2; hoofdstuk XIV, chunk 3 met verzen),
4.643 woorden per profiel. Alle drie de EPUB's zijn met epubcheck 4.2.6
gevalideerd (0 fouten) en de automatische QA gaf 0 meldingen.

| profiel | kosten proef | extrapolatie volledig boek | correcties | aard |
|---|---|---|---|---|
| A (alles Gemini 3.1 Pro) | $0,82 | ± $12 | 9 | getrouw, maar de Pro-revisor mist fouten; één verzonnen woord ("funaber") bleef staan |
| B (alles Opus 5.5) | $0,78 | ± $12 | 33 | natuurlijkste Nederlands, correcte namen; enkele weglatingen ("des", "huwbare leeftijd" voor *puberté*) |
| C (Gemini → Opus → Flash) | $0,62 | ± $9 | 48 | getrouw en het goedkoopst; maar Pro vertaalt "d'O" als "van O" en Opus stelt één keer "doods" voor bij *funèbre* |

Belangrijkste observaties:

- **Gemini 3.1 Pro is verplicht reasoning-model**: ±7.000 verborgen tokens per
  chunk, wat de vertaalfase duur en duurder maakt. Zonder `reasoning.effort:
  minimal` verbruikt het zelfs het hele uitvoerbudget zonder tekst op te leveren.
- **Opus 5.5 is de betere revisor**: 16–34 concrete correcties per chunk tegen
  5–9 bij Gemini Pro, en geen reasoning-overhead.
- **Flash is een goede en snelle verwerker** ($0,018 per chunk tegen $0,215 voor
  Opus), maar voert een onjuiste correctie trouw uit; de kwaliteit hangt dus aan
  de revisor.
- **Budgetprofiel D** (Flash → Opus → Flash) is op één chunk getest: $0,12 en
  verrassend leesbaar ("vechtersbazen", "vreugdeloos", "geslachtsrijpheid"),
  maar met meer kleine fouten en weglatingen dan B. Extrapolatie ± $6.
- De prompts zijn na de proef aangescherpt (eigennamen onschendbaar, valse
  vrienden, getalvorm). Profiel B en C zullen daardoor iets beter scoren.
- Restfouten blijven mogelijk; een menselijke eindredactie blijft nodig,
  vooral bij verzen (het lidwoord in "Het eeuwig vrouwelijke…" ontbrak).

## Definitieve run (profiel B, 29 november 2026)

- 17 secties, 1.002 tekstblokken, 3 typografische puntenlijnen.
- Vertaald, gereviseerd en verwerkt met **Claude Opus 5.5**.
- 59 vertaal-, 62 revisie- en 23 verwerkingscalls; **$11,85**.
- Automatische QA: **0 aandachtspunten** na beoordeling van 12 valse
  positieven (Franse titels, `eau de Cologne`, `encre de Chine`, een Goya-titel,
  `ennui` in een gedicht).
- 13 onopgeloste revisiepunten handmatig beoordeeld: 5 overgenomen, 8 verworpen
  met reden (zie `review_decisions.json`). Daarnaast 6 extra correcties uit een
  spellingscan (o.a. "soldenaars", "kapellessenaar", "almeezecchinen").
- EPUB 3: 17 secties, 240 KB, epubcheck 4.2.6: **0 fouten, 0 waarschuwingen**.

Resterende risico's: dit blijft een modelvertaling. Bij een volgende oplage
verdienen vooral de verzen (XIV), de liturgische passages (V, XI, XV) en de
lange opsommingen (IV, VIII, X) een menselijke leesronde.

## Glossary bijstellen

De glossary staat in `books/a-rebours/glossary/glossary.tsv`. Bewerk liever
`overrides.tsv` (zelfde kolommen; status `drop` verwijdert een term) en bouw
opnieuw:

```bash
python3 tools/glossary_build.py books/a-rebours
```

Voorstellen van de revisor staan in `work/*.json` onder
`meta.glossary_proposals`; neem ze pas op na controle tegen het Frans.

## Volledige run (na de proef)

```bash
python3 tools/run_pipeline.py books/a-rebours --profile B
python3 tools/compare.py books/a-rebours --profiles C --limit 0
```

`run_pipeline.py` zonder `--section` doet alle secties; de run is hervatbaar.
Reken op ± $6 voor het volledige boek met profiel C (Gemini + Opus-revisie).
