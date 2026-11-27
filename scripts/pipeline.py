#!/usr/bin/env python3
"""
OsloSchools one-button pipeline.

Runs the full update in order: bronze ingestion -> validation -> silver ->
gold (Power BI star model). Each step runs as a subprocess; output lines are
streamed to the callback so a UI can show live progress.

Usage:
  from pipeline import run_pipeline, ensure_dependencies
  run_pipeline(log=print)          # blocking; returns True/False

Steps:
  0  Dependencies (pandas + pyarrow, installed on demand)
  1  School<->county mapping        build_skole_fylke_mapping.py
  2  USS skole_id join key          build_uss_skole_id_mapping.py
  3  School details + coordinates   build_school_details.py
  4  Elevundersøkelsen              ingest_elevundersokelsen.py
  5  Grades                         ingest_karakterer.py
  6  Poeng/tests/kompetanse/GSI     ingest_ressurser.py
  7  Geography                      ingest_geografi.py
  8  Bronze validation              validate_bronze.py
  9  Silver layer                   build_silver.py
  10 Gold star model (Power BI)     build_gold.py
"""

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = REPO_ROOT / "scripts"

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
    ("Power BI-prosjekt (PBIP)", "build_pbip.py"),
]

REQUIREMENTS = ["pandas", "pyarrow"]


def ensure_dependencies(log=print) -> bool:
    """Verify pandas + pyarrow are importable; pip-install them if not."""
    try:
        import pandas  # noqa: F401
        import pyarrow  # noqa: F401
        log("[deps] pandas + pyarrow OK")
        return True
    except ImportError:
        log("[deps] pandas/pyarrow missing - installing via pip...")
        req = REPO_ROOT / "requirements.txt"
        proc = subprocess.Popen(
            [sys.executable, "-m", "pip", "install", "-r", str(req)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", bufsize=1)
        for line in proc.stdout:
            log(line.rstrip())
        rc = proc.wait()
        if rc != 0:
            log("[deps] FAILED to install dependencies")
            return False
        log("[deps] dependencies installed")
        return True


def _run_step(name: str, script: str, log=print) -> bool:
    log(f"\n{'=' * 70}\n▶ {name}\n{'=' * 70}")
    proc = subprocess.Popen(
        [sys.executable, str(SCRIPTS / script)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace", bufsize=1, cwd=str(REPO_ROOT))
    for line in proc.stdout:
        log(line.rstrip())
    rc = proc.wait()
    if rc != 0:
        log(f"✗ {name} FAILED (exit {rc})")
        return False
    log(f"✓ {name} OK")
    return True


def run_pipeline(log=print, on_step=None) -> bool:
    """Run the full update. Returns True on success.

    on_step(index, status) is called with 'running'/'done'/'failed' for each
    step (used by the web UI to show per-step progress).
    """
    if not ensure_dependencies(log):
        return False
    for i, (name, script) in enumerate(STEPS):
        if on_step:
            on_step(i, "running")
        ok = _run_step(name, script, log)
        if on_step:
            on_step(i, "done" if ok else "failed")
        if not ok:
            log("\nPipeline STOPPED after a failed step - check the log above.")
            return False
    log("\n✅ ALL DONE - fresh data is ready in bronze/, silver/ and gold/.\n"
        "   In Power BI: Get Data > Parquet > select gold/dim_*.parquet and\n"
        "   gold/fact_*.parquet.")
    return True


if __name__ == "__main__":
    ok = run_pipeline(print)
    sys.exit(0 if ok else 1)
