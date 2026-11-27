#!/usr/bin/env python3
"""
Automated end-to-end quality test suite for OsloSchools.

Covers:
  1. Gold star-schema integrity (PK uniqueness, FK referential integrity, domain bounds)
  2. Regression guards for historical bugs (bullying glob, VGO double-count,
     dim_area duplicate 0301, poeng skole_id recovery, kompetanse vs laerertetthet,
     nasjonaleprover usikkerhet & 5th-grade mastery sum)
  3. Power BI CSV extract integrity (13 tables, zero-padded postnummer, test_fag scope)
  4. Power BI PBIP (TMDL + PBIR) integrity (schema validation, disk-level measure/column
     resolution incl. filterConfig, layout non-overlap, custom theme, model.tmdl sync)
  5. app.py updater UI regression tests

Run:
  python -m unittest discover -s tests -v
"""

import json
import sys
import unittest
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
GOLD = REPO / "gold"
PBI = REPO / "PowerBI"
CSV_DIR = PBI / "data"
SM = PBI / "Report.SemanticModel" / "definition"
RP = PBI / "Report.Report" / "definition"

sys.path.insert(0, str(REPO / "scripts"))
import build_pbip  # noqa: E402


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
        self.assertFalse(
            (PBI / "Report.pbix").exists(),
            "Stale binary PowerBI/Report.pbix should not coexist with Report.pbip",
        )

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
        store, schemas = build_pbip.validator_store()
        rep = json.loads((RP / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(build_pbip.validate_json(rep, "report/3.3.0/schema.json", store, schemas), [])
        self.assertEqual(rep["themeCollection"]["customTheme"]["name"], "OsloSchoolsNordic")
        self.assertTrue((PBI / "Report.Report" / "StaticResources" / "RegisteredResources" / "OsloSchoolsNordic.json").exists())

        pmeta = json.loads((RP / "pages" / "pages.json").read_text(encoding="utf-8"))
        self.assertEqual(build_pbip.validate_json(pmeta, "pagesMetadata/1.1.0/schema.json", store, schemas), [])
        self.assertEqual(pmeta["activePageName"], "oversikt")
        self.assertIn("kompetanse", pmeta["pageOrder"])
        self.assertIn("kvalitet", pmeta["pageOrder"])

        for pdir in sorted((RP / "pages").iterdir()):
            if not pdir.is_dir():
                continue
            pj = json.loads((pdir / "page.json").read_text(encoding="utf-8"))
            self.assertEqual(build_pbip.validate_json(pj, "page/2.1.0/schema.json", store, schemas), [], pdir.name)
            for vd in sorted((pdir / "visuals").iterdir()):
                vj = json.loads((vd / "visual.json").read_text(encoding="utf-8"))
                self.assertEqual(
                    build_pbip.validate_json(vj, "visualContainer/2.1.0/schema.json", store, schemas),
                    [],
                    f"{pdir.name}/{vd.name}",
                )

        sem_errors = build_pbip.disk_semantic_and_layout_checks()
        self.assertEqual(sem_errors, [], f"Semantic/layout errors: {sem_errors}")


class TestAppRegression(unittest.TestCase):
    def test_app_log_append_and_state_reset(self):
        src = (REPO / "app.py").read_text(encoding="utf-8")
        self.assertIn("function appendTerm(", src)
        self.assertIn("LOG.clear()", src)
        self.assertIn('"finished_at"', src)


if __name__ == "__main__":
    unittest.main()
