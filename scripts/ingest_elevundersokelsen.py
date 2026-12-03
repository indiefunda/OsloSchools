#!/usr/bin/env python3
"""
Bronze layer ingestion script for the Elevundersøkelsen statistikkbank API.

Pulls bullying, violence, and wellbeing data for all schools in Oslo (fylke
03) and Akershus (fylke 32), for all available school years, and saves raw JSON
to /bronze/elevundersokelsen/.

API console / docs: https://apikonsoll.statistikkbanken.udir.no/
API base:           https://api.statistikkbanken.udir.no/api/rest/v2/Eksport/

Tables:
  148 = EUG Indikator (grunnskole learning environment)
  149 = EUG Tema      (grunnskole detailed themes - violence + bullying module)
  150 = EUG Mobbing   (grunnskole bullying)
  152 = EUV Indikator (videregående learning environment)
  153 = EUV Mobbing   (videregående bullying)
  154 = EUV Tema      (videregående detailed themes)

What is fetched (per table config below):
  mobbing          (150): 3 victim questions, AndelMobbet per school×trinn
  mobbing_indeks   (150): composite EUIndeks_1398 "Mobbing på skolen"
  vold             (149): violence questions (Trygt miljø theme)
  trivsel          (148): composite EUIndeks_1379 wellbeing indicator
  trivsel_skolen   (148): individual question "Trives du på skolen?" (Q6832)
  mobbing_typer    (149): WHAT KIND of bullying (335/355/380 - "på en eller
                          flere av disse måtene?" types)
  mobbing_utover   (149): perpetrator side (364/667 "har du selv mobbet?",
                          369 digitalt)
  mobbing_sierfra  (149): reporting culture (668 "pleier elevene å si fra
                          til lærerne hvis noen blir mobbet?")
  vgo_mobbing      (153): videregående bullying (334/354/379 + 353 "gjorde
                          skolen noe for å hjelpe deg?" + 668)

Row structure notes:
  - Mobbing (150) rows: one row per school × trinn × question with AndelMobbet.
  - Tema (149) rows: per answer alternative (SvaralternativNavn) with
    Score/Standardavvik/AndelBesvart, NO trinn dimension.
  - VGO (153) rows: per answer alternative; school level is EnhetNivaa(3)
    (not 4 like GSK); no Kommunekode on rows, so Viken-era filtering uses
    the NSR org whitelist (bronze/nsr/skole_fylke_mapping.json).

FIXES vs. previous version:
  - Proper pagination: the API paginates via `sideNummer` (pages are disjoint).
    The old code stopped after page 1 for large result sets (e.g. the violence
    table), silently saving 19-33% of the rows. Now all pages are fetched and
    the result is validated against RaderTotalt; an incomplete result RAISES
    instead of writing a truncated file.
  - Viken-era (2021-22, 2022-23) filtering uses each row's own Kommunekode
    (3019-3037 = old Akershus municipalities) for GSK tables; for VGO tables
    (no Kommunekode on rows) it uses the org whitelist from
    skole_fylke_mapping.json (all current-Akershus orgs were in Viken then).
  - Question-presence validation: after fetching, warn if expected questions
    are missing entirely (e.g. a year where a question is fully suppressed).

NOTE on SSL: use api.statistikkbanken.udir.no (canonical). If you encounter
schannel/SEC_E_WRONG_PRINCIPAL errors, the requests library with verify=False
or the -k curl flag is needed.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen

API_BASE = "https://api.statistikkbanken.udir.no/api/rest/v2/Eksport"

# Table config: (eksportId, name, skjema, questions, enhet_nivaa, is_vgo)
#   enhet_nivaa: 4 = school level for GSK, 3 = school level for VGO
#   is_vgo:      True -> Viken-era filtering uses the org whitelist (VGO rows
#                carry no Kommunekode); False -> Kommunekode-based filtering.
# Filter values:
#   Mobbing (150): 334 = mobbet av andre elever, 354 = digitalt,
#                  379 = av voksne, -50 = composite EUIndeks_1398.
#   Tema (149):    335/355/380 = mobbing TYPES (på en eller flere av disse
#                  måtene?), 364/667 = "har du selv mobbet?", 369 = digitalt,
#                  668 = "pleier elevene å si fra til lærerne?",
#                  387/388/400/407 = violence.
#   Indikator (148): -35 = Trivsel composite, 436 = "Trives du på skolen?".
#   VGO Mobbing (153): 334/354/379 = victim questions, 353 = "Gjorde skolen
#                  noe for å hjelpe deg?", 668 = reporting culture.
TABLES = [
    (150, "mobbing", "gs", "334_354_379", 4, False),
    (150, "mobbing_indeks", "gs", "-50", 4, False),
    (149, "vold", "gs", "387_388_400_407", 4, False),
    (148, "trivsel", "gs", "-35", 4, False),
    (148, "trivsel_skolen", "gs", "436", 4, False),
    (149, "mobbing_typer", "gs", "335_355_380", 4, False),
    (149, "mobbing_utover", "gs", "364_667_369", 4, False),
    (149, "mobbing_sierfra", "gs", "668", 4, False),
    (153, "mobbing", "vgo", "334_354_379_353_668", 3, True),
]

# Expected response kodes per table (validated after fetch).
# Keys are "{skjema}_{table_name}" (e.g. "gs_mobbing" vs "vgo_mobbing").
# (667 = Q7099 is the old duplicate of 364 = Q11819; it may appear in some
# years and not others, so it is not part of the "must be present" set.)
EXPECTED_KODES = {
    "gs_mobbing": {"EUSpoersmaal_Q11811", "EUSpoersmaal_Q11816", "EUSpoersmaal_Q11824"},
    "gs_mobbing_indeks": {"EUIndeks_1398"},
    "gs_vold": {"EUSpoersmaal_Q13159", "EUSpoersmaal_Q13160",
                "EUSpoersmaal_Q13162", "EUSpoersmaal_Q13164"},
    "gs_trivsel": {"EUIndeks_1379"},
    "gs_trivsel_skolen": {"EUSpoersmaal_Q6832"},
    "gs_mobbing_typer": {"EUSpoersmaal_Q11812", "EUSpoersmaal_Q11817",
                         "EUSpoersmaal_Q11825"},
    "gs_mobbing_utover": {"EUSpoersmaal_Q11819", "EUSpoersmaal_Q11821"},
    "gs_mobbing_sierfra": {"EUSpoersmaal_Q7100"},
    "vgo_mobbing": {"EUSpoersmaal_Q11811", "EUSpoersmaal_Q11816",
                    "EUSpoersmaal_Q11824", "EUSpoersmaal_Q11815",
                    "EUSpoersmaal_Q7100"},
}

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

# Old Viken (2020-2023) municipality codes that belong to Akershus.
# Rows whose Kommunekode is in this set are Akershus schools in the Viken era.
AKERSHUS_GAMLE_KOMMUNER = {
    "3019", "3020", "3021", "3022", "3023", "3024", "3025", "3026",
    "3027", "3028", "3029", "3030", "3031", "3032", "3033", "3034",
    "3035", "3036", "3037",
}

REPO_ROOT = Path(__file__).resolve().parents[1]
BRONZE_ELEV = REPO_ROOT / "bronze" / "elevundersokelsen"
MAPPING_FILE = REPO_ROOT / "bronze" / "nsr" / "skole_fylke_mapping.json"

MAX_PAGES = 50

# Lazy-loaded Viken-era org whitelist for VGO rows (which carry no Kommunekode)
_vgo_akershus_orgs: set | None = None


class IncompleteDataError(RuntimeError):
    """Raised when the API returns fewer rows than RaderTotalt advertises."""


def fetch_json(url: str, timeout: int = 120, expect_list: bool = True):
    """GET a JSON URL. Validates list responses unless expect_list=False."""
    req = Request(url, headers={"User-Agent": "OsloSchools-bronze/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    try:
        data = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as e:
        raise RuntimeError(f"non-JSON response from {url[:120]}: {e}") from e
    if expect_list and not isinstance(data, list):
        raise RuntimeError(f"unexpected response type from {url[:120]}: {type(data).__name__}")
    return data


def get_vgo_akershus_orgs() -> set:
    """Org numbers of all current-Akershus schools (used for Viken-era VGO rows).

    VGO rows carry no Kommunekode, so we fall back to the mapping table: every
    school whose CURRENT county is Akershus (32) was under Viken in 2021-23.
    """
    global _vgo_akershus_orgs
    if _vgo_akershus_orgs is None:
        if not MAPPING_FILE.exists():
            raise FileNotFoundError(
                f"{MAPPING_FILE} missing - run build_skole_fylke_mapping.py first "
                "(needed for Viken-era VGO filtering)"
            )
        with open(MAPPING_FILE, encoding="utf-8") as f:
            mapping = json.load(f)
        _vgo_akershus_orgs = {k for k, v in mapping.items()
                              if v.get("fylkekode_nsr") == "32"}
    return _vgo_akershus_orgs


def build_url(eksport_id: int, year_id: str, akershus_fk: str,
              questions: str, enhet_nivaa: int = 4, format_: int = 0) -> str:
    """
    Build a data URL for a table filtered to Oslo + Akershus at school level.

    We pull only the minimal aggregation:
      EierformID(-10)         -> all owner forms (removes duplicate rows)
      EnhetID(-12)            -> "Hele landet" (level-1 root)
      EnhetNivaa({nivaa})     -> school level (4 = GSK, 3 = VGO)
      Fylkekode(03_{akershus_fk}) -> Oslo + Akershus/Viken
      KjoennID(-10)           -> all genders
      SpoersmaalID({questions}) -> only the specific questions we need
      TidID({year})           -> school year (obligatory)
    format: 0=JSON (verified working), 1=CSV (returns HTML error)
    """
    filters = "_".join([
        "EierformID(-10)",
        "EnhetID(-12)",
        f"EnhetNivaa({enhet_nivaa})",
        f"Fylkekode(03_{akershus_fk})",
        "KjoennID(-10)",
        f"SpoersmaalID({questions})",
        f"TidID({year_id})",
    ])
    return f"{API_BASE}/{eksport_id}/data?filter={filters}&format={format_}&sideNummer="


def fetch_all_pages(url_builder, max_pages: int = MAX_PAGES) -> list:
    """
    Fetch all pages of a query and validate completeness.

    The response JSON is a list of rows. Each row carries RaderTotalt (the
    total row count of the query). Pages are disjoint: the loop fetches pages
    until it has >= RaderTotalt rows or a page comes back empty.

    If the loop ends with fewer rows than RaderTotalt, IncompleteDataError is
    raised so a truncated file is never written (fail loudly instead of
    silently caching partial data).
    """
    all_rows = []
    total = None
    for page in range(1, max_pages + 1):
        rows = fetch_json(url_builder(page))
        if not rows:
            break
        all_rows.extend(rows)
        total = rows[0].get("RaderTotalt")
        if total is not None and len(all_rows) >= int(total):
            break
        time.sleep(0.3)  # be polite to the API
    if total is not None and len(all_rows) < int(total):
        raise IncompleteDataError(
            f"incomplete result: got {len(all_rows)} of {total} rows "
            f"(stopped after {page} pages); refusing to write truncated data"
        )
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


def filter_to_oslo_akershus(rows: list, is_vgo: bool) -> list:
    """Keep only rows whose school belongs to Oslo or Akershus.

    Used when the query returned Viken(30) data, which also contains
    Buskerud + Østfold schools that must be dropped.
      - GSK rows carry their own Kommunekode: keep Fylkekode 03 (Oslo) or a
        Kommunekode in the old-Akershus set (3019-3037).
      - VGO rows carry no Kommunekode: keep Fylkekode 03 (Oslo) or an org
        number in the mapping whitelist of current-Akershus schools.
    """
    if is_vgo:
        akershus_orgs = get_vgo_akershus_orgs()
        return [
            r for r in rows
            if r.get("Fylkekode") == "03"
            or r.get("Organisasjonsnummer") in akershus_orgs
        ]
    return [
        r for r in rows
        if r.get("Fylkekode") == "03" or r.get("Kommunekode") in AKERSHUS_GAMLE_KOMMUNER
    ]


def warn_missing_questions(rows: list, kodes_key: str, year_id: str) -> None:
    """Warn if any expected question kode is entirely absent from the rows."""
    expected = EXPECTED_KODES.get(kodes_key)
    if not expected:
        return
    present = {r.get("Spoersmaalkode") for r in rows}
    missing = expected - present
    if missing:
        print(f"  WARN {kodes_key} {year_id}: expected question(s) missing "
              f"from response: {sorted(missing)} (may be fully suppressed "
              f"in this year's data)")


def discover_new_years() -> list:
    """Extend YEARS with any new school years the API now offers.

    Queries table 150's filterVerdier TidID list and appends years newer than
    the hardcoded baseline. New years are mapped to the correct Akershus
    county code (30 = Viken for 2021-23, 32 = Akershus from 2023-24), so a
    yearly update needs no code edits.
    """
    try:
        obj = fetch_json(f"{API_BASE}/150/filterVerdier", expect_list=False)
        if not isinstance(obj, dict):
            raise RuntimeError(f"unexpected filterVerdier type: {type(obj).__name__}")
        known = {y[0] for y in YEARS}
        new = []
        for v in obj.get("TidID", []):
            tid = str(v.get("id"))
            if not tid.isdigit() or tid in known or int(tid) < 202112:
                continue
            new.append((tid, v.get("navn") or tid,
                        "30" if int(tid) <= 202212 else "32"))
        new.sort()
        if new:
            print(f"Discovered new school years: {[n[0] for n in new]}")
            return YEARS + new
    except Exception as e:
        print(f"WARN: school-year discovery failed ({e}); using fixed list.")
    return list(YEARS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true",
                        help="re-fetch all files, ignoring existing ones")
    args = parser.parse_args()

    os.makedirs(BRONZE_ELEV, exist_ok=True)
    years = discover_new_years()
    errors = 0

    for eksport_id, table_name, skjema, questions, enhet_nivaa, is_vgo in TABLES:
        for year_id, year_label, akershus_fk in years:
            out_file = BRONZE_ELEV / f"{skjema}_{table_name}_{year_id}.json"
            # INCREMENTAL: skip years already downloaded (unless --force)
            if not args.force and out_file.exists() and out_file.stat().st_size > 0:
                print(f"SKIP (already present): {out_file.name}")
                continue

            print(f"Fetching {skjema}/{table_name} {year_label} "
                  f"(akershus_fk={akershus_fk}, nivaa={enhet_nivaa}) -> {out_file.name}")

            def url_builder(page, _id=eksport_id, _y=year_id, _afk=akershus_fk,
                            _q=questions, _n=enhet_nivaa):
                return build_url(_id, _y, _afk, _q, enhet_nivaa=_n, format_=0) + str(page)

            try:
                rows = fetch_all_pages(url_builder)
                # Drop Buskerud/Østfold schools from Viken data (2021-22/2022-23)
                if akershus_fk == "30":
                    rows = filter_to_oslo_akershus(rows, is_vgo)
                # Remove exact duplicate rows returned by the API
                rows = deduplicate(rows)
                warn_missing_questions(rows, f"{skjema}_{table_name}", year_id)
                # Only write after the full result is fetched and validated
                with open(out_file, "w", encoding="utf-8") as f:
                    json.dump(rows, f, ensure_ascii=False, indent=2)
                print(f"  saved {len(rows)} rows")
            except Exception as e:
                errors += 1
                print(f"  ERROR: {e} (existing file, if any, was NOT overwritten)")
            time.sleep(0.5)  # rate limiting

    print("Elevundersøkelsen bronze ingestion complete.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
