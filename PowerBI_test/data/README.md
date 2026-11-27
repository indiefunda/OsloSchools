# PowerBI/data - CSV extract of the OsloSchools gold star model

Comma-separated, UTF-8, dot decimals. One folder = one report bundle;
the semantic model at `../Report.SemanticModel` imports these files.

| File | Grain |
|------|-------|
| Skoler.csv | one row per school (lat/long for the map) |
| Kommuner.csv | Oslo + Akershus municipalities with centroids |
| Dato.csv | school years 2020-21 .. 2025-26 |
| Fag.csv | grade subjects + national-test subjects |
| Sporsmal.csv | curated Elevundersøkelsen questions |
| Karakterer.csv | school x year x gradetype x subject (snittkarakter) |
| Grunnskolepoeng.csv | school x year (grunnskolepoeng) |
| NasjonaleProver.csv | school x year x subject x trinn (score, mastery) |
| Elevtall.csv | school x year (number of students) |
| Mobbetall.csv | mobbing questions + composite (andel_mobbet) |
| Trivselstall.csv | wellbeing composite + question (score, andel_svar1-5) |
