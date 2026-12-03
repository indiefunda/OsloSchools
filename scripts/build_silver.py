#!/usr/bin/env python3
"""
SILVER LAYER builder for OsloSchools.

Reads the raw bronze JSON files and writes cleaned, typed, keyed tables to
/silver/*.parquet (one file per source), ready for the Gold star model.

Cleaning done here:
  - comma decimals -> floats ('12,1' -> 12.1)
  - '*' (prikking/suppression) -> NULL
  - school-year ids -> canonical year_key (start year) + label ("2024-25")
  - unified column names (snake_case) with organisasjonsnummer + year_key on
    every fact row (the join keys to dim_school and dim_date)
  - trinn normalization (5-10 for grunnskole, VG1-3 for videregående)

Output tables:
  silver/schools.parquet            school master (coords for the map)
  silver/geografi.parquet           counties + municipalities (SSB Klass)
  silver/bullying.parquet           mobbing questions (AndelMobbet)
  silver/bullying_indeks.parquet    composite EUIndeks_1398
  silver/trivsel.parquet            wellbeing composite + "trives du?" question
  silver/tema.parquet               vold/typer/utover/sierfra/vgo (per answer alternative)
  silver/grades.parquet             standpunkt/muntlig/skriftlig eksamen
  silver/poeng.parquet              grunnskolepoeng
  silver/nasjonaleprover.parquet    national tests (score + mastery, 5/8/9)
  silver/gsi_ressurs.parquet        spesialundervisning, forsterket norsk, kompetanse (per trinngruppe)
  silver/manifest.json              row counts per table (audit)

Usage:
  python scripts/build_silver.py
"""

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BRONZE = REPO_ROOT / "bronze"
SILVER = REPO_ROOT / "silver"

try:
    import pandas as pd
    import pyarrow  # noqa: F401  (parquet engine)
except ImportError:
    print("ERROR: pandas + pyarrow are required. Run: pip install -r requirements.txt")
    sys.exit(1)

manifest = {}


def load_json(p: Path):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def parse_num(v):
    """'12,1' -> 12.1 ; '*' / '' / None -> None"""
    if v is None:
        return None
    s = str(v).strip()
    if not s or s == "*":
        return None
    try:
        return float(s.replace(",", ".").replace(" ", ""))
    except ValueError:
        return None


def parse_int(v):
    v = parse_num(v)
    return int(v) if v is not None and float(v).is_integer() else v


# ---------------------------------------------------------------------------
# Year handling
# ---------------------------------------------------------------------------

def year_key_label(tidid):
    """Map a raw year id to (year_key, label)."""
    tidid = str(tidid)
    if len(tidid) == 8:  # nasjonale prover: 20222023 -> 2022-23
        start = int(tidid[:4])
        return start, f"{start}-{str(start + 1)[2:]}"
    # 6-digit TidID: 202112 -> 2021-22 (elevundersokelsen/GSI),
    # 202106 -> 2020-21 (grades, June = end of year)
    y = int(tidid[:4])
    m = int(tidid[4:6])
    if m == 6:  # grades use June: school year STARTED the previous year
        start = y - 1
    else:  # 10/12: school year started this year
        start = y
    return start, f"{start}-{str(start + 1)[2:]}"


def year_key_from_tidid(tidid):
    return year_key_label(tidid)[0]


def label_from_tidid(tidid):
    return year_key_label(tidid)[1]


def write_frame(df, name):
    path = SILVER / f"{name}.parquet"
    df.to_parquet(path, index=False, engine="pyarrow")
    manifest[name] = int(len(df))
    print(f"  silver/{name}.parquet: {len(df)} rows")
    return df


def fylkenavn_map():
    with open(BRONZE / "geografi" / "fylker.json", encoding="utf-8") as f:
        obj = json.load(f)
    # Keep primary Norwegian name (strip parallel Sami/Kvensk suffix)
    out = {}
    for c in obj.get("codes", []):
        code = c["code"]
        if code not in out:
            out[code] = c["name"].split(" - ")[0].strip()
    return out


def _load_uss_skole_id_map():
    p = BRONZE / "nsr" / "uss_skole_id_mapping.json"
    if not p.exists():
        return {}
    return load_json(p)


def _clean_postnummer(v):
    if v is None:
        return None
    s = str(v).strip()
    if not s:
        return None
    return s.zfill(4) if s.isdigit() and len(s) <= 4 else s


def build_geografi():
    print("Geografi:")
    fylker = fylkenavn_map()
    with open(BRONZE / "geografi" / "kommuner.json", encoding="utf-8") as f:
        kom = json.load(f)
    rows = []
    seen = set()
    for c in kom.get("codes", []):
        kode = c["code"]
        if kode in seen:
            continue
        seen.add(kode)
        fk = kode[:2]
        rows.append({
            "kommunekode": kode,
            "kommunenavn": c["name"].split(" - ")[0].strip(),
            "fylkeskode": fk,
            "fylkesnavn": fylker.get(fk, ""),
        })
    df = pd.DataFrame(rows)
    write_frame(df, "geografi")


def build_schools():
    print("Schools:")
    details = load_json(BRONZE / "nsr" / "school_details.json")
    mapping = load_json(BRONZE / "nsr" / "skole_fylke_mapping.json")
    rows = []
    for d in details:
        orgnr = d.get("organisasjonsnummer")
        m = mapping.get(orgnr, {})
        coord = d.get("koordinat") or {}
        rows.append({
            "organisasjonsnummer": orgnr,
            "navn": (d.get("navn") or "").strip(),
            "fylkeskode": m.get("fylkekode_nsr", ""),
            "fylkesnavn": (d.get("fylke") or "").strip(),
            "kommunekode": m.get("kommunekode_nsr", ""),
            "kommunenavn": (d.get("kommune") or "").strip(),
            "er_grunnskole": m.get("er_grunnskole", False),
            "er_videregaaende": m.get("er_videregaaende", False),
            "er_offentlig": m.get("er_offentlig", False),
            "er_privat": m.get("er_privat", False),
            "er_aktiv": m.get("er_aktiv", True),
            "er_spesialskole": m.get("er_spesialskole", False),
            "elevtall": parse_int(d.get("elevtall")),
            "antall_ansatte": parse_int(d.get("antall_ansatte")),
            "adresse": (d.get("adresse") or "").strip(),
            "postnummer": _clean_postnummer(d.get("postnummer")),
            "poststed": (d.get("poststed") or "").strip(),
            "latitude": parse_num(coord.get("Breddegrad") or coord.get("breddegrad")),
            "longitude": parse_num(coord.get("Lengdegrad") or coord.get("lengdegrad")),
            "koordinat_kilde": coord.get("GeoKilde"),
        })
    df = pd.DataFrame(rows)
    write_frame(df, "schools")


def build_bullying():
    print("Bullying (mobbing):")
    rows = []
    # Match ONLY gs_mobbing_YYYYMM.json (NOT gs_mobbing_indeks/typer/utover/sierfra!)
    for p in sorted((BRONZE / "elevundersokelsen").glob("gs_mobbing_[0-9][0-9][0-9][0-9][0-9][0-9].json")):
        tidid = p.stem.split("_")[-1]
        for r in load_json(p):
            rows.append({
                "organisasjonsnummer": r.get("Organisasjonsnummer"),
                "year_key": year_key_from_tidid(tidid),
                "skoleaar": label_from_tidid(tidid),
                "kommunekode": r.get("Kommunekode"),
                "kommune": r.get("Kommune"),
                "trinn": parse_int(r.get("TrinnKode")),
                "spoersmaal_kode": r.get("Spoersmaalkode"),
                "spoersmaal_navn": r.get("Spoersmaalnavn"),
                "spoersmaal_gruppe": r.get("Spoersmaalgruppe"),
                "andel_mobbet": parse_num(r.get("AndelMobbet")),
                # Note: in Elevundersokelsen table 150, AntallBesvart is the count
                # of students who reported being bullied (0 when AndelMobbet=0.0).
                "antall_mobbet": parse_int(r.get("AntallBesvart")),
            })
    df = pd.DataFrame(rows)
    write_frame(df, "bullying")


def build_bullying_indeks():
    print("Bullying composite (EUIndeks_1398):")
    rows = []
    for p in sorted((BRONZE / "elevundersokelsen").glob("gs_mobbing_indeks_*.json")):
        tidid = p.stem.split("_")[-1]
        for r in load_json(p):
            rows.append({
                "organisasjonsnummer": r.get("Organisasjonsnummer"),
                "year_key": year_key_from_tidid(tidid),
                "skoleaar": label_from_tidid(tidid),
                "kommunekode": r.get("Kommunekode"),
                "kommune": r.get("Kommune"),
                "trinn": parse_int(r.get("TrinnKode")),
                "andel_mobbet": parse_num(r.get("AndelMobbet")),
                "antall_mobbet": parse_int(r.get("AntallBesvart")),
            })
    df = pd.DataFrame(rows)
    write_frame(df, "bullying_indeks")


def build_trivsel():
    print("Trivsel:")
    rows = []
    for p in sorted((BRONZE / "elevundersokelsen").glob("gs_trivsel*.json")):
        tidid = p.stem.split("_")[-1]
        for r in load_json(p):
            rows.append({
                "organisasjonsnummer": r.get("Organisasjonsnummer"),
                "year_key": year_key_from_tidid(tidid),
                "skoleaar": label_from_tidid(tidid),
                "kommunekode": r.get("Kommunekode"),
                "kommune": r.get("Kommune"),
                "trinn": parse_int(r.get("TrinnKode")),
                "spoersmaal_kode": r.get("Spoersmaalkode"),
                "spoersmaal_navn": r.get("Spørsmål") or r.get("Spoersmaalnavn"),
                "score": parse_num(r.get("Score")),
                "standardavvik": parse_num(r.get("Standardavvik")),
                "andel_svar1": parse_num(r.get("AndelSvaralternativ1")),
                "andel_svar2": parse_num(r.get("AndelSvaralternativ2")),
                "andel_svar3": parse_num(r.get("AndelSvaralternativ3")),
                "andel_svar4": parse_num(r.get("AndelSvaralternativ4")),
                "andel_svar5": parse_num(r.get("AndelSvaralternativ5")),
                "antall_besvart": parse_int(r.get("AntallBesvart")),
            })
    df = pd.DataFrame(rows)
    write_frame(df, "trivsel")


def _trinn_from_row(r):
    kode = r.get("TrinnKode")
    if kode is not None:
        return parse_int(kode)
    navn = r.get("Trinnnavn") or ""
    for vg in ("1", "2", "3"):
        if f"trinn {vg}" in navn.lower():
            return int(vg)
    return None


def _trinn_label(trinn, is_vgo):
    if trinn is None:
        return None
    return f"VG{trinn}" if is_vgo else f"{trinn}. trinn"


def build_tema():
    print("Tema (vold/typer/utover/sierfra/vgo):")
    categories = {
        "gs_vold_[0-9][0-9][0-9][0-9][0-9][0-9]": "vold",
        "gs_mobbing_typer_*": "mobbing_typer",
        "gs_mobbing_utover_*": "mobbing_utover",
        "gs_mobbing_sierfra_*": "mobbing_sierfra",
        "vgo_mobbing_*": "vgo_mobbing",
    }
    rows = []
    for pattern, category in categories.items():
        is_vgo = (category == "vgo_mobbing")
        for p in sorted((BRONZE / "elevundersokelsen").glob(pattern + ".json")):
            tidid = p.stem.split("_")[-1]
            for r in load_json(p):
                # VGO table 153 returns school totals (ProgramomraadeNivaa=0) PLUS
                # separate Studieforberedende / Yrkesfaglig splits (Nivaa=1).
                # Keep school-level totals only to avoid 2-3x double counting.
                if is_vgo and r.get("ProgramomraadeNivaa") not in (None, 0):
                    continue
                trinn = _trinn_from_row(r)
                svar_kode = r.get("SvaralternativKode")
                rows.append({
                    "organisasjonsnummer": r.get("Organisasjonsnummer"),
                    "year_key": year_key_from_tidid(tidid),
                    "skoleaar": label_from_tidid(tidid),
                    "fylkekode": r.get("Fylkekode"),
                    "kommunekode": r.get("Kommunekode"),
                    "kommune": r.get("Kommune"),
                    "trinn": trinn,
                    "trinn_label": _trinn_label(trinn, is_vgo),
                    "kategori": category,
                    "spoersmaal_kode": r.get("Spoersmaalkode"),
                    "spoersmaal_navn": r.get("Spoersmaalnavn"),
                    "tema": r.get("Temanavn"),
                    "svaralternativ_kode": svar_kode,
                    "svaralternativ_navn": r.get("SvaralternativNavn"),
                    "er_alle_svar": svar_kode == "Alle",
                    "score": parse_num(r.get("Score")),
                    "standardavvik": parse_num(r.get("Standardavvik")),
                    "andel_besvart": parse_num(r.get("AndelBesvart")),
                    "antall_besvart": parse_int(r.get("AntallBesvart")),
                })
    df = pd.DataFrame(rows)
    write_frame(df, "tema")


GRADE_NAMES = {"standpunkt": "Standpunkt", "muntlig_eksamen": "Muntlig eksamen",
               "skriftlig_eksamen": "Skriftlig eksamen"}


def build_grades():
    print("Grades:")
    uss_map = _load_uss_skole_id_map()
    rows = []
    for p in sorted((BRONZE / "karakterer").glob("*.json")):
        parts = p.stem.split("_")
        # {county}_{grade_name}_{tidid} where grade_name may contain underscores
        county, tidid = parts[0], parts[-1]
        grade_key = "_".join(parts[1:-1])
        for r in load_json(p):
            orgnr = r.get("organisasjonsnummer") or uss_map.get(str(r.get("skole_id", "")), {}).get("orgnr")
            rows.append({
                "organisasjonsnummer": orgnr,
                "year_key": year_key_from_tidid(tidid),
                "skoleaar": label_from_tidid(tidid),
                "kommune": r.get("kommune"),
                "gradetype": GRADE_NAMES.get(grade_key, grade_key),
                "fag_id": r.get("fag_id"),
                "fag_navn": r.get("fag_navn"),
                "snittkarakter": parse_num(r.get("snittkarakter")),
            })
    df = pd.DataFrame(rows)
    write_frame(df, "grades")


def build_poeng():
    print("Grunnskolepoeng:")
    uss_map = _load_uss_skole_id_map()
    rows = []
    for p in sorted((BRONZE / "grunnskolepoeng").glob("*.json")):
        tidid = p.stem.split("_")[-1]
        for r in load_json(p):
            verdier = r.get("verdier") or []
            orgnr = r.get("organisasjonsnummer") or uss_map.get(str(r.get("skole_id", "")), {}).get("orgnr")
            rows.append({
                "organisasjonsnummer": orgnr,
                "year_key": year_key_from_tidid(tidid),
                "skoleaar": label_from_tidid(tidid),
                "kommune": r.get("kommune"),
                "grunnskolepoeng": parse_num(verdier[0] if verdier else None),
            })
    df = pd.DataFrame(rows)
    write_frame(df, "poeng")


def build_arsverk():
    """Staff per school per year (GSI report 1, questions 6-11)."""
    print("Årsverk (lærere / assistenter):")
    uss_map = _load_uss_skole_id_map()
    rows = []
    for p in sorted((BRONZE / "gsi_arsverk").glob("*.json")):
        tidid = p.stem.split("_")[-1]
        for r in load_json(p):
            orgnr = r.get("organisasjonsnummer") or uss_map.get(str(r.get("skole_id", "")), {}).get("orgnr")
            rows.append({
                "organisasjonsnummer": orgnr,
                "year_key": year_key_from_tidid(tidid),
                "skoleaar": label_from_tidid(tidid),
                "kommune": r.get("kommune"),
                "laerere": parse_num(r.get("laerere")),
                "laerere_kontakt": parse_num(r.get("laerere_kontakt")),
                "laererarsverk": parse_num(r.get("laererarsverk")),
                "laererarsverk_undervisning":
                    parse_num(r.get("laererarsverk_undervisning")),
                "assistentarsverk": parse_num(r.get("assistentarsverk")),
                "elever_per_laererarsverk":
                    parse_num(r.get("elever_per_laererarsverk")),
            })
    df = pd.DataFrame(rows)
    df = df[df["organisasjonsnummer"].notna()]
    write_frame(df, "arsverk")


NP_FAG = {"regning": "Regning", "lesing": "Lesing", "engelsk": "Engelsk"}


def build_nasjonaleprover():
    print("Nasjonale prøver:")
    uss_map = _load_uss_skole_id_map()
    rows = []
    for p in sorted((BRONZE / "nasjonale_proever_skole").glob("*.json")):
        # {county}_{fag}_{tidid}[_5trinn]
        stem = p.stem
        is5 = stem.endswith("_5trinn")
        core = stem[:-7] if is5 else stem
        _, fag, tidid = core.split("_")
        for r in load_json(p):
            verdier = r.get("verdier") or []
            orgnr = r.get("organisasjonsnummer") or uss_map.get(str(r.get("skole_id", "")), {}).get("orgnr")
            base = {
                "organisasjonsnummer": orgnr,
                "year_key": year_key_from_tidid(tidid),
                "skoleaar": label_from_tidid(tidid),
                "kommune": r.get("kommune"),
                "fag": NP_FAG.get(fag, fag),
            }
            if is5:
                # Report 2 (5. trinn) official Udir metadata columns:
                # [0]=Skalapoeng, [1]=Antall elever totalt, [2]=Antall elever deltatt,
                # [3]=Usikkerhet, [4]=Mestringsnivaa 1 %, [5]=Mestringsnivaa 2 %,
                # [6]=Mestringsnivaa 3 %, [9]=Fritatt %, [10]=Ikke deltatt %
                def _v(i):
                    return verdier[i] if i < len(verdier) else None
                rows.append({
                    **base,
                    "trinn": 5,
                    "score": parse_num(_v(0)),
                    "usikkerhet": parse_num(_v(3)),
                    "elever_totalt": parse_int(_v(1)),
                    "elever_deltatt": parse_int(_v(2)),
                    "mestringsnivaa_1_pct": parse_num(_v(4)),
                    "mestringsnivaa_2_pct": parse_num(_v(5)),
                    "mestringsnivaa_3_pct": parse_num(_v(6)),
                    "fritatt_pct": parse_num(_v(9)),
                })
            else:
                # Report 1 (8/9. trinn) official Udir metadata columns:
                # [8.Skalapoeng, 8.Usikkerhet, 9.Skalapoeng, 9.Usikkerhet]
                # (Engelsk is only held at 8th grade -> 2 values)
                empty5 = {
                    "elever_totalt": None, "elever_deltatt": None,
                    "mestringsnivaa_1_pct": None, "mestringsnivaa_2_pct": None,
                    "mestringsnivaa_3_pct": None, "fritatt_pct": None,
                }
                if len(verdier) >= 2:
                    rows.append({**base, "trinn": 8,
                                 "score": parse_num(verdier[0]),
                                 "usikkerhet": parse_num(verdier[1]),
                                 **empty5})
                if len(verdier) >= 4:
                    rows.append({**base, "trinn": 9,
                                 "score": parse_num(verdier[2]),
                                 "usikkerhet": parse_num(verdier[3]),
                                 **empty5})
    df = pd.DataFrame(rows)
    write_frame(df, "nasjonaleprover")


def build_gsi_ressurs():
    print("GSI ressurs (spesialundervisning / forsterket norsk / kompetanse / laerertetthet):")
    # Also extract laerertetthet_alle (verdier[1]) from bronze/laerer_kompetanse/*.json
    # Official Udir GSI/2/1 metadata confirms:
    #   TG=-10 -> data[0] = Andel undervisning gitt av laerere med godkjent utdanning (%),
    #             data[1] = Laerertetthet i ordinaer undervisning (elever per laerer)
    #   TG=15/16/14 -> data[0] = Laerertetthet i ordinaer undervisning per trinngruppe
    #   (the bronze gsi_ressurs keys kompetanse_tg* actually store laerertetthet!)
    uss_map = _load_uss_skole_id_map()
    tetthet_alle = {}
    for p in sorted((BRONZE / "laerer_kompetanse").glob("*.json")):
        tidid = p.stem.split("_")[-1]
        yk = year_key_from_tidid(tidid)
        for r in load_json(p):
            orgnr = r.get("organisasjonsnummer") or uss_map.get(str(r.get("skole_id", "")), {}).get("orgnr")
            verdier = r.get("verdier") or []
            if orgnr and len(verdier) > 1:
                val = parse_num(verdier[1])
                if val is not None and val >= 0:
                    tetthet_alle[(orgnr, yk)] = val

    KEY_REMAP = {
        "kompetanse_tg1_4": "laerertetthet_tg1_4",
        "kompetanse_tg5_7": "laerertetthet_tg5_7",
        "kompetanse_tg8_10": "laerertetthet_tg8_10",
    }
    rows = []
    for p in sorted((BRONZE / "gsi_ressurs").glob("*.json")):
        tidid = p.stem.split("_")[-1]
        yk = year_key_from_tidid(tidid)
        for r in load_json(p):
            orgnr = r.get("organisasjonsnummer") or uss_map.get(str(r.get("skole_id", "")), {}).get("orgnr")
            row = {
                "organisasjonsnummer": orgnr,
                "year_key": yk,
                "skoleaar": label_from_tidid(tidid),
                "kommune": r.get("kommune"),
                "laerertetthet_alle": tetthet_alle.get((orgnr, yk)),
            }
            for k, v in r.items():
                if k in ("skole_id", "organisasjonsnummer", "skole_navn", "kommune"):
                    continue
                col = KEY_REMAP.get(k, k)
                row[col] = parse_num(v) if isinstance(v, (str, int, float)) else v
            rows.append(row)
    df = pd.DataFrame(rows)
    write_frame(df, "gsi_ressurs")


def main():
    SILVER.mkdir(exist_ok=True)
    build_geografi()
    build_schools()
    build_bullying()
    build_bullying_indeks()
    build_trivsel()
    build_tema()
    build_grades()
    build_poeng()
    build_nasjonaleprover()
    build_gsi_ressurs()
    build_arsverk()
    with open(SILVER / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"\nSilver layer complete: {len(manifest)} tables -> {SILVER}")


if __name__ == "__main__":
    sys.exit(main())
