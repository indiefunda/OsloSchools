#!/usr/bin/env python3
"""
Bronze layer ingestion script for the Elevundersøkelsen statistikkbank API.

Pulls bullying (Mobbing) and learning-environment (Indikator) data for all
schools in Oslo (fylke 03) and Akershus (fylke 32), for all available school
years, and saves raw CSV/JSON to /bronze/elevundersokelsen/.

API console / docs: https://apikonsoll.statistikkbanken.udir.no/
API base:           https://api.statistikkbanken.udir.no/api/rest/v2/Eksport/

Tables:
  148 = EUG Indikator (grunnskole learning environment)
  150 = EUG Mobbing   (grunnskole bullying)
  152 = EUV Indikator (videregående learning environment)
  153 = EUV Mobbing   (videregående bullying)

NOTE on SSL: use api.statistikkbanken.udir.no (canonical). If you encounter
schannel/SEC_E_WRONG_PRINCIPAL errors, the requests library with verify=False
or the -k curl flag is needed.
"""

import json
import os
import time
from pathlib import Path
from urllib.request import Request, urlopen

API_BASE = "https://api.statistikkbanken.udir.no/api/rest/v2/Eksport"

# Table config: (eksportId, name, skjema)
TABLES = [
    (150, "mobbing", "gs"),
    (148, "indikator", "gs"),
    (153, "mobbing", "vgo"),
    (152, "indikator", "vgo"),
]

# School years available (TidID)
YEARS = [
    ("202112", "2021-22"),
    ("202212", "2022-23"),
    ("202312", "2023-24"),
    ("202412", "2024-25"),
    ("202512", "2025-26"),
]

REPO_ROOT = Path(__file__).resolve().parents[1]
BRONZE_ELEV = REPO_ROOT / "bronze" / "elevundersokelsen"


def fetch(url: str, timeout: int = 120):
    """GET a URL, returning raw bytes."""
    req = Request(url, headers={"User-Agent": "OsloSchools-bronze/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        return resp.read()


def build_url(eksport_id: int, year_id: str, format_: int = 0) -> str:
    """
    Build a data URL for a table filtered to Oslo+Akershus at school level.

    filter components (must be alphabetical):
      EnhetID(-12)            -> "Hele landet" (level-1 root)
      EnhetNivaa(4)           -> school level
      Fylkekode(03_32)        -> Oslo + Akershus
      KjoennID(-10)           -> all genders
      TidID({year})           -> school year (obligatory)
    format: 0=JSON (verified working), 1=CSV (currently returns HTML error)
    """
    filters = "_".join([
        "EnhetID(-12)",
        "EnhetNivaa(4)",
        f"Fylkekode(03_32)",
        "KjoennID(-10)",
        f"TidID({year_id})",
    ])
    return f"{API_BASE}/{eksport_id}/data?filter={filters}&format={format_}&sideNummer=1"


def fetch_all_pages(url_builder, max_pages: int = 100):
    """
    Fetch all pages of a query. The response JSON is a list of rows.
    Each row has Sidenummer/RaderTotalt; stop when we have all rows.
    """
    all_rows = []
    seen_total = None
    for page in range(1, max_pages + 1):
        url = url_builder(page)
        data = fetch(url)
        rows = json.loads(data.decode("utf-8"))
        if not rows:
            break
        all_rows.extend(rows)
        seen_total = rows[0].get("RaderTotalt")
        if seen_total is not None and len(all_rows) >= int(seen_total):
            break
        time.sleep(0.3)
    return all_rows


def main():
    os.makedirs(BRONZE_ELEV, exist_ok=True)

    for eksport_id, table_name, skjema in TABLES:
        for year_id, year_label in YEARS:
            out_file = BRONZE_ELEV / f"{skjema}_{table_name}_{year_id}.json"
            print(f"Fetching {skjema}/{table_name} {year_label} -> {out_file.name}")

            def url_builder(page, _id=eksport_id, _y=year_id):
                return build_url(_id, _y, format_=0) + f"&sideNummer={page}"

            try:
                rows = fetch_all_pages(url_builder)
                with open(out_file, "w", encoding="utf-8") as f:
                    json.dump(rows, f, ensure_ascii=False, indent=2)
                print(f"  saved {len(rows)} rows")
            except Exception as e:
                print(f"  ERROR: {e}")
            time.sleep(0.5)  # rate limiting

    print("Elevundersøkelsen bronze ingestion complete.")


if __name__ == "__main__":
    main()
