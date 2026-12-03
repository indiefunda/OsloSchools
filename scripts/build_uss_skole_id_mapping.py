#!/usr/bin/env python3
"""
Build the USS skole_id -> org number mapping.

The USS (statistikkportalen) API uses internal `skole_id` values (e.g. 6047)
for schools, while the NSR API uses organisation numbers (e.g. 974589648).
This mapping lets us join USS data (grades, grunnskolepoeng, national tests,
teacher competence, GSI) to the NSR school master data (locations, student
counts).

IMPORTANT: the mapping is merged from MULTIPLE USS tables' filterVerdier
EnhetID lists, because each table only lists the schools that appear in it:
  - ResultatFagG  -> schools with 10th-grade grades (ungdomsskoler)
  - ResultatG     -> grunnskolepoeng schools (ungdomsskoler)
  - NasjonaleProever (report 1 AND 2) -> 8/9 AND 5th-grade schools (barneskoler!)
  - GSI (report 2) -> ALL grunnskoler (incl. barneskoler 1-7)
A mapping built only from grades would miss barneskoler and leave empty
organisasjonsnummer on 5th-grade and GSI data.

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

# (skjema, table, report, version) whose filterVerdier EnhetID lists schools
SOURCES = [
    ("GSK", "ResultatFagG", 1, 2),
    ("GSK", "ResultatG", 1, 1),
    ("GSK", "NasjonaleProever", 1, 1),
    ("GSK", "NasjonaleProever", 2, 1),
    ("GSK", "GSI", 2, 1),
]


def fetch_json(url: str, timeout: int = 120):
    req = Request(url, headers={"User-Agent": "OsloSchools/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    merged = {}
    failed_sources = 0
    for skjema, table, report, version in SOURCES:
        url = (f"{API_BASE}/Statistikk/{skjema}/{table}/{report}/{version}"
               f"/filterVerdier")
        try:
            obj = fetch_json(url)
        except Exception as e:
            failed_sources += 1
            print(f"WARN: could not fetch {table}/{report}/{version}: {e}")
            continue
        n = 0
        for v in obj.get("EnhetID", []):
            if v.get("nivaa") == 4 and v.get("kode"):
                sid = str(v["id"])
                if sid not in merged:
                    merged[sid] = {
                        "orgnr": v.get("kode"),
                        "navn": v.get("navn"),
                        "kommune_id": v.get("forelder"),
                    }
                    n += 1
        print(f"  {table}/{report}/{version}: added {n} new schools "
              f"(total {len(merged)})")

    if not merged:
        print(f"ERROR: failed to fetch any school mappings ({failed_sources}/{len(SOURCES)} "
              f"sources failed); existing {OUT_FILE.name} was NOT overwritten.")
        return 1

    if failed_sources and OUT_FILE.exists():
        try:
            with open(OUT_FILE, encoding="utf-8") as f:
                existing = json.load(f)
            if isinstance(existing, dict):
                preserved = 0
                for sid, entry in existing.items():
                    if sid not in merged:
                        merged[sid] = entry
                        preserved += 1
                if preserved:
                    print(f"  preserved {preserved} existing school mappings after "
                          f"{failed_sources} partial source failure(s)")
        except Exception as e:
            print(f"WARN: could not read existing {OUT_FILE.name} to merge: {e}")

    os.makedirs(OUT_FILE.parent, exist_ok=True)
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)

    with_org = sum(1 for v in merged.values() if v.get("orgnr"))
    print(f"Saved {len(merged)} school mappings ({with_org} with org number) "
          f"-> {OUT_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
