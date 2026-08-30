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
| Grunnskole violence (vold/knives/fights) | Elevundersøkelsen table 149 | `gs_vold_*.json` (5 years) | "Trygt miljø" theme, per school×year×trinn |
| **Grunnskole grades (karakterer)** | **USS API** | `karakterer/*.json` (6y × 3 types) | Per school×subject×grade-type average grade |
| **Grunnskolepoeng** | **USS API** | `grunnskolepoeng/*.json` (6 years) | Average grunnskolepoeng per school |
| **Nasjonale prøver (school level)** | **USS API** | `nasjonale_proever_skole/*.json` (6y × 3 subjects) | Regning/Lesing/Engelsk per school |
| **Lærer kompetanse (with/without studies)** | **USS API** | `laerer_kompetanse/*.json` (6 years) | Share of teaching by competent teachers |
| School↔county mapping | NSR + statistikkbank | `skole_fylke_mapping.json` | **578 real schools** (240 Oslo + 338 Akershus) |
| USS skole_id↔org mapping | USS filterVerdier | `uss_skole_id_mapping.json` | **Join key**: maps USS `skole_id` → NSR `organisasjonsnummer` |
| School org-number list | NSR | `oslo_akershus_orgs.json` | 578 real schools (excludes gyms/companies) |
| Counties & municipalities | SSB Klass | `fylker.json`, `kommuner.json` | 17 counties, 361 municipalities |

**❌ NOT YET IMPLEMENTED (gaps to address):**
| Data | Why missing | Effort |
|------|-------------|--------|
| **Videregående (VGO)** grades + data | USS has a VGO scheme, not yet added | Medium |
| **Learning-environment indicators (elevundersøkelse)** | Removed to reduce volume (was 145 MB); re-add if needed | Low |

**The safety data you specifically asked about (drugs, knives, fights):**
- **Knives/weapons & fights/violence** — ✅ available in `gs_vold_*.json` (Tema table 149, "Trygt miljø" theme, question 388 = "angrepet med våpen").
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

### ⚠️ IMPORTANT: Join key between USS data and NSR data
The **USS API** (grades, grunnskolepoeng, national tests, teacher competence) uses an **internal `skole_id`** (e.g. `6047`), NOT the NSR organisation number (e.g. `974589648`). To join USS data to the NSR school master data (locations, student counts, etc.), use the **`bronze/nsr/uss_skole_id_mapping.json`** which maps `skole_id` → `organisasjonsnummer`. All USS-derived bronze files now include the `organisasjonsnummer` field.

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

- **VGO Mobbing (153):** Has extra dimensions `ProgramomraadeID` (program area), `TemaID` (theme), and **`SvaralternativID`** (answer alternatives). It does NOT have a single `AndelMobbet` — instead it has `Score`, `Standardavvik`, `AndelBesvart`, `AntallBesvart` per answer alternative. The full dataset is much larger (`RaderTotalt` ~478k for one year). A simple `filter=Fylkekode(03)_TidID(202212)` returns rows with `SvaralternativNavn` like "Ikke særlig fornøyd". **This table is more complex and may not be needed for the core bullying metric.**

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
School-level national test results **are available**, but only through the **Skoleporten/Analysebrettet** (Qlik-based), NOT through the anonymous CSVs. See section 5 below. **This is a major gap for the bronze layer** — school-level national test scores require scraping the Qlik dashboard or finding an alternative.

---

## 4. GSI — Grunnskolens Informasjonssystem (Teacher competence / resource data) ⚠️ PARTIAL

**Website:** `https://gsi.udir.no/` (redirects to `https://www.udir.no/tall-og-forskning/innrapportering/gsi/`)
**Dataset on data.norge.no:** "Årsverk i grunnskolen" `https://data.norge.no/datasets/2aa649c0-c343-3c9f-a7db-42e455a4bb32`

### What it provides
GSI is the source for detailed **resource data** in primary schools, including:
- Number of students
- Number of teachers and **teacher competence** (andel undervisning med godkjent utdanning vs. uten — i.e. **with vs. without required studies**)
- Årsverk (full-time equivalents) for teachers and assistants
- Number of teacher-years with/without required competence

### ⚠️ Limitation
The **"with/without needed studies" (kompetanse) data is NOT available via a clean open REST API.** The GSI data is:
- Reported through the GSI web portal (login required for reporting)
- Published as aggregate statistics on Udir's statistics pages and in the Qlik-based **Analysebrettet**
- The "Årsverk i grunnskolen" dataset on data.norge.no has **no documented API** — only a description

**This is a gap.** To get school-level teacher-competence data for the bronze layer, you must either:
1. Scrape the **Analysebrettet** Qlik dashboard (complex, see section 5), OR
2. Find an alternative source (SSB / KOSTRA may have aggregate municipality-level data), OR
3. Use the NSR `AntallAnsatte` (total employees) as a proxy (but this does NOT distinguish competent vs. non-competent teachers).

---

## 5. Skoleporten / Analysebrettet — GRADES + NATIONAL TESTS + COMPETENCE ⚠️ QLIK-BASED (HARD)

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

# 3. Fetch Elevundersøkelsen (bullying + violence) — incremental, skips existing files
python scripts/ingest_elevundersokelsen.py

# 4. Fetch Grunnskole grades (karakterer) from USS API — incremental
python scripts/ingest_karakterer.py

# 5. Fetch grunnskolepoeng + national tests + teacher competence from USS API
python scripts/ingest_ressurser.py

# 6. Fetch geography reference
python scripts/ingest_geografi.py
```

## Recommended ingestion approach

### Step 1 — NSR school master (Python script `scripts/ingest_nsr.py`)
1. Call `GET /v4/enheter/fylke/03` and `/v4/enheter/fylke/32` (paginate with `antallperside=1000` and `sidenummer`).
2. Keep only entries where `ErSkole == true`.
3. For each school, call `GET /v4/enhet/{organisasjonsnummer}` to get `Koordinat`, `Elevtall`, `AntallAnsatte`, `Skoletrinn*`, address, etc.
4. Save raw JSON to `/bronze/nsr/`.
5. **Handle rate limits** — add a small delay between calls; there are ~1900+ schools in Oslo+Akershus.

### Step 2 — Elevundersøkelsen (Python script `scripts/ingest_elevundersokelsen.py`)
1. For each year (`202112` … `202512`) and each table (150, 153 for mobbing; 148, 152 for indikator):
2. Query `GET /Eksport/{id}/data?filter=TidID({year})_EnhetID(-12)_EnhetNivaa(4)_Fylkekode(03_32)_KjoennID(-10)` — get all schools in Oslo (03) and Akershus (32).
3. Use `format=0` (JSON) or `format=1` (CSV). For large volumes, use the **full-dataset CSV zips** from the API console.
4. Save raw output to `/bronze/elevundersokelsen/`.
5. Note: `AndelMobbet` comes as comma-decimal string; `*` = suppressed.

### Step 3 — Nasjonale prøver (Python script `scripts/ingest_nasjonale_prover.py`)
1. Download the CSV files (research-only; no school ID). Keep for possible national-level analysis.

### Step 4 — Geografi reference (Python script `scripts/ingest_geografi.py`)
1. Pull counties/municipalities from NXR fellestjeneste (SSB Klass).

### Step 5 — Grades + competence (⚠️ needs decision)
The grade data and school-level national tests are **not** available via a clean API. **Recommended approach:** use a headless browser to scrape the **Analysebrettet** Qlik dashboard for the specific schools, OR defer this and use the Elevundersøkelsen + NSR data first. This is the known gap to flag to the user.

---

# PROJECT STRUCTURE (as built)

```
OsloSchools/
├── README.md              ← this file
├── docs/
│   └── (future: data dictionary, model design)
├── bronze/                ← raw data (this phase)
│   ├── nsr/
│   ├── elevundersokelsen/
│   ├── nasjonale_prover/
│   └── geografi/
├── scripts/
│   ├── ingest_nsr.py
│   ├── ingest_elevundersokelsen.py
│   ├── ingest_nasjonale_prover.py
│   └── ingest_geografi.py
├── silver/                ← (future) cleaned/joined parquet
└── gold/                  ← (future) star schema for Power BI
```

---

# INCREMENTAL LOADING STRATEGY

All ingestion scripts are designed to be **idempotent and incremental** — re-running them only fetches what is missing or changed. This is important for scheduled refreshes and for not hammering the APIs.

| Source | Incremental mechanism |
|--------|----------------------|
| **NSR API** | Uses the built-in `GET /v4/enheter/endretetter?dato={last_run}` endpoint. On first run, fetches everything. On subsequent runs, computes the max `DatoEndret` from the existing summary file and fetches only units changed since then. Per-school detail files are skipped if their `DatoEndret` is unchanged. |
| **Elevundersøkelsen** | Skips any `{skjema}_{table}_{year}.json` file that already exists on disk. Old school years never change, so once downloaded they are never re-fetched. New years (e.g. 2026-27) are picked up automatically when they appear in the `YEARS` list. |
| **Nasjonale prøver** | Skips any CSV file that already exists. Historical test files are static. |
| **Geografi** | Static reference data; fetch rarely. |

**To force a full re-fetch** (e.g. after a schema change or bug fix), delete the relevant files in `/bronze/` and re-run the script.

---

# DATA STRUCTURE DECISION (Bronze = JSON, Silver/Gold = Parquet)

## Bronze layer: raw JSON / CSV (as-is)
- **Why:** The bronze layer is the **source of truth** — it stores exactly what the APIs return, with zero transformation. This lets you re-run silver/gold transformations with different logic without re-fetching from the network.
- **Elevundersøkelsen + NSR** → the APIs return **JSON**, so we store JSON.
- **Nasjonale prøver** → the source is **CSV**, so we store CSV.
- **Geografi** → JSON from SSB Klass.

## Silver layer: Parquet (cleaned + joined)
- **Why:** Parquet is columnar, compressed, fast to query, and **natively readable by Power BI**.
- This is where cleaning happens:
  - Parse `AndelMobbet` from string `"12,1"` → numeric `12.1`
  - Resolve `*` (suppressed/prikket values) → `NULL`
  - Join `Organisasjonsnummer` to NSR school master data
  - Convert school-year strings (`2022-23`) to proper date/period types
- One Parquet file per fact/dimension table.

## Gold layer: Parquet (star schema)
- `dim_school`, `dim_date`, `dim_subject`, `dim_area`, `fact_bullying`, `fact_learning_env`, `fact_grades`, `fact_national_tests`
- Ready for direct import into Power BI.

## Why not a full data warehouse (SQL/Postgres/DuckDB)?
- For a **Power BI dataset** scoped to Oslo+Akershus (~1300 schools), Parquet files are the simplest, most direct path — no server, no operational overhead.
- **DuckDB** is a good optional addition if you later want: SQL querying, scheduled refresh, or a single-file warehouse. It reads Parquet directly, so it can be layered on top of the Silver/Gold Parquet without changing the pipeline.

---

# LICENSES & LEGAL
All Udir datasets are under **Norsk lisens for offentlig data (NLOD)** — free to copy, modify, combine, and use commercially, with attribution. GeoNorge WFS data is from Kartverket (also open). No API keys required except the Register for lærebedrifter (NLR) which requires an authentication key (not needed for this project).

---

# KEY GAPS / DECISIONS NEEDED
1. **Grades (karakterer):** Only behind the Qlik-based Analysebrettet. Need to decide: scrape Qlik, scrape HTML statistics tables, or defer.
2. **School-level national test scores:** Same Qlik issue. The anonymous CSVs cannot be linked to schools.
3. **Teacher competence (with/without studies):** Only in GSI/Analysebrettet, no clean API. NSR `AntallAnsatte` is a proxy but doesn't split by competence.
4. **`Elevtall`/`AntallAnsatte` timeliness:** NSR values reflect GSI as of 1 Oct, published late December — may lag current year.
