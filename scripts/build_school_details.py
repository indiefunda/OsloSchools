#!/usr/bin/env python3
"""
Build bronze/nsr/school_details.json - the flattened school master file.

The NSR API (https://data-nsr.udir.no) provides the full school model via
`GET /v4/enhet/{organisasjonsnummer}`. This script extracts the fields used by
the Power BI map/dimension and writes them in the SAME structure as the file
currently in bronze (verified structure, one entry per real school):

  {
    "organisasjonsnummer": "974589648",
    "navn": "Abildsø skole",
    "koordinat": { "Lengdegrad": ..., "Breddegrad": ..., "Zoom": ..., "GeoKilde": ... },
    "elevtall": 486,
    "antall_ansatte": 104,
    "adresse": "Enebakkveien 264",
    "postnummer": "1187",
    "poststed": "OSLO",
    "fylke": "Oslo",
    "kommune": "Oslo"
  }

Only REAL schools are kept (ErSkole AND (ErGrunnskole OR ErVideregaaendeSkole)),
matching build_skole_fylke_mapping.py. The org-number list comes from
bronze/nsr/oslo_akershus_orgs.json (built by build_skole_fylke_mapping.py).

Usage:
  python scripts/build_school_details.py            # incremental (no-op if file exists)
  python scripts/build_school_details.py --force    # re-fetch all schools
  python scripts/build_school_details.py --limit 3  # fetch only N schools (testing)
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen

NSR_BASE = "https://data-nsr.udir.no"

REPO_ROOT = Path(__file__).resolve().parents[1]
BRONZE_NSR = REPO_ROOT / "bronze" / "nsr"
OUT_FILE = BRONZE_NSR / "school_details.json"
ORG_LIST_FILE = BRONZE_NSR / "oslo_akershus_orgs.json"


def fetch_json(url: str, timeout: int = 60) -> dict:
    req = Request(url, headers={"Accept": "application/json", "User-Agent": "OsloSchools/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def flatten_detail(d: dict) -> dict:
    """Extract the flattened fields from the full NsrEnhetApiModel."""
    koordinat = d.get("Koordinat") or {}
    fylke = d.get("Fylke") or {}
    kommune = d.get("Kommune") or {}
    adresse = d.get("Beliggenhetsadresse") or {}
    return {
        "organisasjonsnummer": d.get("Organisasjonsnummer"),
        "navn": d.get("Navn"),
        "koordinat": {
            "Lengdegrad": koordinat.get("Lengdegrad"),
            "Breddegrad": koordinat.get("Breddegrad"),
            "Zoom": koordinat.get("Zoom"),
            "GeoKilde": koordinat.get("GeoKilde"),
        },
        "elevtall": d.get("Elevtall"),
        "antall_ansatte": d.get("AntallAnsatte"),
        "adresse": adresse.get("Adresse"),
        "postnummer": adresse.get("Postnummer"),
        "poststed": adresse.get("Poststed"),
        "fylke": fylke.get("Navn"),
        "kommune": kommune.get("Navn"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true",
                        help="re-fetch all schools, overwriting the existing file")
    parser.add_argument("--limit", type=int, default=0,
                        help="fetch only the first N schools (for testing)")
    args = parser.parse_args()

    if not ORG_LIST_FILE.exists():
        print(f"ERROR: {ORG_LIST_FILE} not found. Run build_skole_fylke_mapping.py first.")
        return 1

    with open(ORG_LIST_FILE, encoding="utf-8") as f:
        orgs = json.load(f)
    print(f"Loaded {len(orgs)} real school org numbers.")

    # INCREMENTAL: load existing records and fetch only newly added schools
    # unless --force is passed (so newly opened schools in future years get
    # coordinates automatically).
    existing = []
    if OUT_FILE.exists() and not args.force:
        with open(OUT_FILE, encoding="utf-8") as f:
            existing = json.load(f)
        existing_orgs = {d.get("organisasjonsnummer") for d in existing}
        missing_orgs = [o for o in orgs if o not in existing_orgs]
        if not missing_orgs:
            print(f"SKIP: {OUT_FILE} already covers all {len(orgs)} schools (use --force to re-fetch).")
            return 0
        print(f"Incremental delta: fetching {len(missing_orgs)} new school(s) not yet in {OUT_FILE.name}.")
        orgs = missing_orgs

    if args.limit:
        orgs = orgs[:args.limit]
        print(f"LIMIT mode: fetching only {len(orgs)} schools.")

    details = list(existing)
    for i, orgnr in enumerate(orgs, 1):
        try:
            detail = fetch_json(f"{NSR_BASE}/v4/enhet/{orgnr}")
            details.append(flatten_detail(detail))
        except Exception as e:
            print(f"  WARN: failed for {orgnr}: {e}")
        time.sleep(0.2)  # rate limiting; be polite to the API
        if i % 100 == 0:
            print(f"  ... {i}/{len(orgs)} schools fetched")

    os.makedirs(BRONZE_NSR, exist_ok=True)
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(details, f, ensure_ascii=False, indent=2)
    with_coords = sum(1 for d in details if d["koordinat"].get("Breddegrad"))
    print(f"Saved {len(details)} schools -> {OUT_FILE} ({with_coords} with coordinates)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
