#!/usr/bin/env python3
"""
Bronze layer ingestion script for GRUNNSKOLEKARAKTERER (primary school grades).

Data source: USS (Udirs StatistikkSystem) API at statistikkportalen.udir.no
  OpenAPI: https://statistikkportalen.udir.no/api/rapportering/swagger/v1/swagger.json

The grade data is in the GSK scheme, table "ResultatFagG" (Grunnskolekarakterer),
report 1, version 2. It contains average grades (standpunkt, written exam, oral
exam) for all subjects on 10th grade, per school.

API endpoint:
  GET /api/rapportering/rest/v1/Statistikk/GSK/ResultatFagG/1/2/data
    ?filter=EnhetID({fylke})_KaraktertypeID({type})_TidID({year})_EierformID(-10)_KjoennID(-10)
    &radSti={path}

Filters (from filterVerdier):
  TidID          - school year (e.g. 202506 = 2024-25, 202606 = 2025-26)
  FagID          - subject (e.g. 39155 = Matematikk 10.trinn)
  KaraktertypeID - 1=Standpunkt, 2=Muntlig eksamen, 3=Skriftlig eksamen
  EnhetID        - geographic hierarchy (fylke/kommune/skole)
  EierformID     - owner form (-10 = all)
  KjoennID       - gender (-10 = all)

County codes (EnhetID filter):
  -17 = Oslo, -785 = Akershus (current), -535 = Viken (2020-2023)

radSti (row path) for school-level data:
  Oslo     -> *.1.3.*.*   (fag.nasjonalt.Oslo.kommune.skole)
  Akershus -> *.1.52.*.*  (fag.nasjonalt.Akershus.kommune.skole)

NOTE: This is the ONLY source of per-school grade data. It is NOT in the
Elevundersøkelsen statistikkbank API. Grades are confirmed NOT available as a
downloadable dataset (data.norge.no has 0 distributions).
"""

import json
import os
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API_BASE = "https://statistikkportalen.udir.no/api/rapportering/rest/v1"

# Grade types: 1=Standpunkt (final), 2=Muntlig eksamen, 3=Skriftlig eksamen
GRADE_TYPES = [
    (1, "standpunkt"),
    (2, "muntlig_eksamen"),
    (3, "skriftlig_eksamen"),
]

# School years (TidID). For each year, the EnhetID and radSti for Akershus:
#   Viken era (2020-2023) -> Viken (-535), path 46 (contains Buskerud+Østfold too)
#   Current era (2023-24 onwards) -> Akershus (-785), path 52
# Only 2021-2026 kept (per user requirement).
# Note: For Viken years we must filter to Akershus municipalities only.
YEARS = [
    ("202106", "2020-21", "-535", "*.1.46.*.*"),
    ("202206", "2021-22", "-535", "*.1.46.*.*"),
    ("202306", "2022-23", "-535", "*.1.46.*.*"),
    ("202406", "2023-24", "-785", "*.1.52.*.*"),
    ("202506", "2024-25", "-785", "*.1.52.*.*"),
    ("202606", "2025-26", "-785", "*.1.52.*.*"),
]

# Oslo: always fylke -17, path *.1.3.*.*
OSLO_ENHET = "-17"
OSLO_PATH = "*.1.3.*.*"

# Old Viken municipality EnhetIDs that belong to Akershus (parent 3140).
# Used to filter out Buskerud + Østfold schools from Viken grade data.
VIKEN_AKERSHUS_KOMMUNER = {
    -546, -627, -626, -635, -629, -624, -633, -637, -631, -630,
    -636, -634, -625, -632, -545, -628, -547, -623, -783,
}

# Akershus municipality names as they appear in Viken-era grade data
# (with the " (2020 - 2023)" suffix).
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
BRONZE_KAR = REPO_ROOT / "bronze" / "karakterer"


def fetch_url(url: str, timeout: int = 120):
    """GET a URL, returning raw bytes."""
    req = Request(url, headers={"User-Agent": "OsloSchools-bronze/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch_fag_mapping() -> dict:
    """Fetch the FagID -> subject-name mapping from filterVerdier."""
    url = f"{API_BASE}/Statistikk/GSK/ResultatFagG/1/2/filterVerdier"
    data = fetch_url(url)
    obj = json.loads(data.decode("utf-8"))
    return {str(v["id"]): v["navn"] for v in obj.get("FagID", [])}


def load_skole_id_map() -> dict:
    """Load the USS skole_id -> org number mapping (for joining to NSR)."""
    map_file = REPO_ROOT / "bronze" / "nsr" / "uss_skole_id_mapping.json"
    if not map_file.exists():
        raise FileNotFoundError(
            f"USS skole_id mapping not found: {map_file}. "
            "Run build_uss_skole_id_mapping.py first."
        )
    with open(map_file, encoding="utf-8") as f:
        return json.load(f)


def fetch_grades(enhet_id: str, rad_sti: str, grade_type: int, year_id: str,
                 fag_map: dict, akershus_kommunenavn: set | None = None) -> list:
    """
    Fetch grade data for a county, grade type, and year, returning parsed rows.

    If akershus_kommunenavn is provided (Viken era), only rows whose
    municipality name is in that set are kept (drops Buskerud/Østfold).
    """
    params = {
        "filter": f"EnhetID({enhet_id})_KaraktertypeID({grade_type})_TidID({year_id})"
                  f"_EierformID(-10)_KjoennID(-10)",
        "radSti": rad_sti,
    }
    url = f"{API_BASE}/Statistikk/GSK/ResultatFagG/1/2/data?{urlencode(params)}"
    data = fetch_url(url)
    obj = json.loads(data.decode("utf-8"))

    # First pass: build kommune path -> name map from municipality-level rows
    # (4-part rows like {fag}.{nasjonalt}.{fylke}.{kommune}).
    kommune_navn = {}
    for row in obj.get("rows", []):
        path = row.get("id", "")
        parts = path.split(".")
        if len(parts) == 4:
            kommune_navn[parts[3]] = row.get("navn", "")

    # Load the skole_id -> org number mapping for joining to NSR
    try:
        skole_id_map = load_skole_id_map()
    except FileNotFoundError:
        skole_id_map = {}

    # Second pass: collect school-level rows (5-part paths).
    rows = []
    for row in obj.get("rows", []):
        path = row.get("id", "")
        parts = path.split(".")
        if len(parts) == 5:
            fag_id = parts[0]
            kommune_path = parts[3]
            skole_id = parts[4]
            kommune = kommune_navn.get(kommune_path, "")
            # Skip non-Akershus municipalities in Viken era
            if akershus_kommunenavn is not None and kommune not in akershus_kommunenavn:
                continue
            # Resolve org number from skole_id mapping
            skole_info = skole_id_map.get(skole_id, {})
            rows.append({
                "fag_id": fag_id,
                "fag_navn": fag_map.get(fag_id, ""),
                "skole_navn": row.get("navn"),
                "kommune": kommune,
                "kommunepath": kommune_path,
                "skole_id": skole_id,
                "organisasjonsnummer": skole_info.get("orgnr", ""),
                "snittkarakter": row.get("data", [None])[0] if row.get("data") else None,
            })

    return rows


def main():
    os.makedirs(BRONZE_KAR, exist_ok=True)
    fag_map = fetch_fag_mapping()
    print(f"Loaded {len(fag_map)} subject names.")

    for year_id, year_label, akershus_enhet, akershus_path in YEARS:
        for grade_type, grade_name in GRADE_TYPES:
            # Oslo
            oslo_file = BRONZE_KAR / f"oslo_{grade_name}_{year_id}.json"
            if not (oslo_file.exists() and oslo_file.stat().st_size > 0):
                print(f"Fetching Oslo {grade_name} {year_label}...", end=" ", flush=True)
                try:
                    rows = fetch_grades(OSLO_ENHET, OSLO_PATH, grade_type, year_id, fag_map)
                    with open(oslo_file, "w", encoding="utf-8") as f:
                        json.dump(rows, f, ensure_ascii=False, indent=2)
                    print(f"{len(rows)} rows")
                except Exception as e:
                    print(f"ERROR: {e}")
                time.sleep(0.3)
            else:
                print(f"SKIP Oslo {grade_name} {year_label}")

            # Akershus / Viken
            ak_file = BRONZE_KAR / f"akershus_{grade_name}_{year_id}.json"
            if not (ak_file.exists() and ak_file.stat().st_size > 0):
                print(f"Fetching Akershus {grade_name} {year_label}...", end=" ", flush=True)
                try:
                    # For Viken years (akershus_enhet == -535), filter to Akershus municipalities
                    akershus_filter = VIKEN_AKERSHUS_KOMMUNENAVN if akershus_enhet == "-535" else None
                    rows = fetch_grades(akershus_enhet, akershus_path, grade_type, year_id,
                                        fag_map, akershus_filter)
                    with open(ak_file, "w", encoding="utf-8") as f:
                        json.dump(rows, f, ensure_ascii=False, indent=2)
                    print(f"{len(rows)} rows")
                except Exception as e:
                    print(f"ERROR: {e}")
                time.sleep(0.3)
            else:
                print(f"SKIP Akershus {grade_name} {year_label}")

    print("Karakterer (grades) bronze ingestion complete.")


if __name__ == "__main__":
    main()
