#!/usr/bin/env python3
"""
Export the gold star model to compact CSV files for Power BI.

The PBIP project at PowerBI/ reads these files (comma-separated, UTF-8, dot
decimals). This keeps the demo file-based - no database, no server.

Output (PowerBI/data/):
  Skoler.csv            school dimension (map-ready lat/long)
  Kommuner.csv          municipality dimension (+ centroids)
  Dato.csv              school-year dimension
  Fag.csv               subject dimension
  Sporsmal.csv          curated Elevundersøkelsen questions
  Karakterer.csv        average grades (school x year x gradetype x subject)
  Grunnskolepoeng.csv   average grunnskolepoeng
  NasjonaleProver.csv   national test scores
  Elevtall.csv          per-year student counts
  Mobbetall.csv         bullying (3 questions + composite) - curated
  Trivselstall.csv      wellbeing (composite + question) - curated

Curated question set (deliberately small - a dashboard does not need 1000
questions):
  Mobbing: EUSpoersmaal_Q11811 (av elever), Q11816 (digitalt), Q11824 (av
  voksne) + EUIndeks_1398 (sammensatt "Mobbing på skolen").
  Trivsel: EUIndeks_1379 (sammensatt), EUSpoersmaal_Q6832 (Trives du på
  skolen?).
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
GOLD = REPO_ROOT / "gold"
DATA = REPO_ROOT / "PowerBI" / "data"

try:
    import pandas as pd
except ImportError:
    print("ERROR: pandas required. Run: pip install -r requirements.txt")
    sys.exit(1)

MOBBING_QUESTIONS = ["EUSpoersmaal_Q11811", "EUSpoersmaal_Q11816",
                     "EUSpoersmaal_Q11824"]
TRIVSEL_QUESTIONS = ["EUIndeks_1379", "EUSpoersmaal_Q6832"]

QUESTION_RENAMES = {
    "EUIndeks_1398": "Mobbing på skolen (sammensatt)",
}


def g(name):
    return pd.read_parquet(GOLD / f"{name}.parquet")


def clean_str(s):
    """Strip surrounding whitespace (NSR names carry trailing spaces)."""
    return s.astype(str).str.strip() if s.dtype == object else s


def write(df, name):
    path = DATA / f"{name}.csv"
    df.to_csv(path, index=False, sep=",", encoding="utf-8",
              lineterminator="\n")
    print(f"  {name}.csv: {len(df)} rows x {len(df.columns)} cols")


# The report covers grunnskole only: barneskole (1-7), ungdomsskole (8-10),
# combined 1-10 schools and special schools that teach grunnskole. Pure
# upper-secondary (videregående) and combined grunnskole+VGS units are out of
# scope - the user wants the dataset concentrated on the two normal
# grunnskole types, and special schools belong to them when they are primary.
GRUNNSKOLE_KATEGORIER = ("Barneskole 1-7", "Ungdomsskole 8-10",
                         "Kombinert 1-10", "Spesialskole")


def keep(df, kept_keys):
    """Restrict a fact to the in-scope schools."""
    if "school_key" not in df.columns:
        return df
    return df[df["school_key"].isin(kept_keys)]


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    print("Exporting gold -> PowerBI/data CSVs...")

    # ---- dimensions ----
    school = g("dim_school")

    # ---- school level (barneskole / ungdomsskole / kombinert) ----
    # skoletype alone only says "Grunnskole" for both 1-7 and 8-10 schools.
    # Derive the level from which trinn actually report data:
    #   trinn 1-7  -> barneskole,  trinn 8-10 -> ungdomsskole
    # (Elevundersokelsen trinn 5-10, nasjonale prover 5/8/9, 10th grade
    #  grades, and GSI teacher counts per trinn group).
    trinn_frames = [g("fact_bullying")[["school_key", "trinn"]],
                    g("fact_nasjonaleprover")[["school_key", "trinn"]]]
    try:
        trinn_frames.append(g("fact_trivsel")[["school_key", "trinn"]])
    except Exception:
        pass
    trinn = pd.concat(trinn_frames, ignore_index=True).dropna()
    trinn["trinn"] = pd.to_numeric(trinn["trinn"], errors="coerce")
    has_barn = set(trinn.loc[trinn["trinn"].between(1, 7), "school_key"])
    has_ungdom = set(trinn.loc[trinn["trinn"].between(8, 10), "school_key"])
    has_ungdom |= set(g("fact_grades")["school_key"])
    komp = g("fact_kompetanse")
    for col in ("kompetanse_tg1_4", "kompetanse_tg5_7"):
        if col in komp:
            has_barn |= set(komp.loc[komp[col].fillna(0) > 0, "school_key"])
    if "kompetanse_tg8_10" in komp:
        has_ungdom |= set(komp.loc[komp["kompetanse_tg8_10"].fillna(0) > 0,
                          "school_key"])

    def level(row):
        # Any unit flagged as upper-secondary is out of scope, even when it
        # also teaches grunnskole (a VGS campus with a grunnskole department).
        if row["er_videregaaende"]:
            return "Videregående"
        if row["er_spesialskole"]:
            return "Spesialskole"
        if row["er_videregaaende"] and row["er_grunnskole"]:
            return "Grunnskole + VGS"
        if row["er_videregaaende"]:
            return "Videregående"
        key = row["school_key"]
        barn = key in has_barn
        ungdom = key in has_ungdom
        if barn and ungdom:
            return "Kombinert 1-10"
        if ungdom:
            return "Ungdomsskole 8-10"
        if barn:
            return "Barneskole 1-7"
        return "Grunnskole (ukjent trinn)"

    school = school.copy()
    school["skolekategori"] = school.apply(level, axis=1)

    # ---- scope: grunnskole only ----
    before = len(school)
    excluded = school[~school["skolekategori"].isin(GRUNNSKOLE_KATEGORIER)]
    school = school[school["skolekategori"].isin(GRUNNSKOLE_KATEGORIER)].copy()

    # second pass: some units carry "videregående" in their name while their
    # NSR flags say grunnskole (a VGS campus' grunnskole department). They are
    # private/administrative VGS units, so drop them too.
    by_name = school["navn"].astype(str).str.contains(
        r"videregående|vgs", case=False, na=False)
    if by_name.any():
        print("  dropped (VGS name):", school.loc[by_name, "navn"].tolist())
    school = school[~by_name].copy()

    print(f"  scope: grunnskole only -> {len(school)} of {before} units")
    print("  kept:", school["skolekategori"].value_counts().to_dict())
    print("  excluded:", excluded["skolekategori"].value_counts().to_dict())
    kept = set(school["school_key"])

    # 51 units (mostly upper-secondary) have no coordinates in NSR. Without a
    # fallback they are invisible on the map, so place them at the
    # municipality centroid and flag the source.
    school["koordinat_kilde"] = "skole"
    area = g("dim_area")
    cent = (area.sort_values("kommunekode")
                .drop_duplicates("kommunekode")
                .set_index("kommunekode")[["latitude", "longitude"]])
    miss = school["latitude"].isna() | school["longitude"].isna()
    if miss.any():
        school.loc[miss, "latitude"] = school.loc[miss, "area_key"].map(
            cent["latitude"])
        school.loc[miss, "longitude"] = school.loc[miss, "area_key"].map(
            cent["longitude"])
        school.loc[miss, "koordinat_kilde"] = "kommune-sentroid"
    print("  koordinat_kilde:", school["koordinat_kilde"].value_counts().to_dict())

    skoler = pd.DataFrame({
        "school_key": school["school_key"],
        "navn": clean_str(school["navn"]),
        "skoletype": school["skoletype"],
        "skolekategori": school["skolekategori"],
        "fylkesnavn": school["fylkesnavn"],
        "kommunekode": school["area_key"],
        "kommunenavn": school["kommunenavn"],
        "adresse": clean_str(school["adresse"]),
        "postnummer": school["postnummer"],
        "poststed": clean_str(school["poststed"]),
        "latitude": school["latitude"].round(6),
        "longitude": school["longitude"].round(6),
        "elevtall": school["elevtall"],
        "antall_ansatte": school["antall_ansatte"],
        "koordinat_kilde": school["koordinat_kilde"],
    })
    write(skoler, "Skoler")

    area = g("dim_area")
    komm = area[area["fylkeskode"].isin(["03", "32"])][
        ["kommunekode", "kommunenavn", "fylkeskode", "fylkesnavn",
         "latitude", "longitude"]].copy()
    komm["kommunenavn"] = clean_str(komm["kommunenavn"])
    komm["fylkesnavn"] = clean_str(komm["fylkesnavn"])
    # normalise the parallel-name variants (SSB lists "Oslo - Oslove" etc.)
    komm["kommunenavn"] = komm["kommunenavn"].str.split(" - ").str[0]
    komm["fylkesnavn"] = komm["fylkesnavn"].str.split(" - ").str[0]
    write(komm, "Kommuner")

    date = g("dim_date")
    dato = date[["year_key", "skoleaar", "start_date", "end_date"]].copy()
    dato["start_date"] = pd.to_datetime(dato["start_date"]).dt.strftime("%Y-%m-%d")
    dato["end_date"] = pd.to_datetime(dato["end_date"]).dt.strftime("%Y-%m-%d")
    write(dato, "Dato")

    subj = g("dim_subject")
    # ONE subject dimension: grade subjects + national-test subjects
    # (Regning/Lesing/Engelsk at trinn 5/8/9). "subject_kategori" tells them
    # apart. Subjects with no data left in the grunnskole scope are dropped so
    # the slicer never offers an empty selection.
    fag = subj[["subject_key", "subject_navn", "subject_kategori", "trinn"]].copy()
    fag["subject_navn"] = clean_str(fag["subject_navn"])
    # explicit test-family column for the national tests - lets DAX do a plain
    # equality filter instead of matching on the display name
    def test_family(name):
        for fam in ("Regning", "Lesing", "Engelsk"):
            if fam.lower() in str(name).lower():
                return fam
        return ""
    fag["test_fag"] = fag["subject_navn"].map(test_family)
    used_subjects = (set(keep(g("fact_grades"), kept)["subject_key"])
                     | set(keep(g("fact_nasjonaleprover"), kept)["subject_key"]))
    unused = fag[~fag["subject_key"].isin(used_subjects)]
    if len(unused):
        print("  subjects without data (dropped):",
              unused["subject_navn"].tolist())
    fag = fag[fag["subject_key"].isin(used_subjects)]
    fag = fag[["subject_key", "subject_navn", "subject_kategori",
                "trinn", "test_fag"]]
    write(fag, "Fag")

    q = g("dim_question")
    sp = q[["question_key", "question_navn", "question_gruppe",
            "question_kategori"]].copy()
    sp["question_navn"] = sp["question_navn"].str.strip()
    for k, v in QUESTION_RENAMES.items():
        sp.loc[sp["question_key"] == k, "question_navn"] = v
    write(sp, "Sporsmal")

    # ---- facts ----
    grades = g("fact_grades")
    karakterer = grades[["school_key", "year_key", "gradetype", "subject_key",
                         "snittkarakter"]].copy()
    karakterer["snittkarakter"] = karakterer["snittkarakter"].round(2)
    write(keep(karakterer, kept), "Karakterer")

    poeng = g("fact_poeng")
    poeng = poeng[["school_key", "year_key", "grunnskolepoeng"]].copy()
    poeng["grunnskolepoeng"] = poeng["grunnskolepoeng"].round(1)
    write(keep(poeng, kept), "Grunnskolepoeng")

    np_ = g("fact_nasjonaleprover")
    # "mastery" is NOT published: the API returns it positionally without
    # headers, the values run 1.0-8.4 for a 1-5 level scale (58 rows out of
    # range), and no visual uses it. Only the validated "score" column goes out.
    np_ = np_[["school_key", "year_key", "subject_key", "trinn", "score"]].copy()
    np_["score"] = np_["score"].round(1)
    write(keep(np_, kept), "NasjonaleProver")

    elever = g("fact_elever")
    elever = elever[["school_key", "year_key", "elevtall"]].copy()
    # special education and "forsterket norsk" come from the same GSI report,
    # so they join 1:1 on school x year. Having them in the same table lets
    # Power BI compute shares (spesial / elevtall) without a bridge.
    ress = g("fact_gsi_ressurs")[
        ["school_key", "year_key", "spesial_alle", "forsterket_alle"]]
    ress = ress.rename(columns={"spesial_alle": "spesial",
                                "forsterket_alle": "forsterket"})
    elever = elever.merge(ress, on=["school_key", "year_key"], how="left")
    write(keep(elever, kept), "Elevtall")

    # staffing per school per year (GSI): teachers, teacher FTE, assistant FTE
    ans = g("fact_ansatte")
    # NOTE: Udir's own "elever_per_laererarsverk" is NOT exported - it is
    # coarse (235 of 445 schools = 16.0) and inconsistent with elevtall/FTE.
    # The ratio is computed in DAX from elever and teaching FTE instead.
    ans_cols = ["laerere", "laererarsverk", "laererarsverk_undervisning",
                "assistentarsverk"]
    ans = ans[["school_key", "year_key"] + ans_cols].copy()
    for c in ans_cols:
        ans[c] = ans[c].round(1)
    write(keep(ans, kept), "Ansatte")

    mob = g("fact_bullying")
    mob = mob[mob["question_key"].isin(MOBBING_QUESTIONS)]
    mob = mob[["school_key", "year_key", "trinn", "question_key",
               "andel_mobbet", "antall_besvart"]].copy()
    comp = g("fact_bullying_indeks")
    comp = comp.assign(question_key="EUIndeks_1398")[
        ["school_key", "year_key", "trinn", "question_key", "andel_mobbet",
         "antall_besvart"]].copy()
    mob = pd.concat([mob, comp], ignore_index=True)
    mob["andel_mobbet"] = mob["andel_mobbet"].round(2)
    write(keep(mob, kept), "Mobbetall")

    triv = g("fact_trivsel")
    triv = triv[triv["question_key"].isin(TRIVSEL_QUESTIONS)][
        ["school_key", "year_key", "trinn", "question_key", "score",
         "andel_svar1", "andel_svar2", "andel_svar3", "andel_svar4",
         "andel_svar5"]].copy()
    for c in ["score", "andel_svar1", "andel_svar2", "andel_svar3",
              "andel_svar4", "andel_svar5"]:
        triv[c] = triv[c].round(2)
    write(keep(triv, kept), "Trivselstall")

    # ---- data folder README ----
    readme = DATA / "README.md"
    readme.write_text(
        "# PowerBI/data - CSV extract of the OsloSchools gold star model\n\n"
        "Comma-separated, UTF-8, dot decimals. One folder = one report bundle;\n"
        "the semantic model at `../Report.SemanticModel` imports these files.\n\n"
        "| File | Grain |\n"
        "|------|-------|\n"
        "| Skoler.csv | one row per school (lat/long for the map) |\n"
        "| Kommuner.csv | Oslo + Akershus municipalities with centroids |\n"
        "| Dato.csv | school years 2020-21 .. 2025-26 |\n"
        "| Fag.csv | grade subjects + national-test subjects |\n"
        "| Sporsmal.csv | curated Elevundersøkelsen questions |\n"
        "| Karakterer.csv | school x year x gradetype x subject (snittkarakter) |\n"
        "| Grunnskolepoeng.csv | school x year (grunnskolepoeng) |\n"
        "| NasjonaleProver.csv | school x year x subject x trinn (score, mastery) |\n"
        "| Elevtall.csv | school x year (number of students) |\n"
        "| Mobbetall.csv | mobbing questions + composite (andel_mobbet) |\n"
        "| Trivselstall.csv | wellbeing composite + question (score, andel_svar1-5) |\n",
        encoding="utf-8")
    print(f"\nDone -> {DATA}")


if __name__ == "__main__":
    sys.exit(main())
