#!/usr/bin/env python3
"""
Bronze layer ingestion script for additional GSK data from the USS API.

Fetches three more datasets for Oslo + Akershus schools (2021-2026):
  1. Grunnskolepoeng (ResultatG)     - average grunnskolepoeng per school
  2. Nasjonale prøver (NasjonaleProever) - national test results (Regning/Lesing/Engelsk)
  3. Lærer kompetanse (GSI report 2)  - share of teaching by competent teachers

Data source: USS (Udirs StatistikkSystem) API at statistikkportalen.udir.no
  OpenAPI: https://statistikkportalen.udir.no/api/rapportering/swagger/v1/swagger.json

County codes (EnhetID filter): -17=Oslo, -785=Akershus (current), -535=Viken (2020-2023)
radSti row paths (Nasjonalt.Fylke.Kommune.Enhet):
  Oslo     -> 1.3.*.*    (fylke path 3)
  Akershus -> 1.52.*.*   (fylke path 52)
  Viken    -> 1.46.*.*   (fylke path 46, must filter to Akershus municipalities)
"""

import json
import os
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API_BASE = "https://statistikkportalen.udir.no/api/rapportering/rest/v1"

OSLO_ENHET = "-17"
OSLO_PATH = "1.3.*.*"

# Akershus municipality names (Viken era) to filter out Buskerud/Østfold
VIKEN_AKERSHUS_KOMMUNENAVN = {
    "Asker (2020 - 2023)", "Aurskog-Høland (2020 - 2023)", "Bærum (2020 - 2023)",
    "Eidsvoll (2020 - 2023)", "Enebakk (2020 - 2023)", "Frogn (2020 - 2023)",
    "Gjerdrum (2020 - 2023)", "Hurdal (2020 - 2023)", "Lillestrøm (2020 - 2023)",
    "Lørenskog (2020 - 2023)", "Nannestad (2020 - 2023)", "Nes (2020 - 2023)",
    "Nesodden (2020 - 2023)", "Nittedal (2020 - 2023)", "Nordre Follo (2020 - 2023)",
    "Rælingen (2020 - 2023)", "Ullensaker (2020 - 2023)", "Vestby (2020 - 2023)",
    "Ås (2020 - 2023)",
}

REPO_ROOT = Path(__file__).resolve().parents[1]
BRONZE = REPO_ROOT / "bronze"


def fetch_url(url: str, timeout: int = 120):
    req = Request(url, headers={"User-Agent": "OsloSchools-bronze/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        return resp.read()


def load_skole_id_map() -> dict:
    """Load the USS skole_id -> org number mapping (for joining to NSR)."""
    map_file = REPO_ROOT / "bronze" / "nsr" / "uss_skole_id_mapping.json"
    if not map_file.exists():
        return {}
    with open(map_file, encoding="utf-8") as f:
        return json.load(f)


def fetch_school_rows(enhet_id: str, rad_sti: str, table: str, report: int,
                      version: int, filtre: list, ekskluder_kommuner: set | None = None) -> list:
    """
    Fetch school-level rows from a USS table.

    filtre: list of "Name(value)" filter strings (already combined).
    Returns list of dicts with school info.
    """
    filter_str = "_".join(filtre)
    url = (f"{API_BASE}/Statistikk/GSK/{table}/{report}/{version}/data"
           f"?filter={filter_str}&radSti={rad_sti}")
    data = fetch_url(url)
    obj = json.loads(data.decode("utf-8"))

    # Load the skole_id -> org number mapping for joining to NSR
    skole_id_map = load_skole_id_map()

    # Build kommune path -> name map from 3-part rows
    kommune_navn = {}
    for row in obj.get("rows", []):
        parts = row.get("id", "").split(".")
        if len(parts) == 3:
            kommune_navn[parts[2]] = row.get("navn", "")

    # Collect school-level rows (4-part: nasjonalt.fylke.kommune.skole)
    rows = []
    for row in obj.get("rows", []):
        parts = row.get("id", "").split(".")
        if len(parts) == 4:
            kommune = kommune_navn.get(parts[2], "")
            if ekskluder_kommuner is not None and kommune not in ekskluder_kommuner:
                continue
            skole_id = parts[3]
            skole_info = skole_id_map.get(skole_id, {})
            rows.append({
                "skole_navn": row.get("navn"),
                "kommune": kommune,
                "skole_id": skole_id,
                "organisasjonsnummer": skole_info.get("orgnr", ""),
                "verdier": row.get("data", []),
            })
    return rows


_STATS = {"fetched": 0, "skipped": 0}


def save_if_missing(out_file: Path, fetch_fn) -> bool:
    """
    Write fetched rows to out_file ONLY if it does not already exist.

    fetch_fn is a lazy callable that performs the API request - it is only
    invoked when the file is actually missing, so re-runs are truly
    incremental (previously the fetch happened before the existence check,
    hammering the API on every run for files that were going to be skipped).
    """
    if out_file.exists() and out_file.stat().st_size > 0:
        _STATS["skipped"] += 1
        return False  # already present (incremental)
    rows = fetch_fn()
    os.makedirs(out_file.parent, exist_ok=True)
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    _STATS["fetched"] += 1
    return True


def ingest_grunnskolepoeng():
    """Fetch average grunnskolepoeng per school."""
    out_dir = BRONZE / "grunnskolepoeng"
    years = _discover("ResultatG", 1, 1, "TidID", YEARS, 2020, 2024)
    for year_id, year_label, ak_enhet, ak_path, ak_filter in years:
        # Oslo
        f = f"oslo_{year_id}.json"
        if save_if_missing(out_dir / f,
                           lambda: fetch_school_rows(OSLO_ENHET, OSLO_PATH, "ResultatG", 1, 1,
                                                     [f"EnhetID({OSLO_ENHET})", f"TidID({year_id})",
                                                      "EierformID(-10)", "KjoennID(-10)"])):
            print(f"  Oslo grunnskolepoeng {year_label}")
        # Akershus
        f = f"akershus_{year_id}.json"
        if save_if_missing(out_dir / f,
                           lambda: fetch_school_rows(ak_enhet, ak_path, "ResultatG", 1, 1,
                                                     [f"EnhetID({ak_enhet})", f"TidID({year_id})",
                                                      "EierformID(-10)", "KjoennID(-10)"], ak_filter)):
            print(f"  Akershus grunnskolepoeng {year_label}")


def _discover(table: str, report: int, version: int, year_field: str,
              baseline: list, min_year: int, akershus_split: int) -> list:
    """Extend a hardcoded year list with new years from a table's filterVerdier.

    year_field: "TidID" or "SkoleAarID". akershus_split: the first year
    (6-digit or 8-digit leading year) where Akershus uses -785; before that
    Viken -535 with the Akershus municipality-name filter applied.
    min_year is the first *start year* (e.g. 2020 for the 2020-21 baseline) -
    years before the baseline are not backfilled.
    """
    try:
        url = (f"{API_BASE}/Statistikk/GSK/{table}/{report}/{version}"
               f"/filterVerdier")
        obj = json.loads(fetch_url(url).decode("utf-8"))
        known = {y[0] for y in baseline}
        new = []
        for v in obj.get(year_field, []):
            tid = str(v.get("id"))
            if not tid.isdigit() or tid in known:
                continue
            # June-format TidIDs (202106 = end of 2020-21) start the year before
            start = (int(tid[:4]) - 1) if len(tid) == 6 and tid[4:6] == "06" \
                else int(tid[:4])
            if start < min_year:
                continue
            label = v.get("navn") or tid
            if int(tid[:4]) >= akershus_split:
                ak_enhet, ak_path, ak_filter = "-785", "1.52.*.*", None
            else:
                ak_enhet, ak_path = "-535", "1.46.*.*"
                ak_filter = VIKEN_AKERSHUS_KOMMUNENAVN
            new.append((tid, label, ak_enhet, ak_path, ak_filter))
        new.sort()
        if new:
            print(f"  Discovered new {table} years: {[n[0] for n in new]}")
            return baseline + new
    except Exception as e:
        print(f"  WARN: year discovery failed for {table} ({e}); using fixed list.")
    return baseline


def ingest_nasjonale_proever():
    """
    Fetch national test results per school (Regning/Lesing/Engelsk).

    IMPORTANT: The national test table uses SkoleAarID in 8-digit format
    (e.g. 20222023 for 2022-23), NOT the TidID format used by grades.
    Report 1 covers 8th and 9th grade (5th grade is in Report 2).
    """
    out_dir = BRONZE / "nasjonale_proever_skole"
    test_types = [(1, "regning"), (2, "lesing"), (3, "engelsk")]
    np_years = _discover("NasjonaleProever", 1, 1, "SkoleAarID",
                         NP_YEARS, 2022, 2024)
    for skoleaar, year_label, ak_enhet, ak_path, ak_filter in np_years:
        for test_id, test_name in test_types:
            # Oslo (Report 1, 8th+9th grade)
            f = f"oslo_{test_name}_{skoleaar}.json"
            if save_if_missing(out_dir / f,
                               lambda: fetch_school_rows(OSLO_ENHET, OSLO_PATH, "NasjonaleProever", 1, 1,
                                                         [f"EnhetID({OSLO_ENHET})", f"SkoleAarID({skoleaar})",
                                                          f"ProevetypeID({test_id})", "EierformID(-10)", "KjoennID(-10)"])):
                print(f"  Oslo {test_name} {year_label} (8/9 trinn)")
            # Akershus
            f = f"akershus_{test_name}_{skoleaar}.json"
            if save_if_missing(out_dir / f,
                               lambda: fetch_school_rows(ak_enhet, ak_path, "NasjonaleProever", 1, 1,
                                                         [f"EnhetID({ak_enhet})", f"SkoleAarID({skoleaar})",
                                                          f"ProevetypeID({test_id})", "EierformID(-10)", "KjoennID(-10)"],
                                                         ak_filter),
                               ):
                print(f"  Akershus {test_name} {year_label} (8/9 trinn)")

            # 5th grade (Report 2, TrinnID 4)
            f5 = f"oslo_{test_name}_{skoleaar}_5trinn.json"
            if save_if_missing(out_dir / f5,
                               lambda: fetch_school_rows(OSLO_ENHET, OSLO_PATH, "NasjonaleProever", 2, 1,
                                                         [f"EnhetID({OSLO_ENHET})", f"SkoleAarID({skoleaar})",
                                                          f"ProevetypeID({test_id})", "TrinnID(4)",
                                                          "EierformID(-10)", "KjoennID(-10)"])):
                print(f"  Oslo {test_name} {year_label} (5 trinn)")
            f5a = f"akershus_{test_name}_{skoleaar}_5trinn.json"
            if save_if_missing(out_dir / f5a,
                               lambda: fetch_school_rows(ak_enhet, ak_path, "NasjonaleProever", 2, 1,
                                                         [f"EnhetID({ak_enhet})", f"SkoleAarID({skoleaar})",
                                                          f"ProevetypeID({test_id})", "TrinnID(4)",
                                                          "EierformID(-10)", "KjoennID(-10)"],
                                                         ak_filter)):
                print(f"  Akershus {test_name} {year_label} (5 trinn)")


# GSI TidID format (ends in 10), with Akershus county per school year.
# NOTE: the 2023-24 school year data is still under Viken (-535) because that
# school year started before the Jan 2024 county reform.
GSI_YEARS = [
    ("202010", "2020-21", "-535", "1.46.*.*", VIKEN_AKERSHUS_KOMMUNENAVN),
    ("202110", "2021-22", "-535", "1.46.*.*", VIKEN_AKERSHUS_KOMMUNENAVN),
    ("202210", "2022-23", "-535", "1.46.*.*", VIKEN_AKERSHUS_KOMMUNENAVN),
    ("202310", "2023-24", "-535", "1.46.*.*", VIKEN_AKERSHUS_KOMMUNENAVN),
    ("202410", "2024-25", "-785", "1.52.*.*", None),
    ("202510", "2025-26", "-785", "1.52.*.*", None),
]


def ingest_laerer_kompetanse():
    """
    Fetch share of teaching by competent teachers (GSI report 2, Q17).

    IMPORTANT: GSI uses TidID in a different format than grades (ends in 10,
    not 06). E.g. 202110 = 2021-22.
    """
    out_dir = BRONZE / "laerer_kompetanse"
    gsi_years = _discover("GSI", 2, 1, "TidID", GSI_YEARS, 2020, 2024)
    for tidid, year_label, ak_enhet, ak_path, ak_filter in gsi_years:
        # Oslo
        f = f"oslo_{tidid}.json"
        if save_if_missing(out_dir / f,
                           lambda: fetch_school_rows(OSLO_ENHET, OSLO_PATH, "GSI", 2, 1,
                                                     [f"EnhetID({OSLO_ENHET})", f"TidID({tidid})", "SpoersmaalID(17)"])):
            print(f"  Oslo lærerkompetanse {year_label}")
        # Akershus
        f = f"akershus_{tidid}.json"
        if save_if_missing(out_dir / f,
                           lambda: fetch_school_rows(ak_enhet, ak_path, "GSI", 2, 1,
                                                     [f"EnhetID({ak_enhet})", f"TidID({tidid})", "SpoersmaalID(17)"],
                                                     ak_filter)):
            print(f"  Akershus lærerkompetanse {year_label}")


def ingest_gsi_elever():
    """
    Fetch GSI student resource figures per school (GSI report 2, Q1+Q2+Q3):

      Q1 = Antall elever
      Q2 = Antall elever med individuelt tilrettelagt opplæring/spesialundervisning
      Q3 = Antall elever med forsterket opplæring i norsk
           (the published proxy for minority-language students; Udir suppresses
           the classic "minoritetsspråklige" figures below national level for
           privacy, so Q3 with '*' suppression is the school-level alternative)

    Saves raw rows to /bronze/gsi_elever/. Each row keeps the raw `verdier`
    array from the API - the column layout is the Analysebrettet GSI report
    definition and must be mapped in the silver layer (see README).
    """
    out_dir = BRONZE / "gsi_elever"
    gsi_years = _discover("GSI", 2, 1, "TidID", GSI_YEARS, 2020, 2024)
    for tidid, year_label, ak_enhet, ak_path, ak_filter in gsi_years:
        # Oslo
        f = f"oslo_{tidid}.json"
        if save_if_missing(out_dir / f,
                           lambda: fetch_school_rows(OSLO_ENHET, OSLO_PATH, "GSI", 2, 1,
                                                     [f"EnhetID({OSLO_ENHET})", f"TidID({tidid})",
                                                      "SpoersmaalID(1_2_3)"])):
            print(f"  Oslo GSI elever/ressurser {year_label}")
        # Akershus
        f = f"akershus_{tidid}.json"
        if save_if_missing(out_dir / f,
                           lambda: fetch_school_rows(ak_enhet, ak_path, "GSI", 2, 1,
                                                     [f"EnhetID({ak_enhet})", f"TidID({tidid})",
                                                      "SpoersmaalID(1_2_3)"],
                                                     ak_filter)):
            print(f"  Akershus GSI elever/ressurser {year_label}")


# Years + Akershus county config (2021-2026). The lists are extended at
# runtime with any new years the APIs offer (see _discover) - a yearly update
# needs no code edits.
YEARS = [
    ("202106", "2020-21", "-535", "1.46.*.*", VIKEN_AKERSHUS_KOMMUNENAVN),
    ("202206", "2021-22", "-535", "1.46.*.*", VIKEN_AKERSHUS_KOMMUNENAVN),
    ("202306", "2022-23", "-535", "1.46.*.*", VIKEN_AKERSHUS_KOMMUNENAVN),
    ("202406", "2023-24", "-785", "1.52.*.*", None),
    ("202506", "2024-25", "-785", "1.52.*.*", None),
    ("202606", "2025-26", "-785", "1.52.*.*", None),
]

# National test years use SkoleAarID 8-digit format.
# Akershus county: -535=Viken for 2022-23 AND 2023-24 (the 2023-24 school
# year started Aug 2023, before the Jan 2024 county reform), then
# -785=Akershus for 2024-25 onwards.
NP_YEARS = [
    ("20222023", "2022-23", "-535", "1.46.*.*", VIKEN_AKERSHUS_KOMMUNENAVN),
    ("20232024", "2023-24", "-535", "1.46.*.*", VIKEN_AKERSHUS_KOMMUNENAVN),
    ("20242025", "2024-25", "-785", "1.52.*.*", None),
    ("20252026", "2025-26", "-785", "1.52.*.*", None),
]


# GSI question -> column prefix for the clean per-TG facts
GSI_FAKTA_QUESTIONS = [
    (2, "spesial"),    # Antall elever med spesialundervisning (andel/antall, * suppressed)
    (3, "forsterket"), # Antall elever med forsterket opplæring i norsk (minority-language proxy)
    (17, "kompetanse"),# Andel undervisning gitt av lærere med godkjent utdanning
]
# TrinnGruppeID -> column suffix (GSI report 2 trinn groups)
GSI_TG = [
    (-10, "alle"),     # Alle trinn (school-level value)
    (15, "tg1_4"),     # 1.-4. årstrinn
    (16, "tg5_7"),     # 5.-7. årstrinn
    (14, "tg8_10"),    # 8.-10. årstrinn
]


def _parse_gsi_value(v):
    """Parse a GSI cell: '100,00' -> 100.0; '*' / '' -> None."""
    if v is None:
        return None
    v = str(v).strip()
    if not v or v == "*":
        return None
    return float(v.replace(",", ".").replace(" ", ""))


def ingest_gsi_fakta():
    """
    Fetch CLEAN per-school GSI facts.

    DECODED LAYOUT (verified against real values):
    - Q2 (spesialundervisning) and Q3 (forsterket opplæring i norsk) come from
      GSI **report 1** (GSI/1/1) with TrinnID(-10) = all trinn: the response
      cell is [value, value, ''] and data[0] is the school-level COUNT
      ('*' = prikket/suppressed). Report 2 returns 0,00/* for these questions
      and cannot be used.
    - Q17 (andel undervisning med godkjent utdanning) comes from GSI report 2
      per TrinnGruppe (data[0] of each cell = andel, verified 100,00 pattern).

    Output: bronze/gsi_ressurs/{county}_{tidid}.json
      one row per school: {skole_id, organisasjonsnummer, skole_navn, kommune,
      spesial_alle, forsterket_alle,
      kompetanse_alle, kompetanse_tg1_4, kompetanse_tg5_7, kompetanse_tg8_10}
    """
    out_dir = BRONZE / "gsi_ressurs"
    gsi_years = _discover("GSI", 2, 1, "TidID", GSI_YEARS, 2020, 2024)
    for tidid, year_label, ak_enhet, ak_path, ak_filter in gsi_years:
        for county, c_enhet, c_path, c_filter in (
            ("oslo", OSLO_ENHET, OSLO_PATH, None),
            ("akershus", ak_enhet, ak_path, ak_filter),
        ):
            out_file = out_dir / f"{county}_{tidid}.json"
            if out_file.exists() and out_file.stat().st_size > 0:
                _STATS["skipped"] += 1
                continue  # incremental
            print(f"  GSI fakta {county} {year_label}...", flush=True)

            # --- Q1 (elevtall) + Q2 + Q3 school totals from report 1 (TrinnID -10) ---
            totals = {}
            for q_id, prefix in ((1, "elevtall"), (2, "spesial"), (3, "forsterket")):
                rows = fetch_school_rows(
                    c_enhet, c_path, "GSI", 1, 1,
                    [f"EnhetID({c_enhet})", f"TidID({tidid})",
                     f"SpoersmaalID({q_id})", "TrinnID(-10)",
                     "KjoennID(-10)", "KommunalitetID(-10)"],
                    c_filter)
                for r in rows:
                    skole_id = r.get("skole_id")
                    if not skole_id:
                        continue
                    cell = totals.setdefault(skole_id, {
                        "skole_id": skole_id,
                        "organisasjonsnummer": r.get("organisasjonsnummer", ""),
                        "skole_navn": r.get("skole_navn"),
                        "kommune": r.get("kommune"),
                    })
                    vals = r.get("verdier") or []
                    cell[f"{prefix}_alle"] = _parse_gsi_value(
                        vals[0] if vals else None)

            # --- Q17 kompetanse per trinn group from report 2 ---
            for tg_id, tg_suffix in GSI_TG:
                rows = fetch_school_rows(
                    c_enhet, c_path, "GSI", 2, 1,
                    [f"EnhetID({c_enhet})", f"TidID({tidid})",
                     "SpoersmaalID(17)", f"TrinnGruppeID({tg_id})"],
                    c_filter)
                for r in rows:
                    skole_id = r.get("skole_id")
                    if skole_id is None:
                        continue
                    cell = totals.setdefault(skole_id, {
                        "skole_id": skole_id,
                        "organisasjonsnummer": r.get("organisasjonsnummer", ""),
                        "skole_navn": r.get("skole_navn"),
                        "kommune": r.get("kommune"),
                    })
                    vals = r.get("verdier") or []
                    cell[f"kompetanse_{tg_suffix}"] = _parse_gsi_value(
                        vals[0] if vals else None)

            os.makedirs(out_dir, exist_ok=True)
            with open(out_file, "w", encoding="utf-8") as f:
                json.dump(list(totals.values()), f, ensure_ascii=False, indent=2)
            _STATS["fetched"] += 1
            print(f"    saved {len(totals)} schools -> {out_file.name}")


# GSI questions that describe staffing (report 1). Names come back in the
# response metadata, so the mapping below is by label, not by position.
ARSVERK_QUESTIONS = [6, 7, 8, 9, 10, 11]
ARSVERK_LABELS = {
    "Antall lærere": "laerere",
    "Antall lærere med kontaktlærerfunksjon": "laerere_kontakt",
    "Antall lærerårsverk": "laererarsverk",
    "Antall lærerårsverk til undervisning": "laererarsverk_undervisning",
    "Antall assistentårsverk i undervisningen": "assistentarsverk",
    "Antall elever per lærerårsverk til undervisning":
        "elever_per_laererarsverk",
}


def _fetch_arsverk(enhet_id: str, rad_sti: str, tidid: str,
                   ekskluder_kommuner: set | None = None) -> list:
    """Fetch staff figures (lærere / årsverk / assistenter) for one county-year.

    The GSI report returns a positional ``data`` array; the column order comes
    from ``metadata.columns[-1]`` (the Spoersmaal dimension), so questions are
    matched by their published label.
    """
    filter_str = "_".join([
        f"EnhetID({enhet_id})", f"TidID({tidid})", "TrinnID(-10)",
        "KjoennID(-10)", "KommunalitetID(-10)",
        f"SpoersmaalID({'_'.join(str(q) for q in ARSVERK_QUESTIONS)})",
    ])
    url = (f"{API_BASE}/Statistikk/GSK/GSI/1/1/data"
           f"?filter={filter_str}&radSti={rad_sti}")
    obj = json.loads(fetch_url(url).decode("utf-8"))
    cols = (obj.get("metadata") or {}).get("columns") or []
    names = [c.get("name") for c in (cols[-1] if cols else [])]

    skole_id_map = load_skole_id_map()
    kommune_navn = {}
    for row in obj.get("rows", []):
        parts = str(row.get("id", "")).split(".")
        if len(parts) == 3:
            kommune_navn[parts[2]] = (row.get("navn") or "").strip()

    out = []
    for row in obj.get("rows", []):
        parts = str(row.get("id", "")).split(".")
        if len(parts) != 4:
            continue
        kommune = kommune_navn.get(parts[2], "")
        if ekskluder_kommuner is not None and kommune not in ekskluder_kommuner:
            continue
        verdier = row.get("data") or []
        rec = {
            "skole_id": parts[3],
            "organisasjonsnummer": skole_id_map.get(parts[3], {}).get("orgnr"),
            "skole_navn": (row.get("navn") or "").strip(),
            "kommune": kommune,
        }
        for i, name in enumerate(names):
            key = ARSVERK_LABELS.get((name or "").strip())
            if key and i < len(verdier):
                rec[key] = verdier[i]
        out.append(rec)
    return out


def ingest_arsverk():
    """Staff per school per year: lærere, lærerårsverk, assistentårsverk."""
    out_dir = BRONZE / "gsi_arsverk"
    years = _discover("GSI", 1, 1, "TidID", GSI_YEARS, 2020, 2024)
    for tidid, year_label, ak_enhet, ak_path, ak_filter in years:
        f = f"oslo_{tidid}.json"
        if save_if_missing(out_dir / f,
                           lambda: _fetch_arsverk(OSLO_ENHET, OSLO_PATH, tidid)):
            print(f"  Oslo årsverk {year_label}")
        f = f"akershus_{tidid}.json"
        if save_if_missing(out_dir / f,
                           lambda: _fetch_arsverk(ak_enhet, ak_path, tidid,
                                                  ak_filter)):
            print(f"  Akershus årsverk {year_label}")


def _run_section(idx: int, total: int, title: str, fn):
    print(f"[{idx}/{total}] === {title} ===", flush=True)
    before_f, before_s = _STATS["fetched"], _STATS["skipped"]
    fn()
    df, ds = _STATS["fetched"] - before_f, _STATS["skipped"] - before_s
    if df or ds:
        print(f"  -> {df} nye filer hentet, {ds} allerede i bronze/", flush=True)


def main():
    sections = [
        ("Grunnskolepoeng", ingest_grunnskolepoeng),
        ("Nasjonale prøver", ingest_nasjonale_proever),
        ("Lærerkompetanse & lærertetthet (alle trinn)", ingest_laerer_kompetanse),
        ("GSI elever/ressurser (elevtall, spesialundervisning, forsterket norsk)", ingest_gsi_elever),
        ("GSI fakta (per trinngruppe: spesialundervisning, forsterket norsk, lærertetthet)", ingest_gsi_fakta),
        ("GSI årsverk (lærere, lærerårsverk, assistentårsverk)", ingest_arsverk),
    ]
    for i, (title, fn) in enumerate(sections, 1):
        _run_section(i, len(sections), title, fn)
    print(f"Complete. Totalt: {_STATS['fetched']} nye filer, {_STATS['skipped']} allerede lastet ned.")


if __name__ == "__main__":
    main()
