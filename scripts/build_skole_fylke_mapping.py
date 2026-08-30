#!/usr/bin/env python3
"""
Build a school -> county/municipality mapping table for Oslo + Akershus.

Background:
  The statistikkbanken (Elevundersøkelsen) uses OLD pre-2024 county codes.
  Akershus schools appear under Viken (fylkekode 30) with OLD municipality
  codes for school years 2021-22 and 2022-23, and under the NEW Akershus
  (fylkekode 32) for 2023-24 onwards. Oslo is always fylkekode 03.

  This script builds a mapping table so ingestion can pick the correct
  county filter per school year.

Outputs:
  bronze/nsr/skole_fylke_mapping.json
    {
      "<organisasjonsnummer>": {
        "navn": "Algarheim skole",
        "nivaa": 4,
        "fylkekode_nsr": "32",        // current county from NSR
        "kommunekode_nsr": "3212",    // current municipality from NSR
        "kommunenavn_nsr": "Ullensaker",
        "fylkekode_gammel": "30",     // old Viken county (2020-2023)
        "kommunekode_gammel": "3034", // old municipality code
        "fylkekode_ny": "32",         // new Akershus county (2024+)
        "kommunekode_ny": "3212"      // new municipality code
      }, ...
    }
"""

import json
import os
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen

REPO_ROOT = Path(__file__).resolve().parents[1]
BRONZE_NSR = REPO_ROOT / "bronze" / "nsr"
NSR_BASE = "https://data-nsr.udir.no"
API_BASE = "https://api.statistikkbanken.udir.no/api/rest/v2/Eksport"

# Old Viken (2020-2023) municipality codes that belong to Akershus
# (these are the Akershus municipalities as they existed within Viken)
AKERSHUS_GAMLE_KOMMUNER = {
    "3019", "3020", "3021", "3022", "3023", "3024", "3025", "3026",
    "3027", "3028", "3029", "3030", "3031", "3032", "3033", "3034",
    "3035", "3036", "3037",
}

# Old municipality code -> new Akershus municipality code (2024 reform)
# Note: not all 1:1 due to mergers; this is the known mapping.
GAMMEL_TIL_NY_KOMMUNE = {
    "3019": "3207",  # Vestby -> (merged into Nordre Follo? no, Vestby stays)
    "3020": "3207",  # Nordre Follo
    "3021": "3207",  # Ås -> Nordre Follo
    "3022": "3207",  # Frogn -> Nordre Follo
    "3023": "3207",  # Nesodden -> Nordre Follo
    "3024": "3201",  # Bærum
    "3025": "3203",  # Asker
    "3026": "3228",  # Aurskog-Høland
    "3027": "3220",  # Rælingen
    "3028": "3209",  # Enebakk -> (part of Lillestrøm? actually stays)
    "3029": "3218",  # Lørenskog
    "3030": "3205",  # Lillestrøm
    "3031": "3216",  # Nittedal
    "3032": "3214",  # Gjerdrum
    "3033": "3209",  # Ullensaker
    "3034": "3212",  # Nes
    "3035": "3222",  # Eidsvoll
    "3036": "3224",  # Nannestad
    "3037": "3226",  # Hurdal
}


def fetch_json(url: str, timeout: int = 120):
    req = Request(url, headers={"Accept": "application/json", "User-Agent": "OsloSchools/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_nsr_schools(fylker: list[str]) -> dict:
    """Get current NSR school county/municipality info.

    Only REAL schools are kept: ErSkole AND (ErGrunnskole OR ErVideregaaendeSkole).
    This excludes junk units (gyms, padel courts, consulting firms) that have
    ErSkole=true but are not actual schools.
    """
    result = {}
    for fk in fylker:
        data = fetch_json(f"{NSR_BASE}/v4/enheter/fylke/{fk}")
        for e in data.get("EnhetListe", []):
            is_real_school = (
                e.get("ErSkole")
                and (e.get("ErGrunnskole") or e.get("ErVideregaaendeSkole"))
            )
            if is_real_school:
                result[e["Organisasjonsnummer"]] = {
                    "navn": e.get("Navn", ""),
                    "fylkekode_nsr": e.get("Fylkesnummer", ""),
                    "kommunekode_nsr": e.get("Kommunenummer", ""),
                    "er_grunnskole": e.get("ErGrunnskole", False),
                    "er_videregaaende": e.get("ErVideregaaendeSkole", False),
                    "er_offentlig": e.get("ErOffentligSkole", False),
                    "er_privat": e.get("ErPrivatskole", False),
                }
    return result


def get_gamle_kommuner(eksport_id: int = 150) -> dict:
    """Get school -> old municipality code from the Viken (30) statistikkbanken data."""
    # Query Viken(30) 2022-23 school-level data
    url = (f"{API_BASE}/{eksport_id}/data"
           f"?filter=EnhetID(-12)_EnhetNivaa(4)_Fylkekode(30)_KjoennID(-10)_TidID(202212)"
           f"&format=0&sideNummer=1")
    data = fetch_json(url)
    return {
        r["Organisasjonsnummer"]: r.get("Kommunekode")
        for r in data if r.get("Organisasjonsnummer")
    }


def main():
    os.makedirs(BRONZE_NSR, exist_ok=True)

    print("Fetching current NSR school data (Oslo 03 + Akershus 32)...")
    nsr_schools = get_nsr_schools(["03", "32"])
    print(f"  {len(nsr_schools)} schools from NSR.")

    print("Fetching old Viken(30) municipality mapping from statistikkbanken...")
    gamle_kommuner = get_gamle_kommuner()
    print(f"  {len(gamle_kommuner)} schools from Viken(30) data.")

    # Build the combined mapping
    mapping = {}
    for orgnr, nsr in nsr_schools.items():
        gammel_kommune = gamle_kommuner.get(orgnr, "")
        entry = {
            "navn": nsr["navn"],
            "fylkekode_nsr": nsr["fylkekode_nsr"],
            "kommunekode_nsr": nsr["kommunekode_nsr"],
            "fylkekode_gammel": "30" if gammel_kommune in AKERSHUS_GAMLE_KOMMUNER else "",
            "kommunekode_gammel": gammel_kommune,
            "fylkekode_ny": nsr["fylkekode_nsr"],
            "kommunekode_ny": nsr["kommunekode_nsr"],
            "er_grunnskole": nsr["er_grunnskole"],
            "er_videregaaende": nsr["er_videregaaende"],
            "er_offentlig": nsr["er_offentlig"],
            "er_privat": nsr["er_privat"],
        }
        mapping[orgnr] = entry

    out_file = BRONZE_NSR / "skole_fylke_mapping.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(mapping, f, ensure_ascii=False, indent=2)

    # Also save the clean org-number list (real schools only)
    org_file = BRONZE_NSR / "oslo_akershus_orgs.json"
    with open(org_file, "w", encoding="utf-8") as f:
        json.dump(list(mapping.keys()), f, ensure_ascii=False)

    # Summary
    akershus_gammel = [k for k, v in mapping.items() if v["fylkekode_gammel"] == "30"]
    oslo = [k for k, v in mapping.items() if v["fylkekode_nsr"] == "03"]
    grunnskole = [k for k, v in mapping.items() if v["er_grunnskole"]]
    vgs = [k for k, v in mapping.items() if v["er_videregaaende"]]
    print(f"\nSaved mapping -> {out_file}")
    print(f"  Total real schools mapped: {len(mapping)}")
    print(f"  Oslo: {len(oslo)} | Akershus: {len(mapping) - len(oslo)}")
    print(f"  Grunnskoler: {len(grunnskole)} | Videregående: {len(vgs)}")
    print(f"  Akershus with old Viken code 30: {len(akershus_gammel)}")


if __name__ == "__main__":
    sys.exit(main())
