#!/usr/bin/env python3
"""
Final automated quality gate for OsloSchools (Pipeline Step 12).

Runs:
  1. Power BI CSV referential-integrity & schema check (scripts/check_powerbi_csv.py)
  2. Full automated test suite (tests/test_data_quality.py)
  3. Compact dataset freshness summary (schools, municipalities, latest year per table)

Exits 0 only if every single check and unit test passes.

Run standalone:
  python scripts/quality_gate.py
"""

import subprocess
import sys
import unittest
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
CSV_DIR = REPO / "PowerBI" / "data"


def print_freshness_summary() -> None:
    print("\n--- Datagrunnlag & aktualitet (PowerBI/data) ---")
    skoler = pd.read_csv(CSV_DIR / "Skoler.csv", dtype=str)
    kommuner = pd.read_csv(CSV_DIR / "Kommuner.csv", dtype=str)
    dato = pd.read_csv(CSV_DIR / "Dato.csv")
    yr_to_label = dict(zip(dato["year_key"], dato["skoleaar"]))

    print(f"  Skoler:    {len(skoler):>6,}  (Oslo: {(skoler['fylkesnavn'] == 'Oslo').sum()}, "
          f"Akershus: {(skoler['fylkesnavn'] == 'Akershus').sum()})")
    print(f"  Kommuner:  {len(kommuner):>6,}")

    fact_files = [
        ("Karakterer", "Karakterer.csv"),
        ("Grunnskolepoeng", "Grunnskolepoeng.csv"),
        ("Nasjonale prøver", "NasjonaleProver.csv"),
        ("Elevtall & spesial", "Elevtall.csv"),
        ("Ansatte / årsverk", "Ansatte.csv"),
        ("Kompetanse & norm", "Kompetanse.csv"),
        ("Mobbetall", "Mobbetall.csv"),
        ("Trivselstall", "Trivselstall.csv"),
        ("Skolemiljø/trygg.", "Skolemiljo.csv"),
    ]
    for label, fname in fact_files:
        p = CSV_DIR / fname
        if not p.exists():
            print(f"  {label:<20} MANGLER ({fname})")
            continue
        df = pd.read_csv(p, usecols=["year_key"])
        lo = int(df["year_key"].min())
        hi = int(df["year_key"].max())
        print(f"  {label:<20} {len(df):>7,} rader   ({yr_to_label.get(lo, lo)} .. {yr_to_label.get(hi, hi)})")


def main() -> int:
    print("1/2  Kjører Power BI CSV-integritetssjekk (check_powerbi_csv.py)...")
    rc = subprocess.call(
        [sys.executable, "-u", str(REPO / "scripts" / "check_powerbi_csv.py")],
        cwd=str(REPO),
    )
    if rc != 0:
        print("✗ CSV-integritetssjekk feilet!")
        return rc

    print("\n2/2  Kjører automatisk test-suite (tests/)...")
    suite = unittest.defaultTestLoader.discover(str(REPO / "tests"), pattern="test_*.py")
    runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=2)
    result = runner.run(suite)
    if not result.wasSuccessful():
        print(f"✗ Test-suite feilet ({len(result.failures)} feil, {len(result.errors)} unntak)!")
        return 1

    print_freshness_summary()
    print(f"\n✓ Kvalitetssjekk bestått ({result.testsRun} tester, 0 feil).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
