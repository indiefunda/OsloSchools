# PowerBI/data - CSV extract of the OsloSchools gold star model

Comma-separated, UTF-8, dot decimals. One folder = one report bundle;
the semantic model at `../Report.SemanticModel` imports these files.

| File | Grain |
|------|-------|
| Skoler.csv | one row per grunnskole (lat/long + disambiguated navn_unik) |
| Kommuner.csv | Oslo + Akershus municipalities with centroids |
| Dato.csv | school years 2020-21 .. 2026-27 |
| Fag.csv | grade subjects + national-test subjects (+ fag_gruppe) |
| Sporsmal.csv | curated Elevundersøkelsen questions |
| Karakterer.csv | school x year x gradetype x subject (snittkarakter) |
| Grunnskolepoeng.csv | school x year (grunnskolepoeng) |
| NasjonaleProver.csv | school x year x subject x trinn (score, usikkerhet, 5.trinn mestringsnivå 1-3) |
| Elevtall.csv | school x year (elevtall, spesialundervisning, forsterket norsk) |
| Ansatte.csv | school x year (lærere, lærerårsverk, assistentårsverk) |
| Kompetanse.csv | school x year (godkjent lærerkompetanse %, lærertetthet per trinngruppe) |
| Mobbetall.csv | mobbing questions + composite (andel_mobbet, antall_mobbet) |
| Trivselstall.csv | wellbeing composite + question (score, andel_svar1-5, antall_besvart) |
| Skolemiljo.csv | bullying types, perpetrator share, school safety (violence), reporting culture |
