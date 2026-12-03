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
  Elevtall.csv          per-year student counts, spesialundervisning, forsterket norsk
  Ansatte.csv           per-year teacher & assistant FTEs (GSI årsverk)
  Kompetanse.csv        teacher competence % + student/teacher ratio per grade band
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
    """Strip surrounding whitespace (NSR names carry trailing spaces) while preserving nulls."""
    if pd.api.types.is_string_dtype(s) or s.dtype == object:
        return s.where(s.isna(), s.astype(str).str.strip())
    return s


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
    for col in ("laerertetthet_tg1_4", "laerertetthet_tg5_7",
                "kompetanse_tg1_4", "kompetanse_tg5_7"):
        if col in komp:
            has_barn |= set(komp.loc[komp[col].fillna(0) > 0, "school_key"])
    for col in ("laerertetthet_tg8_10", "kompetanse_tg8_10"):
        if col in komp:
            has_ungdom |= set(komp.loc[komp[col].fillna(0) > 0, "school_key"])

    def level(row):
        # Any unit flagged as upper-secondary is out of scope, even when it
        # also teaches grunnskole (a VGS campus with a grunnskole department).
        if row["er_videregaaende"]:
            return "Videregående"
        if row["er_spesialskole"]:
            return "Spesialskole"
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

    # second pass: drop non-grunnskole / out-of-geography units whose NSR flags
    # still say grunnskole: VGS departments, adult education (voksenopplæring),
    # and Norwegian schools abroad registered to Oslo municipality (Kenya).
    by_name = school["navn"].astype(str).str.contains(
        r"videregående|vgs|voksenopplæring|skolen i kenya", case=False, na=False)
    if by_name.any():
        print("  dropped (non-grunnskole/abroad name):", school.loc[by_name, "navn"].tolist())
    school = school[~by_name].copy()

    print(f"  scope: grunnskole only -> {len(school)} of {before} units")
    print("  kept:", school["skolekategori"].value_counts().to_dict())
    print("  excluded:", excluded["skolekategori"].value_counts().to_dict())
    kept = set(school["school_key"])

    # Recompute navn_unik inside the grunnskole scope so only true in-scope
    # duplicates get a "(Kommune)" suffix.
    school["navn"] = clean_str(school["navn"])
    dup_name = school.duplicated("navn", keep=False)
    school["navn_unik"] = school["navn"]
    school.loc[dup_name, "navn_unik"] = (
        school.loc[dup_name, "navn"] + " (" + school.loc[dup_name, "kommunenavn"] + ")"
    )

    # Units without coordinates in NSR fall back to municipality centroid.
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

    def to_int64(series):
        """Convert numeric series to nullable Int64 so CSVs write '486' not '486.0'."""
        return pd.to_numeric(series, errors="coerce").round().astype("Int64")


    skoler = pd.DataFrame({
        "school_key": school["school_key"],
        "navn": school["navn"],
        "navn_unik": school["navn_unik"],
        "skoletype": school["skoletype"],
        "skolekategori": school["skolekategori"],
        "fylkesnavn": school["fylkesnavn"],
        "kommunekode": school["area_key"],
        "kommunenavn": school["kommunenavn"],
        "adresse": clean_str(school["adresse"]),
        "postnummer": school["postnummer"].fillna("").astype(str).str.strip().apply(
            lambda s: s.zfill(4) if s.isdigit() and len(s) <= 4 else s),
        "poststed": clean_str(school["poststed"]),
        "latitude": school["latitude"].round(6),
        "longitude": school["longitude"].round(6),
        "elevtall": to_int64(school["elevtall"]),
        "antall_ansatte": to_int64(school["antall_ansatte"]),
        "koordinat_kilde": school["koordinat_kilde"],
    })
    write(skoler, "Skoler")

    area = g("dim_area")
    komm = area[area["fylkeskode"].isin(["03", "32"])][
        ["kommunekode", "kommunenavn", "fylkeskode", "fylkesnavn",
         "latitude", "longitude"]].copy()
    komm["kommunenavn"] = clean_str(komm["kommunenavn"]).str.split(" - ").str[0]
    komm["fylkesnavn"] = clean_str(komm["fylkesnavn"]).str.split(" - ").str[0]
    komm = komm.drop_duplicates(subset="kommunekode", keep="first")
    write(komm, "Kommuner")

    date = g("dim_date")
    dato = date[["year_key", "skoleaar", "start_date", "end_date"]].copy()
    dato["start_date"] = pd.to_datetime(dato["start_date"]).dt.strftime("%Y-%m-%d")
    dato["end_date"] = pd.to_datetime(dato["end_date"]).dt.strftime("%Y-%m-%d")
    write(dato, "Dato")

    subj = g("dim_subject")
    fag = subj[["subject_key", "subject_navn", "subject_kategori",
                "fag_gruppe", "trinn"]].copy()
    fag["subject_navn"] = clean_str(fag["subject_navn"])
    fag["trinn"] = to_int64(fag["trinn"])
    # Populate test_fag ONLY for national tests (not grade subjects!)
    def test_family(row):
        if row["subject_kategori"] != "Nasjonal prøve":
            return ""
        name = str(row["subject_navn"]).lower()
        for fam in ("Regning", "Lesing", "Engelsk"):
            if fam.lower() in name:
                return fam
        return ""
    fag["test_fag"] = fag.apply(test_family, axis=1)
    used_subjects = (set(keep(g("fact_grades"), kept)["subject_key"])
                     | set(keep(g("fact_nasjonaleprover"), kept)["subject_key"]))
    unused = fag[~fag["subject_key"].isin(used_subjects)]
    if len(unused):
        print("  subjects without data (dropped):",
              unused["subject_navn"].tolist())
    fag = fag[fag["subject_key"].isin(used_subjects)]
    fag = fag[["subject_key", "subject_navn", "subject_kategori",
                "fag_gruppe", "trinn", "test_fag"]]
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
    # Official Udir metadata columns: score (Skalapoeng), usikkerhet (95% CI),
    # and 5th-grade mastery distributions (Mestringsnivaa 1-3 %) + participation.
    np_cols = ["school_key", "year_key", "subject_key", "trinn",
               "score", "usikkerhet", "elever_deltatt",
               "mestringsnivaa_1_pct", "mestringsnivaa_2_pct",
               "mestringsnivaa_3_pct", "fritatt_pct"]
    np_ = np_[np_cols].copy()
    np_["trinn"] = to_int64(np_["trinn"])
    np_["elever_deltatt"] = to_int64(np_["elever_deltatt"])
    for c in ("score", "usikkerhet", "mestringsnivaa_1_pct",
              "mestringsnivaa_2_pct", "mestringsnivaa_3_pct", "fritatt_pct"):
        np_[c] = np_[c].round(1)
    write(keep(np_, kept), "NasjonaleProver")

    elever = g("fact_elever")
    elever = elever[["school_key", "year_key", "elevtall"]].copy()
    elever["elevtall"] = to_int64(elever["elevtall"])
    ress = g("fact_gsi_ressurs")[
        ["school_key", "year_key", "spesial_alle", "forsterket_alle"]]
    ress = ress.rename(columns={"spesial_alle": "spesial",
                                "forsterket_alle": "forsterket"})
    elever = elever.merge(ress, on=["school_key", "year_key"], how="left")
    write(keep(elever, kept), "Elevtall")

    # staffing per school per year (GSI): teachers, teacher FTE, assistant FTE
    ans = g("fact_ansatte")
    ans_cols = ["laerere", "laererarsverk", "laererarsverk_undervisning",
                "assistentarsverk"]
    ans = ans[["school_key", "year_key"] + ans_cols].copy()
    for c in ans_cols:
        ans[c] = ans[c].round(1)
    write(keep(ans, kept), "Ansatte")

    # teacher competence (%) & official teacher density (laerernorm) from GSI
    komp_cols = ["kompetanse_alle", "laerertetthet_alle",
                 "laerertetthet_tg1_4", "laerertetthet_tg5_7",
                 "laerertetthet_tg8_10"]
    komp_out = komp[["school_key", "year_key"] + [c for c in komp_cols if c in komp.columns]].copy()
    for c in komp_cols:
        if c in komp_out.columns:
            # Cap extreme tiny-special-school division outliers (>100 students/teacher)
            # in laerertetthet as NULL so municipal/county averages are not distorted.
            if c.startswith("laerertetthet_"):
                komp_out.loc[(komp_out[c] <= 0) | (komp_out[c] > 60), c] = pd.NA
            komp_out[c] = komp_out[c].round(2)
    write(keep(komp_out, kept), "Kompetanse")

    mob = g("fact_bullying")
    mob = mob[mob["question_key"].isin(MOBBING_QUESTIONS)]
    mob = mob[["school_key", "year_key", "trinn", "question_key",
               "andel_mobbet", "antall_mobbet"]].copy()
    comp = g("fact_bullying_indeks")
    comp = comp.assign(question_key="EUIndeks_1398")[
        ["school_key", "year_key", "trinn", "question_key", "andel_mobbet",
         "antall_mobbet"]].copy()
    mob = pd.concat([mob, comp], ignore_index=True)
    mob["trinn"] = to_int64(mob["trinn"])
    mob["antall_mobbet"] = to_int64(mob["antall_mobbet"])
    mob["andel_mobbet"] = mob["andel_mobbet"].round(2)
    write(keep(mob, kept), "Mobbetall")

    triv = g("fact_trivsel")
    triv = triv[triv["question_key"].isin(TRIVSEL_QUESTIONS)][
        ["school_key", "year_key", "trinn", "question_key", "score",
         "andel_svar1", "andel_svar2", "andel_svar3", "andel_svar4",
         "andel_svar5", "antall_besvart"]].copy()
    triv["trinn"] = to_int64(triv["trinn"])
    triv["antall_besvart"] = to_int64(triv["antall_besvart"])
    for c in ["score", "andel_svar1", "andel_svar2", "andel_svar3",
              "andel_svar4", "andel_svar5"]:
        triv[c] = triv[c].round(2)
    write(keep(triv, kept), "Trivselstall")

    # Curated school-environment & safety deep-dive from fact_tema
    # (bullying types, perpetrator share, school safety/violence, reporting culture).
    tema = g("fact_tema")
    tema = tema[
        (tema["kategori"] != "vgo_mobbing")
        & (tema["question_key"] != "EUSpoersmaal_Q7099")  # legacy dup of Q11819
        & (tema["andel_besvart"].notna() | tema["score"].notna())
    ].copy()
    kat_labels = {
        "mobbing_utover": "Mobbing – utøver",
        "mobbing_typer": "Mobbing – typer",
        "vold": "Trygt miljø – vold",
        "mobbing_sierfra": "Meldekultur",
    }
    svar_short = {
        ("EUSpoersmaal_Q11812", "1"): "Verbalt / erting (skole)",
        ("EUSpoersmaal_Q11812", "2"): "Utestengt / baksnakket (skole)",
        ("EUSpoersmaal_Q11812", "3"): "Fysisk: slått / dyttet (skole)",
        ("EUSpoersmaal_Q11817", "1"): "Digitalt: stygge ting / erting",
        ("EUSpoersmaal_Q11817", "2"): "Digitalt: utestengt / baksnakket",
        ("EUSpoersmaal_Q11817", "3"): "Digitalt: spredt sårende innhold",
        ("EUSpoersmaal_Q11825", "1"): "Voksen: sårende ord",
        ("EUSpoersmaal_Q11825", "2"): "Voksen: lo på sårende måte",
        ("EUSpoersmaal_Q11825", "3"): "Voksen: fikk andre til å le",
        ("EUSpoersmaal_Q11825", "4"): "Voksen: følte meg utenfor",
        ("EUSpoersmaal_Q11825", "5"): "Voksen: fysisk (slått / dyttet)",
        ("EUSpoersmaal_Q13160", "1"): "Truet med vold",
        ("EUSpoersmaal_Q13160", "2"): "Fysisk angrepet (slått / dyttet)",
        ("EUSpoersmaal_Q13160", "3"): "Angrepet med gjenstand / våpen",
        ("EUSpoersmaal_Q13160", "4"): "Synlige skader av vold",
        ("EUSpoersmaal_Q13160", "5"): "Mottatt legehjelp etter vold",
    }
    tema["kategori"] = tema["kategori"].map(kat_labels).fillna(tema["kategori"])
    tema["svaralternativ_kode"] = tema["svaralternativ_kode"].astype(str).str.strip()
    tema["svaralternativ_navn"] = tema["svaralternativ_navn"].fillna("").astype(str).str.strip()
    tema["svaralternativ_navn"] = [
        svar_short.get((qk, sk), sn)
        for qk, sk, sn in zip(tema["question_key"], tema["svaralternativ_kode"], tema["svaralternativ_navn"])
    ]
    tema["er_alle_svar"] = tema["er_alle_svar"].map({True: "Ja", False: "Nei"}).fillna("Nei")
    tema["trinn"] = to_int64(tema["trinn"])
    tema["antall_besvart"] = to_int64(tema["antall_besvart"])
    tema["score"] = tema["score"].round(2)
    tema["andel_besvart"] = tema["andel_besvart"].round(2)
    skolemiljo = tema[[
        "school_key", "year_key", "trinn", "kategori", "question_key",
        "svaralternativ_kode", "svaralternativ_navn", "er_alle_svar",
        "score", "andel_besvart", "antall_besvart",
    ]].copy()
    write(keep(skolemiljo, kept), "Skolemiljo")

    # ---- data folder README ----
    readme = DATA / "README.md"
    readme.write_text(
        "# PowerBI/data - CSV extract of the OsloSchools gold star model\n\n"
        "Comma-separated, UTF-8, dot decimals. One folder = one report bundle;\n"
        "the semantic model at `../Report.SemanticModel` imports these files.\n\n"
        "| File | Grain |\n"
        "|------|-------|\n"
        "| Skoler.csv | one row per grunnskole (lat/long + disambiguated navn_unik) |\n"
        "| Kommuner.csv | Oslo + Akershus municipalities with centroids |\n"
        "| Dato.csv | school years 2020-21 .. 2026-27 |\n"
        "| Fag.csv | grade subjects + national-test subjects (+ fag_gruppe) |\n"
        "| Sporsmal.csv | curated Elevundersøkelsen questions |\n"
        "| Karakterer.csv | school x year x gradetype x subject (snittkarakter) |\n"
        "| Grunnskolepoeng.csv | school x year (grunnskolepoeng) |\n"
        "| NasjonaleProver.csv | school x year x subject x trinn (score, usikkerhet, 5.trinn mestringsnivå 1-3) |\n"
        "| Elevtall.csv | school x year (elevtall, spesialundervisning, forsterket norsk) |\n"
        "| Ansatte.csv | school x year (lærere, lærerårsverk, assistentårsverk) |\n"
        "| Kompetanse.csv | school x year (godkjent lærerkompetanse %, lærertetthet per trinngruppe) |\n"
        "| Mobbetall.csv | mobbing questions + composite (andel_mobbet, antall_mobbet) |\n"
        "| Trivselstall.csv | wellbeing composite + question (score, andel_svar1-5, antall_besvart) |\n"
        "| Skolemiljo.csv | bullying types, perpetrator share, school safety (violence), reporting culture |\n",
        encoding="utf-8")
    print(f"\nDone -> {DATA}")


if __name__ == "__main__":
    sys.exit(main())
