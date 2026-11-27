#!/usr/bin/env python3
"""
Bronze layer validation / audit script.

Checks every bronze dataset for the failure modes that have bitten this
project in the past:

  1. Missing or unparseable (non-UTF-8 / non-JSON) files.
  2. Truncated API results: elevundersokelsen rows vs. the RaderTotalt the API
     reported. (The old ingestion once saved only page 1 of the violence
     table, silently dropping ~70-80% of rows.)
  3. Year-fallback contamination: the USS grade API silently returns the
     latest year's data when the requested year has no data. Any two
     DIFFERENT years with byte-identical (non-empty) grade files are flagged.
  4. Known-empty expectations: muntlig/skriftlig eksamen 2020-21/2021-22 must
     be [] (exams were cancelled during COVID).
  5. Missing questions: expected question kodes must be present per year for
     mobbing/vold.
  6. School coverage outside expected ranges (configurable, warn-only).
  7. USS rows whose organisasjonsnummer does not resolve via the
     uss_skole_id_mapping.json join key.

Exit code 0 = no errors (warnings OK), 1 = at least one error found.

Usage:
  python scripts/validate_bronze.py
  python scripts/validate_bronze.py --quiet   # only print problems
"""

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BRONZE = REPO_ROOT / "bronze"

# ---------------------------------------------------------------------------
# Expected files and coverage
# ---------------------------------------------------------------------------

MOBBING_YEARS = ["202112", "202212", "202312", "202412", "202512"]
VOLD_YEARS = ["202112", "202212", "202312", "202412", "202512"]
GRADE_YEARS = ["202106", "202206", "202306", "202406", "202506", "202606"]
POENG_YEARS = ["202106", "202206", "202306", "202406", "202506", "202606"]
NP_YEARS = ["20222023", "20232024", "20242025", "20252026"]
NP_SUBJECTS = ["regning", "lesing", "engelsk"]
KOMPETANSE_YEARS = ["202010", "202110", "202210", "202310", "202410", "202510"]

# (kode) -> human-readable name, used to verify question coverage
MOBBING_KODES = {
    "EUSpoersmaal_Q11811": "mobbet av andre elever",
    "EUSpoersmaal_Q11816": "mobbet digitalt",
    "EUSpoersmaal_Q11824": "mobbet av voksne",
}
MOBBING_INDEKS_KODES = {
    "EUIndeks_1398": "Mobbing på skolen (composite)",
}
VOLD_KODES = {
    "EUSpoersmaal_Q13159": "utsatt for vold",
    "EUSpoersmaal_Q13160": "voldstyper (kniv/våpen/skader)",
    "EUSpoersmaal_Q13162": "vitne til vold",
    "EUSpoersmaal_Q13164": "utøvd vold",
}
TRIVSEL_KODES = {
    "EUIndeks_1379": "Trivsel (composite)",
}
TRIVSEL_SKOLEN_KODES = {
    "EUSpoersmaal_Q6832": "Trives du på skolen?",
}
MOBBING_TYPER_KODES = {
    "EUSpoersmaal_Q11812": "mobbetyper av elever",
    "EUSpoersmaal_Q11817": "mobbetyper digitalt",
    "EUSpoersmaal_Q11825": "mobbetyper av voksne",
}
MOBBING_UTOVER_KODES = {
    "EUSpoersmaal_Q11819": "har selv mobbet",
    "EUSpoersmaal_Q11821": "har mobbet digitalt",
}
MOBBING_SIERFRA_KODES = {
    "EUSpoersmaal_Q7100": "sier fra til lærerne",
}
VGO_MOBBING_KODES = {
    "EUSpoersmaal_Q11811": "mobbet av andre elever (VGO)",
    "EUSpoersmaal_Q11816": "mobbet digitalt (VGO)",
    "EUSpoersmaal_Q11824": "mobbet av voksne (VGO)",
    "EUSpoersmaal_Q11815": "gjorde skolen noe for å hjelpe? (VGO)",
    "EUSpoersmaal_Q7100": "sier fra til lærerne (VGO)",
}

# Loose school-count ranges per dataset (distinct orgs). Out-of-range -> WARN.
# (Violence 2024-25+ is heavily suppressed upstream at school level; the low
# end is intentionally permissive and a separate warn fires below 20.)
COVERAGE_RANGES = {
    "mobbing": (380, 460),
    "mobbing_indeks": (250, 460),
    "trivsel": (250, 460),
    "vold": (1, 460),
    "mobbing_typer": (50, 460),
    "mobbing_utover": (50, 460),
    # "Pleier elevene å si fra til lærerne?" (Q7100) is rarely published at
    # school level (7-32 schools) - upstream sparsity, not an ingestion bug.
    "mobbing_sierfra": (1, 460),
    "vgo_mobbing": (20, 200),
    "standpunkt_oslo": (60, 80),
    "standpunkt_akershus": (80, 100),
    "eksamen_oslo": (60, 80),
    "eksamen_akershus": (85, 105),
    "poeng_oslo": (60, 80),
    "poeng_akershus": (85, 100),
    "np_oslo": (65, 85),
    "np_akershus": (85, 115),
    "np5_oslo": (110, 135),
    "np5_akershus": (185, 210),
    "kompetanse_oslo": (155, 175),
    "kompetanse_akershus": (280, 310),
}

# ---------------------------------------------------------------------------

errors = []
warnings = []


def err(msg):
    errors.append(msg)
    print(f"  ERROR: {msg}")


def warn(msg):
    warnings.append(msg)
    print(f"  WARN:  {msg}")


def load_json(path: Path):
    """Load a JSON file, recording an error on any failure."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        err(f"{path.relative_to(REPO_ROOT)}: unreadable ({e})")
        return None


def check_exists(rel: str) -> Path | None:
    p = BRONZE / rel
    if not p.exists():
        err(f"missing file: {rel}")
        return None
    if p.stat().st_size == 0:
        err(f"empty (0 bytes) file: {rel}")
        return None
    return p


def check_rows_vs_total(rows: list, rel: str, year_id: str = ""):
    """Warn if the saved rows are fewer than the API's RaderTotalt.

    For Viken-era years (2021-22/2022-23) the result is intentionally filtered
    after pagination to drop Buskerud/Østfold schools, so the saved count can
    be well below RaderTotalt - the threshold is looser there. The old
    (truncated) files were 19-32% of RaderTotalt; complete files are 60-80%+.
    """
    totals = [r.get("RaderTotalt") for r in rows if r.get("RaderTotalt") is not None]
    if totals:
        total = max(int(t) for t in totals)
        threshold = 0.5 if year_id in ("202112", "202212") else 0.95
        if len(rows) < int(total * threshold):
            warn(f"{rel}: {len(rows)} rows < RaderTotalt {total} "
                 f"(truncated API result? re-fetch this file)")


def check_question_coverage(rows: list, kodes: dict, rel: str, year_id: str):
    present = {r.get("Spoersmaalkode") for r in rows}
    for kode, label in kodes.items():
        if kode not in present:
            warn(f"{rel}: question '{label}' ({kode}) missing for {year_id} "
                 f"(suppressed upstream or fetch issue)")


def check_coverage(rows: list, label: str, rel: str, also_warn_low_vold=False):
    orgs = {r.get("organisasjonsnummer") or r.get("Organisasjonsnummer") for r in rows}
    orgs.discard(None)
    orgs.discard("")
    lo, hi = COVERAGE_RANGES[label]
    if not (lo <= len(orgs) <= hi):
        warn(f"{rel}: {len(orgs)} schools outside expected range {lo}-{hi} for {label}")
    if also_warn_low_vold and len(orgs) < 20:
        warn(f"{rel}: only {len(orgs)} schools with vold data "
             f"(2024-25+ school-level violence is heavily suppressed upstream)")


def grade_file_identity_groups():
    """Group grade files by content hash; return groups with >1 DISTINCT years."""
    groups = defaultdict(list)
    for p in sorted((BRONZE / "karakterer").glob("*.json")):
        if p.stat().st_size <= 2:  # empty [] files are all identical by design
            continue
        h = hashlib.md5(p.read_bytes()).hexdigest()
        groups[h].append(p.name)
    return [g for g in groups.values() if len(g) > 1]


def validate_elevundersokelsen():
    print("Elevundersøkelsen:")
    # (prefix, table, years, kodes, cov_label, vold_low, trinn_check, skip_total)
    for prefix, table, years, kodes, cov_label, vold_low, trinn_check, skip_total in (
        ("gs", "mobbing", MOBBING_YEARS, MOBBING_KODES, "mobbing", False, True, False),
        ("gs", "mobbing_indeks", MOBBING_YEARS, MOBBING_INDEKS_KODES, "mobbing_indeks", False, True, False),
        ("gs", "vold", VOLD_YEARS, VOLD_KODES, "vold", True, False, False),
        ("gs", "trivsel", VOLD_YEARS, TRIVSEL_KODES, "trivsel", False, True, False),
        ("gs", "trivsel_skolen", VOLD_YEARS, TRIVSEL_SKOLEN_KODES, "trivsel", False, True, False),
        ("gs", "mobbing_typer", MOBBING_YEARS, MOBBING_TYPER_KODES, "mobbing_typer", False, False, False),
        ("gs", "mobbing_utover", MOBBING_YEARS, MOBBING_UTOVER_KODES, "mobbing_utover", False, False, False),
        # sierfra: sparse question - the RaderTotalt check is misleading because
        # Buskerud/Østfold dominate the raw response (few Akershus schools answer)
        ("gs", "mobbing_sierfra", MOBBING_YEARS, MOBBING_SIERFRA_KODES, "mobbing_sierfra", False, False, True),
        ("vgo", "mobbing", MOBBING_YEARS, VGO_MOBBING_KODES, "vgo_mobbing", False, False, False),
    ):
        for year in years:
            rel = f"elevundersokelsen/{prefix}_{table}_{year}.json"
            p = check_exists(rel)
            if p is None:
                continue
            rows = load_json(p)
            if rows is None:
                continue
            if not isinstance(rows, list):
                err(f"{rel}: expected a JSON list, got {type(rows).__name__}")
                continue
            if not skip_total:
                check_rows_vs_total(rows, rel, year)
            check_question_coverage(rows, kodes, rel, year)
            check_coverage(rows, cov_label, rel, also_warn_low_vold=vold_low)
            if trinn_check:
                trinn = {r.get("Trinnnavn") for r in rows}
                if len(trinn) < 6:
                    warn(f"{rel}: only {len(trinn)} trinn levels "
                         f"(expected 5-10: {sorted(trinn)})")


def validate_grades():
    print("Karakterer (grades):")
    # 1. Contamination check: identical content across different years
    groups = grade_file_identity_groups()
    for g in groups:
        err(f"year-fallback contamination: identical content in grade files "
            f"labeled as different years: {sorted(g)} (delete/re-fetch)")

    # 2. Per-file checks
    for county in ("oslo", "akershus"):
        for gtype in ("standpunkt", "muntlig_eksamen", "skriftlig_eksamen"):
            for year in GRADE_YEARS:
                rel = f"karakterer/{county}_{gtype}_{year}.json"
                p = check_exists(rel)
                if p is None:
                    continue
                rows = load_json(p)
                if rows is None:
                    continue
                # Exams cancelled 2020-21/2021-22 -> must be empty
                if gtype != "standpunkt" and year in ("202106", "202206"):
                    if rows:
                        err(f"{rel}: expected [] (exams cancelled {year}), "
                            f"got {len(rows)} rows")
                    continue
                if not rows:
                    warn(f"{rel}: empty file (no data for this year?)")
                    continue
                cov_label = ("standpunkt_" + county if gtype == "standpunkt"
                             else "eksamen_" + county)
                check_coverage(rows, cov_label, rel)


def validate_uss_files(dataset, years, subj_suffixes, cov_oslo, cov_ak):
    print(f"{dataset}:")
    for county in ("oslo", "akershus"):
        for year in years:
            for suffix in subj_suffixes:
                rel = f"{dataset}/{county}_{year}{suffix}.json"
                p = check_exists(rel)
                if p is None:
                    continue
                rows = load_json(p)
                if rows is None:
                    continue
                if not rows:
                    warn(f"{rel}: empty file")
                    continue
                check_coverage(rows, cov_oslo if county == "oslo" else cov_ak, rel)


def validate_nasjonale_proever():
    print("Nasjonale prøver (school level):")
    # Files are named {county}_{subject}_{year}.json and
    # {county}_{subject}_{year}_5trinn.json (e.g. oslo_lesing_20222023.json)
    for subject in NP_SUBJECTS:
        for report_suffix, cov_oslo, cov_ak in (("", "np_oslo", "np_akershus"),
                                                ("_5trinn", "np5_oslo", "np5_akershus")):
            for county in ("oslo", "akershus"):
                for year in NP_YEARS:
                    rel = f"nasjonale_proever_skole/{county}_{subject}_{year}{report_suffix}.json"
                    p = check_exists(rel)
                    if p is None:
                        continue
                    rows = load_json(p)
                    if rows is None:
                        continue
                    if not rows:
                        warn(f"{rel}: empty file")
                        continue
                    check_coverage(rows, cov_oslo if county == "oslo" else cov_ak, rel)


def validate_gsi_elever():
    print("GSI elever/ressurser (elevtall, spesialundervisning, forsterket norsk):")
    # GSI years use TidID ending in 10 (202010 = 2020-21)
    for county in ("oslo", "akershus"):
        for tidid in KOMPETANSE_YEARS:
            rel = f"gsi_elever/{county}_{tidid}.json"
            p = check_exists(rel)
            if p is None:
                continue
            rows = load_json(p)
            if rows is None:
                continue
            if not rows:
                warn(f"{rel}: empty file")
                continue
            label = "kompetanse_oslo" if county == "oslo" else "kompetanse_akershus"
            check_coverage(rows, label, rel)
            # Sanity: every row should carry a verdier array (raw GSI columns)
            no_verdier = [r for r in rows if not r.get("verdier")]
            if no_verdier:
                warn(f"{rel}: {len(no_verdier)} rows without verdier array")


def validate_gsi_ressurs():
    print("GSI ressurs fakta (spesialundervisning / forsterket norsk / kompetanse):")
    for county in ("oslo", "akershus"):
        for tidid in KOMPETANSE_YEARS:
            rel = f"gsi_ressurs/{county}_{tidid}.json"
            p = check_exists(rel)
            if p is None:
                continue
            rows = load_json(p)
            if rows is None:
                continue
            if not rows:
                warn(f"{rel}: empty file")
                continue
            label = "kompetanse_oslo" if county == "oslo" else "kompetanse_akershus"
            check_coverage(rows, label, rel)
            # School-level counts from GSI report 1 (TrinnID -10) must be present
            missing = [r for r in rows
                       if "forsterket_alle" not in r or "spesial_alle" not in r
                       or "elevtall_alle" not in r
                       or "kompetanse_alle" not in r]
            if missing:
                warn(f"{rel}: {len(missing)} rows missing "
                     f"elevtall_alle/spesial_alle/forsterket_alle/kompetanse_alle")


def validate_join_keys():
    print("Join keys:")
    map_file = BRONZE / "nsr" / "uss_skole_id_mapping.json"
    if map_file.exists():
        mapping = load_json(map_file) or {}
        known_orgs = {v.get("orgnr") for v in mapping.values() if v.get("orgnr")}
        for dataset in ("grunnskolepoeng", "nasjonale_proever_skole", "laerer_kompetanse",
                        "karakterer", "gsi_ressurs", "gsi_arsverk"):
            dpath = BRONZE / dataset
            if not dpath.exists():
                continue
            for p in sorted(dpath.glob("*.json")):
                rows = load_json(p)
                if not rows:
                    continue
                empty_org = [r for r in rows if not r.get("organisasjonsnummer")]
                if empty_org:
                    warn(f"{p.relative_to(REPO_ROOT)}: {len(empty_org)} rows with "
                         f"empty organisasjonsnummer (resolved via skole_id fallback in silver)")
                unresolved = sorted({r.get("organisasjonsnummer")
                                     for r in rows if r.get("organisasjonsnummer")
                                     and r["organisasjonsnummer"] not in known_orgs})
                if unresolved:
                    warn(f"{p.relative_to(REPO_ROOT)}: {len(unresolved)} rows with "
                         f"org numbers not in uss_skole_id_mapping: {unresolved[:5]}")
    else:
        warn("bronze/nsr/uss_skole_id_mapping.json missing (run build_uss_skole_id_mapping.py)")


def validate_nsr():
    print("NSR master data:")
    m = load_json(BRONZE / "nsr" / "skole_fylke_mapping.json")
    if m:
        counts = Counter(v.get("fylkekode_nsr") for v in m.values())
        if len(m) != 604:
            warn(f"skole_fylke_mapping.json has {len(m)} units (expected 604: "
                 f"578 classified schools + spesialskoler/ressurssentre in the data)")
        if counts.get("03") != 248 or counts.get("32") != 356:
            warn(f"county split {dict(counts)} (expected Oslo 248 / Akershus 356)")
    sd = load_json(BRONZE / "nsr" / "school_details.json")
    if isinstance(sd, list) and sd:
        with_coords = sum(1 for d in sd
                          if d.get("koordinat") and d["koordinat"].get("Breddegrad"))
        if with_coords < 500:
            warn(f"school_details.json: only {with_coords}/578 schools with map coordinates")
        for d in sd:
            if not d.get("organisasjonsnummer"):
                err("school_details.json: entry without organisasjonsnummer")
                break


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quiet", action="store_true", help="only print problems")
    args = parser.parse_args()

    if args.quiet:
        import contextlib
        import io
        null = io.StringIO()
        with contextlib.redirect_stdout(null):
            _run()
        print("\n".join([f"ERROR: {e}" for e in errors] + [f"WARN:  {w}" for w in warnings]))
    else:
        _run()

    print()
    print(f"Validation finished: {len(errors)} errors, {len(warnings)} warnings.")
    return 1 if errors else 0


def _run():
    validate_elevundersokelsen()
    validate_grades()
    validate_uss_files("grunnskolepoeng", POENG_YEARS, [""], "poeng_oslo", "poeng_akershus")
    validate_nasjonale_proever()
    validate_uss_files("laerer_kompetanse", KOMPETANSE_YEARS, [""],
                       "kompetanse_oslo", "kompetanse_akershus")
    validate_gsi_elever()
    validate_gsi_ressurs()
    validate_join_keys()
    validate_nsr()


if __name__ == "__main__":
    sys.exit(main())
