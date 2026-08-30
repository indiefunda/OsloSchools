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

# Table config: (eksportId, name, skjema, questions)
# We only fetch the questions the report needs, at the minimal aggregation:
#   EierformID(-10) = all owner forms, KjoennID(-10) = all genders.
# Bullying questions (Mobbing table 150):
#   334 = mobbet av andre elever, 354 = mobbet digitalt, 379 = mobbet av voksne
# Violence questions (Tema table 149, theme "Trygt miljø"/safe environment):
#   387 = utsatt for vold, 388 = voldstyper (kniv/våpen/skader),
#   400 = vitne til vold, 407 = utøvd vold
TABLES = [
    (150, "mobbing", "gs", "334_354_379"),
    (149, "vold", "gs", "387_388_400_407"),
]

# School years available (TidID). For each year, the fylkekode for Akershus:
#   old years (2021-22, 2022-23) -> Viken (30)
#   new years (2023-24 onwards)  -> Akershus (32)
# The statistikkbanken uses OLD pre-2024 county codes.
YEARS = [
    ("202112", "2021-22", "30"),
    ("202212", "2022-23", "30"),
    ("202312", "2023-24", "32"),
    ("202412", "2024-25", "32"),
    ("202512", "2025-26", "32"),
]

REPO_ROOT = Path(__file__).resolve().parents[1]
BRONZE_ELEV = REPO_ROOT / "bronze" / "elevundersokelsen"
MAPPING_FILE = REPO_ROOT / "bronze" / "nsr" / "skole_fylke_mapping.json"


def fetch(url: str, timeout: int = 120):
    """GET a URL, returning raw bytes."""
    req = Request(url, headers={"User-Agent": "OsloSchools-bronze/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        return resp.read()


def load_mapping() -> dict:
    """Load the school->county mapping table."""
    if not MAPPING_FILE.exists():
        raise FileNotFoundError(
            f"Mapping table not found: {MAPPING_FILE}. "
            "Run: python scripts/build_skole_fylke_mapping.py first."
        )
    with open(MAPPING_FILE, encoding="utf-8") as f:
        return json.load(f)


def get_akershus_orgs(mapping: dict, old_viken: bool) -> set:
    """Get the set of Akershus school org numbers for the given era."""
    orgs = set()
    for orgnr, m in mapping.items():
        if old_viken:
            if m.get("fylkekode_gammel") == "30":
                orgs.add(orgnr)
        else:
            if m.get("fylkekode_nsr") == "32":
                orgs.add(orgnr)
    return orgs


def build_url(eksport_id: int, year_id: str, akershus_fk: str,
              questions: str, format_: int = 0) -> str:
    """
    Build a data URL for a table filtered to Oslo + Akershus at school level.

    We pull only the minimal aggregation:
      EierformID(-10)         -> all owner forms (removes duplicate rows)
      EnhetID(-12)            -> "Hele landet" (level-1 root)
      EnhetNivaa(4)           -> school level
      Fylkekode(03_{akershus_fk}) -> Oslo + Akershus/Viken
      KjoennID(-10)           -> all genders
      SpoersmaalID({questions}) -> only the specific questions we need
      TidID({year})           -> school year (obligatory)
    format: 0=JSON (verified working), 1=CSV (returns HTML error)
    """
    filters = "_".join([
        "EierformID(-10)",
        "EnhetID(-12)",
        "EnhetNivaa(4)",
        f"Fylkekode(03_{akershus_fk})",
        "KjoennID(-10)",
        f"SpoersmaalID({questions})",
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


def deduplicate(rows: list) -> list:
    """Remove exact duplicate rows.

    The statistikkbanken API can return the same row more than once when a
    query combines Fylkekode(03_30) (Oslo + Viken). We dedup by full content.
    """
    seen = set()
    unique = []
    for r in rows:
        s = json.dumps(r, sort_keys=True, ensure_ascii=False)
        if s not in seen:
            seen.add(s)
            unique.append(r)
    return unique


def filter_to_oslo_akershus(rows: list, akershus_orgs: set) -> list:
    """Keep only rows whose school belongs to Oslo or Akershus.

    Used when the query returned Viken(30) data, which also contains
    Buskerud + Østfold schools that must be dropped.
    """
    keep = []
    for r in rows:
        orgnr = r.get("Organisasjonsnummer")
        fk = r.get("Fylkekode")
        if fk == "03":
            keep.append(r)  # Oslo
        elif orgnr in akershus_orgs:
            keep.append(r)  # Akershus school
        # else: Buskerud/Østfold school in Viken data -> drop
    return keep


def main():
    os.makedirs(BRONZE_ELEV, exist_ok=True)
    mapping = load_mapping()

    for eksport_id, table_name, skjema, questions in TABLES:
        for year_id, year_label, akershus_fk in YEARS:
            out_file = BRONZE_ELEV / f"{skjema}_{table_name}_{year_id}.json"
            # INCREMENTAL: skip years already downloaded
            if out_file.exists() and out_file.stat().st_size > 0:
                print(f"SKIP (already present): {out_file.name}")
                continue

            print(f"Fetching {skjema}/{table_name} {year_label} "
                  f"(akershus_fk={akershus_fk}) -> {out_file.name}")

            # Which Akershus org numbers apply for this era
            old_viken = (akershus_fk == "30")
            akershus_orgs = get_akershus_orgs(mapping, old_viken)

            def url_builder(page, _id=eksport_id, _y=year_id, _afk=akershus_fk, _q=questions):
                return build_url(_id, _y, _afk, _q, format_=0) + f"&sideNummer={page}"

            try:
                rows = fetch_all_pages(url_builder)
                # Drop Buskerud/Østfold schools from Viken data
                if akershus_fk == "30":
                    rows = filter_to_oslo_akershus(rows, akershus_orgs)
                # Remove exact duplicate rows returned by the API
                rows = deduplicate(rows)
                with open(out_file, "w", encoding="utf-8") as f:
                    json.dump(rows, f, ensure_ascii=False, indent=2)
                print(f"  saved {len(rows)} rows")
            except Exception as e:
                print(f"  ERROR: {e}")
            time.sleep(0.5)  # rate limiting

    print("Elevundersøkelsen bronze ingestion complete.")


if __name__ == "__main__":
    main()
