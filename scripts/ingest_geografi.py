#!/usr/bin/env python3
"""
Bronze layer ingestion script for geography reference data.

Pulls counties (fylker) and municipalities (kommuner) from the NXR
fellestjeneste (SSB Klass API) to build the area dimension for Power BI.

Doc page: https://www.udir.no/om-udir/data/nxr/

The NXR fellestjeneste provides:
  - fylker (counties)
  - kommuner (municipalities)
  - bydeler (districts)
  - postnummer (postcodes)
  - KOSTRA-groups

NOTE: The exact NXR fellestjeneste endpoint URLs should be confirmed from the
Udir NXR documentation. SSB Klass API (https://data.ssb.no/api/klass/v1/) is a
reliable alternative for county/municipality codes.
"""

import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

# SSB Klass API - reliable source for Norwegian administrative codes
SSB_KLASS = "https://data.ssb.no/api/klass/v1"

REPO_ROOT = Path(__file__).resolve().parents[1]
BRONZE_GEO = REPO_ROOT / "bronze" / "geografi"


def fetch_json(url: str, timeout: int = 60):
    req = Request(url, headers={"User-Agent": "OsloSchools-bronze/1.0", "Accept": "application/json"})
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    os.makedirs(BRONZE_GEO, exist_ok=True)

    # Fylker (counties) - klass 104 is the current county classification
    try:
        fylker = fetch_json(f"{SSB_KLASS}/classifications/104/codes?from=2024-01-01")
        with open(BRONZE_GEO / "fylker.json", "w", encoding="utf-8") as f:
            json.dump(fylker, f, ensure_ascii=False, indent=2)
        print(f"Saved fylker.json ({len(fylker.get('codes', []))} counties)")
    except Exception as e:
        print(f"WARN: could not fetch fylker: {e}")

    # Kommuner (municipalities) - klass 131 is the current municipality classification
    try:
        kommuner = fetch_json(f"{SSB_KLASS}/classifications/131/codes?from=2024-01-01")
        with open(BRONZE_GEO / "kommuner.json", "w", encoding="utf-8") as f:
            json.dump(kommuner, f, ensure_ascii=False, indent=2)
        print(f"Saved kommuner.json ({len(kommuner.get('codes', []))} municipalities)")
    except Exception as e:
        print(f"WARN: could not fetch kommuner: {e}")

    print("Geography bronze ingestion complete.")


if __name__ == "__main__":
    main()
