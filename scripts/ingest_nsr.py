#!/usr/bin/env python3
"""
Bronze layer ingestion script for the Nasjonalt skoleregister (NSR) API.

Pulls all schools in Oslo (fylke 03) and Akershus (fylke 32) from the NSR API
and saves raw JSON to /bronze/nsr/.

API docs: https://data-nsr.udir.no/swagger/index.html
OpenAPI spec: https://data-nsr.udir.no/swagger/v4/swagger.json

Outputs:
  bronze/nsr/schools_oslo_akershus.json   - list of all schools (ErSkole=true)
  bronze/nsr/school_details/*.json         - one file per school (full model)
  bronze/nsr/skolekategorier.json          - reference
"""

import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

NSR_BASE = "https://data-nsr.udir.no"
# Oslo=03, Akershus=32 (2024 county reform)
FYLKER = ["03", "32"]
PAGE_SIZE = 1000

# Bronze directory (repo root / bronze / nsr)
REPO_ROOT = Path(__file__).resolve().parents[1]
BRONZE_NSR = REPO_ROOT / "bronze" / "nsr"
DETAILS_DIR = BRONZE_NSR / "school_details"


def fetch_json(path: str, params: dict | None = None):
    """GET a JSON resource from the NSR API."""
    url = NSR_BASE + path
    if params:
        url += "?" + urlencode(params)
    req = Request(url, headers={"Accept": "application/json", "User-Agent": "OsloSchools-bronze/1.0"})
    with urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_all_schools(fylker: list[str]) -> list[dict]:
    """Fetch all units in the given counties, returning only actual schools."""
    schools = []
    seen = set()
    for fylke in fylker:
        sidenummer = 1
        while True:
            data = fetch_json(f"/v4/enheter/fylke/{fylke}", {"antallperside": PAGE_SIZE, "sidenummer": sidenummer})
            enheter = data.get("EnhetListe", [])
            added = 0
            for enhet in enheter:
                if enhet.get("ErSkole") and enhet.get("Organisasjonsnummer") not in seen:
                    seen.add(enhet.get("Organisasjonsnummer"))
                    schools.append(enhet)
                    added += 1
            if not enheter or len(enheter) != PAGE_SIZE or added == 0:
                break
            sidenummer += 1
            time.sleep(0.3)  # be polite to the API
    return schools


def fetch_school_detail(orgnr: str) -> dict:
    """Fetch the full NsrEnhetApiModel for one school (has coordinates, counts)."""
    time.sleep(0.2)  # rate limiting
    return fetch_json(f"/v4/enhet/{orgnr}")


def main():
    os.makedirs(DETAILS_DIR, exist_ok=True)

    summary_path = BRONZE_NSR / "schools_oslo_akershus.json"

    # INCREMENTAL: if we already have a summary file, only fetch units changed
    # since the last DatoEndret (using the /v4/enheter/endretetter endpoint).
    last_run = None
    if summary_path.exists():
        try:
            with open(summary_path, encoding="utf-8") as f:
                existing = json.load(f)
            if existing:
                last_run = max(e.get("DatoEndret", "") for e in existing)
                print(f"Incremental mode: fetching units changed after {last_run}")
        except Exception:
            last_run = None

    if last_run:
        # Incremental fetch of changed units (both schools and owners)
        changed = fetch_json("/v4/enheter/endretetter", {"dato": last_run})
        changed_units = changed.get("EnhetListe", [])
        print(f"Found {len(changed_units)} units changed since last run.")
        # Re-load existing summary so we can merge
        with open(summary_path, encoding="utf-8") as f:
            schools = json.load(f)
        # Merge: replace any school that appears in the changed set
        changed_by_org = {u["Organisasjonsnummer"]: u for u in changed_units}
        merged = []
        seen = set()
        for s in schools + changed_units:
            orgnr = s["Organisasjonsnummer"]
            if orgnr in seen:
                continue
            seen.add(orgnr)
            merged.append(changed_by_org.get(orgnr, s))
        schools = [s for s in merged if s.get("ErSkole")]
    else:
        print(f"Full fetch: counties {', '.join(FYLKER)}")
        schools = fetch_all_schools(FYLKER)

    print(f"{len(schools)} schools (ErSkole=true).")

    # Save the summary list
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(schools, f, ensure_ascii=False, indent=2)
    print(f"Saved summary list -> {summary_path}")

    # Save full details for each school (skip if already present unless changed)
    details = []
    for i, school in enumerate(schools, 1):
        orgnr = school["Organisasjonsnummer"]
        detail_file = DETAILS_DIR / f"{orgnr}.json"
        # INCREMENTAL: skip detail fetch if file exists and DatoEndret unchanged
        if detail_file.exists():
            try:
                with open(detail_file, encoding="utf-8") as f:
                    existing_detail = json.load(f)
                if existing_detail.get("DatoEndret") == school.get("DatoEndret"):
                    details.append(existing_detail)
                    continue  # already up to date
            except Exception:
                pass
        try:
            detail = fetch_school_detail(orgnr)
            details.append(detail)
            with open(detail_file, "w", encoding="utf-8") as f:
                json.dump(detail, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"  WARN: failed for {orgnr} ({school.get('Navn')}): {e}")
        if i % 100 == 0:
            print(f"  ... {i}/{len(schools)} schools detailed")

    # Also save a combined details file for convenience
    combined_path = BRONZE_NSR / "school_details_combined.json"
    with open(combined_path, "w", encoding="utf-8") as f:
        json.dump(details, f, ensure_ascii=False, indent=2)
    print(f"Saved {len(details)} detailed school records -> {combined_path}")

    # Save reference: skolekategorier
    try:
        kategorier = fetch_json("/v4/skolekategorier")
        with open(BRONZE_NSR / "skolekategorier.json", "w", encoding="utf-8") as f:
            json.dump(kategorier, f, ensure_ascii=False, indent=2)
        print("Saved skolekategorier.json")
    except Exception as e:
        print(f"WARN: could not fetch skolekategorier: {e}")

    print("NSR bronze ingestion complete.")


if __name__ == "__main__":
    sys.exit(main())
