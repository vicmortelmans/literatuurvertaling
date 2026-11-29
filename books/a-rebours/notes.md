# Vertaalnotities — *À rebours* / *Tegen de keer*

## Bron
- Franse Wikisource, editie G. Crès et Cie, 1922, proefgelezen (100%).
- De 1922-editie splitst het eerste deel van hoofdstuk I af als **NOTICE**
  (p. 31–41). Dat deel loopt naadloos door in **Chapitre I** (p. 43 vv.):
  de Notice eindigt met het vertrek van des Esseintes uit Parijs, hoofdstuk I
  opent met de twee maanden daarna. Beide zijn in `book.yaml` samengevoegd tot
  `ch01`; in de EPUB komt één kop "Hoofdstuk I".

## Vastgelegde keuzes
| Kwestie | Keuze | Reden |
|---|---|---|
| Register | verzorgd, licht literair Nederlands, lange zinnen behouden | recht doet aan het fin-de-siècle-proza zonder valse archaïsmen |
| Latijn | behouden, cursief | de verteller citeert Latijn; vertalen zou de distinctie wissen |
| Echte werktitels | in de brontaal, cursief | idem; geen anachronistische Nederlandse titels |
| Eigennamen | onvertaald (des Esseintes, Fontenay-aux-Roses, Lourps) |roman is aan Frankrijk gebonden |
| Eenheden en geld | frank, lieue, etc. behouden | conversie zou precisie suggereren die er niet is |
| Aanhalingstekens | Nederlandse “…” | leesbaarheid in het Nederlands |
| Verzen | vertaald, zelfde aantal regels | anders blijft de lezer verstoken van de poëzie |

## Epigraaf
De bron drukt de epigraaf in het Frans af (vertaling van Ruusbroec). De
Nederlandse weergave in `book.yaml` is een voorlopige eigen vertaling; het
verdient aanbeveling de oorspronkelijke Middelnederlandse formulering op te
zoeken (Ruusbroec, *Die geestelike brulocht*) en die, met bronvermelding, te
gebruiken.

## Eindredactie (29 november 2026)

- Volledige run met profiel B (Claude Opus 5.5): 1.002 tekstblokken,
  17 secties, **$11,85**. Projectledger inclusief proeven: **$14,37**.
- 13 onopgeloste revisiepunten beoordeeld in `review_decisions.json`:
  5 correcties overgenomen (o.a. de majesteit van het gregoriaans, de
  onderwerpslijst in het voorwoord, "kwalijk gestelden"), 8 verworpen met
  reden (o.a. "Albert Dürer", "Grote Vérole", "herinneringen aan").
- 11 handmatige correcties in `manual_fixes.json`, waaronder zeven woorden die
  geen Nederlands zijn: "soldenaars", "kapellessenaar" (2×), "hanteerder" (2×),
  "almeezecchinen", "onwelzijnden".
- 12 QA-meldingen beoordeeld als valse positieven en vastgelegd in
  `qa_ignore.json` (Franse titels, productnamen als "eau de Cologne" en
  "encre de Chine", "rue de Paris", "ennui" in een gedicht).
- Eindcontrole: 1.002/1.002 blokken verwerkt, 3 puntenlijnen, QA 0 punten,
  epubcheck 0 fouten/0 waarschuwingen.
- Restrisico: dit is en blijft een modelvertaling. Een menselijke leesronde
  blijft aanbevolen, met prioriteit voor de verzen (XIV), de liturgische
  hoofdstukken (V, XI, XV) en de opsommende hoofdstukken (IV, VIII, X).

## Openstaande punten (voor een volgende leesronde)

- Controle van de "Notice"-grens na de proefvertaling.
- Glossary aanvalspunten: juwelen (hoofdstuk IV), bloemen (VIII), parfums (X),
  kerkmuziek en liturgie (V), Latijnse hymnen (XI), literaire kritiek (XII, XIV).
- Verzen van Verlaine, Baudelaire, Mallarmé e.a. worden vertaald; controleer of
  een bestaande Nederlandse vertaling als vindplaats moet worden vermeld.
