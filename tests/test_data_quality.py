#!/usr/bin/env python3
"""
Automated end-to-end quality test suite for OsloSchools.

Covers:
  1. Gold star-schema integrity (PK uniqueness, FK referential integrity, domain bounds)
  2. Regression guards for historical bugs (bullying glob, VGO double-count,
     dim_area duplicate 0301, poeng skole_id recovery, kompetanse vs laerertetthet,
     nasjonaleprover usikkerhet & 5th-grade mastery sum)
  3. Power BI CSV extract integrity (14 tables, zero-padded postnummer, test_fag scope)
  4. Power BI PBIP (TMDL + PBIR) integrity (schema validation across all versions on disk,
     disk-level measure/column resolution incl. filterConfig & page filters,
     Desktop-compat lint, layout non-overlap, theme wiring, DAX BLANK guards, Report.pbix sanity)
  5. Pipeline & app.py updater regression + HTTP smoke tests

Run:
  python -m unittest discover -s tests -v
"""

import json
import re
import sys
import threading
import unittest
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
GOLD = REPO / "gold"
PBI = REPO / "PowerBI"
CSV_DIR = PBI / "data"
SM = PBI / "Report.SemanticModel" / "definition"
RP = PBI / "Report.Report" / "definition"

sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO))
import build_pbip  # noqa: E402
import pipeline  # noqa: E402


class TestGoldQuality(unittest.TestCase):
    def test_all_gold_primary_keys_unique(self):
        pk_specs = {
            "dim_school": ["school_key"],
            "dim_area": ["kommunekode"],
            "dim_date": ["year_key"],
            "dim_subject": ["subject_key"],
            "dim_question": ["question_key"],
            "fact_bullying": ["school_key", "year_key", "trinn", "question_key"],
            "fact_bullying_indeks": ["school_key", "year_key", "trinn"],
            "fact_trivsel": ["school_key", "year_key", "trinn", "question_key"],
            "fact_tema": ["school_key", "year_key", "trinn", "kategori", "question_key", "svaralternativ_kode"],
            "fact_grades": ["school_key", "year_key", "gradetype", "subject_key"],
            "fact_poeng": ["school_key", "year_key"],
            "fact_nasjonaleprover": ["school_key", "year_key", "subject_key", "trinn"],
            "fact_ansatte": ["school_key", "year_key"],
            "fact_kompetanse": ["school_key", "year_key"],
            "fact_gsi_ressurs": ["school_key", "year_key"],
            "fact_elever": ["school_key", "year_key"],
        }
        for name, cols in pk_specs.items():
            df = pd.read_parquet(GOLD / f"{name}.parquet")
            self.assertEqual(int(df.duplicated(subset=cols).sum()), 0, f"{name} has duplicate PKs")
            self.assertEqual(int(df[cols].isna().any(axis=1).sum()), 0, f"{name} has null PKs")

    def test_bullying_only_contains_victim_questions(self):
        """Regression guard: gs_mobbing_*.json must NOT pull in indeks/typer/utover/sierfra."""
        fb = pd.read_parquet(GOLD / "fact_bullying.parquet")
        self.assertEqual(
            set(fb["question_key"].unique()),
            {"EUSpoersmaal_Q11811", "EUSpoersmaal_Q11816", "EUSpoersmaal_Q11824"},
        )
        self.assertLess(len(fb), 25_000)
        self.assertGreater(fb["andel_mobbet"].notna().mean(), 0.35)

    def test_dim_area_oslo_deduplicated(self):
        da = pd.read_parquet(GOLD / "dim_area.parquet")
        oslo = da[da["kommunekode"] == "0301"]
        self.assertEqual(len(oslo), 1)
        self.assertEqual(oslo.iloc[0]["kommunenavn"], "Oslo")
        self.assertEqual(oslo.iloc[0]["fylkesnavn"], "Oslo")

    def test_dim_school_unique_names_and_coords(self):
        ds = pd.read_parquet(GOLD / "dim_school.parquet")
        self.assertEqual(int(ds["navn_unik"].duplicated().sum()), 0)
        self.assertIn("Spesialskole", set(ds["skoletype"].unique()))
        coords = ds[ds["har_koordinater"]]
        self.assertTrue(coords["latitude"].between(58.0, 62.0).all())
        self.assertTrue(coords["longitude"].between(9.0, 13.0).all())

    def test_poeng_recovered_international_schools(self):
        fp = pd.read_parquet(GOLD / "fact_poeng.parquet")
        self.assertGreaterEqual(len(fp), 955)
        # Oslo International School (971845635) & Norlights (915601618) recovered
        self.assertIn("971845635", set(fp["school_key"]))
        self.assertIn("915601618", set(fp["school_key"]))

    def test_kompetanse_vs_laerertetthet_separated(self):
        fk = pd.read_parquet(GOLD / "fact_kompetanse.parquet")
        self.assertIn("kompetanse_alle", fk.columns)
        self.assertIn("laerertetthet_alle", fk.columns)
        self.assertIn("laerertetthet_tg1_4", fk.columns)
        self.assertNotIn("kompetanse_tg1_4", fk.columns)
        self.assertTrue(fk["kompetanse_alle"].dropna().between(0.0, 100.0).all())

    def test_nasjonaleprover_usikkerhet_and_mastery_sum(self):
        fnp = pd.read_parquet(GOLD / "fact_nasjonaleprover.parquet")
        self.assertIn("usikkerhet", fnp.columns)
        self.assertNotIn("mastery", fnp.columns)
        g5 = fnp[(fnp["trinn"] == 5)
                 & fnp["mestringsnivaa_1_pct"].notna()
                 & fnp["mestringsnivaa_2_pct"].notna()
                 & fnp["mestringsnivaa_3_pct"].notna()]
        self.assertGreater(len(g5), 3000)
        totals = g5["mestringsnivaa_1_pct"] + g5["mestringsnivaa_2_pct"] + g5["mestringsnivaa_3_pct"]
        self.assertTrue(totals.between(99.5, 100.5).all())


class TestPowerBICSVQuality(unittest.TestCase):
    def test_csv_integrity_and_schema(self):
        skoler = pd.read_csv(CSV_DIR / "Skoler.csv", dtype={"school_key": str, "kommunekode": str, "postnummer": str})
        kommuner = pd.read_csv(CSV_DIR / "Kommuner.csv", dtype={"kommunekode": str, "fylkeskode": str})
        dato = pd.read_csv(CSV_DIR / "Dato.csv")
        fag = pd.read_csv(CSV_DIR / "Fag.csv")
        spors = pd.read_csv(CSV_DIR / "Sporsmal.csv")

        self.assertEqual(int(skoler["school_key"].duplicated().sum()), 0)
        self.assertEqual(int(skoler["navn_unik"].duplicated().sum()), 0)
        self.assertEqual(int(kommuner["kommunekode"].duplicated().sum()), 0)
        self.assertEqual(int(skoler["latitude"].isna().sum()), 0)
        # Zero-padded Norwegian 4-digit postcodes
        nonempty_pn = skoler["postnummer"].dropna()
        nonempty_pn = nonempty_pn[nonempty_pn != ""]
        self.assertTrue(nonempty_pn.str.len().eq(4).all())

        # test_fag must ONLY be populated on Nasjonal prøve rows (8 rows)
        tf_nonnull = fag[fag["test_fag"].notna() & (fag["test_fag"] != "")]
        self.assertEqual(len(tf_nonnull), 8)
        self.assertTrue((tf_nonnull["subject_kategori"] == "Nasjonal prøve").all())

        # All 8 fact CSVs must resolve 100% of foreign keys
        sk_set = set(skoler["school_key"])
        yr_set = set(dato["year_key"])
        sj_set = set(fag["subject_key"])
        qk_set = set(spors["question_key"])
        for fname, check_sj, check_qk in (
            ("Karakterer.csv", True, False),
            ("Grunnskolepoeng.csv", False, False),
            ("NasjonaleProver.csv", True, False),
            ("Elevtall.csv", False, False),
            ("Ansatte.csv", False, False),
            ("Kompetanse.csv", False, False),
            ("Mobbetall.csv", False, True),
            ("Trivselstall.csv", False, True),
            ("Skolemiljo.csv", False, True),
        ):
            df = pd.read_csv(CSV_DIR / fname, dtype={"school_key": str, "subject_key": str, "question_key": str})
            self.assertTrue(df["school_key"].isin(sk_set).all(), f"{fname} orphan school_key")
            self.assertTrue(df["year_key"].isin(yr_set).all(), f"{fname} orphan year_key")
            if check_sj:
                self.assertTrue(df["subject_key"].isin(sj_set).all(), f"{fname} orphan subject_key")
            if check_qk:
                self.assertTrue(df["question_key"].isin(qk_set).all(), f"{fname} orphan question_key")


class TestPBIPQuality(unittest.TestCase):
    def test_tmdl_model_sync_and_no_dangling_refs(self):
        model_txt = (SM / "model.tmdl").read_text(encoding="utf-8")
        self.assertNotIn("LocalDateTable_", model_txt)
        self.assertNotIn("DateTableTemplate_", model_txt)
        self.assertIn("__PBI_TimeIntelligenceEnabled = 0", model_txt)
        for t in build_pbip.TABLES:
            self.assertIn(f"ref table {t['name']}", model_txt)
            self.assertTrue((SM / "tables" / f"{t['name']}.tmdl").exists())
        expr_txt = (SM / "expressions.tmdl").read_text(encoding="utf-8")
        self.assertIn("expression DataFolder =", expr_txt)

    def test_m_queries_match_csv_and_en_us_culture(self):
        """Every TMDL M partition must match its CSV header, enforce en-US, and have clean Int64 values."""
        for spec in build_pbip.TABLES:
            if not spec.get("csv"):
                continue
            tname = spec["name"]
            csv_path = CSV_DIR / f"{spec['csv']}.csv"
            tmdl_txt = (SM / "tables" / f"{tname}.tmdl").read_text(encoding="utf-8")
            self.assertNotIn("Columns=", tmdl_txt, f"{tname}.tmdl must not hardcode Columns=N")
            self.assertIn(', "en-US")', tmdl_txt, f"{tname}.tmdl must enforce en-US culture")
            # Exact CSV header parity
            with open(csv_path, encoding="utf-8") as f:
                header = f.readline().strip().split(",")
            self.assertEqual(header, [c for c, _ in spec["cols"]], f"{tname} CSV header mismatch")
            # No .0 floats in Int64 columns
            raw_df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
            for col, typ in spec["cols"]:
                if typ == "int":
                    bad = raw_df[col].str.contains(r"\.", regex=True)
                    self.assertFalse(bad.any(), f"{tname}.{col} has decimal '.' in int column")

    def test_pbir_schemas_semantics_and_layout(self):
        schema_errors, schema_warnings, n_files = build_pbip.validate_all_on_disk(try_fetch=False)
        self.assertGreaterEqual(n_files, 160)
        self.assertEqual(schema_errors, [], f"PBIR schema errors: {schema_errors}")
        self.assertEqual(schema_warnings, [], f"PBIR schema warnings: {schema_warnings}")

        rep = json.loads((RP / "report.json").read_text(encoding="utf-8"))
        ct = rep["themeCollection"]["customTheme"]
        pkg_type = ct.get("type", "RegisteredResources")
        items = [it for pkg in rep.get("resourcePackages", [])
                 if pkg.get("type") == pkg_type for it in pkg.get("items", [])]
        match = [it for it in items if it.get("name") == ct.get("name")]
        self.assertTrue(match, f"customTheme '{ct.get('name')}' not registered in {pkg_type}")
        self.assertTrue((PBI / "Report.Report" / "StaticResources" / pkg_type / match[0]["path"]).exists())

        pmeta = json.loads((RP / "pages" / "pages.json").read_text(encoding="utf-8"))
        self.assertIn(pmeta["activePageName"], pmeta["pageOrder"])
        self.assertIn("skolemiljo", pmeta["pageOrder"])
        self.assertIn("kompetanse", pmeta["pageOrder"])
        self.assertIn("kvalitet", pmeta["pageOrder"])

        sem_errors = build_pbip.disk_semantic_and_layout_checks()
        self.assertEqual(sem_errors, [], f"Semantic/Desktop-compat/layout errors: {sem_errors}")

    def test_dax_measures_blank_safe_comparisons(self):
        """Regression guard: DAX '<' / '<=' evaluates BLANK() as 0 (TRUE). Every such filter must guard NOT ISBLANK."""
        tmdl = (SM / "tables" / "MeasuresArchive.tmdl").read_text(encoding="utf-8")
        for m in re.finditer(r"measure\s+('[^']+'|\S+)\s*=\s*(.+)", tmdl):
            name, expr = m.group(1), m.group(2)
            for cmp_m in re.finditer(r"(\w+\[\w+\])\s*<=?\s*\d", expr):
                col_ref = cmp_m.group(1)
                self.assertIn(
                    f"NOT ISBLANK({col_ref})", expr,
                    f"DAX measure {name} compares {col_ref} with </<= without NOT ISBLANK guard (BLANK coerces to 0!)",
                )
        # Verify lærernorm 1-4 compliance is strictly in [0, 1] and partitions all tg1_4 schools
        k = pd.read_csv(CSV_DIR / "Kompetanse.csv")
        ky = k[k["year_key"] == k["year_key"].max()]
        tot = int(ky["laerertetthet_tg1_4"].notna().sum())
        ok = int((ky["laerertetthet_tg1_4"].notna() & (ky["laerertetthet_tg1_4"] <= 15)).sum())
        over = int((ky["laerertetthet_tg1_4"] > 15).sum())
        self.assertGreater(tot, 250)
        self.assertEqual(ok + over, tot)
        self.assertLessEqual(ok / tot, 1.0)

    def test_pbix_bundle_valid_if_present(self):
        """If PowerBI/Report.pbix was saved from Desktop, verify it is a fresh valid PBIX bundle."""
        pbix = PBI / "Report.pbix"
        if not pbix.exists():
            return
        self.assertTrue(zipfile.is_zipfile(pbix), "PowerBI/Report.pbix is not a valid ZIP archive")
        with zipfile.ZipFile(pbix) as zf:
            names = set(zf.namelist())
        self.assertIn("DataModel", names)
        self.assertTrue(
            any(n.startswith("Report/StaticResources/") and n.endswith(".json") for n in names),
            "PBIX missing theme resource JSON",
        )
        for page in ("oversikt", "kart", "prover", "resultater", "trivsel",
                     "kompetanse", "ansatte", "spesial", "kvalitet", "sammenligning"):
            self.assertIn(f"Report/definition/pages/{page}/page.json", names, f"PBIX missing page {page}")


class TestPipelineAndApp(unittest.TestCase):
    def test_pipeline_steps_and_unbuffered_config(self):
        self.assertEqual(len(pipeline.STEPS), 12)
        self.assertIn("jsonschema", pipeline.REQUIREMENTS)
        scripts = [script for _, script in pipeline.STEPS]
        self.assertNotIn(
            "build_pbip.py",
            scripts,
            "Routine data refreshes must NOT overwrite PowerBI/Report.pbip",
        )
        for name, script in pipeline.STEPS:
            self.assertTrue((REPO / "scripts" / script).is_file(), f"Missing pipeline script: {script} ({name})")
        src = (REPO / "scripts" / "pipeline.py").read_text(encoding="utf-8")
        self.assertIn('"-u"', src)
        self.assertIn("PYTHONUNBUFFERED", src)

    def test_app_endpoints_and_console_streaming(self):
        import app
        src = (REPO / "app.py").read_text(encoding="utf-8")
        self.assertIn("function appendTerm(", src)
        self.assertIn("LOG.clear()", src)
        self.assertIn('"finished_at"', src)
        self.assertIn("_console_print(", src)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as r:
                self.assertEqual(r.status, 200)
                html = r.read().decode("utf-8")
                self.assertIn("OsloSchools", html)
                self.assertIn("progBar", html)
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=5) as r:
                st = json.loads(r.read().decode("utf-8"))
                self.assertEqual(st["total_steps"], len(pipeline.STEPS))
                self.assertIn("progress_pct", st)
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/summary", timeout=5) as r:
                sm = json.loads(r.read().decode("utf-8"))
                expected_schools = len(pd.read_csv(CSV_DIR / "Skoler.csv"))
                expected_munis = len(pd.read_csv(CSV_DIR / "Kommuner.csv"))
                self.assertEqual(sm["schools"], expected_schools)
                self.assertGreaterEqual(sm["schools"], 450)
                self.assertEqual(sm["municipalities"], expected_munis)
                self.assertEqual(sm["report_pages"], 11)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_bind_server_skips_occupied_port(self):
        """Regression guard: bind_server must detect an occupied port and pick the next free one."""
        import socket
        import app
        blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        blocker.bind(("127.0.0.1", 0))
        blocker.listen(1)
        busy_port = blocker.getsockname()[1]
        try:
            srv, chosen = app.bind_server(start_port=busy_port, host="127.0.0.1", max_tries=10)
            self.assertIsNotNone(srv)
            self.assertNotEqual(chosen, busy_port)
            self.assertGreater(chosen, busy_port)
            srv.server_close()
        finally:
            blocker.close()

    def test_app_embedded_js_syntax(self):
        """Regression guard: embedded <script> in app.PAGE must parse cleanly with no raw-string escape bugs."""
        import re
        import shutil
        import subprocess
        import tempfile
        import app
        m = re.search(r"<script>(.*)</script>", app.PAGE, re.S)
        self.assertIsNotNone(m, "Missing <script> block in app.PAGE")
        js = m.group(1)
        self.assertIn(r".join('\n')", js, "app.PAGE must preserve escaped '\\n' (use raw string r\"\"\"...\"\"\")")
        self.assertIn("async function startRun(", js)
        node = shutil.which("node")
        if node:
            with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
                tf.write(js)
                tf_path = tf.name
            try:
                res = subprocess.run([node, "--check", tf_path], capture_output=True, text=True)
                self.assertEqual(res.returncode, 0, f"JS syntax error in app.PAGE:\n{res.stderr}")
            finally:
                Path(tf_path).unlink(missing_ok=True)

    def test_nsr_non_paginated_terminates_cleanly(self):
        """Regression guard: NSR returns >1000 items on page 1 and ignores sidenummer; must NOT infinite-loop."""
        from unittest.mock import patch
        import build_skole_fylke_mapping as m

        fake_units = [
            {"ErSkole": True, "Organisasjonsnummer": str(900000000 + i),
             "Navn": f"Skole {i}", "Fylkesnummer": "03", "Kommunenummer": "0301",
             "ErGrunnskole": True}
            for i in range(1500)
        ]
        calls = []

        def fake_fetch(url, timeout=60):
            calls.append(url)
            if len(calls) > 2:
                raise AssertionError("Infinite pagination loop detected!")
            return {"EnhetListe": fake_units}

        with patch.object(m, "fetch_json", side_effect=fake_fetch):
            out = m.get_nsr_all_units(["03"])
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(out), 1500)

    def test_mestringsnivaa_measures_do_not_force_trinn_5(self):
        """Regression guard: Mestringsnivå 1/2/3 % must NOT hardcode trinn = 5 (would stamp 5th-grade % onto 8th/9th rows)."""
        tmdl = (REPO / "PowerBI" / "Report.SemanticModel" / "definition"
                / "tables" / "MeasuresArchive.tmdl").read_text(encoding="utf-8")
        for line in tmdl.splitlines():
            if "measure 'Mestringsnivå " in line:
                self.assertNotIn("NasjonaleProver[trinn] = 5", line,
                                 f"Hardcoded trinn=5 found in {line}")

    def test_skoler_scope_excludes_abroad_and_adult_ed_and_clean_strings(self):
        """Regression guard: Skoler.csv excludes Den Norske skolen i Kenya & voksenopplæring, and clean_str never emits 'nan'."""
        import export_powerbi_csv as exp
        df = pd.read_csv(CSV_DIR / "Skoler.csv", dtype=str)
        names = df["navn"].fillna("")
        self.assertFalse(names.str.contains(r"skolen i kenya|voksenopplæring", case=False, regex=True).any(),
                         "Out-of-scope abroad or voksenopplæring unit leaked into Skoler.csv")
        for col in df.columns:
            vals = df[col].dropna()
            self.assertFalse((vals == "nan").any(), f"Literal 'nan' string found in Skoler.{col}")
            self.assertFalse((vals != vals.str.strip()).any(), f"Untrimmed whitespace in Skoler.{col}")
        # Unit check clean_str directly on both object and StringDtype Series with NAs
        for dtype in ("object", "string"):
            s = pd.Series(["  Oslo  ", None, "Bærum "], dtype=dtype)
            cleaned = exp.clean_str(s)
            self.assertEqual(cleaned.iloc[0], "Oslo")
            self.assertTrue(pd.isna(cleaned.iloc[1]))
            self.assertEqual(cleaned.iloc[2], "Bærum")

    def test_elevundersokelsen_discover_new_years_accepts_dict(self):
        """Regression guard: discover_new_years() calls filterVerdier (dict) with expect_list=False."""
        from unittest.mock import patch
        import io
        import ingest_elevundersokelsen as elev

        payload = json.dumps({"TidID": [
            {"id": 202512, "navn": "2025-26"},
            {"id": 202612, "navn": "2026-27"},
        ]}).encode("utf-8")

        class _FakeResp(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False

        with patch.object(elev, "urlopen", return_value=_FakeResp(payload)):
            years = elev.discover_new_years()
        self.assertIn("202612", [y[0] for y in years])

    def test_uss_mapping_never_overwrites_on_total_failure(self):
        """Regression guard: build_uss_skole_id_mapping.main() must exit 1 and preserve existing file when API is unreachable."""
        import tempfile
        from unittest.mock import patch
        import build_uss_skole_id_mapping as uss

        with tempfile.TemporaryDirectory() as td:
            fake_out = Path(td) / "uss_skole_id_mapping.json"
            original = {"1234": {"orgnr": "999999999", "navn": "Test skole", "kommune_id": 1}}
            fake_out.write_text(json.dumps(original), encoding="utf-8")
            with patch.object(uss, "OUT_FILE", fake_out), \
                 patch.object(uss, "fetch_json", side_effect=OSError("network down")):
                rc = uss.main()
            self.assertEqual(rc, 1)
            self.assertEqual(json.loads(fake_out.read_text(encoding="utf-8")), original)

    def test_app_worker_resets_running_on_exception_and_log_since_clamp(self):
        """Regression guard: app.worker() resets STATE['running'] even if run_pipeline raises; /api/log clamps negative/stale since."""
        from unittest.mock import patch
        import app

        with app.LOCK:
            app.STATE["running"] = True
            app.STATE["started_at"] = 0.0
            app.LOG.clear()
            app.LOG.extend(["line0", "line1"])

        with patch.object(app.pipeline, "run_pipeline", side_effect=RuntimeError("boom")):
            app.worker(skip_ingest=True)

        with app.LOCK:
            self.assertFalse(app.STATE["running"])
            self.assertTrue(app.STATE["done"])
            self.assertFalse(app.STATE["success"])

        srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/log?since=-5", timeout=5) as r:
                d = json.loads(r.read().decode("utf-8"))
                self.assertGreaterEqual(len(d["lines"]), 2)
                self.assertEqual(d["since"], len(d["lines"]))
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/log?since=999999", timeout=5) as r:
                d = json.loads(r.read().decode("utf-8"))
                self.assertGreaterEqual(len(d["lines"]), 2)
                self.assertEqual(d["since"], len(d["lines"]))
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
