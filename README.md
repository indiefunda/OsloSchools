# OsloSchools — Power BI Dataset for Schools in Oslo & Akershus

## Project Goal

Build a **complex Power BI dataset** with reporting on schools in **Oslo and Akershus** counties, Norway. The dataset must support:

- A **map** showing where schools are located
- **Filters** by school, area (county/municipality), **school year**, and **course/subject** (e.g. Maths, Reading, English)
- Metrics for each school/area:
  - **Number of students** (Elevtall)
  - **Number of employees** (AntallAnsatte)
  - **Share of teachers with vs. without required studies/competence** (kompetanse)
  - **Average grades** of students (karakterer)
  - **Bullying numbers** (mobbing from Elevundersøkelsen)
  - **National test results** (nasjonale prøver)

## ⚠️ IMPLEMENTATION STATUS (read this first)

This is the honest, current state of what has been built in the bronze layer.

**✅ DONE (working, data in `/bronze/`):**
| Data | Source | Files | Notes |
|------|--------|-------|-------|
| Grunnskole bullying (mobbing) | Elevundersøkelsen table 150 | `gs_mobbing_*.json` (5 years) | 3 questions, per school×year×trinn, both counties |
| **Mobbing composite indicator** | Elevundersøkelsen table 150 | `gs_mobbing_indeks_*.json` (5 years) | `EUIndeks_1398` "Mobbing på skolen" — single `AndelMobbet` per school×year covering all 3 bullying questions |
| **Trivsel (wellbeing) indicator** | Elevundersøkelsen table 148 | `gs_trivsel_*.json` (5 years) | `EUIndeks_1379` — mean Score (1-5) + answer-option distribution per school×year |
| **Trivsel: "Trives du på skolen?"** | Elevundersøkelsen table 148 | `gs_trivsel_skolen_*.json` (5 years) | `Q6832` — the individual wellbeing question feeding the composite (andel per answer option) |
| **Bullying TYPES (what kind)** | Elevundersøkelsen table 149 | `gs_mobbing_typer_*.json` (5 years) | `Q335/355/380` "...på en eller flere av disse måtene?" — utestengt, slått, kalt stygge ting, holdt utenfor, etc. (per answer alternative) |
| **Perpetrator (andel som mobber)** | Elevundersøkelsen table 149 | `gs_mobbing_utover_*.json` (5 years) | `Q364/667/369` — "har du selv vært med på å mobbe?" (skolen, digitalt) |
| **Reporting culture** | Elevundersøkelsen table 149 | `gs_mobbing_sierfra_*.json` (5 years) | `Q668` — "pleier elevene å si fra til lærerne hvis noen blir mobbet?" ⚠️ sparse upstream (7-32 schools) |
| **VGO mobbing (videregående)** | Elevundersøkelsen table 153 | `vgo_mobbing_*.json` (5 years) | `Q334/354/379` + `Q353` "gjorde skolen noe for å hjelpe deg?" + `Q668`; school level = EnhetNivaa 3; 77-83 VGS schools |
| Grunnskole violence (vold/knives/fights) | Elevundersøkelsen table 149 | `gs_vold_*.json` (5 years) | "Trygt miljø" theme. **2021-22 to 2023-24: complete. 2024-25/2025-26: school-level data heavily suppressed upstream (~5-16 schools publish); use county/kommune level for those years** |
| **Grunnskole grades (karakterer)** | **USS API** | `karakterer/*.json` (6y × 3 types) | Per school×subject×grade-type average grade |
| **Grunnskolepoeng** | **USS API** | `grunnskolepoeng/*.json` (6 years) | Average grunnskolepoeng per school |
| **Nasjonale prøver 8/9 (school level)** | **USS API** | `nasjonale_proever_skole/*.json` (4y × 3 subjects) | Regning/Lesing/Engelsk, 8th+9th grade |
| **Nasjonale prøver 5 (school level)** | **USS API** | `nasjonale_proever_skole/*_5trinn.json` (4y × 3 subjects) | Regning/Lesing/Engelsk, 5th grade |
| **Lærer kompetanse (with/without studies)** | **USS API** | `laerer_kompetanse/*.json` (6 years) | Share of teaching by competent teachers |
| **GSI student resources** | **USS API** | `gsi_elever/*.json` (6 years) | GSI Q1 elevtall, Q2 spesialundervisning, Q3 **forsterket opplæring i norsk** (minority-language proxy). ⚠️ Raw 48-value `verdier` arrays — column layout = Analysebrettet GSI report definition (silver-layer mapping) |
| **School details + coordinates** | NSR API | `school_details.json` | 604 units (578 schools + 26 spesialskoler/ressurssentre), 553 with map coordinates |
| School↔county mapping | NSR + statistikkbank | `skole_fylke_mapping.json` | **578 real schools** (240 Oslo + 338 Akershus) |
| USS skole_id↔org mapping | USS filterVerdier | `uss_skole_id_mapping.json` | **Join key**: maps USS `skole_id` → NSR `organisasjonsnummer` |
| School org-number list | NSR | `oslo_akershus_orgs.json` | 578 real schools (excludes gyms/companies) |
| Counties & municipalities | SSB Klass | `fylker.json`, `kommuner.json` | 17 counties, 361 municipalities |

**❌ NOT YET IMPLEMENTED (gaps to address):**
| Data | Why missing | Effort |
|------|-------------|--------|
| **Videregående (VGO)** grades/absence/completion | VGO mobbing is now done; the rest of the USS VGO scheme not yet added | Medium |
| **Teacher/staff survey (Lærerundersøkelsen)** | ⚠️ NOT available per school in any open API (see KEY GAPS #7) | N/A |
| **Learning-environment indicators (elevundersøkelse)** | Only Trivsel fetched so far; rest of table 148 available | Low |

**The safety data you specifically asked about (drugs, knives, fights):**
- **Knives/weapons & fights/violence** — ✅ available in `gs_vold_*.json` (Tema table 149, "Trygt miljø" theme, question 388 = "angrepet med våpen") for **2021-22 to 2023-24** at school level. ⚠️ **For 2024-25 and 2025-26, Udir heavily suppresses school-level violence cells** (the redesigned survey publishes school-level vold data for only ~5-16 of 578 schools). For those years, query county/kommune-level aggregates (EnhetNivaa 2/3) instead — the school-level files contain what the API publishes.
- **Drugs** — ❌ **NOT a topic in the Elevundersøkelsen.** The student survey does not ask about drugs/narcotics. There is no drug data in any of these sources.

### ⚠️ IMPORTANT: Real school counts (the NSR "ErSkole" filter includes JUNK)
The NSR `ErSkole == true` filter returns **not just schools but also school-owner companies, gyms, padel courts, and consulting firms** that happen to be registered as school units. In Oslo this inflated the count to 1306 "units", but only **240 are real schools** (171 grunnskoler + 80 videregående).

**The correct filter for REAL schools is:**
```
ErSkole == true AND (ErGrunnskole == true OR ErVideregaaendeSkole == true)
```
This keeps public + private schools but excludes the junk (gyms, companies). Real counts:
- **Oslo**: 240 real schools (171 grunnskoler + 80 videregående; 203 public + 37 private)
- **Akershus**: 338 real schools (293 grunnskoler + 55 videregående; 303 public + 35 private)

**Plus 26 additional educational units** (spesialskoler, ressurssentre,
"forsterket skoletilbud", some steinerskoler) that NSR lists with
`ErSkole == true` but WITHOUT the grunnskole/vgs flag — they are included in
the model because they appear in the actual data (GSI, elevundersøkelsen) and
have students. Total **604 units** (248 Oslo + 356 Akershus), of which **553
have map coordinates**. Non-school NSR units (gyms, padel, companies) and
kommune-level SENTRALT aggregates are excluded from the facts.

### ⚠️ IMPORTANT: Join key between USS data and NSR data
The **USS API** (grades, grunnskolepoeng, national tests, teacher competence) uses an **internal `skole_id`** (e.g. `6047`), NOT the NSR organisation number (e.g. `974589648`). To join USS data to the NSR school master data (locations, student counts, etc.), use the **`bronze/nsr/uss_skole_id_mapping.json`** which maps `skole_id` → `organisasjonsnummer`. All USS-derived bronze files now include the `organisasjonsnummer` field.

### 📊 DATA QUALITY — what we can CONFIDENTLY report on
Coverage = distinct schools with data (after full audit).

| Dataset | Oslo schools | Akershus schools | Years | Status |
|---------|-------------|------------------|-------|--------|
| Grades (standpunkt) | 67-70 | 87-93 | 2020-21 to 2025-26 (6y) | ✅ **Solid** |
| Grades (muntlig/skriftlig eksamen) | 60-68 | 85-91 | 2022-23 to 2025-26 (4y) | ✅ **Solid** (exams cancelled 2020-21/2021-22 → files are `[]`) |
| Grunnskolepoeng | 65-70 | 88-92 | 2020-21 to 2025-26 (6y) | ✅ **Solid** |
| National tests 8/9 | 69-71 | 89-110 | 2022-23 to 2025-26 (4y) | ✅ **Solid** |
| National tests 5 | 120-125 | 194-201 | 2022-23 to 2025-26 (4y) | ✅ **Solid** |
| Teacher competence | 163-167 | 287-299 | 2020-21 to 2025-26 (6y) | ✅ **Solid** |
| Bullying | yes | yes | 2021-22 to 2025-26 (5y) | ✅ **Solid** |
| Bullying composite (andel mobbet) | ~414-429 | ~414-429 | 2021-22 to 2025-26 (5y) | ✅ **Solid** |
| Bullying types (what kind) | ~405-417 | ~405-417 | 2021-22 to 2025-26 (5y) | ✅ **Solid** |
| Perpetrator (andel som mobber) | ~414-429 | ~414-429 | 2021-22 to 2025-26 (5y) | ✅ **Solid** |
| Reporting culture (Q668) | 7-32 | 7-32 | 2021-22 to 2025-26 (5y) | ⚠️ **Sparse upstream** (question rarely published at school level) |
| VGO mobbing | 77-83 | 77-83 | 2021-22 to 2025-26 (5y) | ✅ **Solid** (of 135 VGS schools) |
| Trivsel/wellbeing | ~414-429 | ~414-429 | 2021-22 to 2025-26 (5y) | ✅ **Solid** |
| Trivsel "Trives du på skolen?" | ~414-429 | ~414-429 | 2021-22 to 2025-26 (5y) | ✅ **Solid** |
| GSI student resources (elevtall/spesialundervisning/forsterket norsk) | 163-167 | 287-299 | 2020-21 to 2025-26 (6y) | ✅ **Solid** (clean school-level counts; `*` where prikket) |
| Violence/knives | yes | yes | 2021-22 to 2025-26 (5y) | ⚠️ **Solid 2021-22→2023-24; 2024-25/2025-26 school-level heavily suppressed upstream** |
| Map coordinates | 553 of 604 | | current | ✅ **Solid** |

**Notes on coverage:**
- **Grades/poeng/tests** only cover **grunnskoler with 10th grade** (ungdomsskoler) that have data — NOT barneskoler (1-7) or videregående. This is expected, not a gap.
- **National tests** only exist for **2022-23 to 2025-26** (the API has no earlier years).
- **5th-grade national tests** cover fewer schools (5th grade is held in barneskoler).
- Coverage is consistent across years (no big year-to-year gaps).

### ⚠️ CRITICAL FIXES MADE (do not repeat these bugs)
1. **National tests used wrong year format.** The API uses `SkoleAarID` (8-digit, e.g. `20222023`), NOT the grade `TidID` format (`202106`). Using the wrong format caused the API to silently return the **default (latest) year** for all files. **Fixed** — national tests now use `SkoleAarID` and have correct per-year data.
2. **Teacher competence used wrong TidID format.** GSI uses `TidID` ending in `10` (e.g. `202110`), NOT `06`. **Fixed.**
3. **2023-24 school year is under Viken, not Akershus.** The 2023-24 school year ran Aug 2023-Jun 2024, before the Jan 2024 county reform. So Akershus data for 2023-24 is under Viken (-535), not Akershus (-785). **Fixed.**
4. **National tests missing 5th grade.** Only 8th/9th (Report 1) was fetched. **Added** 5th grade (Report 2).
5. **No map coordinates.** The NSR detailed endpoint was never run. **Added** `school_details.json` with 530 coordinates (reproducible via `scripts/build_school_details.py`).
6. **Exam-grade year fallback (2020-21/2021-22 contamination).** The USS grades API **silently returns the latest year's data when the requested TidID has no data** — `oslo_muntlig/skriftlig_eksamen_202106/202206.json` were byte-identical to the 2025-26 files (muntlig/skriftlig eksamen were cancelled during COVID, so the API fell back). **Fixed** — `ingest_karakterer.py` never fetches exam grades for 2020-21/2021-22 (writes `[]`), and a generic fallback detector rewrites any earlier year whose content is byte-identical to a later year as `[]`. `scripts/validate_bronze.py` flags any recurrence.
7. **Truncated Elevundersøkelsen pagination.** The statistikkbanken API paginates via `sideNummer` (pages are disjoint), but the old ingestion stopped after page 1 for large result sets — the violence table files contained only **19-33% of rows** and the Viken-era mobbing files were also truncated (missing the "mobbet av voksne" question entirely). **Fixed** — `ingest_elevundersokelsen.py` now fetches all pages, validates the row count against the API's `RaderTotalt`, and **refuses to write a truncated file** (raises instead).
8. **Viken-era filtering dropped schools.** The old code filtered Viken(30) rows using an org-number whitelist built from a single year's data (77 Akershus schools — incl. all VGS — had no old code and their rows were dropped). **Fixed** — filtering now uses each row's own `Kommunekode` (3019-3037 = old Akershus municipalities).
9. **`ingest_ressurser.py` was not actually incremental.** The API fetch happened *before* the file-existence check, so every re-run hammered the API. **Fixed** — fetches are now lazy (`save_if_missing`).

## Architecture

This repository follows a **medallion architecture** (Bronze → Silver → Gold):

```
┌─────────────────────────────────────────────────────────────────────┐
│                         DATA SOURCES (raw)                          │
│                                                                     │
│  NSR API            Elevundersøkelsen      Nasjonale prøver         │
│  (school master)    (statistikkbank)       (CSV files)              │
│  data-nsr.udir.no   apikonsoll...          udir.no/contentassets    │
└──────────────────────────────┬──────────────────────────────────────┘
                               │ ingest
┌──────────────────────────────▼──────────────────────────────────────┐
│                          BRONZE LAYER                               │
│  Raw, unmodified data pulled from APIs, stored as-is                │
│  /bronze/nsr/            - school master data (JSON)                │
│  /bronze/elevundersokelsen/ - bullying/learning env (CSV/JSON)      │
│  /bronze/nasjonale_prover/  - national test raw scores (CSV)        │
└──────────────────────────────┬──────────────────────────────────────┘
                               │ transform
┌──────────────────────────────▼──────────────────────────────────────┐
│                          SILVER LAYER                               │
│  Cleaned, joined, deduplicated, typed tables                        │
│  /silver/schools.parquet        - one row per school                │
│  /silver/bullying.parquet       - one row per school×year×question  │
│  /silver/learning_env.parquet   - one row per school×year×indicator │
│  /silver/grades.parquet         - one row per school×year×subject   │
│  /silver/national_tests.parquet - one row per school×year×subject   │
└──────────────────────────────┬──────────────────────────────────────┘
                               │ model
┌──────────────────────────────▼──────────────────────────────────────┐
│                           GOLD LAYER                                │
│  Star schema for Power BI: dim_school, dim_date, dim_subject,       │
│  dim_area, fact_* tables                                            │
│  /gold/*.parquet                                                    │
└──────────────────────────────┬──────────────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────────────┐
│                          POWER BI                                   │
│  Import the Gold-layer parquet files, build the report              │
└─────────────────────────────────────────────────────────────────────┘
```

---

# DATA SOURCE RESEARCH — COMPLETE FINDINGS

This section documents **every** data source that was researched, what it contains, how it connects, what is usable, and what is missing. **Read this before implementing the bronze layer.**

---

## 1. Nasjonalt skoleregister (NSR) API — SCHOOL MASTER DATA ✅ PRIME SOURCE

**Base URL:** `https://data-nsr.udir.no`
**OpenAPI spec:** `https://data-nsr.udir.no/swagger/v4/swagger.json`
**Swagger UI:** `https://data-nsr.udir.no/swagger/index.html`
**License:** Norsk lisens for offentlig data (NLOD) — free to use commercially
**Auth:** None required (open API)
**Data source:** Brønnøysundregisteret (Brreg) + Grunnskolens Informasjonssystem (GSI) + VIGO
**Update cadence:** Imports from Brreg daily 01:00–02:00

### What it provides
This is the **master registry of all Norwegian schools**. It is the backbone of the whole dataset — it provides the school dimension with coordinates (for the map), student counts, employee counts, and grade levels.

### API Endpoints (v4)

| Endpoint | Purpose |
|----------|---------|
| `GET /v4/enheter` | List all units (paginated, 1000/page) |
| `GET /v4/enheter/fylke/{fylkesnummer}` | List units in a county |
| `GET /v4/enheter/kommune/{kommunenummer}` | List units in a municipality |
| `GET /v4/enheter/skolekategori/{skolekategoriid}` | List units by school category |
| `GET /v4/enheter/sok?navn=...` | Search units by name |
| `GET /v4/enheter/endretetter?dato=...` | Incremental updates (units changed after a date) |
| `GET /v4/enhet/{organisasjonsnummer}` | **Detailed unit** (has coordinates, student/employee counts) |
| `GET /v4/skolekategorier` | Reference: school categories |
| `GET /v4/naeringskoder` | Reference: industry codes |
| `GET /v4/maalformer` | Reference: language forms |
| `GET /v4/organisasjonsformer` | Reference: org forms |
| `GET /v4/utgaattyper` | Reference: exit types |
| `GET /v4/relasjonstyper` | Reference: relation types |

### Response structure
The **list endpoints** (`/v4/enheter`, `/v4/enheter/fylke/{fylke}`, etc.) return an object with a property **`EnhetListe`** (NOT `result`). Each element is a compact `NsrEnhetEnkelApiModel`:

```json
{
  "Organisasjonsnummer": "974589648",
  "Navn": "Abildsø skole",
  "FulltNavn": "Abildsø skole",
  "Karakteristikk": "",
  "Fylkesnummer": "03",
  "Kommunenummer": "0301",
  "ErAktiv": true,
  "ErSkole": true,
  "ErSkoleeier": false,
  "ErGrunnskole": true,
  "ErVideregaaendeSkole": false,
  "ErPrivatskole": false,
  "ErOffentligSkole": true,
  "ErSpesialskole": false,
  "ErGrunnopplaering": true,
  "Skolekategorier": [ { "Id": "1", "Navn": "Grunnskole" } ],
  "DatoEndret": "2026-08-12T01:02:20.437+00:00"
}
```

**⚠️ Important:** The list endpoints return **both schools AND school owners** (foretak). Filter with `ErSkole == true` to get only actual schools. The `ErSkoleeier == true` entries are the owner companies (e.g. "1080 Map AS").

### The DETAILED endpoint — the most important one
`GET /v4/enhet/{organisasjonsnummer}` returns the full `NsrEnhetApiModel` with everything needed for the map and school dimension:

```json
{
  "Organisasjonsnummer": "974589648",
  "Navn": "Abildsø skole",
  "FulltNavn": "Abildsø skole",
  "Fylke": { ... },
  "Kommune": { ... },
  "Beliggenhetsadresse": {
    "Adresse": "Enebakkveien 264",
    "Postnummer": "1187",
    "Poststed": "OSLO",
    "Land": "Norge"
  },
  "Koordinat": {                       // ← For the MAP
    "Lengdegrad": 10.82539,            // longitude
    "Breddegrad": 59.88137,            // latitude
    "Zoom": 12,
    "GeoKilde": "GeoNorge"
  },
  "Elevtall": 486,                     // ← Number of students
  "AntallAnsatte": 104,                // ← Number of employees
  "SkoletrinnGSFra": 1,                // ← Grade levels (grunnskole)
  "SkoletrinnGSTil": 10,
  "SkoletrinnVGSFra": null,            // ← Grade levels (videregående)
  "SkoletrinnVGSTil": null,
  "ErSkole": true,
  "ErGrunnskole": true,
  "ErVideregaaendeSkole": false,
  "ErOffentligSkole": true,
  "ErPrivatskole": false,
  "Skolekategorier": [ ... ],
  "PrivatskoleGodkjenning": null,
  "Maalform": { ... },
  "Organisasjonsform": { ... },
  "Naeringskoder": [ ... ],
  "Internettadresse": "...",
  "OppstartsEllerStiftelsesdato": "...",
  "DatoEndret": "..."
}
```

**Full field list of `NsrEnhetApiModel`:**
`Organisasjonsnummer, Navn, Karakteristikk, FulltNavn, Fylke, Kommune, Beliggenhetsadresse, Postadresse, Koordinat, Internettadresse, Maalform, Organisasjonsform, Naeringskoder, Hjelpeenhetskode, Utgaattype, UtgaattDato, ErAktiv, ErEkskludert, ErSkole, ErSkoleeier, ErGrunnskole, ErPrivatskole, ErOffentligSkole, ErVideregaaendeSkole, ErSpesialskole, ErGrunnopplaering, PrivatskoleGodkjenning, Elevtall, AntallAnsatte, SkoletrinnGSFra, SkoletrinnGSTil, SkoletrinnVGSFra, SkoletrinnVGSTil, Skolekategorier, ForeldreRelasjoner, BarnRelasjoner, OppstartsEllerStiftelsesdato, DatoEndret`

### County / municipality codes (2024 reform)
After the 2024 county reform, the relevant codes for this project are:
- **Fylke 03 = Oslo**
- **Fylke 32 = Akershus** (the new Akershus, split out of former Viken)

To get all schools: call `/v4/enheter/fylke/03` and `/v4/enheter/fylke/32`, filter `ErSkole == true`, then call `/v4/enhet/{orgnr}` for each school to get coordinates + counts.

### School categories (from `/v4/skolekategorier`)
`0=Ingen verdi, 1=Grunnskole, 2=Videregående skole, 3=Offentlig skole, 4=Privat eiet, 5=Kommunal, 6=Fylkeskommunal, 7=Interkommunal, 8=Statlig, 10=Voksenopplæringssenter, 11=Folkehøyskole, 12=Spesialskole, 14=Norsk skole i utlandet, 16=Godkjent privatskole, 17=Kulturskole, 25=Voksenopplæring på grunnskolens område, 32=Grunnopplæring`

### GSI note
NSR data is updated from GSI (Grunnskolens Informasjonssystem) which registers the situation **as of 1 October each year**. GSI data becomes public in late December. So NSR `Elevtall`/`AntallAnsatte` may lag the current school year.

---

## 2. Elevundersøkelsen — Statistikkbanken API ✅ PRIME SOURCE (bullying + learning environment)

**API console (documentation + test client):** `https://apikonsoll.statistikkbanken.udir.no/`
**API base URL:** `https://api.statistikkbanken.udir.no/api/rest/v2/Eksport/`
**Doc page:** `https://www.udir.no/om-udir/data/api-data-fra-elevundersokelsen/`
**License:** NLOD
**Auth:** None required
**Note on SSL:** `curl` may fail with `SEC_E_WRONG_PRINCIPAL` on `api.udir-statistikkbanken.no`; use the canonical host `api.statistikkbanken.udir.no` (works) or `-k`/`-sSk` if needed.

### What it provides
Data from the **Elevundersøkelsen** (student survey), which is the source for **bullying numbers** and **learning environment/wellbeing** indicators. Available for both **grunnskole** (primary/lower secondary) and **videregående** (upper secondary).

### The 8 tables (EksportID)

| EksportID | Skjema | Table | Description |
|-----------|--------|-------|-------------|
| **148** | GSK | **EUG - Indikator** | Grunnskole learning-environment indicators |
| **149** | GSK | EUG - Tema | Grunnskole detailed themes (large, 143–200 MB) |
| **150** | GSK | **EUG - Mobbing** | Grunnskole bullying questions |
| **151** | GSK | EUG - Deltakelse | Grunnskole survey participation |
| **152** | VGO | **EUV - Indikator** | Videregående learning-environment indicators |
| **153** | VGO | **EUV - Mobbing** | Videregående bullying questions |
| **154** | VGO | EUV - Tema | Videregående detailed themes |
| **243** | VGO | EUV - Deltakelse | Videregående survey participation |

### API query format
```
https://api.statistikkbanken.udir.no/api/rest/v2/Eksport/{tabellnummer}/data?filter={...}&format=0&sideNummer=1
```

### Filter syntax (CRITICAL — differs from normal query strings)
- The `filter` parameter uses a **custom notation** with underscores `_` and parentheses `()`.
- Filters are **separated by `_`** and **must be in alphabetical order**.
- Multiple values within one filter are separated by `_` inside parentheses: `filter=Filt1(v1_v2)_Filt2(v10)`
- `Filt1` and `Filt2` are combined with **AND**; values within a filter are combined with **OR**.
- Example: `filter=EnhetID(-12_-538_-720_28170_28474)_KjoennID(-10)` → `WHERE EnhetID IN(-720,-538,-12) AND KjoennID IN(-10)`

### The 6 helper GET endpoints
| Endpoint | Purpose |
|----------|---------|
| `GET /Eksport/` | List all available tables (returns the 8 tables above) |
| `GET /Eksport/format` | List available output formats |
| `GET /Eksport/{eksportId}/filterSpec` | **All defined filters** for a table + field names |
| `GET /Eksport/{eksportId}/filterVerdier` | **All filter values** (id, code, name, level) |
| `GET /Eksport/{eksportId}/filterStatus?filterId={id}` | Valid filter choices given current selections |
| `GET /Eksport/{eksportId}/sideData` | Page/row count for a query |
| `GET /Eksport/{eksportId}/data` | The actual data (JSON or CSV) |

### Mobbing table (150) — filter dimensions
From `filterSpec`:
- **`TidID`** — school year (obligatory). Values: `202112`=2021-22, `202212`=2022-23, `202312`=2023-24, `202412`=2024-25, `202512`=2025-26
- **`EnhetID`** — geographic hierarchy: level 1=Nasjonalt, 2=Fylke, 3=Kommune, 4=Skole. Filter codes: `Nasjonaltkode`, `Fylkekode`, `Kommunekode`, `Organisasjonsnummer`
- **`TrinnID`** — grade level (e.g. `5`, `6`, `7`, `8`, `9`, `10`)
- **`EierformID`** — owner form (e.g. `-10`=all, `3`=offentlig, `4`=privat)
- **`KjoennID`** — gender (`-10`=all, `A`=all, `G`=gut/boys, `J`=jente/girls)
- **`SpoersmaalID`** — the specific bullying questions

### ⚠️ IMPORTANT: Grunnskole vs. Videregående structure DIFFER
The **grunnskole (GSK)** tables (148, 149, 150, 151) and **videregående (VGO)** tables (152, 153, 154, 243) have **different structures**:

- **GSK Mobbing (150):** Each row is a school × trinn × question, with a single **`AndelMobbet`** percentage. This is the clean source for the "bullying numbers" requirement. Confirmed working with `filter=EnhetID(-12)_EnhetNivaa(4)_Fylkekode(03_32)_KjoennID(-10)_TidID({year})` → returns per-school rows.

- **VGO Mobbing (153):** Has extra dimensions `ProgramomraadeID` (program area), `TemaID` (theme), and **`SvaralternativID`** (answer alternatives). It does NOT have a single `AndelMobbet` — instead it has `Score`, `Standardavvik`, `AndelBesvart`, `AntallBesvart` per answer alternative. **Implemented** in `vgo_mobbing_*.json` (Q334/354/379 victim + Q353 "gjorde skolen noe for å hjelpe deg?" + Q668 reporting). **School level is `EnhetNivaa(3)`** for VGO (not 4 like GSK), and VGO rows carry no `Kommunekode`, so Viken-era filtering uses the NSR org whitelist. Coverage: 77-83 of the 135 videregående schools.

**Recommendation:** Use the **GSK Mobbing table (150)** as the primary source for the bullying metric (`AndelMobbet`). The VGO tables are optional and require handling the answer-alternative structure.

### ⚠️ CRITICAL: County code handling (Viken vs Akershus) — 2024 reform
The statistikkbanken uses **OLD pre-2024 county codes**, which change over time due to the 2024 county reform:
- **Oslo** is always `Fylkekode(03)`.
- **Akershus** is under **Viken (`Fylkekode 30`)** for school years **2021-22 and 2022-23**, and under the **new Akershus (`Fylkekode 32`)** for **2023-24 onwards**.

**The `Fylkekode(32)` query returns 0 rows for 2021-22 and 2022-23** (Akershus didn't exist as fylke 32 yet). You must use `Fylkekode(30)` (Viken) for those years.

**However, Viken (30) also contains Buskerud + Østfold schools.** To get only Akershus, you must filter out the non-Akershus schools. This is handled by the **mapping table** (`bronze/nsr/skole_fylke_mapping.json`, built by `build_skole_fylke_mapping.py`), which maps each school's org number to its current and historical county/municipality codes.

**The old Viken municipality codes that belong to Akershus are:** `3019, 3020, 3021, 3022, 3023, 3024, 3025, 3026, 3027, 3028, 3029, 3030, 3031, 3032, 3033, 3034, 3035, 3036, 3037`.

**Deduplication requirement:** The statistikkbanken returns **exact duplicate rows** when a query combines `Fylkekode(03_30)` (Oslo + Viken). The ingestion script deduplicates by full row content.

### Violence questions (Tema table 149, theme "Trygt miljø"/safe environment)
The violence/knives/fights data is in the **Tema table (149)**, NOT the Mobbing table. Questions:
| ID | Question (Norwegian) | English |
|----|----------------------|---------|
| 387 | Er du blitt utsatt for voldelige hendelser på skolen de siste månedene? | Been subjected to violent incidents at school |
| 388 | ...på en eller flere av disse måtene? | ...in one or more of these ways? (**contains the specific types**) |
| 400 | Har du vært vitne til voldelige hendelser på skolen? | Witnessed violent incidents |
| 407 | Har du stått for/utøvd/utført voldelige hendelser på skolen? | Committed violent incidents |

**Question 388 answer alternatives (the specific violence types):**
1. `Jeg har blitt truet med juling og bank` — threatened with a beating
2. `Jeg har blitt angrepet med våpen` — **attacked with a weapon (covers knives)**
3. `Jeg har fått synlige skader på grunn av vold` — visible injuries from violence
4. `Jeg har mottatt legehjelp på grunn av vold` — received medical help

**⚠️ Vold row structure & pagination (important for the silver layer):**
- The Tema table (149) rows are **per answer alternative** (`SvaralternativKode`/`SvaralternativNavn`, e.g. "Flere ganger i uken"), each with `Score`, `Standardavvik`, `AndelBesvart`/`AntallBesvart`. There is **no trinn dimension** in these rows (unlike the Mobbing table).
- The API paginates via `sideNummer`; the old ingestion stopped after page 1 and saved only 19-33% of the rows. `ingest_elevundersokelsen.py` now fetches all pages and validates against `RaderTotalt`.
- ⚠️ **2024-25/2025-26 school-level coverage is heavily suppressed upstream** (only 16 and 5 of 578 schools publish; ~150 schools for 2021-24). For those two years use county/kommune-level aggregates (`EnhetNivaa` 2/3) instead of school level.

**⚠️ Drugs are NOT in the Elevundersøkelsen.** There are no questions about drugs/narcotics in any of these sources. The survey covers bullying and violence only.

### Bullying questions available (Mobbing table, SpoersmaalID)
| ID | Question (Norwegian) | English |
|----|----------------------|---------|
| 334 | Er du blitt mobbet av andre elever på skolen de siste månedene? | Bullied by other students at school |
| 354 | Er du blitt mobbet digitalt (mobil, iPad, PC) de siste månedene? | Bullied digitally (mobile, iPad, PC) |
| 379 | Er du blitt mobbet av voksne på skolen de siste månedene? | Bullied by adults at school |

These three questions form the "Mobbing på skolen" (bullying at school) indicator group (`Spoersmaalgruppekode: EUIndeks_1398`).

### Mobbing data output fields (one row = school × year × trinn × question × gender × owner)
```json
{
  "SpoersmaalNivaa": 2,
  "Spoersmaalgruppekode": "EUIndeks_1398",
  "Spoersmaalgruppe": "Mobbing på skolen",
  "Spoersmaalkode": "EUSpoersmaal_Q11811",
  "Spoersmaalnavn": "Er du blitt mobbet av andre elever på skolen de siste månedene?",
  "Skoleaarnavn": "2022-23",
  "EnhetNivaa": 4,
  "Nasjonaltkode": "I",
  "Nasjonalt": "Hele landet",
  "Fylkekode": "03",
  "Fylke": "Oslo",
  "Kommunekode": "0301",
  "Kommune": "Oslo",
  "Organisasjonsnummer": "913579321",   // ← join key to NSR!
  "Skole": "Teglverket skole ",
  "TrinnNivaa": 1,
  "TrinnKode": "8",
  "Trinnnavn": "8. årstrinn",
  "EierformNivaa": 0,
  "Eierformkode": -10,
  "EierformNavn": "Alle eierformer",
  "KjoennNivaa": 0,
  "KjoennKode": "A",
  "Kjoenn": "Alle kjønn",
  "AndelMobbet": "12,1",               // ← percentage bullied (NOTE: comma decimal, string)
  "AntallBesvart": "8",                // ← number who answered
  "Sidenummer": 1,
  "RaderSide": 127,
  "RaderTotalt": 126
}
```

**⚠️ Critical data-quality notes:**
1. **`AndelMobbet` is a string with comma decimal** (e.g. `"12,1"` = 12.1%). Must be parsed for Power BI.
2. **Prikking (suppression):** For privacy, values that could identify individuals are replaced with `*` (asterisk). The documentation says: *"Datagrunnlaget er derfor ikke egnet for aggregering og Udir anbefaler at man bruker de aggregatene som ligger i dataene."* — meaning you should use the aggregates provided, not re-aggregate. Rows with `*` must be treated as missing/suppressed.
3. `Organisasjonsnummer` is the **join key** to the NSR school master data.
4. When querying at school level (`EnhetNivaa=4`), use `EnhetID(-12)` (level-1 filter for "Hele landet") combined with `EnhetNivaa(4)` and `Fylkekode(03)` to get all schools in Oslo. **You can also filter by specific `Organisasjonsnummer` values directly.**

### Indikator table (148) — learning environment indicators
Same dimensions as Mobbing. The `SpoersmaalID` indicators include (level 2):
- **Wellbeing/trivsel:** "Trives du på skolen?" (436), "Jeg gleder meg til å gå på skolen" (440), "Hvor godt liker du skolearbeidet?" (439), "Er du interessert i å lære på skolen?" (438)
- **Support from teachers:** "Opplever du at lærerne dine bryr seg om deg?" (447), "Opplever du at lærerne dine har tro på at du kan gjøre det bra på skolen?" (448), "Opplever du at lærerne behandler deg med respekt?" (449)
- **Støtte hjemme (home support):** "Hjemme viser de interesse for det jeg gjør på skolen" (443), "Jeg får god hjelp til leksene mine hjemme" (444)
- **Vurdering (assessment):** "Forklarer lærerne hva som er målene i de ulike fagene..." (466)
- **Arbeidsro (working environment):** "Det er god arbeidsro i timene" (453)
- **Elevmedvirkning (student participation):** "Er dere elever med på å foreslå hvordan dere skal arbeide med fagene?" (474)

### Filter-values example query
`GET /Eksport/150/filterVerdier` returns objects keyed by filter name (`TidID`, `EnhetID`, `TrinnID`, `EierformID`, `KjoennID`, `SpoersmaalID`, `MobbingID`).

### Downloading full datasets
The API console also offers **complete CSV downloads** (whole years) which may be faster for large data:
- `Grunnskole_Elevundersøkelsen G_Indikator_2025-26.zip` (25.28 MB)
- `Grunnskole_Elevundersøkelsen G_Mobbing_2025-26.zip` (1.44 MB)
- `Grunnskole_Elevundersøkelsen G_Tema_2025-26.zip` (143.05 MB)
- `Grunnskole_Elevundersøkelsen G_Deltakelse_2025-26.zip` (306 KB)
- ...and same for 2021-22 through 2024-25, and for videregående (VGO)
These are available from the "Hele datasett" tab of the API console. The exact download URLs are not a stable documented API — extract them from the console page HTML.

---

## 3. Nasjonale prøver (National Tests) — CSV FILES ⚠️ PARTIAL / RESEARCH-ONLY

**Data page:** `https://www.udir.no/om-udir/data/data-fra-nasjonale-prover/`
**Dataset on data.norge.no:** `https://data.norge.no/nb/datasets/515efd8f-6ade-34a1-a2f4-abb801df1ba6/skaringsdata-fra-nasjonale-prover`
**License:** NLOD
**Format:** CSV files (one per subject × trinn × year)

### What it provides
Raw **item-level scoring data** from the national tests (nasjonale prøver) in **regning (maths)**, **lesing (reading)**, and **engelsk (English)**. Available from 2022 onward.

### The CSV files
URL pattern: `https://www.udir.no/contentassets/1124267533de49849bc04b658bc44207/np-{fag}-{trinn}_2025.csv`

| Subject | 5. trinn | 8. trinn | 9. trinn |
|---------|----------|----------|----------|
| regning (maths) | ✅ | ✅ | ✅ |
| lesing (reading) | ✅ | ✅ | ✅ |
| engelsk (English) | ✅ | ✅ | ❌ (not held at 9th grade) |

Example URL: `https://www.udir.no/contentassets/1124267533de49849bc04b658bc44207/np-regning-5.-trinn_2025.csv`

### ⚠️ CRITICAL LIMITATION — NO SCHOOL IDENTIFIER
The CSV files are **fully anonymous at the individual-student level**. The columns are:
- `kjonn` (gender: `K`/`M`)
- `item-{id}_score` columns (one per test item, values 0–3 or `NA`)

**There is NO school identifier, NO municipality, NO county in these files.** This means:
- ❌ **Cannot** be linked to individual schools for the Power BI report.
- ❌ **Cannot** be used for school-level or area-level national test scores.
- ✅ **Only** useful for research on the test items themselves or national-level score distributions.

**Score coding:** `0` = wrong/blank, `1`=1 point, `2`=2 points, `3`=3 points, `NA` = student not assigned that item. Anchor items (repeated across years) are marked with an `A` prefix.

### School-level national test results — the REAL source
The anonymous CSVs above are **not** usable for school-level reporting. However, **school-level national test results ARE available** via the **USS API** (section 5) — the `NasjonaleProever` table. This was implemented in `ingest_ressurser.py`:
- **Report 1**: 8th + 9th grade (Regning/Lesing/Engelsk)
- **Report 2**: 5th grade (Regning/Lesing/Engelsk)
- Years **2022-23 to 2025-26** (the API has no earlier national test data)
- Data format: `[8.score, 8.mastery, 9.score, 9.mastery]` per school for Report 1 (Engelsk has only 2 values — the test is not held at 9th grade). **Report 2 (5th grade) rows carry a 20-value array** (score plus per-mastery-level shares); the exact column layout must be mapped from the Analysebrettet report definition in the silver layer.
- **Critical:** uses `SkoleAarID` in 8-digit format (e.g. `20222023`), NOT the grade `TidID` format.

---

## 4. GSI — Grunnskolens Informasjonssystem (Teacher competence / resource data) ✅ VIA USS API

**Website:** `https://gsi.udir.no/` (redirects to `https://www.udir.no/tall-og-forskning/innrapportering/gsi/`)
**Dataset on data.norge.no:** "Årsverk i grunnskolen" `https://data.norge.no/datasets/2aa649c0-c343-3c9f-a7db-42e455a4bb32`

### What it provides
GSI is the source for detailed **resource data** in primary schools, including:
- Number of students
- Number of teachers and **teacher competence** (andel undervisning med godkjent utdanning vs. uten — i.e. **with vs. without required studies**)
- Årsverk (full-time equivalents) for teachers and assistants
- Number of teacher-years with/without required competence

### ✅ Teacher competence IS available via the USS API
The **"share of teaching by competent teachers" (kompetanse)** data IS available through the **USS API** (section 5), in the `GSK/GSI` table, **report 2, question 17** ("Andel undervisning gitt av lærere med godkjent utdanning"). This was implemented in `ingest_ressurser.py`.

**Endpoint:**
```
GET /Statistikk/GSK/GSI/2/1/data?filter=EnhetID({fylke})_TidID({year})_SpoersmaalID(17)&radSti={path}
```

**Critical notes:**
- GSI uses `TidID` in a **different format than grades** — it ends in `10` (e.g. `202110` = 2021-22), NOT `06`.
- The 2023-24 school year is under **Viken (-535)**, not Akershus (-785), because the school year predates the Jan 2024 county reform.
- Other useful GSI questions: `6`=antall lærere, `8`=antall lærerårsverk, `16`=timer med godkjent utdanning, `17`=andel med godkjent utdanning.

### ✅ GSI student resources (elevtall, spesialundervisning, forsterket norsk) — implemented
`ingest_ressurser.py` also fetches GSI **report 2, questions 1+2+3** into `bronze/gsi_elever/`:
- **Q1 = Antall elever** (per-year elevtall, unlike the NSR snapshot)
- **Q2 = Antall elever med individuelt tilrettelagt opplæring/spesialundervisning**
- **Q3 = Antall elever med forsterket opplæring i norsk** ← the published **minority-language proxy** (students with limited Norwegian proficiency; the modern equivalent of "minoritetsspråklige elever")

**⚠️ Data-availability caveats:**
1. **Udir suppresses the classic "minoritetsspråklige elever" figures below national level** for privacy (the GSI system states: "Noen tall er skjult på fylke, kommune og skolenivå... Dette gjelder blant annet forhold knyttet til spesialundervisning og språklige minoriteter"). School-level values come back as `*` where suppressed; non-suppressed schools show real values. For the suppressed cells you must request innsyn from Udir (`post@utdanningsdirektoratet.no`).
2. The USS GSI rows carry **raw 48-value `verdier` arrays** whose column layout is the Analysebrettet GSI report definition — mapping those columns is a **silver-layer task** (the bronze files keep the raw arrays as-is).

---

## 5. Skoleporten / Analysebrettet — GRADES + NATIONAL TESTS + COMPETENCE ✅ VIA USS API

**Analysebrettet:** `https://analysebrettet.udir.no/`
**Reporting API base:** `https://statistikkportalen.udir.no/api/rapportering/rest/v1/`
**Skoleporten (old):** `https://skoleporten.udir.no/` (host no longer resolves — moved to Analysebrettet)

### What it provides
The **Analysebrettet** ("analysis board") is Udir's interactive dashboard that visualizes ALL the key school statistics: **grades (karakterer)**, **national test results**, **teacher competence**, **Elevundersøkelsen results**, **absence**, **completion rates**, etc. It is the source for the **grade data** and **school-level national test data** that the user wants.

### Data categories found (from the JS bundle)
- **Grunnskole:**
  - Ressurstall (resource numbers — students/teachers)
  - Elevundersøkelsen – Læringsmiljø (learning environment)
  - Elevundersøkelsen – Mobbing (bullying)
  - Nasjonale prøver 5. trinn (national tests)
  - Nasjonale prøver 8. og 9. trinn (national tests)
  - Skolebidrag barnetrinnet / ungdomstrinnet (school contribution)
  - **Grunnskolekarakterer** (primary school grades) — text id 1
  - **Grunnskolepoeng** (primary school points) — text id 2
- **Videregående:**
  - Elever og skoler (students and schools)
  - **Karakterer** (grades) — text id 3
  - Fravær (absence) — text id 28
  - Gjennomføring (completion) — text id 156937
  - Elevundersøkelsen – Læringsmiljø / Mobbing

### ⚠️ CRITICAL LIMITATION — Qlik Sense engine, NOT a clean REST API
The **Analysebrettet** (visual dashboard at `analysebrettet.udir.no`) is built on **Qlik Sense**, served from **`qap.udir.no`**. Its data is NOT a simple REST API. However, the underlying statistics ARE available through a separate, documented REST API — see the next section.

### ✅ GRADE DATA IS AVAILABLE via the USS (statistikkportalen) API
**The grade data (karakterer) IS accessible** through the **USS (Udirs StatistikkSystem) API** at `statistikkportalen.udir.no` — this is the backend that powers the Analysebrettet. This was discovered after the initial (incorrect) conclusion that grades were Qlik-only.

**API base:** `https://statistikkportalen.udir.no/api/rapportering/rest/v1/`
**OpenAPI spec:** `https://statistikkportalen.udir.no/api/rapportering/swagger/v1/swagger.json`

**The grade table:** `GSK` scheme → `ResultatFagG` table ("Grunnskolekarakterer") → report 1 → version 2.

**Endpoint:**
```
GET /Statistikk/GSK/ResultatFagG/1/2/data
    ?filter=EnhetID({fylke})_KaraktertypeID({type})_TidID({year})_EierformID(-10)_KjoennID(-10)
    &radSti={path}
```

**Filters:**
- `TidID` — school year (e.g. `202506` = 2024-25, `202606` = 2025-26)
- `KaraktertypeID` — `1`=Standpunkt (final), `2`=Muntlig eksamen, `3`=Skriftlig eksamen
- `EnhetID` — `-17`=Oslo, `-785`=Akershus (current), `-535`=Viken (2020-2023)
- `EierformID` — `-10`=all, `KjoennID` — `-10`=all

**`radSti` (row path) for school-level data:**
- Oslo → `*.1.3.*.*` (fag.nasjonalt.Oslo.kommune.skole)
- Akershus → `*.1.52.*.*`
- Viken (2020-2023) → `*.1.46.*.*` (must filter to Akershus municipalities)

**County code handling (same as Elevundersøkelsen):**
- Akershus is under **Viken (-535, path 46)** for 2020-2023, and **Akershus (-785, path 52)** for 2023-24 onwards.
- For Viken years, filter the results to the 19 Akershus municipalities (drop Buskerud/Østfold).

**Data returned:** per school × subject × grade type, the **average grade** (`snittkarakter`, e.g. `4,1`). Over 40 subjects (Matematikk/Maths, Norsk, Engelsk, Naturfag, etc.). Years 2007-08 through 2025-26.

**Implementation:** `scripts/ingest_karakterer.py` fetches 2021-2026 grades for Oslo + Akershus into `/bronze/karakterer/`.

---

## 6. GeoNorge Skoler WFS — GEOSPATIAL SCHOOL DATA (ALTERNATIVE to NSR coordinates)

**Service page:** `https://register.geonorge.no/inspire-statusregister/skoler-wfs/8e1765d3-6ec0-4745-8ff5-4aaa51fb9f2f`
**WFS GetCapabilities:** `https://wfs.geonorge.no/skwms1/wfs.grunnskoler_vgs?Service=WFS&Request=GetCapabilities`
**Datasets on data.norge.no:** "Grunnskoler" (`a6af7a2a-ec27-376e-97e3-8c80a5dbb201`) and "Videregående skoler" (`a37d8c1e-4a75-3f00-8086-695b9710c502`)
**Owner:** Kartverket (Norwegian Mapping Authority); **Data source:** NSR API

### What it provides
A **WFS (Web Feature Service)** that delivers school locations in **GML format**, including:
- School positions (for the map)
- Contact information
- The data is sourced from the NSR API (same as section 1)

### ⚠️ Note
This is essentially a **geospatial wrapper around the NSR data**. The NSR API already provides `Koordinat` (longitude/latitude) directly on each school, so **you generally do NOT need this WFS service** — the NSR detailed endpoint is simpler. Use this only if you need GML/geospatial-standard output or want the raw geometry for a GIS workflow. Formats available: `gml+xml`, `octet-stream`, `sqlGDB`, `GMLSQL`, `vnd.sosi`, `TXT`, `XML`.

---

## 7. NXR Fellestjeneste — GEOGRAPHY REFERENCE (counties, municipalities, postcodes)

**Doc page:** `https://www.udir.no/om-udir/data/nxr/`
**Contents:** Data about **fylker (counties), kommuner (municipalities), bydeler (districts), postnummer (postcodes)** from SSB's Klass API + Bring. Also **KOSTRA-groups** for municipalities and counties.
**License:** NLOD

### What it provides
Reference/geography data used to build the **area dimension** (county → municipality → district) for the Power BI report. This is useful for building the `dim_area` table and for mapping school locations to areas.

---

# SUMMARY — DATA SOURCE MATRIX

| User requirement | Data source | Availability | Status | How to access |
|------------------|-------------|--------------|--------|---------------|
| **School locations (map)** | NSR API | ✅ Clean REST API | ✅ Implemented | `GET /v4/enhet/{orgnr}` → `Koordinat` |
| **Number of students** | NSR API | ✅ Clean REST API | ✅ Implemented | `GET /v4/enhet/{orgnr}` → `Elevtall` |
| **Number of employees** | NSR API | ✅ Clean REST API | ✅ Implemented | `GET /v4/enhet/{orgnr}` → `AntallAnsatte` |
| **Bullying numbers** | Elevundersøkelsen statistikkbank | ✅ Clean REST API | ✅ Implemented | Table 150 (GSK) / 153 (VGO), `AndelMobbet` |
| **Violence/knives/fights** | Elevundersøkelsen statistikkbank | ✅ Clean REST API | ✅ Implemented | Table 149 (GSK), "Trygt miljø" theme, Q388 "angrepet med våpen" |
| **Learning environment/wellbeing** | Elevundersøkelsen statistikkbank | ✅ Clean REST API | ⚠️ Not fetched | Table 148 (GSK) / 152 (VGO), `SpoersmaalID` indicators |
| **Grade levels offered** | NSR API | ✅ Clean REST API | ✅ Implemented | `SkoletrinnGSFra/To`, `SkoletrinnVGSFra/To` |
| **Average grades (karakterer)** | USS statistikkportalen API | ✅ REST API | ✅ Implemented | `GSK/ResultatFagG/1/2/data`, per school×subject |
| **Grunnskolepoeng** | USS statistikkportalen API | ✅ REST API | ✅ Implemented | `GSK/ResultatG/1/1/data`, per school |
| **National test scores (school level)** | USS statistikkportalen API | ✅ REST API | ✅ Implemented | `GSK/NasjonaleProever/1/1/data`, Regning/Lesing/Engelsk |
| **National test raw scores** | Nasjonale prøver CSVs | ⚠️ Anonymous, no school ID | ⚠️ Research only | CSV files |
| **Teacher competence (with/without studies)** | USS statistikkportalen API | ✅ REST API | ✅ Implemented | `GSK/GSI/2/1/data`, Q17 "andel godkjent utdanning" |
| **County/municipality reference** | NXR fellestjeneste | ✅ | ✅ Implemented | SSB Klass + Bring data |

**Key conclusion:** The **bullying, violence (knives/fights), grades, grunnskolepoeng, national tests, teacher competence, students, employees, and locations** are ALL implemented via clean REST APIs. The only remaining gap is **videregående (VGO)** data, which uses a different USS scheme. **Drugs are not available** in any of these sources (the student survey does not ask about drugs).

---

# BRONZE LAYER IMPLEMENTATION PLAN

## Directory structure (as built)
```
/bronze/
  /nsr/
    skole_fylke_mapping.json        # 578 real schools ↔ county (Viken/Akershus codes)
    uss_skole_id_mapping.json       # USS skole_id → org number (join key)
    oslo_akershus_orgs.json         # 578 real school org numbers
  /elevundersokelsen/
    gs_mobbing_*.json               # Mobbing table 150, per year (grunnskole)
    gs_vold_*.json                  # Violence table 149, per year (grunnskole)
  /karakterer/
    oslo_{type}_{year}.json         # Grunnskole grades, Oslo, per type/year
    akershus_{type}_{year}.json     # Grunnskole grades, Akershus, per type/year
  /grunnskolepoeng/
    oslo_{year}.json                # Average grunnskolepoeng, Oslo
    akershus_{year}.json            # Average grunnskolepoeng, Akershus
  /nasjonale_proever_skole/
    oslo_{fag}_{year}.json          # National test results, Oslo, per subject/year
    akershus_{fag}_{year}.json      # National test results, Akershus
  /laerer_kompetanse/
    oslo_{year}.json                # Share of teaching by competent teachers
    akershus_{year}.json
  /geografi/
    fylker.json                     # counties from SSB Klass
    kommuner.json                   # municipalities from SSB Klass
```

## How to run the ingestion
```bash
# 1. Build the school↔county mapping (real schools only, handles Viken/Akershus codes)
python scripts/build_skole_fylke_mapping.py

# 2. Build the USS skole_id → org number mapping (join key for USS data)
python scripts/build_uss_skole_id_mapping.py

# 3. Build school details (coordinates, elevtall, ansatte) - 578 API calls, ~2 min
#    (incremental: no-op while bronze/nsr/school_details.json exists)
python scripts/build_school_details.py

# 4. Fetch Elevundersøkelsen (bullying + violence) — incremental, skips existing files
python scripts/ingest_elevundersokelsen.py

# 5. Fetch Grunnskole grades (karakterer) from USS API — incremental
python scripts/ingest_karakterer.py

# 6. Fetch grunnskolepoeng + national tests + teacher competence from USS API
python scripts/ingest_ressurser.py

# 7. Fetch geography reference
python scripts/ingest_geografi.py

# 8. VALIDATE the bronze layer (catches truncated/contaminated data)
python scripts/validate_bronze.py

# 9. Build the SILVER layer (cleaned, typed parquet tables)
python scripts/build_silver.py

# 10. Build the GOLD star model for Power BI (dimensions + facts, validated)
python scripts/build_gold.py

# 11. Export the compact CSV set for the Power BI project (PowerBI/data/*.csv)
python scripts/export_powerbi_csv.py

# 12. Build the PBIP (TMDL semantic model + report pages), schema-validated
python scripts/build_pbip.py

# 13. Run the automated quality gate (CSV FK checks + schema/PBIP/data unit tests)
python scripts/quality_gate.py
```

Or run steps 8–13 locally in ~20 seconds without calling external APIs:
```bash
python scripts/pipeline.py --local
```

The gold layer (`gold/dim_*.parquet` + `gold/fact_*.parquet`) feeds the compact
Power BI CSV extract (`PowerBI/data/*.csv`). See [`docs/data_dictionary.md`](docs/data_dictionary.md)
for the full schema, columns, relationships, and quality guarantees.

## 📊 Power BI report (Nordic Executive — Statped showcase)

The repo ships a complete **Power BI Project (PBIP)** in `PowerBI/`:
- **TMDL semantic model** (`PowerBI/Report.SemanticModel/definition/`): star schema with 5 dimensions (`Skoler`, `Kommuner`, `Dato`, `Fag`, `Sporsmal`), 8 fact tables (`Karakterer`, `Grunnskolepoeng`, `NasjonaleProver`, `Elevtall`, `Ansatte`, `Kompetanse`, `Mobbetall`, `Trivselstall`), and `MeasuresArchive` (**51 DAX measures**), using a portable `DataFolder` Power Query parameter and explicit `"en-US"` CSV parsing for `nb-NO` Windows compatibility.
- **Custom Nordic Executive Theme** (`OsloSchoolsNordic.json`) + **10 executive report pages + 1 report-page tooltip** (`indeks_hjelp`), all 149 PBIR JSON files validated against Microsoft's official Fabric PBIR JSON schemas (`PowerBI/_schemas/`).

**Scope: grunnskole only** — **455 schools** (160 Oslo / 295 Akershus across 22 municipalities; barneskole 1–7, ungdomsskole 8–10, kombinert 1–10, and spesialskoler), all 455 with map coordinates (NSR GPS + municipality centroid fallback). Pure videregående, VGS-only special schools, and administrative/adult-education units are excluded from the Power BI extract.

| # | Page | Focus |
|---|------|-------|
| 1 | **Oversikt** | Executive KPI row (skoler, elever, akademisk indeks, mobbing, lærerkompetanse), municipality ranking, indeks vs. trivsel scatter, and full school overview table |
| 2 | **Skolekart** | Interactive bubble map of all 455 schools (lat/lon), KPIs, and top-school leaderboard |
| 3 | **Nasjonale prøver** | Regning / Lesing / Engelsk across grades 5, 8 and 9 — trend, municipality comparison, and 5th-grade mastery distribution (`Mestringsnivå 1–3`) |
| 4 | **Ungdomsskole resultater** | Standpunkt vs. eksamen (`Karaktergap`), grunnskolepoeng trends, and subject breakdown |
| 5 | **Trivsel og mobbing** | Composite bullying (`EUIndeks_1398`), wellbeing (`EUIndeks_1379`), YoY change, data coverage %, and highest-bullying watchlist |
| 6 | **Kompetanse og lærernorm** | Approved teacher competence (`%`), student/teacher ratio (`lærertetthet`) per grade band (1–4, 5–7, 8–10), and lærernorm 1–4 compliance (`≤ 15`) |
| 7 | **Ansatte og bemanning** | Real GSI staffing (`lærerårsverk`, `assistentårsverk`, teachers/assistants per 100 students) |
| 8 | **Spesialundervisning** | Suppression-adjusted share of special education & reinforced Norwegian (`forsterket norsk`), trends, and school scatter |
| 9 | **Kvalitetsmatrise og risiko** | Multi-factor school risk & priority matrix (akademisk indeks vs. bullying, competence, staffing) |
| 10 | **Skolesammenligning** | Side-by-side multi-school benchmark table and comparison visuals |

**Daily / refresh workflow in Power BI Desktop:**
1. Run `start.bat` (or `python scripts/pipeline.py --local`).
2. Open `PowerBI/Report.pbip` in **Power BI Desktop** and click **Oppdater** (*Refresh*).
   - If you moved the repository folder, update the **`DataFolder`** parameter under *Transformer data → Rediger parametere* (or run `python scripts/build_pbip.py --data-dir "<your-path>"`).
3. Save as `PowerBI/Report.pbix` if you want a single shareable file, then commit and push.
   - Local-only Desktop cache files (`.pbi/cache.abf`, `.pbi/localSettings.json`) are gitignored automatically, and `build_pbip.py` emits Desktop-canonical TMDL (zero formatting diffs on re-save) while preserving any measures or pages you add in Desktop.

The full Norwegian demo walkthrough is in [`docs/statped_demo.md`](docs/statped_demo.md).

## 🖱️ One-button updater (live console + browser progress)

Double-click **`start.bat`** (or run `python app.py` — supports `--autorun` and `--local`). It:

1. creates a Python virtual environment (`.venv`) on first run,
2. installs dependencies (`pandas`, `pyarrow`, `jsonschema`) automatically,
3. starts the local web app and opens your browser at **http://127.0.0.1:8765**.

Click **▶ Kjør full oppdatering** (or **⚡ Kun lokal rebuild** to skip API calls and rebuild locally in seconds). Live progress — progress bar, per-step durations, and every streamed log line — appears **both in the browser AND in the console window**:

```
 1 Skolekartlegging (NSR-mapping)          8 Validering av bronze
 2 USS nøkkelkart (skole_id->orgnr)        9 Silver-laget (renset parquet)
 3 Skoledetaljer + kartkoordinater        10 Gold-laget (Power BI stjernemodell)
 4 Elevundersøkelsen                      11 Power BI CSV-uttrekk
 5 Karakterer (grunnskole)                12 Power BI-prosjekt (PBIP)
 6 Poeng / prøver / kompetanse / GSI      13 Kvalitetssjekk (CSV, PBIP & tester)
 7 Geografi (fylker/kommuner)
```

New school years (e.g. `2026-27`) are discovered automatically from the Udir APIs — **run it once a year, no code edits needed**. Bronze re-runs are incremental (existing files are skipped); Silver, Gold, CSV, PBIP, and the test suite rebuild locally in seconds.

---

# PROJECT STRUCTURE (as built)

```
OsloSchools/
├── README.md              ← this file
├── requirements.txt       ← pandas, pyarrow, jsonschema
├── start.bat              ← ONE-CLICK Windows updater (live browser + console progress)
├── app.py                 ← local web UI + live console streamer (stdlib only, :8765)
├── docs/
│   ├── data_dictionary.md ← full data dictionary + Power BI model & DAX documentation
│   └── statped_demo.md    ← Norwegian demo script + Statped interview talking points
├── tests/
│   └── test_data_quality.py ← automated end-to-end test suite (Gold, CSV, PBIP, PBIX, app)
├── PowerBI/               ← Power BI Project (PBIP): Nordic theme + 10 pages + tooltip
│   ├── Report.pbip        ← open this in Power BI Desktop
│   ├── Report.pbix        ← saved single-file Power BI bundle (optional/user-saved)
│   ├── Report.SemanticModel/definition/   ← model.tmdl, expressions.tmdl, relationships.tmdl, tables/*.tmdl
│   ├── Report.Report/
│   │   ├── StaticResources/RegisteredResources/OsloSchoolsNordic.json
│   │   └── definition/pages/              ← 10 executive pages + indeks_hjelp tooltip
│   ├── _schemas/          ← official Microsoft Fabric PBIR JSON schemas (offline validation)
│   └── data/*.csv         ← 13 compact UTF-8 CSV tables (imported via DataFolder parameter)
├── bronze/                ← raw unmodified API data (source of truth)
│   ├── nsr/               ← school master, mappings, coordinates
│   ├── elevundersokelsen/ ← mobbing, mobbing_indeks, trivsel, vold, typer, utover, sierfra, VGO
│   ├── karakterer/        ← grades (JSON)
│   ├── grunnskolepoeng/   ← average grunnskolepoeng (JSON)
│   ├── nasjonale_proever_skole/ ← school-level national tests (JSON)
│   ├── laerer_kompetanse/ ← teacher competence + all-grade student/teacher ratio (JSON)
│   ├── gsi_elever/        ← GSI raw arrays (JSON)
│   ├── gsi_ressurs/       ← GSI decoded per-grade-band facts (JSON)
│   ├── gsi_arsverk/       ← GSI teacher & assistant FTEs (JSON)
│   ├── nasjonale_prover/  ← (unused: anonymous research CSVs, gitignored)
│   └── geografi/          ← counties + municipalities from SSB Klass
├── scripts/
│   ├── build_skole_fylke_mapping.py   ← school↔county mapping (REQUIRED first)
│   ├── build_uss_skole_id_mapping.py  ← USS skole_id→orgnr join key (merged from 5 tables)
│   ├── build_school_details.py        ← reproducible bronze/nsr/school_details.json
│   ├── ingest_elevundersokelsen.py    ← mobbing, trivsel, vold, bullying module, VGO
│   ├── ingest_karakterer.py           ← grades
│   ├── ingest_ressurser.py            ← poeng + tests + competence + GSI facts + årsverk
│   ├── ingest_geografi.py             ← SSB Klass reference data
│   ├── validate_bronze.py             ← AUDIT: catches truncated/contaminated data
│   ├── build_silver.py                ← silver/*.parquet (cleaned, typed, keyed)
│   ├── build_gold.py                  ← gold/*.parquet (star schema, 97 integrity checks)
│   ├── export_powerbi_csv.py          ← PowerBI/data/*.csv (13 grunnskole CSVs)
│   ├── check_powerbi_csv.py           ← standalone CSV FK/PK verification
│   ├── build_pbip.py                  ← generates & validates TMDL + PBIR (Desktop-canonical)
│   ├── fetch_pbir_schemas.py          ← downloads official Fabric PBIR schemas offline
│   ├── quality_gate.py                ← final pipeline check (CSV + unittest + freshness)
│   ├── pipeline.py                    ← 13-step runner (--local for fast local rebuild)
│   ├── ingest_nsr.py                  ← (legacy experimental; superseded by build_* scripts)
│   └── ingest_nasjonale_prover.py     ← (unused; anonymous CSVs have no school ID)
├── silver/                ← cleaned parquet (build_silver.py)
└── gold/                  ← Power BI star schema parquet (build_gold.py)
```

---

# INCREMENTAL LOADING STRATEGY

All ingestion scripts are designed to be **idempotent and incremental** — re-running them only fetches what is missing or changed. This is important for scheduled refreshes and for not hammering the APIs.

| Source | Incremental mechanism |
|--------|----------------------|
| **NSR API** | `build_skole_fylke_mapping.py` fetches the county lists each run (2 quick calls); `build_school_details.py` fetches only newly added org numbers incrementally (use `--force` to refresh all). |
| **Elevundersøkelsen** | Skips any `{skjema}_{table}_{year}.json` file that already exists on disk. Old school years never change, so once downloaded they are never re-fetched. New years (e.g. 2026-27) are discovered automatically. Files are only written after the full paginated result is validated against `RaderTotalt` — a truncated result raises instead of caching partial data. |
| **Karakterer (USS)** | Skips existing files. Exam grades for 2020-21/2021-22 are never fetched (COVID cancellation; written as `[]`). A fallback detector rewrites any earlier year whose content is byte-identical to a later year as `[]`. |
| **Grunnskolepoeng / prøver / kompetanse / GSI** | Skips existing files — the API fetch is only performed when the file is missing (`save_if_missing`). ⚠️ **Note:** Do not delete `bronze/gsi_ressurs/` unless you verify Udir's live `GSI/2/1` endpoint returns recent `TidID` values. |
| **Geografi** | Static reference data; fetched quickly from SSB Klass. |

**After any change or refresh, run `python scripts/quality_gate.py`** (also executed automatically as step 13 of the pipeline) — it verifies every CSV foreign key, every Gold primary key and domain bound, all 149 PBIR JSON files against Microsoft's official Fabric schemas, Desktop compatibility rules, and the updater app endpoints.

---

# DATA STRUCTURE DECISION (Bronze = JSON, Silver/Gold = Parquet, Power BI = CSV)

- **Bronze (`bronze/`):** Raw unmodified JSON from APIs — source of truth so Silver/Gold/Power BI can be rebuilt offline in seconds.
- **Silver (`silver/*.parquet`):** Cleaned, deduplicated, typed Parquet (comma decimals parsed, `*` suppression → `NULL`, Viken → Akershus normalized, `skole_id` joined to `organisasjonsnummer`).
- **Gold (`gold/*.parquet`):** Star schema (`dim_school`, `dim_area`, `dim_date`, `dim_subject`, `dim_question` + 11 fact tables) with 97 automated PK/FK/domain checks.
- **Power BI (`PowerBI/data/*.csv`):** Compact UTF-8 CSV extract scoped to 455 grunnskoler, loaded into `PowerBI/Report.pbip` via the portable `DataFolder` parameter with explicit `"en-US"` culture.
- **Why file-based instead of a database server?** For Oslo + Akershus (455 grunnskoler / 604 total units across 6 school years), file-based Parquet + CSV has zero server/ops overhead and opens anywhere. DuckDB or Fabric Lakehouse can be layered on top of the exact same Parquet files later without changing the model.

---

# LICENSES & LEGAL
All Udir datasets are under **Norsk lisens for offentlig data (NLOD)** — free to copy, modify, combine, and use commercially, with attribution. GeoNorge WFS data is from Kartverket (also open). No API keys required except the Register for lærebedrifter (NLR) which requires an authentication key (not needed for this project).

---

# KNOWN DATA LIMITATIONS & FUTURE EXTENSIONS
1. **Videregående (VGO) data:** VGO mobbing is in Bronze/Silver/Gold (`vgo_mobbing_*.json`). VGO grades, absence, completion, and economy are available in the USS `VGO` scheme if VGS reporting is added later.
2. **Additional Elevundersøkelsen indicators:** Currently `Trivsel` (`EUIndeks_1379`) and `Mobbing` (`EUIndeks_1398` + detail tables) are ingested. Other table 148 indicators (Støtte fra lærer, Mestring, Motivasjon, Elevdemokrati, etc.) can be added cleanly.
3. **Drugs data:** **NOT available in any open source.** Elevundersøkelsen does not ask about drugs/narcotics.
4. **`Elevtall`/`AntallAnsatte` timeliness:** NSR snapshot values reflect GSI as of 1 Oct, published late December.
5. **National tests only 2022-23 to 2025-26:** The Udir API has no earlier school-level national test years.
6. **Violence at school level (2024-25 / 2025-26):** Heavily suppressed upstream in the redesigned survey (~5–16 schools publish); use county/municipality aggregates for those years.
7. **Teacher/staff survey (Lærerundersøkelsen):** Not published per school in open APIs (county/national aggregates only). Closest per-school open proxies are teacher competence, student/teacher ratio (`lærertetthet`), staffing FTEs, and student wellbeing.
8. **Minority-language figures:** Published per-school proxy is GSI Q3 *forsterket opplæring i norsk* (`*` where suppressed → `NULL`, and our DAX measure computes shares strictly over unsuppressed schools).

