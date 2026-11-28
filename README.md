# OsloSchools — School Analytics & Power BI Solution (Oslo & Akershus)

A reproducible, file-based analytics pipeline and **Power BI** reporting solution covering primary and lower-secondary schools (*grunnskoler*) in **Oslo and Akershus**, built exclusively on open Norwegian public-sector APIs (Udir and SSB).

- **Scope (Power BI model):** **455 primary & lower-secondary schools** across **22 municipalities** (160 Oslo, 295 Akershus; *barneskole 1–7*, *ungdomsskole 8–10*, *kombinert 1–10*, and *spesialskole*), all geocoded. *(The Bronze/Silver/Gold data layers cover all 605 school units, including upper-secondary schools.)*
- **Time horizon:** School years **2020–21 to 2026–27** (automatically discovers new school years when published by Udir).
- **Power BI report:** 11 executive pages + 1 report-page tooltip, custom Nordic theme (`OsloSchoolsNordic.json`), 61 DAX measures, and 166 PBIR files validated against Microsoft's official Fabric JSON schemas.
- **Automated quality assurance:** 97 Gold-layer integrity checks, 100% foreign-key verification across all 14 CSV tables, and an automated unit-test suite executed at the end of every pipeline run.

---

## Quick Start

### 1. Refresh Data (One-Click Updater)
Double-click **`start.bat`** (Windows) or run `python app.py` (cross-platform).

- Creates `.venv` and installs dependencies (`pandas`, `pyarrow`, `jsonschema`) automatically on first run.
- Opens the local web dashboard at **`http://127.0.0.1:8785`** (automatically selects the next free port if occupied).
- Click **▶ Kjør full oppdatering** for a full API + data build + quality gate run, or **⚡ Kun lokal rebuild** to rebuild Silver, Gold, CSVs, and run all quality checks locally in ~25 seconds. Routine refreshes only update data (`PowerBI/data/*.csv`) and never touch `PowerBI/Report.pbip` or `Report.pbix`.
- Live step-by-step progress streams simultaneously to both the browser dashboard and the console window.
- CLI alternatives: `python scripts/pipeline.py` (full) or `python scripts/pipeline.py --local` (local rebuild + quality gate).

### 2. Open & Refresh in Power BI Desktop
1. Open **`PowerBI/Report.pbip`** in Power BI Desktop.
2. Click **Oppdater** (*Refresh*). All 14 CSV tables load via the portable **`DataFolder`** Power Query parameter with explicit `"en-US"` number parsing (safe on Norwegian `nb-NO` Windows installations).
   - If you move the repository folder, update `DataFolder` under *Transformer data → Rediger parametere* (or run `python scripts/build_pbip.py --data-dir "<path>"`).
3. Save as **`PowerBI/Report.pbix`** when you want a single shareable file. Local-only Desktop caches (`.pbi/cache.abf`, `.pbi/localSettings.json`) are gitignored automatically.

For full table, column, and DAX measure definitions, see [`docs/data_dictionary.md`](docs/data_dictionary.md).

---

## Power BI Report Overview

| # | Page | Key Indicators & Visuals |
|---|------|--------------------------|
| 1 | **Oversikt** | Executive KPIs (schools, students, academic index with hover tooltip, bullying rate, approved teacher competence), municipality ranking, index vs. wellbeing scatter, school overview table |
| 2 | **Skolekart** | Interactive bubble map of all 455 geocoded schools, summary KPIs, and top-school table |
| 3 | **Nasjonale prøver** | Reading, Numeracy, and English (grades 5, 8, 9) — trends, municipality comparison, and 5th-grade mastery distribution (*Mestringsnivå 1–3*) |
| 4 | **Ungdomsskole resultater** | Coursework vs. exam grades (*Karaktergap*), *grunnskolepoeng* trends, and subject breakdown (LK06/LK20 unified) |
| 5 | **Trivsel og mobbing** | Composite bullying indicator (`EUIndeks_1398`), wellbeing (`EUIndeks_1379`), YoY delta, data coverage %, and follow-up table |
| 6 | **Skolemiljø og trygghet** | Bullying types (verbal, social, physical, digital), perpetrator share (school & digital), reporting culture (*meldekultur*), and school safety / violence (*Trygt miljø*) |
| 7 | **Kompetanse og lærernorm** | Approved teacher competence (%), student/teacher ratio (*lærertetthet*) by grade band (1–4, 5–7, 8–10), and grade 1–4 teacher-norm compliance (`≤ 15`) |
| 8 | **Ansatte og bemanning** | GSI staffing FTEs (*lærerårsverk*, *assistentårsverk*) and teachers/assistants per 100 students |
| 9 | **Spesialundervisning** | Suppression-adjusted shares of special education and reinforced Norwegian (*forsterket norsk*), trends, and school scatter |
| 10 | **Kvalitetsmatrise og risiko** | Multi-dimensional priority matrix combining academic index, bullying, competence, and staffing |
| 11 | **Skolesammenligning** | Side-by-side multi-school benchmark view |

---

## Architecture

```
Public APIs (NSR · Elevundersøkelsen · Udir Statistikkportalen · SSB Klass)
       │  Steps 1–7: Incremental ingestion (JSON)
       ▼
  bronze/          Raw unmodified API responses (source of truth)
       │  Steps 8–9: Validation + cleaning, typing, key mapping (Parquet)
       ▼
  silver/          Deduplicated, typed Parquet tables (* -> NULL, Viken -> Akershus)
       │  Step 10: Star-schema modeling + 97 integrity checks (Parquet)
       ▼
  gold/            5 dimensions + 11 fact tables
       │  Steps 11–12: Power BI CSV extract + read-only automated quality gate
       ▼
  PowerBI/data/    14 CSVs loaded by PowerBI/Report.pbip (TMDL + 11-page PBIR)
```

---

## Data Sources & API Endpoints

All sources are open Norwegian public datasets requiring no API keys.

### 1. Nasjonalt skoleregister (NSR) — School Registry & Geolocation
- **Base URL:** `https://data-nsr.udir.no`
- **Endpoints used:**
  - `GET /v4/enheter/fylke/{03|32}?antallperside=1000&sidenummer={n}` — county school listings (Oslo `03`, Akershus `32`)
  - `GET /v4/enhet/{organisasjonsnummer}` — detailed school profile (address, postcode, GPS coordinates, school levels, student and employee counts)
- **What we extract:** Authoritative master list of schools filtered to active educational units (excluding non-school administrative entities), disambiguated display names (`navn_unik`), coordinates (431 exact school GPS + 24 municipality-centroid fallbacks in the Power BI scope), and school categories.

### 2. Elevundersøkelsen — Udir Statistikkbanken (Wellbeing, Bullying & School Safety)
- **Base URL:** `https://api.statistikkbanken.udir.no/api/rest/v2/Eksport`
- **Endpoints used:**
  - `GET /{eksportId}/data?filter=TidID({year})_EnhetID(-12)_EnhetNivaa({4|3})_Fylkekode({03|30|32})_KjoennID(-10)&format=0&sideNummer={n}`
  - `GET /{eksportId}/filterverdier` — automatic discovery of available school years and question codes
- **Export tables used:**
  - `148` — Learning environment indicators (*Trivsel*: composite `EUIndeks_1379` + individual question `Q6832`)
  - `149` — Theme questions (*Trygt miljø* / violence indicators, bullying types, perpetrator share, and reporting culture)
  - `150` — Primary/lower-secondary bullying (3 victim questions + composite indicator `EUIndeks_1398`)
  - `153` — Upper-secondary (*videregående*) bullying
- **What we extract:** Annual school-level percentages and mean scores (1–5 scale) for 2021–22 through 2025–26, with full pagination verified against `RaderTotalt` and historical Viken (`30`) codes normalized to Akershus (`32`).

### 3. Udir Statistikkportalen (USS / Analysebrettet) — Grades, National Tests & GSI Resources
- **Base URL:** `https://statistikkportalen.udir.no/api/rapportering/rest/v1`
- **Endpoints used:**
  - `GET /Statistikk/{tabell}/{rapport}/{versjon}/filterVerdier` — school ID (`skole_id`) to `organisasjonsnummer` mapping, subject catalog, and school-year discovery
  - `GET /Statistikk/{tabell}/{rapport}/{versjon}/data?radSti=...&filter=...` — school-level statistical rows
- **Tables & reports used:**
  - `ResultatFagG` (Report 1) — 10th-grade coursework (*standpunkt*), written exam, and oral exam average grades per subject (`2020–21` to `2025–26`; 2020–22 cancelled exams recorded as empty)
  - `ResultatG` (Report 1) — average *grunnskolepoeng* per school (`2020–21` to `2025–26`)
  - `NasjonaleProver` (Reports 1 & 2) — school-level national test scale scores, confidence intervals (`usikkerhet`), participation, and 5th-grade mastery levels 1–3 (`2022–23` to `2026–27`)
  - `GSI` (Report 2) — teacher competence share (*godkjent lærerkompetanse*), student/teacher ratios (*lærertetthet*) overall and by grade band (1–4, 5–7, 8–10), student counts, special education, reinforced Norwegian (*forsterket norsk*), and teacher/assistant FTEs (*årsverk*) (`2020–21` to `2025–26`)

### 4. SSB Klass — Official Geography Reference
- **Base URL:** `https://data.ssb.no/api/klass/v1`
- **Endpoints used:**
  - `GET /classifications/104/codes?from=2024-01-01` — official Norwegian county codes (*fylker*)
  - `GET /classifications/131/codes?from=2024-01-01` — official Norwegian municipality codes (*kommuner*)
- **What we extract:** Standardized county and municipality reference tables used to normalize historical Viken codes (`30xx`) to current Akershus (`32xx`) and Oslo (`0301`).

---

## Implementation Status (Working vs. Pending)

### Working & Validated

| Domain | Source | Coverage (Oslo + Akershus) | Years | In Power BI |
|--------|--------|----------------------------|-------|-------------|
| School master & coordinates | NSR | 455 grunnskoler (605 total units) | Current | Yes (`Skoler`) |
| Counties & municipalities | SSB Klass | 2 counties, 22 municipalities | Current | Yes (`Kommuner`) |
| Grades (standpunkt & exams) | USS (`ResultatFagG`) | ~155–163 ungdomsskoler | 2020–21 – 2025–26 | Yes (`Karakterer`) |
| Grunnskolepoeng | USS (`ResultatG`) | ~155–162 ungdomsskoler | 2020–21 – 2025–26 | Yes (`Grunnskolepoeng`) |
| National tests (grades 5, 8, 9) | USS (`NasjonaleProver`) | ~320 grade 5; ~160–180 grade 8/9 | 2022–23 – 2026–27 | Yes (`NasjonaleProver`) |
| Student counts, special ed & reinforced Norwegian | USS (`GSI`) | ~450 schools | 2020–21 – 2025–26 | Yes (`Elevtall`) |
| Staffing & FTEs (*årsverk*) | USS (`GSI`) | ~450 schools | 2020–21 – 2025–26 | Yes (`Ansatte`) |
| Teacher competence & *lærertetthet* | USS (`GSI`) | ~450 schools | 2020–21 – 2025–26 | Yes (`Kompetanse`) |
| Bullying (composite + 3 core questions) | Elevundersøkelsen (`150`) | ~414–429 schools | 2021–22 – 2025–26 | Yes (`Mobbetall`) |
| Wellbeing (*Trivsel*) | Elevundersøkelsen (`148`) | ~414–429 schools | 2021–22 – 2025–26 | Yes (`Trivselstall`) |
| Bullying types, perpetrator, reporting & school safety (violence) | Elevundersøkelsen (`149`) | 422 schools (perpetrator), 242 (types), 183 (safety) | 2021–22 – 2025–26 | Yes (`Skolemiljo`) |
| Upper-secondary (*VGO*) bullying | Elevundersøkelsen (`153`) | ~77–83 VGS schools | 2021–22 – 2025–26 | Gold only (`fact_tema`) |

### Pending / Future Extensions

| Item | Status | Notes |
|------|--------|-------|
| **Upper-secondary (*videregående*) analytics** | Pending | VGO bullying is ingested into Bronze/Silver/Gold; VGO grades, absence, completion, and economy (`ResultatFagV`, `GjennomfoeringV`, `OekonomiV`) can be added via the same USS API. |
| **Additional Elevundersøkelsen indicators** | Pending | Table `148` also provides *Støtte fra lærer*, *Mestring*, *Motivasjon*, *Læringskultur*, and *Elevdemokrati* at school level. |
| **County/municipality aggregates for *Trygt miljø* (violence)** | Not published by Udir | Because *Trygt miljø* is an optional survey theme, Udir only publishes school-level rows (`EnhetNivaa=4`) and leaves national/county/municipality cells blank (`None`); school-level cells are also heavily suppressed from 2024–25 onward. |
| **Staff / parent surveys (*Lærer- og Foreldreundersøkelsen*)** | Not available in open APIs | Published by Udir only as national/county reports, not at individual school level. |
| **Detailed minority-language counts** | Privacy-restricted | Open data provides GSI *forsterket opplæring i norsk* as a proxy; full counts require formal data access (*innsyn*) from Udir. |

---

## Data Quality & Governance

- **Privacy suppression (`*`) preserved as `NULL`:** Suppressed cells are never converted to `0`. Ratio measures for *spesialundervisning* and *forsterket norsk* restrict the denominator strictly to schools with unsuppressed values, and *Datadekning mobbing %* makes suppression transparent directly in the report.
- **Administrative reform normalization:** Historical Viken (`30`) county and municipality codes (2020–23) are mapped cleanly to current Akershus (`32`) and Oslo (`0301`) with zero duplicate keys.
- **API safeguard checks:** `validate_bronze.py` verifies complete pagination (`RaderTotalt`) and detects silent API year-fallback contamination (e.g., cancelled COVID exam years).
- **End-to-end automated quality gate (`scripts/quality_gate.py`):** Runs as Step 12 of every update — read-only verification of all Gold primary keys and domain bounds, 100% foreign-key coverage across all 14 Power BI CSVs, PBIR schema validity across all 166 report files, Desktop compatibility rules, and updater app health.

---

## Project Structure

```
OsloSchools/
├── start.bat                  # One-click Windows launcher
├── app.py                     # Local updater web UI + live console streamer (port 8785)
├── requirements.txt           # pandas, pyarrow, jsonschema
├── docs/
│   └── data_dictionary.md     # Table, column, relationship, and DAX documentation
├── PowerBI/
│   ├── Report.pbip            # Power BI Project entry point (TMDL + PBIR)
│   ├── Report.pbix            # Saved single-file Power BI bundle
│   ├── Report.SemanticModel/  # TMDL model (14 CSV tables + MeasuresArchive)
│   ├── Report.Report/         # Nordic theme + 11 executive pages + tooltip
│   ├── _schemas/              # Official Microsoft Fabric PBIR schemas (offline validation)
│   └── data/*.csv             # 14 UTF-8 CSV extracts loaded by Power BI
├── scripts/
│   ├── pipeline.py            # 12-step data-refresh orchestrator (--local for fast rebuild)
│   ├── build_skole_fylke_mapping.py / build_uss_skole_id_mapping.py / build_school_details.py
│   ├── ingest_elevundersokelsen.py / ingest_karakterer.py / ingest_ressurser.py / ingest_geografi.py
│   ├── validate_bronze.py     # Bronze data quality & completeness audit
│   ├── build_silver.py        # Cleaned & typed Parquet tables
│   ├── build_gold.py          # Star-schema Parquet + 97 integrity checks
│   ├── export_powerbi_csv.py  # Compact grunnskole CSV export
│   ├── check_powerbi_csv.py   # Standalone CSV referential-integrity check
│   ├── quality_gate.py        # Final read-only validation step (CSV + unittest + freshness)
│   ├── build_pbip.py          # Developer tool: regenerate TMDL/PBIR from code (not run on refresh)
│   └── fetch_pbir_schemas.py  # Developer tool: download official Fabric PBIR schemas offline
├── tests/
│   └── test_data_quality.py   # Automated end-to-end test suite
├── bronze/                    # Raw API JSON archives
├── silver/                    # Cleaned Parquet layer
└── gold/                      # Star-schema Parquet layer
```

---

## Licenses

All Udir and SSB datasets are published under **Norsk lisens for offentlig data (NLOD)** — free to copy, combine, and publish with attribution.
