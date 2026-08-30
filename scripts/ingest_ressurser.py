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


def save(rows: list, out_file: Path):
    os.makedirs(out_file.parent, exist_ok=True)
    if out_file.exists() and out_file.stat().st_size > 0:
        return False  # already present (incremental)
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    return True


def ingest_grunnskolepoeng():
    """Fetch average grunnskolepoeng per school."""
    out_dir = BRONZE / "grunnskolepoeng"
    for year_id, year_label, ak_enhet, ak_path, ak_filter in YEARS:
        # Oslo
        f = f"oslo_{year_id}.json"
        if save(fetch_school_rows(OSLO_ENHET, OSLO_PATH, "ResultatG", 1, 1,
                                  [f"EnhetID({OSLO_ENHET})", f"TidID({year_id})",
                                   "EierformID(-10)", "KjoennID(-10)"]),
                out_dir / f):
            print(f"  Oslo grunnskolepoeng {year_label}")
        # Akershus
        f = f"akershus_{year_id}.json"
        if save(fetch_school_rows(ak_enhet, ak_path, "ResultatG", 1, 1,
                                  [f"EnhetID({ak_enhet})", f"TidID({year_id})",
                                   "EierformID(-10)", "KjoennID(-10)"], ak_filter),
                out_dir / f):
            print(f"  Akershus grunnskolepoeng {year_label}")


def ingest_nasjonale_proever():
    """
    Fetch national test results per school (Regning/Lesing/Engelsk).

    IMPORTANT: The national test table uses SkoleAarID in 8-digit format
    (e.g. 20222023 for 2022-23), NOT the TidID format used by grades.
    Only years 2022-23 to 2025-26 exist in this table.
    Report 1 covers 8th and 9th grade (5th grade is in Report 2).
    """
    out_dir = BRONZE / "nasjonale_proever_skole"
    test_types = [(1, "regning"), (2, "lesing"), (3, "engelsk")]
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
    for skoleaar, year_label, ak_enhet, ak_path, ak_filter in NP_YEARS:
        for test_id, test_name in test_types:
            # Oslo (Report 1, 8th+9th grade)
            f = f"oslo_{test_name}_{skoleaar}.json"
            if save(fetch_school_rows(OSLO_ENHET, OSLO_PATH, "NasjonaleProever", 1, 1,
                                      [f"EnhetID({OSLO_ENHET})", f"SkoleAarID({skoleaar})",
                                       f"ProevetypeID({test_id})", "EierformID(-10)", "KjoennID(-10)"]),
                    out_dir / f):
                print(f"  Oslo {test_name} {year_label} (8/9 trinn)")
            # Akershus
            f = f"akershus_{test_name}_{skoleaar}.json"
            if save(fetch_school_rows(ak_enhet, ak_path, "NasjonaleProever", 1, 1,
                                      [f"EnhetID({ak_enhet})", f"SkoleAarID({skoleaar})",
                                       f"ProevetypeID({test_id})", "EierformID(-10)", "KjoennID(-10)"],
                                      ak_filter),
                    out_dir / f):
                print(f"  Akershus {test_name} {year_label} (8/9 trinn)")

            # 5th grade (Report 2, TrinnID 4)
            f5 = f"oslo_{test_name}_{skoleaar}_5trinn.json"
            if save(fetch_school_rows(OSLO_ENHET, OSLO_PATH, "NasjonaleProever", 2, 1,
                                      [f"EnhetID({OSLO_ENHET})", f"SkoleAarID({skoleaar})",
                                       f"ProevetypeID({test_id})", "TrinnID(4)",
                                       "EierformID(-10)", "KjoennID(-10)"]),
                    out_dir / f5):
                print(f"  Oslo {test_name} {year_label} (5 trinn)")
            f5a = f"akershus_{test_name}_{skoleaar}_5trinn.json"
            if save(fetch_school_rows(ak_enhet, ak_path, "NasjonaleProever", 2, 1,
                                      [f"EnhetID({ak_enhet})", f"SkoleAarID({skoleaar})",
                                       f"ProevetypeID({test_id})", "TrinnID(4)",
                                       "EierformID(-10)", "KjoennID(-10)"],
                                      ak_filter),
                    out_dir / f5a):
                print(f"  Akershus {test_name} {year_label} (5 trinn)")


def ingest_laerer_kompetanse():
    """
    Fetch share of teaching by competent teachers (GSI report 2, Q17).

    IMPORTANT: GSI uses TidID in a different format than grades (ends in 10,
    not 06). E.g. 202110 = 2021-22. Also, the 2023-24 school year data is
    still under Viken (-535) because that school year started before the
    Jan 2024 county reform.
    """
    out_dir = BRONZE / "laerer_kompetanse"
    # GSI TidID format (ends in 10), with Akershus county per school year
    GSI_YEARS = [
        ("202010", "2020-21", "-535", "1.46.*.*", VIKEN_AKERSHUS_KOMMUNENAVN),
        ("202110", "2021-22", "-535", "1.46.*.*", VIKEN_AKERSHUS_KOMMUNENAVN),
        ("202210", "2022-23", "-535", "1.46.*.*", VIKEN_AKERSHUS_KOMMUNENAVN),
        ("202310", "2023-24", "-535", "1.46.*.*", VIKEN_AKERSHUS_KOMMUNENAVN),
        ("202410", "2024-25", "-785", "1.52.*.*", None),
        ("202510", "2025-26", "-785", "1.52.*.*", None),
    ]
    for tidid, year_label, ak_enhet, ak_path, ak_filter in GSI_YEARS:
        # Oslo
        f = f"oslo_{tidid}.json"
        if save(fetch_school_rows(OSLO_ENHET, OSLO_PATH, "GSI", 2, 1,
                                  [f"EnhetID({OSLO_ENHET})", f"TidID({tidid})", "SpoersmaalID(17)"]),
                out_dir / f):
            print(f"  Oslo lærerkompetanse {year_label}")
        # Akershus
        f = f"akershus_{tidid}.json"
        if save(fetch_school_rows(ak_enhet, ak_path, "GSI", 2, 1,
                                  [f"EnhetID({ak_enhet})", f"TidID({tidid})", "SpoersmaalID(17)"],
                                  ak_filter),
                out_dir / f):
            print(f"  Akershus lærerkompetanse {year_label}")


# Years + Akershus county config (2021-2026)
YEARS = [
    ("202106", "2020-21", "-535", "1.46.*.*", VIKEN_AKERSHUS_KOMMUNENAVN),
    ("202206", "2021-22", "-535", "1.46.*.*", VIKEN_AKERSHUS_KOMMUNENAVN),
    ("202306", "2022-23", "-535", "1.46.*.*", VIKEN_AKERSHUS_KOMMUNENAVN),
    ("202406", "2023-24", "-785", "1.52.*.*", None),
    ("202506", "2024-25", "-785", "1.52.*.*", None),
    ("202606", "2025-26", "-785", "1.52.*.*", None),
]


def main():
    print("=== Grunnskolepoeng ===")
    ingest_grunnskolepoeng()
    print("=== Nasjonale prøver ===")
    ingest_nasjonale_proever()
    print("=== Lærer kompetanse ===")
    ingest_laerer_kompetanse()
    print("Complete.")


if __name__ == "__main__":
    main()
