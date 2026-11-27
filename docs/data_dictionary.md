# OsloSchools — Data Dictionary & Power BI Model

This document describes every data table in the pipeline: raw bronze JSON, the
cleaned silver parquet layer, and the gold star schema for Power BI.

---

## 1. Architecture

```
bronze/  (raw JSON from Udir APIs - source of truth, re-fetchable)
   |
   |  scripts/build_silver.py
   v
silver/  (cleaned, typed, keyed parquet - one table per source)
   |
   |  scripts/build_gold.py
   v
gold/    (star schema for Power BI: dim_* + fact_*)
```

Run order: `ingest_*`/`build_*` bronze scripts -> `validate_bronze.py` ->
`build_silver.py` -> `build_gold.py`.

---

## 2. Bronze layer (raw)

| Folder | Files | Content | Source |
|--------|-------|---------|--------|
| `bronze/nsr/` | `school_details.json`, `skole_fylke_mapping.json`, `uss_skole_id_mapping.json`, `oslo_akershus_orgs.json` | school master, county mapping, join key, org list | NSR + USS |
| `bronze/geografi/` | `fylker.json`, `kommuner.json` | counties (17), municipalities (361) | SSB Klass |
| `bronze/elevundersokelsen/` | `gs_mobbing_*`, `gs_mobbing_indeks_*`, `gs_vold_*`, `gs_trivsel_*`, `gs_trivsel_skolen_*`, `gs_mobbing_typer_*`, `gs_mobbing_utover_*`, `gs_mobbing_sierfra_*`, `vgo_mobbing_*` | student survey: bullying, wellbeing, violence, bullying module, VGO | statistikkbanken |
| `bronze/karakterer/` | `{county}_{type}_{tidid}.json` | average grades (standpunkt/muntlig/skriftlig) | USS |
| `bronze/grunnskolepoeng/` | `{county}_{tidid}.json` | average grunnskolepoeng | USS |
| `bronze/nasjonale_proever_skole/` | `{county}_{fag}_{aar}[_5trinn].json` | national test results | USS |
| `bronze/laerer_kompetanse/` | `{county}_{tidid}.json` | teacher competence (raw arrays) | USS GSI |
| `bronze/gsi_elever/` | `{county}_{tidid}.json` | GSI raw arrays (elevtall, spesialundervisning, forsterket norsk) | USS GSI |
| `bronze/gsi_ressurs/` | `{county}_{tidid}.json` | **clean** per-school GSI facts (decoded) | USS GSI |

**Value conventions in bronze:** comma decimals (`"12,1"` = 12.1), `*` =
prikket/suppressed (privacy), `""` = missing. Parsing happens in silver.

**Key formats:**
- grades `TidID` `202106` = school year 2020-21 (June = end of year)
- survey/GSI `TidID` `202112` / `202110` = school year 2021-22
- national tests `SkoleAarID` `20222023` = school year 2022-23

---

## 3. Silver layer (`silver/*.parquet`)

Every fact row carries `organisasjonsnummer` (join to `schools`) and
`year_key` (start year of the school year, e.g. 2024 for 2024-25) + `skoleaar`.

| Table | Rows | Key columns |
|-------|------|-------------|
| `schools` | 604 | orgnr, navn, county/municipality, school type (+spesialskole flag), elevtall, antall_ansatte, **latitude/longitude** (553 schools), address |
| `geografi` | 361 | kommunekode -> kommunenavn + fylkeskode + fylkesnavn |
| `bullying` | ~174k | school x year x trinn x question: `andel_mobbet`, `antall_besvart` |
| `bullying_indeks` | ~6.6k | composite EUIndeks_1398 `andel_mobbet` (the headline metric) |
| `trivsel` | ~13k | wellbeing composite + "Trives du på skolen?": `score`, `andel_svar1..5` |
| `tema` | ~249k | vold/typer/utover/sierfra/VGO per answer alternative: `andel_besvart`, `score`, `standardavvik` |
| `grades` | ~30k | school x year x gradetype x fag: `snittkarakter` |
| `poeng` | ~1k | `grunnskolepoeng` |
| `nasjonaleprover` | ~7.5k | school x year x fag x trinn(5/8/9): `score`, `mastery` |
| `gsi_ressurs` | ~2.7k | school x year: `spesial_alle`, `forsterket_alle` (GSI report 1, school totals), `kompetanse_alle/tg1_4/tg5_7/tg8_10` (GSI report 2, andel) |

**GSI decode note (verified against real values):** the minority-language and
special-education school totals come from **GSI report 1 with `TrinnID(-10)`**
(data[0] of the response cell = school-level count, `*` = suppressed; report 2
returns unusable 0,00/* for these questions). Teacher competence comes from
**GSI report 2** per trinn group (data[0] = andel). Examples of correct values:
Haugenstua skole 522 students with forsterket norsk, Stovner 388, Vestli 368.

---

## 4. Gold layer — Power BI star schema (`gold/*.parquet`)

### Dimensions

**dim_school** (604 rows) — one row per school/educational unit
`school_key` (= organisasjonsnummer), `navn`, `skoletype` (Grunnskole /
Videregående / begge / Spesialskole), `er_grunnskole`, `er_videregaaende`,
`er_offentlig`, `er_privat`, `er_aktiv`, `er_spesialskole`, `fylkeskode`,
`fylkesnavn`, `area_key` (= kommunekode, join to dim_area), `kommunenavn`,
`elevtall`, `antall_ansatte`, `adresse`, `postnummer`, `poststed`,
**`latitude`, `longitude`** (map), `har_koordinater`.
*604 = 578 classified schools + 26 spesialskoler/ressurssentre/andre units
present in the data (NSR lists them with ErSkole=true but without the
grunnskole/vgs flag).*

**dim_area** (361 rows) — municipalities + counties
`kommunekode`, `kommunenavn`, `fylkeskode`, `fylkesnavn`, `latitude`,
`longitude` (computed centroid from school coordinates — for area-level maps).

**dim_date** (6 rows) — school years 2020-21 .. 2025-26
`year_key` (int, = start year), `skoleaar` ("2024-25"), `year_start`,
`year_end`, `start_date` (2024-08-01), `end_date` (2025-07-31).

**dim_subject** (94 rows) — `subject_key`, `subject_navn`, `subject_kategori`
(Karakter / Nasjonal prøve), `trinn`. Keys: `fag:{fag_id}` for grades,
`test:{fag}:{trinn}` for national tests.

**dim_question** (18 rows) — Elevundersøkelsen questions
`question_key` (= Spoersmaalkode, e.g. `EUSpoersmaal_Q11811`), `question_navn`
(Norwegian), `question_gruppe` ("Mobbing på skolen"), `question_kategori`
(Mobbing / Trivsel / Tema).

### Facts (all with `school_key` + `year_key`)

| Fact | Grain | Measures |
|------|-------|----------|
| `fact_bullying` | school x year x trinn x question | `andel_mobbet`, `antall_besvart` |
| `fact_bullying_indeks` | school x year x trinn | `andel_mobbet` (composite) |
| `fact_trivsel` | school x year x trinn x question | `score`, `andel_svar1..5`, `antall_besvart` |
| `fact_tema` | school x year x question x answer alternative | `andel_besvart`, `score`, `standardavvik`, `antall_besvart` (+`kategori`, `svaralternativ_navn`) |
| `fact_grades` | school x year x gradetype x subject | `snittkarakter` |
| `fact_poeng` | school x year | `grunnskolepoeng` |
| `fact_nasjonaleprover` | school x year x subject x trinn | `score`, `mastery` |
| `fact_kompetanse` | school x year | `kompetanse_alle`, `kompetanse_tg1_4/5_7/8_10` (andel) |
| `fact_gsi_ressurs` | school x year | `spesial_alle`, `forsterket_alle` (counts) |
| `fact_elever` | school x year | `elevtall` (per-year student count from GSI Q1) |

### Relationships (1:many)

```
fact_*            school_key        -> dim_school.school_key
fact_*            year_key          -> dim_date.year_key
dim_school        area_key          -> dim_area.kommunekode
fact_grades       subject_key       -> dim_subject.subject_key
fact_nasjonaleprover subject_key    -> dim_subject.subject_key
fact_bullying / fact_trivsel / fact_tema  question_key -> dim_question.question_key
```

## 4b. Power BI Project (`PowerBI/`)

The showcase report is a **PBIP** (Power BI Project) imported from the CSV
extract in `PowerBI/data/` (file-based, comma-separated, UTF-8, dot decimals —
no database). The semantic model is in TMDL under
`PowerBI/Report.SemanticModel/definition/`:

- **Dimensions:** `Skoler` (map lat/long), `Kommuner` (with centroids),
  `Dato`, `Fag`, `Sporsmal`.
- **Facts:** `Karakterer`, `Grunnskolepoeng`, `NasjonaleProver`, `Elevtall`,
  `Mobbetall`, `Trivselstall`.
- **Measures:** `Snitt karakter`, `Snitt grunnskolepoeng`,
  `Snitt nasjonal prøve`, `Snitt mestringsnivå`, `Antall elever`,
  `Antall skoler`, `Andel mobbet (sammensatt)`, `Andel mobbet (alle spørsmål)`,
  `Trivsel (snitt)`.
- **Report pages:** `kart` (map + slicers + hover tooltips + best-schools
  table), `resultater` (trends and per-municipality), `trivsel` (mobbing and
  wellbeing).
- Every authored JSON is validated against Microsoft's official PBIR schemas
  and all relationships/visual projections are checked by `build_pbip.py`.
- Open `PowerBI/Report.pbip` in Power BI Desktop; the data source is
  `PowerBI/data/*.csv` (absolute paths, refresh with Home → Refresh).

---

## 5. Power BI usage notes

- **Import** the parquet files from `gold/` (Power BI Desktop: Get Data >
  Parquet). All joins are on integer/string keys (no floats), so relationships
  resolve cleanly.
- **Maps:** `dim_school` latitude/longitude for school points; `dim_area`
  centroids for municipality bubbles. 530/578 schools have coordinates (91.7%);
  the 48 without are shown only in table views.
- **Pages:** filter `fact_*` by `dim_date.skoleaar`, `dim_school` filters
  (fylke/kommune/skoletype), `dim_question.question_kategori`.
- **Suppression:** `NULL` means prikket or no data — do not treat as 0.
  Examples: bullying `andel_mobbet` is non-null on 7% of rows (heavy
  suppression in 2021-23); `fact_bullying_indeks` is the aggregated headline
  (66% non-null); violence 2024-25+ school-level is almost entirely suppressed.
- **Grades exam caveat:** muntlig/skriftlig 2020-21/2021-22 are empty (exams
  cancelled, COVID) — no rows exist for those.
- **VGO:** `fact_tema` includes `kategori='vgo_mobbing'` (videregående);
  `dim_school.skoletype='Videregående'` separates them.
