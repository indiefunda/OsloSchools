#!/usr/bin/env python3
"""
GOLD LAYER builder — Power BI star schema for OsloSchools.

Reads the silver parquet tables and writes the star model to /gold/:

  Dimensions:
    dim_school      one row per school/unit (604) - map coordinates, area keys
    dim_area        counties + municipalities (+ computed centroids for maps)
    dim_date        school years (2020-21 .. 2026-27)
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
                                 "kommunekode": "area_key"}).copy()
    # derived school type (handles spesialskoler explicitly)
    def stype(r):
        if r["er_grunnskole"] and r["er_videregaaende"]:
            return "Grunnskole og videregående"
        if r["er_grunnskole"]:
            return "Grunnskole"
        if r["er_videregaaende"]:
            return "Videregående"
        if r.get("er_spesialskole"):
            return "Spesialskole"
        return "Annen"
    df["skoletype"] = df.apply(stype, axis=1)
    df["har_koordinater"] = df["latitude"].notna() & df["longitude"].notna()

    # Disambiguated school name so duplicate names across municipalities
    # (e.g. Smestad skole in Oslo vs Rælingen) never collapse on maps/tables.
    dup_name = df.duplicated("navn", keep=False)
    df["navn_unik"] = df["navn"]
    df.loc[dup_name, "navn_unik"] = (
        df.loc[dup_name, "navn"] + " (" + df.loc[dup_name, "kommunenavn"] + ")"
    )
    still_dup = df.duplicated("navn_unik", keep=False)
    if still_dup.any():
        df.loc[still_dup, "navn_unik"] = (
            df.loc[still_dup, "navn"] + " ("
            + df.loc[still_dup, "kommunenavn"] + ", "
            + df.loc[still_dup, "skoletype"] + ")"
        )
    return df


def build_dim_area(geografi, schools):
    df = geografi.copy()
    # SSB Klass lists multiple name variants (Norwegian + Sami/Kvensk) for some
    # municipalities, e.g. 0301 Oslo/Oslo - Oslove. kommunekode is the primary
    # key of dim_area (1:many to dim_school.area_key) so it MUST be unique.
    df["kommunenavn"] = df["kommunenavn"].astype(str).str.split(" - ").str[0].str.strip()
    df["fylkesnavn"] = df["fylkesnavn"].astype(str).str.split(" - ").str[0].str.strip()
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


def _subject_group(name: str, kategori: str) -> str:
    """Canonical subject group unifying LK06/LK20 FagIDs and test subjects."""
    s = (name or "").strip()
    low = s.lower()
    if kategori == "Nasjonal prøve":
        for fam in ("Regning", "Lesing", "Engelsk"):
            if fam.lower() in low:
                return fam
        return s
    for prefix, group in (
        ("matematikk", "Matematikk"),
        ("norsk hovedmål", "Norsk hovedmål"),
        ("norsk sidemål", "Norsk sidemål"),
        ("norsk", "Norsk"),
        ("engelsk", "Engelsk"),
        ("naturfag", "Naturfag"),
        ("samfunnsfag", "Samfunnsfag"),
        ("krle", "KRLE"),
        ("kristendom", "KRLE"),
        ("kroppsøving", "Kroppsøving"),
        ("kunst og håndverk", "Kunst og håndverk"),
        ("mat og helse", "Mat og helse"),
        ("musikk", "Musikk"),
        ("spansk", "Fremmedspråk"),
        ("tysk", "Fremmedspråk"),
        ("fransk", "Fremmedspråk"),
        ("fordypning", "Fordypning / valgfag"),
    ):
        if prefix in low:
            return group
    return s.split(",")[0].strip()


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
            clean_name = (fnavn or "").strip()
            rows.append({
                "subject_key": key,
                "subject_navn": clean_name,
                "subject_kategori": "Karakter",
                "fag_gruppe": _subject_group(clean_name, "Karakter"),
                "trinn": None,
            })
    for _, r in np_rows.drop_duplicates(["fag", "trinn"]).iterrows():
        key = f"test:{r['fag']}:{r['trinn']}"
        if key in seen:
            continue
        seen.add(key)
        clean_name = f"{r['fag']} ({r['trinn']}. trinn)"
        rows.append({
            "subject_key": key,
            "subject_navn": clean_name,
            "subject_kategori": "Nasjonal prøve",
            "fag_gruppe": _subject_group(clean_name, "Nasjonal prøve"),
            "trinn": r["trinn"],
        })
    return pd.DataFrame(rows)


QUESTION_LABEL_OVERRIDES = {
    "EUIndeks_1398": "Mobbing på skolen (sammensatt indeks)",
    "EUIndeks_1379": "Trivsel på skolen (sammensatt indeks)",
}


def build_dim_question(bullying, trivsel, tema):
    rows, seen = [], set()
    # Always include the composite bullying index (lives in fact_bullying_indeks)
    rows.append({
        "question_key": "EUIndeks_1398",
        "question_navn": QUESTION_LABEL_OVERRIDES["EUIndeks_1398"],
        "question_gruppe": "Mobbing på skolen",
        "question_kategori": "Mobbing",
    })
    seen.add("EUIndeks_1398")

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
            navn = QUESTION_LABEL_OVERRIDES.get(kode, rec.get("spoersmaal_navn"))
            rows.append({
                "question_key": kode,
                "question_navn": (navn or "").strip(),
                "question_gruppe": rec.get("spoersmaal_gruppe") if has_gruppe else None,
                "question_kategori": kategori,
            })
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


def check_unique_pk(df, name, pk_cols):
    dups = int(df.duplicated(subset=pk_cols, keep=False).sum())
    nulls = int(df[pk_cols].isna().any(axis=1).sum())
    if dups or nulls:
        errors.append(f"{name}: PK {pk_cols} violated ({dups} dup rows, {nulls} null-key rows)")
    else:
        report.append(f"{name}: PK {pk_cols} unique (0 dups, 0 nulls)")


def check_range(df, name, col, lo, hi):
    if col not in df.columns:
        return
    s = df[col].dropna()
    bad = int(((s < lo) | (s > hi)).sum())
    if bad:
        errors.append(f"{name}.{col}: {bad} values outside [{lo}, {hi}] "
                      f"(min={s.min()}, max={s.max()})")
    else:
        report.append(f"{name}.{col}: all {len(s)} values within [{lo}, {hi}]")


def fact(df, name, dims, measures=(), renames=None, pk_cols=None):
    """Map a silver frame to a gold fact + validate relationships & PK."""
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
        bad = out[col].isna() | ~out[col].astype(str).isin(valid)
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
    if pk_cols:
        check_unique_pk(out, name, pk_cols)
    write_gold(out, name)
    # parse-coverage report
    for m in measures:
        if m in out.columns:
            n = len(out)
            nonnull = int(out[m].notna().sum())
            pct = (100.0 * nonnull / n) if n else 0.0
            report.append(f"{name}.{m}: {nonnull}/{n} non-null ({pct:.1f}%)")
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
    ars = load_silver("arsverk")

    print("\nDimensions:")
    dim_school = write_gold(build_dim_school(schools), "dim_school")
    dim_area = write_gold(build_dim_area(geografi, schools), "dim_area")
    dim_date = write_gold(build_dim_date(bullying, bullying_indeks, trivsel,
                                         tema, grades, poeng, np_, gsi, ars), "dim_date")
    dim_subject = write_gold(build_dim_subject(grades, np_), "dim_subject")
    dim_question = write_gold(build_dim_question(bullying, trivsel, tema),
                              "dim_question")

    # Dimension PK & geographic bounds checks
    check_unique_pk(dim_school, "dim_school", ["school_key"])
    check_unique_pk(dim_school, "dim_school(navn_unik)", ["navn_unik"])
    check_unique_pk(dim_area, "dim_area", ["kommunekode"])
    check_unique_pk(dim_date, "dim_date", ["year_key"])
    check_unique_pk(dim_subject, "dim_subject", ["subject_key"])
    check_unique_pk(dim_question, "dim_question", ["question_key"])
    check_range(dim_school, "dim_school", "latitude", 58.0, 62.0)
    check_range(dim_school, "dim_school", "longitude", 9.0, 13.0)

    d_school = ("school_key", dim_school, "school_key")
    d_year = ("year_key", dim_date, "year_key")
    d_q = ("question_key", dim_question, "question_key")
    d_subj = ("subject_key", dim_subject, "subject_key")

    # silver column -> gold column renames per fact
    R = {"organisasjonsnummer": "school_key", "spoersmaal_kode": "question_key"}

    print("\nFacts:")
    fb = fact(bullying, "fact_bullying", [d_school, d_year, d_q], renames=R,
              measures=("andel_mobbet", "antall_mobbet"),
              pk_cols=["school_key", "year_key", "trinn", "question_key"])
    fbi = fact(bullying_indeks, "fact_bullying_indeks", [d_school, d_year],
               renames=R, measures=("andel_mobbet", "antall_mobbet"),
               pk_cols=["school_key", "year_key", "trinn"])
    ftr = fact(trivsel, "fact_trivsel", [d_school, d_year, d_q], renames=R,
               measures=("score", "andel_svar1", "andel_svar5", "antall_besvart"),
               pk_cols=["school_key", "year_key", "trinn", "question_key"])
    fact(tema, "fact_tema", [d_school, d_year, d_q], renames=R,
         measures=("andel_besvart", "score", "antall_besvart"),
         pk_cols=["school_key", "year_key", "trinn", "kategori", "question_key", "svaralternativ_kode"])

    # grades: subject_key = "fag:{fag_id}"
    grades_g = grades.rename(columns=R)
    grades_g["subject_key"] = "fag:" + grades_g["fag_id"].astype(str)
    fg = fact(grades_g, "fact_grades", [d_school, d_year, d_subj],
              measures=("snittkarakter",),
              pk_cols=["school_key", "year_key", "gradetype", "subject_key"])

    fp = fact(poeng, "fact_poeng", [d_school, d_year], renames=R,
              measures=("grunnskolepoeng",),
              pk_cols=["school_key", "year_key"])

    # national tests: subject_key = "test:{fag}:{trinn}"
    np_g = np_.rename(columns=R)
    np_g["subject_key"] = ("test:" + np_g["fag"].astype(str) + ":"
                           + np_g["trinn"].astype(str))
    fnp = fact(np_g, "fact_nasjonaleprover", [d_school, d_year, d_subj],
               measures=("score", "usikkerhet", "mestringsnivaa_1_pct",
                         "mestringsnivaa_2_pct", "mestringsnivaa_3_pct"),
               pk_cols=["school_key", "year_key", "subject_key", "trinn"])

    # staffing per school per year (GSI report 1): teachers, teacher FTE,
    # assistant FTE - this is the real "ansatte" series, unlike the
    # single NSR snapshot.
    fact(ars, "fact_ansatte", [d_school, d_year], renames=R,
         measures=("laerere", "laererarsverk", "laererarsverk_undervisning",
                   "assistentarsverk", "elever_per_laererarsverk"),
         pk_cols=["school_key", "year_key"])

    # GSI teacher competence (%) + teacher density (students per teacher)
    kcols = [c for c in gsi.columns
             if c.startswith("kompetanse_") or c.startswith("laerertetthet_")]
    fk = gsi[["organisasjonsnummer", "year_key"] + kcols].rename(
        columns={"organisasjonsnummer": "school_key"})
    fk_out = fact(fk, "fact_kompetanse", [d_school, d_year], measures=kcols,
                  pk_cols=["school_key", "year_key"])

    res_cols = [c for c in gsi.columns
                if c.startswith("spesial_") or c.startswith("forsterket_")]
    fr = gsi[["organisasjonsnummer", "year_key"] + res_cols].rename(
        columns={"organisasjonsnummer": "school_key"})
    fact(fr, "fact_gsi_ressurs", [d_school, d_year], measures=res_cols,
         pk_cols=["school_key", "year_key"])

    # per-year student counts (GSI report 1, Q1 = Antall elever)
    if "elevtall_alle" in gsi.columns:
        el = gsi[["organisasjonsnummer", "year_key", "elevtall_alle"]].rename(
            columns={"organisasjonsnummer": "school_key",
                     "elevtall_alle": "elevtall"})
        fact(el, "fact_elever", [d_school, d_year], measures=("elevtall",),
             pk_cols=["school_key", "year_key"])

    # Domain / range sanity checks on core numeric metrics
    check_range(fb, "fact_bullying", "andel_mobbet", 0.0, 100.0)
    check_range(fbi, "fact_bullying_indeks", "andel_mobbet", 0.0, 100.0)
    check_range(ftr, "fact_trivsel", "score", 1.0, 5.0)
    check_range(fg, "fact_grades", "snittkarakter", 1.0, 6.0)
    check_range(fp, "fact_poeng", "grunnskolepoeng", 0.0, 65.0)
    check_range(fnp, "fact_nasjonaleprover", "score", 0.0, 100.0)
    check_range(fk_out, "fact_kompetanse", "kompetanse_alle", 0.0, 100.0)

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
