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
| `schools` | 604 | orgnr, navn, county/municipality, school type (+spesialskole flag), elevtall, antall_ansatte, **latitude/longitude** (553 schools), zero-padded postnummer |
| `geografi` | 358 | deduplicated kommunekode -> normalized kommunenavn + fylkeskode + fylkesnavn |
| `bullying` | ~19.8k | school x year x trinn x question (3 victim questions only): `andel_mobbet`, `antall_mobbet` |
| `bullying_indeks` | ~6.6k | composite EUIndeks_1398 `andel_mobbet`, `antall_mobbet` (the headline metric) |
| `trivsel` | ~13.2k | wellbeing composite + "Trives du på skolen?": `score`, `andel_svar1..5`, `antall_besvart` |
| `tema` | ~212k | vold/typer/utover/sierfra/VGO (school totals only, `ProgramomraadeNivaa=0`) per answer alternative: `trinn_label`, `er_alle_svar`, `andel_besvart`, `score`, `standardavvik` |
| `grades` | ~30k | school x year x gradetype x fag: `snittkarakter` |
| `poeng` | ~963 | `grunnskolepoeng` (with `uss_skole_id_mapping` fallback) |
| `nasjonaleprover` | ~9.4k | school x year x fag x trinn(5/8/9): `score`, `usikkerhet` (± 95% CI), + 5th-grade `mestringsnivaa_1..3_pct`, `elever_totalt/deltatt`, `fritatt_pct` |
| `gsi_ressurs` | ~2.7k | school x year: `elevtall_alle`, `spesial_alle`, `forsterket_alle`, `kompetanse_alle` (%), `laerertetthet_alle/tg1_4/tg5_7/tg8_10` (students/teacher) |
| `arsverk` | ~2.7k | school x year: `laerere`, `laererarsverk`, `laererarsverk_undervisning`, `assistentarsverk` |

**Verified Udir API column semantics (confirmed against live `metadata.columns`):**
- **GSI report 1 (`TrinnID -10`):** school-level counts (`elevtall_alle`, `spesial_alle`, `forsterket_alle`, `*` = suppressed).
- **GSI report 2 (`Q17`):** `TrinnGruppeID(-10)` returns `kompetanse_alle` (`Andel undervisning gitt av lærere med godkjent utdanning`, %) in `data[0]` and `laerertetthet_alle` (`Lærertetthet i ordinær undervisning`, students/teacher) in `data[1]`. Per-trinn-group calls (`TG 15/16/14`) return **`laerertetthet_tg1_4/5_7/8_10`** (NOT competence %).
- **Nasjonale prøver:** Report 1 (8./9. trinn) returns `[Skalapoeng, Usikkerhet]` (95% CI, NOT mastery). Report 2 (5. trinn) returns 20 columns including `Usikkerhet`, `Mestringsnivå 1–3` (%), and participation counts.
- **Elevundersøkelsen table 150 (`Mobbing`):** `AntallBesvart` is the count of students who reported being bullied (renamed `antall_mobbet` in Silver/Gold/CSV).

---

## 4. Gold layer — Power BI star schema (`gold/*.parquet`)

### Dimensions

**dim_school** (604 rows in Gold; 455 grunnskoler in `PowerBI/data/Skoler.csv`)
`school_key` (= organisasjonsnummer), `navn`, `navn_unik` (disambiguates duplicate names across municipalities, e.g. `Smestad skole (Oslo)` vs `Smestad skole (Rælingen)`), `skoletype` (`Grunnskole` / `Videregående` / `Grunnskole og videregående` / `Spesialskole` / `Annen`), `fylkeskode`, `fylkesnavn`, `area_key`, `kommunenavn`, `elevtall`, `antall_ansatte`, `adresse`, `postnummer`, `poststed`, `latitude`, `longitude`, `har_koordinater`.

**dim_area** (358 deduplicated rows in Gold; 22 Oslo/Akershus rows in `PowerBI/data/Kommuner.csv`)
Unique `kommunekode`, normalized `kommunenavn`, `fylkeskode`, `fylkesnavn`, `latitude`, `longitude` (municipality centroids).

**dim_date** (7 rows: 2020-21 .. 2026-27)
`year_key`, `skoleaar`, `year_start`, `year_end`, `start_date`, `end_date`.

**dim_subject** (94 rows)
`subject_key`, `subject_navn`, `subject_kategori` (`Karakter` / `Nasjonal prøve`), `fag_gruppe` (unifies LK06/LK20 FagIDs), `trinn`.

**dim_question** (18 rows)
`question_key`, descriptive `question_navn`, `question_gruppe`, `question_kategori` (`Mobbing` / `Trivsel` / `Tema`).

### Facts (all PK-unique, 0 orphans, domain-validated in `build_gold.py` + `tests/test_data_quality.py`)

| Fact | Grain | Measures |
|------|-------|----------|
| `fact_bullying` | school x year x trinn x question (3 victim Qs) | `andel_mobbet`, `antall_mobbet` |
| `fact_bullying_indeks` | school x year x trinn | `andel_mobbet`, `antall_mobbet` (composite `EUIndeks_1398`) |
| `fact_trivsel` | school x year x trinn x question | `score`, `andel_svar1..5`, `antall_besvart` |
| `fact_tema` | school x year x trinn x kategori x question x svaralt | `trinn_label`, `er_alle_svar`, `andel_besvart`, `score`, `antall_besvart` |
| `fact_grades` | school x year x gradetype x subject | `snittkarakter` |
| `fact_poeng` | school x year | `grunnskolepoeng` |
| `fact_nasjonaleprover` | school x year x subject x trinn | `score`, `usikkerhet`, `elever_totalt`, `elever_deltatt`, `mestringsnivaa_1..3_pct`, `fritatt_pct` |
| `fact_kompetanse` | school x year | `kompetanse_alle` (%), `laerertetthet_alle/tg1_4/tg5_7/tg8_10` |
| `fact_gsi_ressurs` | school x year | `spesial_alle`, `forsterket_alle` (counts) |
| `fact_elever` | school x year | `elevtall` (per-year student count from GSI Q1) |
| `fact_ansatte` | school x year | `laerere`, `laererarsverk`, `laererarsverk_undervisning`, `assistentarsverk` |

## 4b. Power BI Project (`PowerBI/`)

The showcase report is a **PBIP** (Power BI Project) imported from the CSV extract in `PowerBI/data/` via a portable Power Query parameter `DataFolder` (`expressions.tmdl`):

- **Dimensions:** `Skoler` (with `navn_unik`, lat/lon `dataCategory`), `Kommuner`, `Dato` (`sortByColumn: year_key`), `Fag` (`fag_gruppe`, `test_fag`), `Sporsmal`.
- **Facts:** `Karakterer`, `Grunnskolepoeng`, `NasjonaleProver`, `Elevtall`, `Ansatte`, `Kompetanse`, `Mobbetall`, `Trivselstall`, `Skolemiljo` (bullying types, perpetrator share, school safety/violence, reporting culture).
- **Measures:** 61 DAX measures organized into 10 display folders in `MeasuresArchive`, including suppression-adjusted shares, YoY deltas, `Karaktergap (Standpunkt - Eksamen)`, `Godkjent lærerkompetanse %`, `Lærertetthet` / lærernorm compliance, 5th-grade `Mestringsnivå 1-3 %`, `Datadekning mobbing %`, and school-safety/bullying-type indicators.
- **Theme & Pages:** Custom **OsloSchoolsNordic** theme with 11 executive pages (`Oversikt`, `Skolekart`, `Nasjonale prøver`, `Ungdomsskole resultater`, `Trivsel og mobbing`, `Skolemiljø og trygghet`, `Kompetanse og lærernorm`, `Ansatte og bemanning`, `Spesialundervisning`, `Kvalitetsmatrise og risiko`, `Skolesammenligning`) + 1 tooltip page (`Indeks – forklaring`), validated against Microsoft's official Fabric PBIR JSON schemas with 0 schema errors, 0 broken refs, and 0 layout overlaps.

---

## 5. Quality Verification

- Run `python scripts/validate_bronze.py` (bronze audit)
- Run `python scripts/build_silver.py && python scripts/build_gold.py` (97 gold integrity checks)
- Run `python scripts/export_powerbi_csv.py && python scripts/check_powerbi_csv.py` (CSV integrity)
- Run `python scripts/build_pbip.py --force-pages` (PBIP build + Fabric PBIR schema & layout check)
- Run `python -m unittest discover -s tests -v` (automated regression & quality suite)
