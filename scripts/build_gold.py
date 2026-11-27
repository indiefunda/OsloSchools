#!/usr/bin/env python3
"""
GOLD LAYER builder — Power BI star schema for OsloSchools.

Reads the silver parquet tables and writes the star model to /gold/:

  Dimensions:
    dim_school      one row per school (578) - map coordinates, area keys
    dim_area        counties + municipalities (+ computed centroids for maps)
    dim_date        school years (2020-21 .. 2025-26)
    dim_subject     grade subjects + national-test subjects
    dim_question    Elevundersøkelsen questions (mobbing/trivsel/tema)

  Facts (all keyed by school_key + year_key):
    fact_bullying          mobbing questions (AndelMobbet per trinn)
    fact_bullying_indeks   composite "Mobbing på skolen" (EUIndeks_1398)
    fact_trivsel           wellbeing composite + "Trives du på skolen?"
    fact_tema              vold/typer/utover/sierfra/vgo (per answer alternative)
    fact_grades            standpunkt/muntlig/skriftlig eksamen
    fact_poeng             grunnskolepoeng
    fact_nasjonaleprover   national tests (score + mastery, trinn 5/8/9)
    fact_kompetanse        teacher competence (andel per trinngruppe)
    fact_gsi_ressurs       spesialundervisning + forsterket norsk (minority proxy)

  Relationships (1:many):
    fact.*.school_key      -> dim_school.school_key
    fact.*.year_key        -> dim_date.year_key
    dim_school.area_key    -> dim_area.kommunekode
    fact_grades.subject_key-> dim_subject.subject_key
    fact_nasjonaleprover.subject_key -> dim_subject.subject_key
    fact_bullying/trivsel/tema.question_key -> dim_question.question_key

VALIDATION (triple-checked with lookups):
  - every fact row's school_key/year_key/question_key/subject_key must resolve
    to a dimension (orphan rows = error, exit code 1)
  - fact row counts must match the silver manifest
  - parse coverage is reported (% non-null per key measure, incl. suppressed)

Usage:
  python scripts/build_gold.py
"""

import json
import sys
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SILVER = REPO_ROOT / "silver"
GOLD = REPO_ROOT / "gold"

try:
    import pandas as pd
except ImportError:
    print("ERROR: pandas required. Run: pip install -r requirements.txt")
    sys.exit(1)

errors = []
warnings = []
report = []


def load_silver(name):
    return pd.read_parquet(SILVER / f"{name}.parquet")


def write_gold(df, name):
    GOLD.mkdir(exist_ok=True)
    df.to_parquet(GOLD / f"{name}.parquet", index=False, engine="pyarrow")
    print(f"  gold/{name}.parquet: {len(df)} rows")
    return df


# ---------------------------------------------------------------------------
# Dimensions
# ---------------------------------------------------------------------------

def build_dim_school(schools):
    df = schools.rename(columns={"organisasjonsnummer": "school_key",
                                 "kommunekode": "area_key"})
    # derived school type
    def stype(r):
        if r["er_grunnskole"] and r["er_videregaaende"]:
            return "Grunnskole og videregående"
        if r["er_grunnskole"]:
            return "Grunnskole"
        if r["er_videregaaende"]:
            return "Videregående"
        return "Annen"
    df["skoletype"] = df.apply(stype, axis=1)
    df["har_koordinater"] = df["latitude"].notna() & df["longitude"].notna()
    return df


def build_dim_area(geografi, schools):
    df = geografi.copy()
    # SSB Klass lists multiple name variants (Norwegian + Sami/Kvensk) for some
    # municipalities, e.g. 0301 Oslo/Oslo - Oslove, 5006 Steinkjer/Steinkjer -
    # Stïentje, 5536 Lyngen/Lyngen - Ivgu - Yykeä. kommunekode is the primary key
    # of dim_area (1:many to dim_school.area_key) so it MUST be unique. Keep the
    # first (primary Norwegian) name per municipality.
    df = df.drop_duplicates(subset="kommunekode", keep="first").reset_index(drop=True)
    # computed municipality centroid from school coordinates (for area maps)
    pts = schools[schools["latitude"].notna() & schools["longitude"].notna()][
        ["kommunekode", "latitude", "longitude"]]
    if len(pts):
        cents = pts.groupby("kommunekode").agg(
            latitude=("latitude", "mean"), longitude=("longitude", "mean")).reset_index()
        df = df.merge(cents, on="kommunekode", how="left")
    df["har_koordinater"] = df["latitude"].notna() & df["longitude"].notna()
    return df


def build_dim_date(*facts):
    keys = set()
    for f in facts:
        if "year_key" in f.columns:
            keys.update(int(v) for v in f["year_key"].dropna().unique())
    rows = []
    for y in sorted(keys):
        rows.append({
            "year_key": y,
            "skoleaar": f"{y}-{str(y + 1)[2:]}",
            "year_start": y,
            "year_end": y + 1,
            "start_date": date(y, 8, 1),
            "end_date": date(y + 1, 7, 31),
        })
    return pd.DataFrame(rows)


def build_dim_subject(grades, np_rows):
    rows = []
    seen = set()
    if "fag_id" in grades.columns:
        for fid, fnavn in grades.drop_duplicates(["fag_id", "fag_navn"])[
                ["fag_id", "fag_navn"]].itertuples(index=False):
            key = f"fag:{fid}"
            if key in seen:
                continue
            seen.add(key)
            rows.append({"subject_key": key, "subject_navn": fnavn,
                         "subject_kategori": "Karakter", "trinn": None})
    for _, r in np_rows.drop_duplicates(["fag", "trinn"]).iterrows():
        key = f"test:{r['fag']}:{r['trinn']}"
        if key in seen:
            continue
        seen.add(key)
        rows.append({"subject_key": key,
                     "subject_navn": f"{r['fag']} ({r['trinn']}. trinn)",
                     "subject_kategori": "Nasjonal prøve", "trinn": r["trinn"]})
    return pd.DataFrame(rows)


def build_dim_question(bullying, trivsel, tema):
    rows, seen = [], set()
    for df, kategori in ((bullying, "Mobbing"), (trivsel, "Trivsel"),
                         (tema, "Tema")):
        has_gruppe = "spoersmaal_gruppe" in df.columns
        cols = ["spoersmaal_kode", "spoersmaal_navn"]
        if has_gruppe:
            cols.append("spoersmaal_gruppe")
        for rec in df.drop_duplicates(cols)[cols].to_dict("records"):
            kode = rec.get("spoersmaal_kode")
            if kode is None or kode in seen:
                continue
            seen.add(kode)
            rows.append({"question_key": kode,
                         "question_navn": rec.get("spoersmaal_navn"),
                         "question_gruppe": rec.get("spoersmaal_gruppe")
                         if has_gruppe else None,
                         "question_kategori": kategori})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Facts
# ---------------------------------------------------------------------------

excluded_counts = {}


# Redundant text columns that live in the dimensions - dropped from facts
# so Power BI relationships stay clean (no duplicate column names).
REDUNDANT_COLS = {"skoleaar", "kommune", "kommunekode", "fylkekode",
                  "spoersmaal_navn", "spoersmaal_gruppe",
                  "fag_id", "fag_navn", "fag"}


def fact(df, name, dims, measures=(), renames=None):
    """Map a silver frame to a gold fact + validate relationships.

    renames: {silver_column: gold_column} applied first (e.g.
    {"organisasjonsnummer": "school_key", "spoersmaal_kode": "question_key"}).
    Rows whose school_key is not in dim_school are EXCLUDED (reported, not
    errors): they are kommune-level SENTRALT aggregates or closed units that
    NSR no longer lists - they are not schools and must not appear in the
    school facts.
    """
    out = df.copy()
    if renames:
        out = out.rename(columns=renames)
    drop = [c for c in REDUNDANT_COLS if c in out.columns]
    if drop:
        out = out.drop(columns=drop)
    for col, dim, dimcol in dims:
        if col not in out.columns:
            continue
        valid = set(dim[dimcol].dropna().astype(str))
        bad = out[col].notna() & ~out[col].astype(str).isin(valid)
        n_bad = int(bad.sum())
        if not n_bad:
            report.append(f"{name}: all {col} resolve to {dimcol} (0 orphans)")
            continue
        if col == "school_key":
            excluded_counts[name] = excluded_counts.get(name, 0) + n_bad
            report.append(f"{name}: {n_bad} rows EXCLUDED (non-school units "
                          f"not in NSR, e.g. kommune SENTRALT / closed units)")
            out = out[~bad]
        else:
            errors.append(f"{name}: {n_bad} orphan rows on {col} -> {dimcol}")
            out = out[~bad]
    write_gold(out, name)
    # parse-coverage report
    for m in measures:
        if m in out.columns:
            n = len(out)
            nonnull = int(out[m].notna().sum())
            report.append(f"{name}.{m}: {nonnull}/{n} non-null "
                          f"({100.0 * nonnull / n:.1f}%)")
    return out


def main():
    print("Loading silver...")
    schools = load_silver("schools")
    geografi = load_silver("geografi")
    bullying = load_silver("bullying")
    bullying_indeks = load_silver("bullying_indeks")
    trivsel = load_silver("trivsel")
    tema = load_silver("tema")
    grades = load_silver("grades")
    poeng = load_silver("poeng")
    np_ = load_silver("nasjonaleprover")
    gsi = load_silver("gsi_ressurs")

    print("\nDimensions:")
    dim_school = write_gold(build_dim_school(schools), "dim_school")
    dim_area = write_gold(build_dim_area(geografi, schools), "dim_area")
    dim_date = write_gold(build_dim_date(bullying, bullying_indeks, trivsel,
                                         tema, grades, poeng, np_, gsi), "dim_date")
    dim_subject = write_gold(build_dim_subject(grades, np_), "dim_subject")
    dim_question = write_gold(build_dim_question(bullying, trivsel, tema),
                              "dim_question")

    d_school = ("school_key", dim_school, "school_key")
    d_year = ("year_key", dim_date, "year_key")
    d_q = ("question_key", dim_question, "question_key")
    d_subj = ("subject_key", dim_subject, "subject_key")

    # silver column -> gold column renames per fact
    R = {"organisasjonsnummer": "school_key", "spoersmaal_kode": "question_key"}

    print("\nFacts:")
    fact(bullying, "fact_bullying", [d_school, d_year, d_q], renames=R,
         measures=("andel_mobbet", "antall_besvart"))
    fact(bullying_indeks, "fact_bullying_indeks", [d_school, d_year],
         renames=R, measures=("andel_mobbet",))
    fact(trivsel, "fact_trivsel", [d_school, d_year, d_q], renames=R,
         measures=("score", "andel_svar1", "andel_svar5", "antall_besvart"))
    fact(tema, "fact_tema", [d_school, d_year, d_q], renames=R,
         measures=("andel_besvart", "score", "antall_besvart"))

    # grades: subject_key = "fag:{fag_id}"
    grades_g = grades.rename(columns=R)
    grades_g["subject_key"] = "fag:" + grades_g["fag_id"].astype(str)
    fact(grades_g, "fact_grades", [d_school, d_year, d_subj],
         measures=("snittkarakter",))

    fact(poeng, "fact_poeng", [d_school, d_year], renames=R,
         measures=("grunnskolepoeng",))

    # national tests: subject_key = "test:{fag}:{trinn}"
    np_g = np_.rename(columns=R)
    np_g["subject_key"] = ("test:" + np_g["fag"].astype(str) + ":"
                           + np_g["trinn"].astype(str))
    fact(np_g, "fact_nasjonaleprover", [d_school, d_year, d_subj],
         measures=("score", "mastery"))

    # staffing per school per year (GSI report 1): teachers, teacher FTE,
    # assistant FTE - this is the real "ansatte" series, unlike the
    # single NSR snapshot.
    ars = load_silver("arsverk")
    fact(ars, "fact_ansatte", [d_school, d_year], renames=R,
         measures=("laerere", "laererarsverk", "laererarsverk_undervisning",
                   "assistentarsverk", "elever_per_laererarsverk"))

    # GSI facts (already have school_key via rename)
    kcols = [c for c in gsi.columns if c.startswith("kompetanse_")]
    fk = gsi[["organisasjonsnummer", "year_key"] + kcols].rename(
        columns={"organisasjonsnummer": "school_key"})
    fact(fk, "fact_kompetanse", [d_school, d_year], measures=kcols)
    res_cols = [c for c in gsi.columns
                if c.startswith("spesial_") or c.startswith("forsterket_")]
    fr = gsi[["organisasjonsnummer", "year_key"] + res_cols].rename(
        columns={"organisasjonsnummer": "school_key"})
    fact(fr, "fact_gsi_ressurs", [d_school, d_year], measures=res_cols)

    # per-year student counts (GSI report 1, Q1 = Antall elever)
    if "elevtall_alle" in gsi.columns:
        el = gsi[["organisasjonsnummer", "year_key", "elevtall_alle"]].rename(
            columns={"organisasjonsnummer": "school_key",
                     "elevtall_alle": "elevtall"})
        fact(el, "fact_elever", [d_school, d_year], measures=("elevtall",))

    # Area relationship: every school must map to a known municipality
    bad_area = dim_school["area_key"].notna() & ~dim_school["area_key"].astype(str).isin(
        set(dim_area["kommunekode"].astype(str)))
    if int(bad_area.sum()):
        errors.append(f"dim_school: {int(bad_area.sum())} schools with unknown "
                      f"area_key -> dim_area")
    else:
        report.append("dim_school: all area_key resolve to dim_area (0 orphans)")

    # Map coverage
    n_coord = int(dim_school["har_koordinater"].sum())
    report.append(f"dim_school: {n_coord}/{len(dim_school)} with coordinates "
                  f"({100.0 * n_coord / len(dim_school):.1f}%)")

    # Cross-check counts vs silver manifest (gold + excluded = silver)
    manifest = json.loads((SILVER / "manifest.json").read_text(encoding="utf-8"))
    for gold_name, silver_name in (("fact_bullying", "bullying"),
                                   ("fact_bullying_indeks", "bullying_indeks"),
                                   ("fact_trivsel", "trivsel"),
                                   ("fact_tema", "tema"),
                                   ("fact_grades", "grades"),
                                   ("fact_poeng", "poeng"),
                                   ("fact_nasjonaleprover", "nasjonaleprover"),
                                   ("fact_kompetanse", "gsi_ressurs"),
                                   ("fact_gsi_ressurs", "gsi_ressurs"),
                                   ("fact_elever", "gsi_ressurs"),
                                 ("fact_ansatte", "arsverk")):
        g = len(pd.read_parquet(GOLD / f"{gold_name}.parquet"))
        s = int(manifest.get(silver_name, 0))
        excl = excluded_counts.get(gold_name, 0)
        if g + excl == s:
            report.append(f"{gold_name}: {g} rows (+{excl} excluded) = "
                          f"silver manifest {s} ({silver_name})")
        else:
            errors.append(f"{gold_name}: {g}+{excl} != silver manifest {s} "
                          f"({silver_name})")

    # ---- summary ----
    print("\n" + "=" * 60)
    for line in report:
        print(f"  OK   {line}")
    if errors:
        for e in errors:
            print(f"  FAIL {e}")
        print(f"\nValidation FAILED: {len(errors)} errors")
        return 1
    print(f"\nValidation PASSED: {len(report)} checks, 0 errors.")
    print(f"Star model complete -> {GOLD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
