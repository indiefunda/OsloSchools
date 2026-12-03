#!/usr/bin/env python3
"""
OsloSchools one-button pipeline.

Runs the full data refresh in order:
  bronze ingestion -> bronze validation -> silver -> gold -> Power BI CSV ->
  automated quality gate (read-only verification of CSV, TMDL/PBIR & tests).

The Power BI report definition (PowerBI/Report.pbip) is NOT modified by routine
data refreshes — it stays locked so manual edits in Power BI Desktop are never
overwritten. (Use `python scripts/build_pbip.py` manually only when intentionally
changing the semantic model or regenerating pages from code.)

Each step runs as an unbuffered subprocess (`python -u`); output lines stream
live to the callback so both the console and the local web UI show real-time
progress.

Usage:
  python scripts/pipeline.py            # full update (API ingest + local build + tests)
  python scripts/pipeline.py --local    # skip API ingest; rebuild silver/gold/CSV + tests

Programmatic:
  from pipeline import run_pipeline, ensure_dependencies
  run_pipeline(log=print, on_step=None, skip_ingest=False) -> bool

Steps (12):
  1   School<->county mapping        build_skole_fylke_mapping.py
  2   USS skole_id join key          build_uss_skole_id_mapping.py
  3   School details + coordinates   build_school_details.py
  4   Elevundersøkelsen              ingest_elevundersokelsen.py
  5   Grades                         ingest_karakterer.py
  6   Poeng/tests/kompetanse/GSI     ingest_ressurser.py
  7   Geography                      ingest_geografi.py
  8   Bronze validation              validate_bronze.py
  9   Silver layer (parquet)         build_silver.py
  10  Gold star model (parquet)      build_gold.py
  11  Power BI CSV extract           export_powerbi_csv.py
  12  Quality gate (CSV + tests)     quality_gate.py
"""

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = REPO_ROOT / "scripts"

# Number of leading steps that call external APIs (skipped in --local mode).
INGEST_STEP_COUNT = 7

STEPS = [
    ("Skolekartlegging (NSR-mapping)", "build_skole_fylke_mapping.py"),
    ("USS nøkkelkart (skole_id->orgnr)", "build_uss_skole_id_mapping.py"),
    ("Skoledetaljer + kartkoordinater", "build_school_details.py"),
    ("Elevundersøkelsen (mobbing/trivsel/vold)", "ingest_elevundersokelsen.py"),
    ("Karakterer (grunnskole)", "ingest_karakterer.py"),
    ("Poeng / nasjonale prøver / kompetanse / GSI", "ingest_ressurser.py"),
    ("Geografi (fylker/kommuner)", "ingest_geografi.py"),
    ("Validering av bronze", "validate_bronze.py"),
    ("Silver-laget (renset parquet)", "build_silver.py"),
    ("Gold-laget (Power BI stjernemodell)", "build_gold.py"),
    ("Power BI CSV-uttrekk", "export_powerbi_csv.py"),
    ("Kvalitetssjekk (CSV, modell & tester)", "quality_gate.py"),
]

REQUIREMENTS = ["pandas", "pyarrow", "jsonschema"]


def _child_env() -> dict:
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def ensure_dependencies(log=print) -> bool:
    """Verify pandas + pyarrow + jsonschema are importable; pip-install if not."""
    missing = []
    for pkg in REQUIREMENTS:
        try:
            __import__(pkg)
        except ImportError:
            missing.append(pkg)
    if not missing:
        log(f"[deps] {' + '.join(REQUIREMENTS)} OK")
        return True

    log(f"[deps] Mangler {', '.join(missing)} — installerer via pip...")
    req = REPO_ROOT / "requirements.txt"
    proc = subprocess.Popen(
        [sys.executable, "-m", "pip", "install", "-r", str(req)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace", bufsize=1, env=_child_env())
    for line in proc.stdout:
        log(line.rstrip())
    rc = proc.wait()
    if rc != 0:
        log("[deps] ✗ FAILED to install dependencies")
        return False
    log("[deps] ✓ Dependencies installed")
    return True


def _run_step(idx: int, total: int, name: str, script: str, log=print) -> bool:
    t0 = time.monotonic()
    log(f"\n{'=' * 70}\n[{idx}/{total}] ▶ {name}  ({script})\n{'=' * 70}")
    proc = subprocess.Popen(
        [sys.executable, "-u", str(SCRIPTS / script)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace", bufsize=1,
        cwd=str(REPO_ROOT), env=_child_env())
    for line in proc.stdout:
        log(line.rstrip())
    rc = proc.wait()
    dt = time.monotonic() - t0
    if rc != 0:
        log(f"✗ [{idx}/{total}] {name} FAILED (exit {rc}, {dt:.1f}s)")
        return False
    log(f"✓ [{idx}/{total}] {name} OK ({dt:.1f}s)")
    return True


def run_pipeline(log=print, on_step=None, skip_ingest: bool = False) -> bool:
    """Run the pipeline. Returns True on success.

    on_step(index, status) is called with 'running'/'done'/'failed'/'skipped'
    for each step (used by the web UI to show per-step progress).
    """
    t_all = time.monotonic()
    mode_label = "lokal rebuild (uten API-nedlasting)" if skip_ingest else "full oppdatering"
    log(f"[pipeline] Starter {mode_label} ({len(STEPS)} steg)...")
    if not ensure_dependencies(log):
        return False

    total = len(STEPS)
    for i, (name, script) in enumerate(STEPS):
        if skip_ingest and i < INGEST_STEP_COUNT:
            if on_step:
                on_step(i, "skipped")
            log(f"[{i + 1}/{total}] ↷ Hopper over (lokal modus): {name}")
            continue
        if on_step:
            on_step(i, "running")
        ok = _run_step(i + 1, total, name, script, log)
        if on_step:
            on_step(i, "done" if ok else "failed")
        if not ok:
            log("\n✗ Pipeline STOPPED after a failed step — se loggen over.")
            return False

    total_dt = time.monotonic() - t_all
    log(
        f"\n✅ FERDIG ({total_dt:.1f}s) — ferske data er klare i bronze/, silver/, gold/ og PowerBI/data/.\n"
        "   Neste steg i Power BI Desktop:\n"
        "   1. Åpne PowerBI/Report.pbip\n"
        "   2. Klikk «Oppdater» (Refresh)\n"
        "   3. Lagre som PowerBI/Report.pbix og push til Git"
    )
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="OsloSchools data pipeline")
    parser.add_argument("--local", action="store_true",
                        help="skip API ingestion; rebuild silver, gold, Power BI CSVs and run quality gate")
    args = parser.parse_args()
    ok = run_pipeline(print, skip_ingest=args.local)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
