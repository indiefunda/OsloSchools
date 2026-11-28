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

# Viken-era school years to query for the old municipality codes.
# Querying both years maximizes coverage (a school present in only one of the
# two years still gets its old code). The new-era code (kommunekode_ny) comes
# straight from NSR, so no hardcoded old->new mapping is needed here.
GAMLE_KOMMUNE_QUERY_YEARS = ["202112", "202212"]


def fetch_json(url: str, timeout: int = 120):
    req = Request(url, headers={"Accept": "application/json", "User-Agent": "OsloSchools/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_nsr_all_units(fylker: list[str]) -> dict:
    """Get ALL ErSkole units (classified or not) from the NSR county lists.

    Note: NSR's `/v4/enheter/fylke/{fk}` endpoint ignores pagination parameters
    and returns the full county list (>1,000 units) in a single response. We
    still support paginated responses safely by stopping whenever:
      - a page returns empty, OR
      - a page returns a count != page_size (including > page_size), OR
      - a page adds 0 new organisation numbers (API ignored sidenummer).
    """
    result = {}
    page_size = 1000
    fylke_labels = {"03": "Oslo", "32": "Akershus"}
    for fk in fylker:
        label = fylke_labels.get(fk, fk)
        page = 1
        t0 = time.monotonic()
        while True:
            print(f"  -> Henter NSR fylke {fk} ({label}), side {page}...", flush=True)
            data = fetch_json(
                f"{NSR_BASE}/v4/enheter/fylke/{fk}?antallperside={page_size}&sidenummer={page}",
                timeout=60,
            )
            enheter = data.get("EnhetListe", [])
            added = 0
            for e in enheter:
                org = e.get("Organisasjonsnummer")
                if e.get("ErSkole") and org and org not in result:
                    kategorier = {c.get("Navn") for c in (e.get("Skolekategorier") or [])}
                    result[org] = {
                        "navn": e.get("Navn", ""),
                        "fylkekode_nsr": e.get("Fylkesnummer", ""),
                        "kommunekode_nsr": e.get("Kommunenummer", ""),
                        "er_grunnskole": e.get("ErGrunnskole", False),
                        "er_videregaaende": e.get("ErVideregaaendeSkole", False),
                        "er_offentlig": e.get("ErOffentligSkole", False),
                        "er_privat": e.get("ErPrivatskole", False),
                        "er_aktiv": e.get("ErAktiv", True),
                        "er_spesialskole": "Spesialskole" in kategorier,
                    }
                    added += 1
            print(f"     {len(enheter)} enheter mottatt (+{added} skoler) på {time.monotonic() - t0:.1f}s", flush=True)
            if not enheter or len(enheter) != page_size or added == 0:
                break
            page += 1
            time.sleep(0.2)
    return result


def orgs_in_bronze_data() -> set:
    """Collect every organisasjonsnummer referenced in the bronze fact files.

    Units that appear in the actual data (GSI, elevundersøkelsen, national
    tests, grades) are real educational units - even when NSR does not classify
    them as regular grunnskoler (e.g. spesialskoler, ressurssentre).
    """
    import glob
    orgs = set()
    patterns = [
        "gsi_ressurs/*.json",
        "elevundersokelsen/*.json",
        "nasjonale_proever_skole/*.json",
        "karakterer/*.json",
        "grunnskolepoeng/*.json",
        "laerer_kompetanse/*.json",
    ]
    for pat in patterns:
        for p in glob.glob(str(BRONZE_NSR.parent / pat)):
            try:
                with open(p, encoding="utf-8") as f:
                    for r in json.load(f):
                        o = r.get("organisasjonsnummer") or r.get("Organisasjonsnummer")
                        if o and str(o).isdigit():
                            orgs.add(str(o))
            except Exception:
                pass
    return orgs


def get_gamle_kommuner(eksport_id: int = 150) -> dict:
    """Get school -> old municipality code from Viken (30) 2021-23 data.

    Viken was abolished on 1 Jan 2024, so these historical 2021-22 / 2022-23
    codes never change. When already cached in bronze/elevundersokelsen/, read
    them locally in milliseconds instead of waiting ~25s on the live API.
    """
    merged = {}
    eu_dir = BRONZE_NSR.parent / "elevundersokelsen"
    for tid in GAMLE_KOMMUNE_QUERY_YEARS:
        cached = eu_dir / f"gs_mobbing_{tid}.json"
        if cached.exists() and cached.stat().st_size > 0:
            data = json.loads(cached.read_text(encoding="utf-8"))
            for r in data:
                orgnr = r.get("Organisasjonsnummer")
                kk = r.get("Kommunekode")
                if orgnr and kk in AKERSHUS_GAMLE_KOMMUNER and orgnr not in merged:
                    merged[orgnr] = kk
            print(f"  -> Viken(30) kommunekoder {tid}: lest lokalt fra {cached.name} ({len(merged)} skoler)", flush=True)
            continue
        t0 = time.monotonic()
        print(f"  -> Henter Viken(30) kommunekoder for TidID {tid} fra API...", flush=True)
        url = (f"{API_BASE}/{eksport_id}/data"
               f"?filter=EnhetID(-12)_EnhetNivaa(4)_Fylkekode(30)_KjoennID(-10)_TidID({tid})"
               f"&format=0&sideNummer=1")
        data = fetch_json(url, timeout=60)
        for r in data:
            orgnr = r.get("Organisasjonsnummer")
            if orgnr and orgnr not in merged:
                merged[orgnr] = r.get("Kommunekode")
        print(f"     {len(data)} rader ({len(merged)} unike skoler) på {time.monotonic() - t0:.1f}s", flush=True)
    return merged


def main():
    os.makedirs(BRONZE_NSR, exist_ok=True)

    print("Fetching current NSR school data (Oslo 03 + Akershus 32)...")
    all_units = get_nsr_all_units(["03", "32"])
    nsr_schools = {k: v for k, v in all_units.items()
                   if v["er_grunnskole"] or v["er_videregaaende"]}
    print(f"  {len(all_units)} ErSkole units total; {len(nsr_schools)} classified schools.")

    # Include non-classified units (spesialskoler, ressurssentre, ...) that
    # appear in the bronze data - they have students and survey data, so the
    # model would otherwise lose them.
    data_orgs = orgs_in_bronze_data()
    extra = {k: v for k, v in all_units.items()
             if k not in nsr_schools and k in data_orgs}
    if extra:
        print(f"  Adding {len(extra)} non-classified NSR units present in the data:")
        for k, v in sorted(extra.items()):
            print(f"    {k} {v['navn']} (spesialskole={v['er_spesialskole']}, "
                  f"aktiv={v['er_aktiv']})")
    nsr_schools.update(extra)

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
            "er_aktiv": nsr.get("er_aktiv", True),
            "er_spesialskole": nsr.get("er_spesialskole", False),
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
