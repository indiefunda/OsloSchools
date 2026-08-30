#!/usr/bin/env python3
"""
Build the USS skole_id -> org number mapping.

The USS (statistikkportalen) API uses internal `skole_id` values (e.g. 6047)
for schools, while the NSR API uses organisation numbers (e.g. 974589648).
This mapping lets us join USS data (grades, grunnskolepoeng, national tests,
teacher competence) to the NSR school master data (locations, student counts).

Output:
  bronze/nsr/uss_skole_id_mapping.json
    { "<skole_id>": { "orgnr": "...", "navn": "...", "kommune_id": ... }, ... }
"""

import json
import os
import sys
from pathlib import Path
from urllib.request import Request, urlopen

API_BASE = "https://statistikkportalen.udir.no/api/rapportering/rest/v1"
REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_FILE = REPO_ROOT / "bronze" / "nsr" / "uss_skole_id_mapping.json"


def fetch_json(url: str, timeout: int = 120):
    req = Request(url, headers={"User-Agent": "OsloSchools/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    # The grade table (ResultatFagG) filterVerdier contains the full school list
    url = f"{API_BASE}/Statistikk/GSK/ResultatFagG/1/2/filterVerdier"
    obj = fetch_json(url)

    skole_map = {}
    for v in obj.get("EnhetID", []):
        if v.get("nivaa") == 4:  # school level
            skole_map[str(v["id"])] = {
                "orgnr": v.get("kode"),
                "navn": v.get("navn"),
                "kommune_id": v.get("forelder"),
            }

    os.makedirs(OUT_FILE.parent, exist_ok=True)
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(skole_map, f, ensure_ascii=False, indent=2)

    print(f"Saved {len(skole_map)} school mappings -> {OUT_FILE}")


if __name__ == "__main__":
    sys.exit(main())
