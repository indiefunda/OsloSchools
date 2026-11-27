#!/usr/bin/env python3
"""
Build the Power BI Project (PBIP) for the Statped showcase.

Writes:
  PowerBI/Report.SemanticModel/definition/
      tables/<Table>.tmdl      TMDL tables (CSV partitions via Csv.Document)
      relationships.tmdl       star-schema relationships
  PowerBI/Report.Report/definition/
      pages/...                three report pages with visuals

Every authored JSON is validated against the official Fabric PBIR schemas
(downloaded to PowerBI/_schemas by scripts/build_pbip.py --fetch-schemas).

Usage:
  python scripts/build_pbip.py
"""

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PBIP = REPO / "PowerBI"
DATA = PBIP / "data"
SM = PBIP / "Report.SemanticModel" / "definition"
RP = PBIP / "Report.Report" / "definition"
SCHEMAS = PBIP / "_schemas"

SCHEMA_VC = ("https://developer.microsoft.com/json-schemas/fabric/item/"
             "report/definition/visualContainer/2.1.0/schema.json")
SCHEMA_PAGE = ("https://developer.microsoft.com/json-schemas/fabric/item/"
               "report/definition/page/2.1.0/schema.json")
SCHEMA_PAGES = ("https://developer.microsoft.com/json-schemas/fabric/item/"
                "report/definition/pagesMetadata/1.1.0/schema.json")
SCHEMA_REPORT = ("https://developer.microsoft.com/json-schemas/fabric/item/"
                 "report/definition/report/3.3.0/schema.json")
SCHEMA_BASE = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"

# TMDL dataType + M type per logical type
# NOTE: TMDL column dataType enum members are string/int64/double/decimal/
# dateTime/boolean/binary - "date" is NOT a valid value (Desktop rejects it).
TYPES = {
    "text": ("string", "type text"),
    "int": ("int64", "Int64.Type"),
    "double": ("double", "type number"),
    "date": ("dateTime", "type date"),
}

# ---------------------------------------------------------------------------
# Table specs: columns in CSV order, TMDL type per column, measures
# ---------------------------------------------------------------------------
TABLES = [
    dict(name="Skoler", csv="Skoler", cols=[
        ("school_key", "text"), ("navn", "text"), ("skoletype", "text"),
        ("skolekategori", "text"), ("fylkesnavn", "text"),
        ("kommunekode", "text"),
        ("kommunenavn", "text"), ("adresse", "text"),
        ("postnummer", "text"), ("poststed", "text"),
        ("latitude", "double"), ("longitude", "double"),
        ("elevtall", "int"), ("antall_ansatte", "int"),
        ("koordinat_kilde", "text"),
    ], measures=[
        dict(name="Antall skoler", dax="COUNTROWS(Skoler)", fmt="#,##0"),
        # Bubble size: staff (NSR) covers 569/604 schools including all the
        # upper-secondary ones; the coalesce keeps the remaining ones visible.
        dict(name="Boblestørrelse",
             dax="COALESCE(SUM(Skoler[antall_ansatte]), 1)",
             fmt="#,##0"),
        # Staff snapshot (NSR has no per-year staff counts) and the ratio the
        # user asked for: students per employee.
        dict(name="Antall ansatte", dax="SUM(Skoler[antall_ansatte])",
             fmt="#,##0"),
        dict(name="Elever per ansatt",
             dax="DIVIDE([Antall elever], [Antall ansatte])", fmt="0.0"),
    ]),
    dict(name="Kommuner", csv="Kommuner", cols=[
        ("kommunekode", "text"), ("kommunenavn", "text"),
        ("fylkeskode", "text"), ("fylkesnavn", "text"),
        ("latitude", "double"), ("longitude", "double"),
    ], measures=[]),
    dict(name="Dato", csv="Dato", cols=[
        ("year_key", "int"), ("skoleaar", "text"),
        ("start_date", "date"), ("end_date", "date"),
    ], measures=[]),
    dict(name="Fag", csv="Fag", cols=[
        ("subject_key", "text"), ("subject_navn", "text"),
        ("subject_kategori", "text"), ("trinn", "int"),
        ("test_fag", "text"),
    ], measures=[
        # used by the measure filters on the Fag slicers: each page only offers
        # subjects that page can actually show data for
        dict(name="Fag treff karakter", dax="COUNTROWS(Karakterer)",
             fmt="#,##0"),
        dict(name="Fag treff prøve", dax="COUNTROWS(NasjonaleProver)",
             fmt="#,##0"),
    ]),
    dict(name="Sporsmal", csv="Sporsmal", cols=[
        ("question_key", "text"), ("question_navn", "text"),
        ("question_gruppe", "text"), ("question_kategori", "text"),
    ], measures=[]),
    dict(name="Karakterer", csv="Karakterer", cols=[
        ("school_key", "text"), ("year_key", "int"),
        ("gradetype", "text"), ("subject_key", "text"),
        ("snittkarakter", "double"),
    ], measures=[
        # Standpunkt only: the table also holds oral/written exam averages, and
        # averaging them together would weight subjects by row count instead of
        # by students. "Snitt karakter" = average of the standpunkt grades.
        dict(name="Snitt karakter",
             dax="CALCULATE(AVERAGE(Karakterer[snittkarakter]), "
                 "Karakterer[gradetype] = \"Standpunkt\")",
             fmt="0.0"),
        dict(name="Snitt eksamen",
             dax="CALCULATE(AVERAGE(Karakterer[snittkarakter]), "
                 "Karakterer[gradetype] <> \"Standpunkt\")",
             fmt="0.0"),
    ]),
    dict(name="Grunnskolepoeng", csv="Grunnskolepoeng", cols=[
        ("school_key", "text"), ("year_key", "int"),
        ("grunnskolepoeng", "double"),
    ], measures=[
        dict(name="Snitt grunnskolepoeng",
             dax="AVERAGE(Grunnskolepoeng[grunnskolepoeng])", fmt="0.0"),
    ]),
    dict(name="NasjonaleProver", csv="NasjonaleProver", cols=[
        ("school_key", "text"), ("year_key", "int"),
        ("subject_key", "text"), ("trinn", "int"),
        ("score", "double"),
    ], measures=[
        dict(name="Snitt nasjonal prøve", dax="AVERAGE(NasjonaleProver[score])",
             fmt="0.0"),
        # ------------------------------------------------------------------
        # Akademisk indeks* - explainable composite of the national tests.
        #
        # Weights: Regning 50 %, Lesing 40 %, Engelsk 10 %, re-normalised over
        # the tests a school actually has.
        #
        # Two sub-indices so mixed schools are handled explicitly:
        #   barnetrinn   -> trinn 5 tests (barneskole 1-7)
        #   ungdomstrinn -> trinn 8/9 tests (ungdomsskole 8-10)
        # The headline index is the MEAN OF THE AVAILABLE SUB-INDICES, so a
        # 1-10 school is comparable with a 1-7 or 8-10 school instead of being
        # dominated by whichever level happens to have more test rows.
        # Fag filters are removed so the index always uses all three tests.
        # ------------------------------------------------------------------
        dict(name="Indeks barnetrinn",
             dax="VAR wR = 0.6 VAR wL = 0.3 VAR wE = 0.1 "
                 "VAR y = MAX(NasjonaleProver[year_key]) "
                 "VAR bR = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \"Regning\", "
                 "NasjonaleProver[trinn] = 5, NasjonaleProver[year_key] = y) "
                 "VAR bL = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \"Lesing\", "
                 "NasjonaleProver[trinn] = 5, NasjonaleProver[year_key] = y) "
                 "VAR bE = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \"Engelsk\", "
                 "NasjonaleProver[trinn] = 5, NasjonaleProver[year_key] = y) "
                 "VAR den = IF(NOT ISBLANK(bR), wR, 0) "
                 "+ IF(NOT ISBLANK(bL), wL, 0) + IF(NOT ISBLANK(bE), wE, 0) "
                 "RETURN DIVIDE("
                 "IF(NOT ISBLANK(bR), wR, 0) * COALESCE(bR, 0) "
                 "+ IF(NOT ISBLANK(bL), wL, 0) * COALESCE(bL, 0) "
                 "+ IF(NOT ISBLANK(bE), wE, 0) * COALESCE(bE, 0), den)",
             fmt="0.0"),
        dict(name="Indeks ungdomstrinn",
             dax="VAR wR = 0.6 VAR wL = 0.3 VAR wE = 0.1 "
                 "VAR y = MAX(NasjonaleProver[year_key]) "
                 "VAR uR = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \"Regning\", "
                 "NasjonaleProver[trinn] IN {8, 9}, "
                 "NasjonaleProver[year_key] = y) "
                 "VAR uL = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \"Lesing\", "
                 "NasjonaleProver[trinn] IN {8, 9}, "
                 "NasjonaleProver[year_key] = y) "
                 "VAR uE = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \"Engelsk\", "
                 "NasjonaleProver[trinn] IN {8, 9}, "
                 "NasjonaleProver[year_key] = y) "
                 "VAR den = IF(NOT ISBLANK(uR), wR, 0) "
                 "+ IF(NOT ISBLANK(uL), wL, 0) + IF(NOT ISBLANK(uE), wE, 0) "
                 "RETURN DIVIDE("
                 "IF(NOT ISBLANK(uR), wR, 0) * COALESCE(uR, 0) "
                 "+ IF(NOT ISBLANK(uL), wL, 0) * COALESCE(uL, 0) "
                 "+ IF(NOT ISBLANK(uE), wE, 0) * COALESCE(uE, 0), den)",
             fmt="0.0"),
        dict(name="Akademisk indeks",
             dax="VAR b = [Indeks barnetrinn] "
                 "VAR u = [Indeks ungdomstrinn] "
                 "RETURN DIVIDE(IF(NOT ISBLANK(b), b, 0) "
                 "+ IF(NOT ISBLANK(u), u, 0), "
                 "IF(NOT ISBLANK(b), 1, 0) + IF(NOT ISBLANK(u), 1, 0))",
             fmt="0.0"),
        dict(name="Siste prøveår",
             dax="MAX(NasjonaleProver[year_key])", fmt="0"),
        dict(name="Forklaring akademisk indeks",
             dax="\"* Akademisk indeks – vektet snitt av nasjonale prøver \""
                 " & \"(regning 60 %, lesing 30 %, engelsk 10 %). \""
                 " & \"Hold musa over for full forklaring.\"",
             fmt=None),
        dict(name="Forklaring akademisk indeks detaljert",
             dax="\"* Akademisk indeks – slik regnes den ut:\" & UNICHAR(10) "
                 "& \"Vektet snitt av nasjonale prøver: regning 60 %, \""
                 " & \"lesing 30 %, engelsk 10 %.\" & UNICHAR(10) "
                 "& \"Vektene normaliseres til prøvene skolen faktisk har, \""
                 " & \"så en skole uten engelsk ikke straffes.\" & UNICHAR(10) "
                 "& \"Barneskole 1-7: trinn 5-prøvene.\" & UNICHAR(10) "
                 "& \"Ungdomsskole 8-10: trinn 8/9-prøvene.\" & UNICHAR(10) "
                 "& \"Kombinert 1-10: gjennomsnittet av de to nivåindeksene, \""
                 " & \"slik at skolen blir sammenlignbar med begge.\"",
             fmt=None),
    ]),
    dict(name="Elevtall", csv="Elevtall", cols=[
        ("school_key", "text"), ("year_key", "int"), ("elevtall", "int"),
        ("spesial", "double"), ("forsterket", "double"),
    ], measures=[
        # share of students with special education - a strong signal about the
        # school. Both parts come from the same GSI report, so the ratio is
        # valid whether or not a year is selected.
        # NOTE: every one of these uses the selected school year (defaulting to
        # the latest). Summing the whole column added every year together -
        # that is what produced "79 students, 360 in special education".
        dict(name="Andel spesialundervisning",
             dax="DIVIDE("
                 "CALCULATE(SUM(Elevtall[spesial]), "
                 "Elevtall[year_key] = MAX(Elevtall[year_key])), "
                 "CALCULATE(SUM(Elevtall[elevtall]), "
                 "Elevtall[year_key] = MAX(Elevtall[year_key]))) * 100",
             fmt="0.0"),
        dict(name="Elever med spesialundervisning",
             dax="CALCULATE(SUM(Elevtall[spesial]), "
                 "Elevtall[year_key] = MAX(Elevtall[year_key]))", fmt="#,##0"),
        dict(name="Andel forsterket norsk",
             dax="DIVIDE("
                 "CALCULATE(SUM(Elevtall[forsterket]), "
                 "Elevtall[year_key] = MAX(Elevtall[year_key])), "
                 "CALCULATE(SUM(Elevtall[elevtall]), "
                 "Elevtall[year_key] = MAX(Elevtall[year_key]))) * 100",
             fmt="0.0"),
        # Student counts are per school-year; without a year filter the sum
        # would add up every year. Filter through Dato (the dimension) so the
        # selected year is used, defaulting to the latest year; fall back to
        # the school dimension's own figure when the year's fact is missing.
        dict(name="Antall elever",
             dax="VAR f = CALCULATE(SUM(Elevtall[elevtall]), "
                 "Elevtall[year_key] = MAX(Elevtall[year_key])) "
                 "VAR d = SUM(Skoler[elevtall]) "
                 "RETURN IF(NOT ISBLANK(f), f, d)",
             fmt="#,##0"),
    ]),
    dict(name="Ansatte", csv="Ansatte", cols=[
        ("school_key", "text"), ("year_key", "int"),
        ("laerere", "double"), ("laererarsverk", "double"),
        ("laererarsverk_undervisning", "double"),
        ("assistentarsverk", "double"),
    ], measures=[
        # all staff figures use the selected school year (default: latest)
        dict(name="Lærerårsverk",
             dax="CALCULATE(SUM(Ansatte[laererarsverk]), "
                 "Ansatte[year_key] = MAX(Ansatte[year_key]))", fmt="#,##0.0"),
        dict(name="Assistentårsverk",
             dax="CALCULATE(SUM(Ansatte[assistentarsverk]), "
                 "Ansatte[year_key] = MAX(Ansatte[year_key]))", fmt="#,##0.0"),
        dict(name="Årsverk i alt",
             dax="[Lærerårsverk] + [Assistentårsverk]", fmt="#,##0.0"),
        # teaching FTE, and the ratio CALCULATED from our own numbers.
        # Udir's published "elever per lærerårsverk" column is coarse (235 of
        # 445 schools are exactly 16.0) and does not match elevtall/FTE, so it
        # is not used.
        dict(name="Lærerårsverk undervisning",
             dax="CALCULATE(SUM(Ansatte[laererarsverk_undervisning]), "
                 "Ansatte[year_key] = MAX(Ansatte[year_key]))", fmt="#,##0.0"),
        dict(name="Elever per lærerårsverk",
             dax="DIVIDE([Antall elever], [Lærerårsverk undervisning])",
             fmt="0.0"),
        dict(name="Lærere (antall)",
             dax="CALCULATE(SUM(Ansatte[laerere]), "
                 "Ansatte[year_key] = MAX(Ansatte[year_key]))", fmt="#,##0"),
        # staff per 100 students: low teacher ratio + high assistant ratio is
        # the pattern of covering lessons with (cheaper) support staff
        dict(name="Lærere per 100 elever",
             dax="DIVIDE([Lærerårsverk] * 100, [Antall elever])", fmt="0.0"),
        dict(name="Assistenter per 100 elever",
             dax="DIVIDE([Assistentårsverk] * 100, [Antall elever])",
             fmt="0.0"),
        dict(name="Assistentårsverk per 100 lærerårsverk",
             dax="DIVIDE([Assistentårsverk] * 100, [Lærerårsverk])",
             fmt="0.0"),
    ]),
    dict(name="Mobbetall", csv="Mobbetall", cols=[
        ("school_key", "text"), ("year_key", "int"), ("trinn", "int"),
        ("question_key", "text"), ("andel_mobbet", "double"),
        ("antall_besvart", "int"),
    ], measures=[
        dict(name="Andel mobbet (sammensatt)",
             dax='CALCULATE(AVERAGE(Mobbetall[andel_mobbet]), '
                 'Mobbetall[question_key] = "EUIndeks_1398")', fmt="0.0"),
        dict(name="Andel mobbet (alle spørsmål)",
             dax="AVERAGE(Mobbetall[andel_mobbet])", fmt="0.0"),
    ]),
    dict(name="Trivselstall", csv="Trivselstall", cols=[
        ("school_key", "text"), ("year_key", "int"), ("trinn", "int"),
        ("question_key", "text"), ("score", "double"),
        ("andel_svar1", "double"), ("andel_svar2", "double"),
        ("andel_svar3", "double"), ("andel_svar4", "double"),
        ("andel_svar5", "double"),
    ], measures=[
        dict(name="Trivsel (snitt)",
             dax='CALCULATE(AVERAGE(Trivselstall[score]), '
                 'Trivselstall[question_key] = "EUIndeks_1379")', fmt="0.0"),
    ]),
]

# ---------------------------------------------------------------------------
# MeasuresArchive: every user-facing measure in ONE table, grouped in display
# folders (Power BI "categories"). The two Fag filter measures stay on Fag
# because the slicer filters reference them through the Fag alias.
# ---------------------------------------------------------------------------
MEASURE_FOLDERS = {
    "Antall skoler": "Skoler",
    "Boblestørrelse": "Skoler",
    "Antall elever": "Elever",
    "Andel spesialundervisning": "Elever",
    "Elever med spesialundervisning": "Elever",
    "Andel forsterket norsk": "Elever",
    "Antall ansatte": "Bemanning",
    "Elever per ansatt": "Bemanning",
    "Lærerårsverk": "Bemanning",
    "Lærerårsverk undervisning": "Bemanning",
    "Assistentårsverk": "Bemanning",
    "Årsverk i alt": "Bemanning",
    "Lærere (antall)": "Bemanning",
    "Lærere per 100 elever": "Bemanning",
    "Assistenter per 100 elever": "Bemanning",
    "Assistentårsverk per 100 lærerårsverk": "Bemanning",
    "Elever per lærerårsverk": "Bemanning",
    "Snitt karakter": "Karakterer",
    "Snitt eksamen": "Karakterer",
    "Snitt grunnskolepoeng": "Karakterer",
    "Snitt nasjonal prøve": "Nasjonale prøver",
    "Akademisk indeks": "Akademisk indeks",
    "Indeks barnetrinn": "Akademisk indeks",
    "Indeks ungdomstrinn": "Akademisk indeks",
    "Siste prøveår": "Akademisk indeks",
    "Forklaring akademisk indeks": "Hjelp og forklaring",
    "Forklaring akademisk indeks detaljert": "Hjelp og forklaring",
    "Andel mobbet (sammensatt)": "Trivsel og mobbing",
    "Andel mobbet (alle spørsmål)": "Trivsel og mobbing",
    "Trivsel (snitt)": "Trivsel og mobbing",
}


def _build_archive():
    archive = {"name": "MeasuresArchive", "csv": None,
               "cols": [("Dummy", "text")], "measures": []}
    for t in TABLES:
        if t["name"] in ("Fag",):
            continue
        for m in t.pop("measures", []):
            m["folder"] = MEASURE_FOLDERS.get(m["name"], "Annet")
            archive["measures"].append(m)
    TABLES.append(archive)


_build_archive()


RELATIONSHIPS = [
    ("Karakterer", "school_key", "Skoler", "school_key"),
    ("Karakterer", "year_key", "Dato", "year_key"),
    ("Karakterer", "subject_key", "Fag", "subject_key"),
    ("Grunnskolepoeng", "school_key", "Skoler", "school_key"),
    ("Grunnskolepoeng", "year_key", "Dato", "year_key"),
    ("NasjonaleProver", "school_key", "Skoler", "school_key"),
    ("NasjonaleProver", "year_key", "Dato", "year_key"),
    ("NasjonaleProver", "subject_key", "Fag", "subject_key"),
    ("Elevtall", "school_key", "Skoler", "school_key"),
    ("Elevtall", "year_key", "Dato", "year_key"),
    ("Ansatte", "school_key", "Skoler", "school_key"),
    ("Ansatte", "year_key", "Dato", "year_key"),
    ("Mobbetall", "school_key", "Skoler", "school_key"),
    ("Mobbetall", "year_key", "Dato", "year_key"),
    ("Mobbetall", "question_key", "Sporsmal", "question_key"),
    ("Trivselstall", "school_key", "Skoler", "school_key"),
    ("Trivselstall", "year_key", "Dato", "year_key"),
    ("Trivselstall", "question_key", "Sporsmal", "question_key"),
    ("Skoler", "kommunekode", "Kommuner", "kommunekode"),
]


def uid():
    import uuid
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# TMDL generation
# ---------------------------------------------------------------------------

def csv_header(path: Path) -> list:
    with open(path, encoding="utf-8") as f:
        return f.readline().strip().split(",")


def m_expression(csv_path: Path, cols: list) -> list:
    """Return M code importing one CSV with explicit types.

    Emitted as ONE self-contained expression (no ``let``/step names) so the
    partition can never be confused with another query's step names.
    """
    header = csv_header(csv_path)
    if header != [c for c, _ in cols]:
        raise SystemExit(f"CSV header mismatch for {csv_path.name}: "
                         f"{header} vs {[c for c, _ in cols]}")
    m_pairs = ", ".join(
        f'{{"{name}", {TYPES[t][1]}}}' for name, t in cols)
    path = str(csv_path).replace('"', '""')
    n = len(cols)
    return [
        f'Table.TransformColumnTypes(Table.PromoteHeaders('
        f'Csv.Document(File.Contents("{path}"),[Delimiter=",", Columns={n}, '
        f'Encoding=65001, QuoteStyle=QuoteStyle.Csv]),'
        f' [PromoteAllScalars=true]), {{{m_pairs}}})'
    ]


def table_tmdl(spec) -> str:
    lines = [f"table {spec['name']}", f"\tlineageTag: {uid()}", ""]
    for m in spec.get("measures", []):
        lines.append(f"\tmeasure '{m['name']}' = {m['dax']}")
        if m.get("fmt"):
            lines.append(f"\t\tformatString: {m['fmt']}")
        if m.get("folder"):
            lines.append(f"\t\tdisplayFolder: {m['folder']}")
        lines.append(f"\t\tlineageTag: {uid()}")
        lines.append("")
    for name, t in spec["cols"]:
        lines.append(f"\tcolumn {name}")
        lines.append(f"\t\tdataType: {TYPES[t][0]}")
        lines.append(f"\t\tlineageTag: {uid()}")
        lines.append("\t\tsummarizeBy: none")
        lines.append(f"\t\tsourceColumn: {name}")
        if name == "Dummy":
            lines.append("\t\tisHidden")
        lines.append("")
    lines.append(f"\tpartition {spec['name']} = m")
    lines.append("\t\tmode: import")
    lines.append("\t\tsource =")
    if spec.get("csv"):
        for mline in m_expression(DATA / f"{spec['csv']}.csv", spec["cols"]):
            lines.append("\t" * 4 + mline)
    else:
        # measure-only table: one empty column, no rows
        lines.append("\t" * 4 + "#table(type table [Dummy = text], {})")
    lines.append("\t\tannotation PBI_ResultType = Table")
    return "\n".join(lines) + "\n"


def relationships_tmdl() -> str:
    parts = []
    for from_t, from_c, to_t, to_c in RELATIONSHIPS:
        parts.append(f"relationship {uid()}")
        parts.append(f"\tfromColumn: {from_t}.{from_c}")
        parts.append(f"\ttoColumn: {to_t}.{to_c}")
        parts.append("")
    return "\n".join(parts) + "\n"


# ---------------------------------------------------------------------------
# Report generation
# ---------------------------------------------------------------------------

def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def title_objects(text):
    return {"title": [{"properties": {
        "show": lit("true"),
        "text": lit("'" + text + "'"),
        "fontSize": lit("12D"),
    }}]}


def col_field(entity, prop):
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}},
                       "Property": prop}}


def measure_field(entity, prop):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": entity}},
                        "Property": prop}}


def proj_col(entity, prop, display=None, active=False):
    p = {"field": col_field(entity, prop),
         "queryRef": f"{entity}.{prop}",
         "nativeQueryRef": display or prop,
         "displayName": display or prop}
    if active:
        p["active"] = True
    return p


MEASURE_ENTITY = "MeasuresArchive"


def proj_meas(entity, prop, display=None, fmt=None):
    """Every user-facing measure lives in MeasuresArchive."""
    p = {"field": measure_field(MEASURE_ENTITY, prop),
         "queryRef": f"{MEASURE_ENTITY}.{prop}",
         "nativeQueryRef": display or prop,
         "displayName": display or prop}
    if fmt:
        p["format"] = fmt
    return p


def visual(name, vtype, x, y, w, h, query_state, sort_desc=None, title=None,
           tooltip_page=None):
    vis = {"visualType": vtype}
    query = {"queryState": query_state}
    if sort_desc is not None:
        query["sortDefinition"] = {"sort": [
            {"field": sort_desc, "direction": "Descending"}]}
    vis["query"] = query
    vis["drillFilterOtherVisuals"] = True
    if title:
        vis["visualContainerObjects"] = title_objects(title)
    if tooltip_page:
        objs = vis.setdefault("objects", {})
        objs["tooltip"] = [{"properties": {"section": {
            "expr": {"Literal": {"Value": "'%s'" % tooltip_page}}}}}]
    return {"$schema": SCHEMA_VC, "name": name,
            "position": {"x": x, "y": y, "z": 0, "width": w, "height": h,
                         "tabOrder": 0},
            "visual": vis}


def slicer(name, x, y, entity, prop, title, w=250, h=150, data_filter=None):
    v = visual(name, "slicer", x, y, w, h,
               {"Values": {"projections": [proj_col(entity, prop, active=True)]}},
               title=title)
    # hide the slicer's own field-name header; the container title is enough
    v["visual"]["objects"] = {
        "header": [{"properties": {"show": {
            "expr": {"Literal": {"Value": "false"}}}}}]
    }
    if data_filter:
        # filterConfig is a SIBLING of "visual" at the root of visual.json
        v["filterConfig"] = {"filters": [data_filter]}
    return v


def fag_scope_filter(measure="Fag treff karakter"):
    """Slicer filter: only offer subjects that have data in the current
    context. Each page passes the measure matching its content (grades vs
    national tests), so the Fag slicer never offers a subject the page cannot
    show.

    NOTE: the filter's `field` must reference the table by Entity; only the
    Where clause refers to the From alias (Source). Mixing them makes Power BI
    reject the visual with a SourceRef oneOf error.
    """
    field_meas = {"Measure": {"Expression": {"SourceRef": {"Entity": "Fag"}},
                              "Property": measure}}
    where_meas = {"Measure": {"Expression": {"SourceRef": {"Source": "f"}},
                              "Property": measure}}
    cond = {"Comparison": {"ComparisonKind": 1,
                           "Left": where_meas,
                           "Right": {"Literal": {"Value": "0D"}}}}
    return {
        "name": "fag_scope",
        "field": field_meas,
        "type": "Advanced",
        "filter": {
            "Version": 2,
            "From": [{"Name": "f", "Entity": "Fag", "Type": 0}],
            "Where": [{"Condition": cond}],
        },
    }


def card(name, x, y, entity, prop, title, fmt=None, w=340, h=120, font=24,
         tooltip_page=None):
    v = visual(name, "card", x, y, w, h,
               {"Values": {"projections": [proj_meas(entity, prop, fmt=fmt)]}},
               title=title, tooltip_page=tooltip_page)
    # keep the callout small enough that the value never clips, and hide the
    # card's own category label - the container title already carries the name
    objs = v["visual"].setdefault("objects", {})
    objs["labels"] = [{"properties": {"fontSize": {
        "expr": {"Literal": {"Value": "%dD" % font}}}}}]
    objs["categoryLabels"] = [{"properties": {"show": {
        "expr": {"Literal": {"Value": "false"}}}}}]
    return v


def footnote(name, x, y, w, h):
    """Compact * note as a CARD (no table header); hover opens the tooltip."""
    return card(name, x, y, "NasjonaleProver",
                "Forklaring akademisk indeks", None, w=w, h=h, font=9,
                tooltip_page="indeks_hjelp")


def line_chart(name, x, y, w, h, cat_entity, cat_prop, meas_entity,
               meas_prop, series_entity=None, series_prop=None, title=None):
    qs = {"Category": {"projections": [proj_col(cat_entity, cat_prop, active=True)]},
          "Y": {"projections": [proj_meas(meas_entity, meas_prop, fmt="0.0")]}}
    if series_entity:
        qs["Series"] = {"projections": [proj_col(series_entity, series_prop, active=True)]}
    return visual(name, "lineChart", x, y, w, h, qs, title=title)


def column_chart(name, x, y, w, h, cat_entity, cat_prop, meas_entity,
                 meas_prop, fmt="0.0", title=None):
    qs = {"Category": {"projections": [proj_col(cat_entity, cat_prop, active=True)]},
          "Y": {"projections": [proj_meas(meas_entity, meas_prop, fmt=fmt)]}}
    return visual(name, "clusteredColumnChart", x, y, w, h, qs, title=title)


def table_visual(name, x, y, w, h, projections, sort_projection,
                 title=None, tooltip_page=None):
    qs = {"Values": {"projections": projections}}
    return visual(name, "tableEx", x, y, w, h, qs,
                  sort_desc=sort_projection["field"],
                  title=title, tooltip_page=tooltip_page)


def build_pages():
    # ---------------- page 1: skolekart ----------------
    p1 = [
        # left filter column
        slicer("slicer_fylke", 16, 16, "Skoler", "fylkesnavn", "Fylke"),
        slicer("slicer_kommune", 16, 178, "Skoler", "kommunenavn", "Kommune"),
        slicer("slicer_skoletype", 16, 340, "Skoler", "skolekategori", "Skolenivå"),
        slicer("slicer_fag", 16, 502, "Fag", "subject_navn", "Fag"),
        slicer("slicer_aar", 16, 664, "Dato", "skoleaar", "Skoleår"),
        # KPI row
        card("card_antall_skoler", 280, 16, "Skoler", "Antall skoler",
             "Antall skoler"),
        card("card_snitt_karakter", 640, 16, "Karakterer", "Snitt karakter",
             "Snitt karakter"),
        card("card_antall_elever", 1000, 16, "Elevtall", "Antall elever",
             "Antall elever"),
        # Map: the visual's coordinate roles are "lat"/"lon" (the wells show
        # Breddegrad/Lengdegrad). "Category" = Posisjon, "Size" = Boblestørrelse,
        # "Tooltips" = Verktøytips. Role matching is case-insensitive.
        # Map: "active": true is only valid on axis-shaped roles (Category,
        # Series, slicer Values). On lat/lon it makes Power BI discard the
        # projection on load, so the Breddegrad/Lengdegrad wells come up empty.
        # Size uses staff numbers (NSR) because student counts exist for
        # grunnskole only - this way every school keeps a bubble.
        visual("map_skoler", "map", 280, 156, 1160, 884,
               {"Category": {"projections": [proj_col("Skoler", "navn", active=True)]},
                "lat": {"projections": [proj_col("Skoler", "latitude")]},
                "lon": {"projections": [proj_col("Skoler", "longitude")]},
                "Size": {"projections": [proj_meas("Skoler", "Boblestørrelse",
                                                   fmt="#,##0")]},
                "Tooltips": {"projections": [
                    proj_meas("Karakterer", "Snitt karakter", fmt="0.0"),
                    proj_meas("Elevtall", "Antall elever", fmt="#,##0"),
                ]}},
               title="Skolekart - Oslo og Akershus"),
        table_visual("table_topp_skoler", 1456, 156, 448, 884,
                     [proj_col("Skoler", "navn"),
                      proj_col("Skoler", "kommunenavn"),
                      proj_meas("Karakterer", "Snitt karakter", fmt="0.0"),
                      proj_meas("Elevtall", "Antall elever", fmt="#,##0")],
                     proj_meas("Karakterer", "Snitt karakter", fmt="0.0"),
                     title="Beste skoler (etter valgte filtre)"),
    ]

    # ---------------- page 2: resultater ----------------
    p2 = [
        slicer("slicer_fylke", 16, 16, "Skoler", "fylkesnavn", "Fylke",
               w=250, h=120),
        slicer("slicer_kommune", 16, 150, "Skoler", "kommunenavn", "Kommune",
               w=250, h=120),
        slicer("slicer_fag", 16, 284, "Fag", "subject_navn", "Fag",
               w=250, h=120,
               data_filter=fag_scope_filter("Fag treff karakter")),
        slicer("slicer_aar", 16, 418, "Dato", "skoleaar", "Skoleår",
               w=250, h=120),
        card("card_snitt_karakter", 280, 16, "Karakterer", "Snitt karakter",
             "Snitt karakter"),
        card("card_snitt_poeng", 636, 16, "Grunnskolepoeng",
             "Snitt grunnskolepoeng", "Snitt grunnskolepoeng"),
        card("card_antall_skoler", 992, 16, "Skoler", "Antall skoler",
             "Antall skoler"),
        line_chart("line_karakter", 280, 152, 800, 400,
                   "Dato", "skoleaar", "Karakterer", "Snitt karakter",
                   "Skoler", "fylkesnavn", "Karakterer over tid"),
        column_chart("col_karakter", 1096, 152, 808, 400,
                     "Skoler", "kommunenavn", "Karakterer", "Snitt karakter",
                     title="Karakterer per kommune"),
        line_chart("line_poeng", 280, 568, 800, 400,
                   "Dato", "skoleaar", "Grunnskolepoeng",
                   "Snitt grunnskolepoeng", "Skoler", "fylkesnavn",
                   "Grunnskolepoeng over tid"),
        column_chart("col_elever", 1096, 568, 808, 400,
                     "Skoler", "kommunenavn", "Elevtall", "Antall elever",
                     fmt="#,##0", title="Antall elever per kommune"),
    ]

    # ---------------- page 3: trivsel og mobbing ----------------
    p3 = [
        slicer("slicer_fylke", 16, 16, "Skoler", "fylkesnavn", "Fylke",
               w=250, h=120),
        slicer("slicer_kommune", 16, 150, "Skoler", "kommunenavn", "Kommune",
               w=250, h=120),
        slicer("slicer_niva", 16, 284, "Skoler", "skolekategori", "Skolenivå",
               w=250, h=120),
        slicer("slicer_aar", 16, 418, "Dato", "skoleaar", "Skoleår",
               w=250, h=120),
        card("card_mobbet", 280, 16, "Mobbetall", "Andel mobbet (sammensatt)",
             "Andel mobbet (sammensatt)"),
        card("card_trivsel", 636, 16, "Trivselstall", "Trivsel (snitt)",
             "Trivsel (snitt)"),
        card("card_antall_skoler", 992, 16, "Skoler", "Antall skoler",
             "Antall skoler"),
        line_chart("line_mobbet", 280, 152, 800, 400,
                   "Dato", "skoleaar", "Mobbetall",
                   "Andel mobbet (sammensatt)", "Skoler", "fylkesnavn",
                   "Mobbing over tid"),
        column_chart("col_mobbet", 1096, 152, 808, 400,
                     "Skoler", "kommunenavn", "Mobbetall",
                     "Andel mobbet (sammensatt)",
                     title="Mobbing per kommune"),
        table_visual("table_mobbet", 280, 568, 1624, 400,
                     [proj_col("Skoler", "navn"),
                      proj_col("Skoler", "kommunenavn"),
                      proj_col("Skoler", "skolekategori"),
                      proj_meas("Mobbetall", "Andel mobbet (sammensatt)",
                                fmt="0.0"),
                      proj_meas("Trivselstall", "Trivsel (snitt)", fmt="0.0")],
                     proj_meas("Mobbetall", "Andel mobbet (sammensatt)",
                               fmt="0.0"),
                     title="Skoler med høyest mobbing (etter valgte filtre)"),
    ]

    # ---------------- page 4: nasjonale proever ----------------
    p4 = [
        slicer("slicer_fylke", 16, 16, "Skoler", "fylkesnavn", "Fylke",
               w=250, h=120),
        slicer("slicer_kommune", 16, 150, "Skoler", "kommunenavn", "Kommune",
               w=250, h=120),
        slicer("slicer_niva", 16, 284, "Skoler", "skolekategori", "Skolenivå",
               w=250, h=120),
        slicer("slicer_provefag", 16, 418, "Fag", "subject_navn",
               "Fag", w=250, h=120,
               data_filter=fag_scope_filter("Fag treff prøve")),
        slicer("slicer_trinn", 16, 552, "NasjonaleProver", "trinn", "Trinn",
               w=250, h=120),
        card("card_np_score", 280, 16, "NasjonaleProver",
             "Snitt nasjonal prøve", "Snitt score"),
        card("card_np_skoler", 636, 16, "Skoler", "Antall skoler",
             "Antall skoler"),
        line_chart("line_np", 280, 152, 800, 400,
                   "Dato", "skoleaar", "NasjonaleProver",
                   "Snitt nasjonal prøve", "Skoler", "fylkesnavn",
                   "Nasjonale prøver over tid"),
        column_chart("col_np", 1096, 152, 808, 400,
                     "Skoler", "kommunenavn", "NasjonaleProver",
                     "Snitt nasjonal prøve",
                     title="Snitt score per kommune"),
        table_visual("table_np", 280, 568, 1624, 400,
                     [proj_col("Skoler", "navn"),
                      proj_col("Skoler", "kommunenavn"),
                      proj_col("NasjonaleProver", "trinn"),
                      proj_meas("NasjonaleProver", "Snitt nasjonal prøve",
                                fmt="0.0")],
                     proj_meas("NasjonaleProver", "Snitt nasjonal prøve",
                               fmt="0.0"),
                     title="Skoler – valgt prøve"),
    ]

    # ---------------- page 5: oversikt (general view) ----------------
    p5 = [
        slicer("slicer_fylke", 16, 16, "Skoler", "fylkesnavn", "Fylke",
               w=250, h=120),
        slicer("slicer_kommune", 16, 150, "Skoler", "kommunenavn", "Kommune",
               w=250, h=120),
        slicer("slicer_niva", 16, 284, "Skoler", "skolekategori", "Skolenivå",
               w=250, h=120),
        slicer("slicer_aar", 16, 418, "Dato", "skoleaar", "Skoleår",
               w=250, h=120),
        card("card_ov_skoler", 280, 16, "Skoler", "Antall skoler",
             "Antall skoler"),
        card("card_ov_elever", 636, 16, "Elevtall", "Antall elever",
             "Antall elever"),
        card("card_ov_laererarsverk", 992, 16, "Ansatte", "Lærerårsverk",
             "Lærerårsverk"),
        card("card_ov_elever_laerer", 1348, 16, "Ansatte",
             "Elever per lærerårsverk", "Elever per lærerårsverk"),
        table_visual("table_oversikt", 280, 152, 1624, 700,
                     [proj_col("Skoler", "navn"),
                      proj_col("Skoler", "kommunenavn"),
                      proj_col("Skoler", "skolekategori"),
                      proj_meas("NasjonaleProver", "Akademisk indeks",
                                display="Akademisk indeks*",
                                fmt="0.0"),
                      proj_meas("NasjonaleProver", "Indeks barnetrinn",
                                fmt="0.0"),
                      proj_meas("NasjonaleProver", "Indeks ungdomstrinn",
                                fmt="0.0"),
                      proj_meas("Elevtall", "Antall elever", fmt="#,##0"),
                      proj_meas("Ansatte", "Lærerårsverk", fmt="#,##0.0"),
                      proj_meas("Ansatte", "Elever per lærerårsverk",
                                fmt="0.0")],
                     proj_meas("NasjonaleProver", "Akademisk indeks",
                               display="Akademisk indeks*",
                               fmt="0.0"),
                     tooltip_page="indeks_hjelp"),
        footnote("note_indeks", 280, 868, 1000, 96),
    ]

    # ---------------- page 6: ansatte (staffing) ----------------
    p6 = [
        slicer("slicer_fylke", 16, 16, "Skoler", "fylkesnavn", "Fylke",
               w=250, h=120),
        slicer("slicer_kommune", 16, 150, "Skoler", "kommunenavn", "Kommune",
               w=250, h=120),
        slicer("slicer_niva", 16, 284, "Skoler", "skolekategori", "Skolenivå",
               w=250, h=120),
        slicer("slicer_aar", 16, 418, "Dato", "skoleaar", "Skoleår",
               w=250, h=120),
        card("card_laerere_per_100", 280, 16, "Ansatte",
             "Lærere per 100 elever", "Lærere per 100 elever"),
        card("card_assist_per_100", 636, 16, "Ansatte",
             "Assistenter per 100 elever", "Assistenter per 100 elever"),
        card("card_laererarsverk", 992, 16, "Ansatte", "Lærerårsverk",
             "Lærerårsverk"),
        card("card_assistentarsverk", 1348, 16, "Ansatte",
             "Assistentårsverk", "Assistentårsverk"),
        visual("scatter_bemanning", "scatterChart", 280, 152, 800, 400,
               {"Category": {"projections": [proj_col("Skoler", "navn", active=True)]},
                "X": {"projections": [proj_meas("Ansatte",
                                                "Lærere per 100 elever",
                                                fmt="0.0")]},
                "Y": {"projections": [proj_meas("Ansatte",
                                                "Assistenter per 100 elever",
                                                fmt="0.0")]},
                "Size": {"projections": [proj_meas("Elevtall",
                                                   "Antall elever", fmt="#,##0")]}},
               title="Lærere vs. assistenter per 100 elever"),
        line_chart("line_assist", 1096, 152, 808, 400,
                   "Dato", "skoleaar", "Ansatte", "Assistenter per 100 elever",
                   "Skoler", "fylkesnavn", "Assistenter per 100 elever over tid"),
        table_visual("table_ansatte", 280, 568, 1624, 400,
                     [proj_col("Skoler", "navn"),
                      proj_col("Skoler", "kommunenavn"),
                      proj_col("Skoler", "skolekategori"),
                      proj_meas("Elevtall", "Antall elever", fmt="#,##0"),
                      proj_meas("Ansatte", "Lærere per 100 elever", fmt="0.0"),
                      proj_meas("Ansatte", "Assistenter per 100 elever",
                                fmt="0.0"),
                      proj_meas("Ansatte", "Assistentårsverk per 100 lærerårsverk",
                                fmt="0.0")],
                     proj_meas("Ansatte", "Assistenter per 100 elever",
                               fmt="0.0"),
                     title="Skoler – bemanning per 100 elever"),
    ]

    # ---------------- page 7: spesialundervisning ----------------
    p7 = [
        slicer("slicer_fylke", 16, 16, "Skoler", "fylkesnavn", "Fylke",
               w=250, h=120),
        slicer("slicer_kommune", 16, 150, "Skoler", "kommunenavn", "Kommune",
               w=250, h=120),
        slicer("slicer_niva", 16, 284, "Skoler", "skolekategori", "Skolenivå",
               w=250, h=120),
        slicer("slicer_aar", 16, 418, "Dato", "skoleaar", "Skoleår",
               w=250, h=120),
        card("card_andel_spesial", 280, 16, "Elevtall",
             "Andel spesialundervisning", "Andel spesialundervisning"),
        card("card_elever_spesial", 636, 16, "Elevtall",
             "Elever med spesialundervisning", "Elever med spesialundervisning"),
        card("card_andel_forsterket", 992, 16, "Elevtall",
             "Andel forsterket norsk", "Andel forsterket norsk"),
        card("card_spesial_skoler", 1348, 16, "Skoler", "Antall skoler",
             "Antall skoler"),
        line_chart("line_spesial", 280, 152, 800, 400,
                   "Dato", "skoleaar", "Elevtall", "Andel spesialundervisning",
                   "Skoler", "fylkesnavn", "Andel spesialundervisning over tid"),
        column_chart("col_spesial", 1096, 152, 808, 400,
                     "Skoler", "kommunenavn", "Elevtall",
                     "Andel spesialundervisning",
                     title="Andel spesialundervisning per kommune"),
        table_visual("table_spesial", 280, 568, 1624, 400,
                     [proj_col("Skoler", "navn"),
                      proj_col("Skoler", "kommunenavn"),
                      proj_col("Skoler", "skolekategori"),
                      proj_meas("Elevtall", "Antall elever", fmt="#,##0"),
                      proj_meas("Elevtall", "Elever med spesialundervisning",
                                fmt="#,##0"),
                      proj_meas("Elevtall", "Andel spesialundervisning",
                                fmt="0.0")],
                     proj_meas("Elevtall", "Andel spesialundervisning",
                               fmt="0.0"),
                     title="Skoler med høyest andel spesialundervisning"),
    ]

    # ---------------- page 8: skolesammenligning ----------------
    p8 = [
        slicer("slicer_fylke", 16, 16, "Skoler", "fylkesnavn", "Fylke",
               w=250, h=120),
        slicer("slicer_kommune", 16, 150, "Skoler", "kommunenavn", "Kommune",
               w=250, h=120),
        slicer("slicer_skole", 16, 284, "Skoler", "navn", "Skole", w=250,
               h=300),
        slicer("slicer_fag_sam", 16, 598, "Fag", "subject_navn", "Fag",
               w=250, h=120,
               data_filter=fag_scope_filter("Fag treff prøve")),
        line_chart("line_indeks_sam", 280, 16, 800, 420,
                   "Dato", "skoleaar", "NasjonaleProver", "Akademisk indeks",
                   "Skoler", "navn", "Akademisk indeks* per skole over tid"),
        line_chart("line_fag_sam", 1096, 16, 808, 420,
                   "Dato", "skoleaar", "NasjonaleProver",
                   "Snitt nasjonal prøve", "Skoler", "navn",
                   "Valgt fag – snitt score per skole over tid"),
        table_visual("table_sam", 280, 452, 1624, 448,
                     [proj_col("Skoler", "navn"),
                      proj_col("Skoler", "kommunenavn"),
                      proj_col("Skoler", "skolekategori"),
                      proj_meas("NasjonaleProver", "Akademisk indeks",
                                display="Akademisk indeks*",
                                fmt="0.0"),
                      proj_meas("NasjonaleProver", "Snitt nasjonal prøve",
                                fmt="0.0"),
                      proj_meas("Elevtall", "Antall elever", fmt="#,##0")],
                     proj_meas("NasjonaleProver", "Akademisk indeks",
                               display="Akademisk indeks*",
                               fmt="0.0"),
                     title="Utvalgte skoler – akademisk indeks* og valgt fag",
                     tooltip_page="indeks_hjelp"),
        footnote("note_sammenligning", 280, 908, 1000, 96),
    ]

    # ---------------- tooltip page: index explanation ----------------
    ptip = [
        card("tip_forklaring", 8, 8, "NasjonaleProver",
             "Forklaring akademisk indeks detaljert",
             "Akademisk indeks – algoritmen", w=344, h=244, font=8),
    ]

    return [
        dict(name="kart", display="Skolekart", visuals=p1),
        dict(name="resultater", display="Ungdomsskole resultater", visuals=p2),
        dict(name="trivsel", display="Trivsel og mobbing", visuals=p3),
        dict(name="prover", display="Nasjonale prøver", visuals=p4),
        dict(name="oversikt", display="Oversikt", visuals=p5),
        dict(name="ansatte", display="Ansatte", visuals=p6),
        dict(name="spesial", display="Spesialundervisning", visuals=p7),
        dict(name="sammenligning", display="Skolesammenligning", visuals=p8),
        dict(name="indeks_hjelp", display="Indeks – forklaring", visuals=ptip,
             type="Tooltip", width=360, height=260),
    ]

    # ---------------- page 8: skolesammenligning ----------------
    p8 = [
        slicer("slicer_fylke", 16, 16, "Skoler", "fylkesnavn", "Fylke",
               w=250, h=120),
        slicer("slicer_kommune", 16, 150, "Skoler", "kommunenavn", "Kommune",
               w=250, h=120),
        slicer("slicer_skole", 16, 284, "Skoler", "navn", "Skole", w=250,
               h=300),
        slicer("slicer_fag_sam", 16, 598, "Fag", "subject_navn", "Fag",
               w=250, h=120,
               data_filter=fag_scope_filter("Fag treff prøve")),
        line_chart("line_indeks_sam", 280, 16, 800, 420,
                   "Dato", "skoleaar", "NasjonaleProver", "Akademisk indeks",
                   "Skoler", "navn", "Akademisk indeks* per skole over tid"),
        line_chart("line_fag_sam", 1096, 16, 808, 420,
                   "Dato", "skoleaar", "NasjonaleProver",
                   "Snitt nasjonal prøve", "Skoler", "navn",
                   "Valgt fag – snitt score per skole over tid"),
        table_visual("table_sam", 280, 452, 1624, 448,
                     [proj_col("Skoler", "navn"),
                      proj_col("Skoler", "kommunenavn"),
                      proj_col("Skoler", "skolekategori"),
                      proj_meas("NasjonaleProver", "Akademisk indeks",
                                display="Akademisk indeks*",
                                fmt="0.0"),
                      proj_meas("NasjonaleProver", "Snitt nasjonal prøve",
                                fmt="0.0"),
                      proj_meas("Elevtall", "Antall elever", fmt="#,##0")],
                     proj_meas("NasjonaleProver", "Akademisk indeks",
                               display="Akademisk indeks*",
                               fmt="0.0"),
                     title="Utvalgte skoler – akademisk indeks* og valgt fag",
                     tooltip_page="indeks_hjelp"),
        footnote("note_sammenligning", 280, 908, 1000, 96),
    ]

    # ---------------- tooltip page: index explanation ----------------
    ptip = [
        card("tip_forklaring", 8, 8, "NasjonaleProver",
             "Forklaring akademisk indeks detaljert",
             "Akademisk indeks – algoritmen", w=344, h=244, font=8),
    ]

    return [
        dict(name="kart", display="Skolekart", visuals=p1),
        dict(name="resultater", display="Resultater", visuals=p2),
        dict(name="trivsel", display="Trivsel og mobbing", visuals=p3),
        dict(name="prover", display="Nasjonale prøver", visuals=p4),
        dict(name="oversikt", display="Oversikt", visuals=p5),
        dict(name="ansatte", display="Ansatte", visuals=p6),
    ]


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validator_store():
    from jsonschema import Draft7Validator, RefResolver
    files = {
        "report/3.3.0/schema.json": "report_3.3.0",
        "page/2.1.0/schema.json": "page_2.1.0",
        "pagesMetadata/1.1.0/schema.json": "pagesMetadata_1.1.0",
        "visualContainer/2.1.0/schema.json": "visualContainer_2.1.0",
        "visualConfiguration/2.1.0/schema-embedded.json": "visualConfiguration_2.1.0",
        "semanticQuery/1.3.0/schema.json": "semanticQuery_1.3.0",
        "semanticQuery/1.4.0/schema.json": "semanticQuery_1.4.0",
        "filterConfiguration/1.2.0/schema-embedded.json": "filterConfiguration_1.2.0",
        "filterConfiguration/1.3.0/schema-embedded.json": "filterConfiguration_1.3.0",
        "formattingObjectDefinitions/1.4.0/schema.json": "formattingObjectDefinitions_1.4.0",
        "formattingObjectDefinitions/1.5.0/schema.json": "formattingObjectDefinitions_1.5.0",
    }
    store, schemas = {}, {}
    for rel, fname in files.items():
        p = SCHEMAS / (fname + ".json")
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            store[SCHEMA_BASE + rel] = data
            schemas[rel] = data
    return store, schemas


def validate_json(instance, schema_rel, store, schemas):
    from jsonschema import Draft7Validator, RefResolver
    schema = schemas[schema_rel]
    resolver = RefResolver(base_uri=SCHEMA_BASE, referrer=schema, store=store)
    errors = sorted(Draft7Validator(schema, resolver=resolver)
                    .iter_errors(instance), key=lambda e: list(e.path))
    return errors


def semantic_checks(pages):
    """Verify relationships and visual projections resolve inside the model."""
    errors = []
    tables = {t["name"]: t for t in TABLES}

    def has_column(tname, cname):
        t = tables.get(tname)
        return t is not None and cname in [c for c, _ in t["cols"]]

    def has_measure(tname, mname):
        t = tables.get(tname)
        return t is not None and mname in [m["name"] for m in t.get("measures", [])]

    for from_t, from_c, to_t, to_c in RELATIONSHIPS:
        if not has_column(from_t, from_c):
            errors.append(f"relationship: column {from_t}.{from_c} missing")
        if not has_column(to_t, to_c):
            errors.append(f"relationship: column {to_t}.{to_c} missing")

    def check_field(where, field):
        kind = "Column" if "Column" in field else "Measure"
        ref = field[kind]
        ent = ref["Expression"]["SourceRef"]["Entity"]
        prop = ref["Property"]
        if ent not in tables:
            errors.append(f"{where}: unknown entity '{ent}'")
        elif kind == "Column" and not has_column(ent, prop):
            errors.append(f"{where}: column {ent}.{prop} not found")
        elif kind == "Measure" and not has_measure(ent, prop):
            errors.append(f"{where}: measure {ent}.{prop} not found")

    for page in pages:
        for v in page["visuals"]:
            vis = v.get("visual", {})
            query = vis.get("query", {})
            where = f"{page['name']}/{v['name']}"
            for role, proj in query.get("queryState", {}).items():
                for p in proj.get("projections", []):
                    check_field(where, p["field"])
            sort = query.get("sortDefinition", {})
            for s in sort.get("sort", []):
                check_field(where + " (sort)", s["field"])
    return errors


def main():
    print("Building TMDL semantic model...")
    tables_dir = SM / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)
    for old in tables_dir.glob("*.tmdl"):
        old.unlink()
    for spec in TABLES:
        (tables_dir / f"{spec['name']}.tmdl").write_text(
            table_tmdl(spec), encoding="utf-8")
        print(f"  tables/{spec['name']}.tmdl")
    (SM / "relationships.tmdl").write_text(relationships_tmdl(),
                                           encoding="utf-8")
    print("  relationships.tmdl")

    print("Building report pages...")
    pages_dir = RP / "pages"
    # Pages edited by hand in Power BI Desktop are the source of truth: only
    # pages that do not exist yet are generated. Delete a page folder (or pass
    # --force-pages) if you want it regenerated.
    force_pages = "--force-pages" in sys.argv
    existing_pages = {p.name for p in pages_dir.iterdir() if p.is_dir()} \
        if pages_dir.exists() else set()
    pages = build_pages()
    page_order = []
    generated_pages = set()
    for page in pages:
        pid = page["name"]
        page_order.append(pid)
        pdir = pages_dir / pid
        if pid in existing_pages and not force_pages:
            print(f"  pages/{pid}: kept (edited in Desktop)")
            continue
        generated_pages.add(pid)
        vdir = pdir / "visuals"
        vdir.mkdir(parents=True, exist_ok=True)
        page_obj = {
            "$schema": SCHEMA_PAGE,
            "name": pid,
            "displayName": page["display"],
            "displayOption": "FitToPage",
            "height": page.get("height", 1080),
            "width": page.get("width", 1920),
        }
        if page.get("type"):
            page_obj["type"] = page["type"]
        (pdir / "page.json").write_text(json.dumps(
            page_obj, indent=2, ensure_ascii=False), encoding="utf-8")
        for v in page["visuals"]:
            (vdir / v["name"]).mkdir(exist_ok=True)
            (vdir / v["name"] / "visual.json").write_text(
                json.dumps(v, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"  pages/{pid}: {len(page['visuals'])} visuals")
    meta_path = pages_dir / "pages.json"
    old_order, old_active = [], None
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            old_order = [p for p in meta.get("pageOrder", [])
                         if (pages_dir / p).is_dir()]
            old_active = meta.get("activePageName")
        except Exception:
            pass
    merged = old_order + [p for p in page_order if p not in old_order]
    active = old_active if old_active in merged else (merged[0] if merged else None)
    meta_path.write_text(json.dumps({
        "$schema": SCHEMA_PAGES,
        "pageOrder": merged,
        "activePageName": active,
    }, indent=2), encoding="utf-8")

    # ---- schema validation ----
    store, schemas = validator_store()
    total_errors = 0

    def check(path, schema_rel, label):
        nonlocal total_errors
        inst = json.loads(path.read_text(encoding="utf-8"))
        errs = validate_json(inst, schema_rel, store, schemas)
        if errs:
            print(f"  FAIL {label}: {len(errs)} schema error(s)")
            for e in errs[:4]:
                print("      ", list(e.path), e.message[:160])
            total_errors += len(errs)
        else:
            print(f"  OK   {label}")

    print("Validating authored JSON against Fabric schemas...")
    check(RP / "pages" / "pages.json", "pagesMetadata/1.1.0/schema.json",
          "pages.json")
    for page in pages:
        if page["name"] not in generated_pages:
            continue  # Desktop-authored page: Power BI's own schema/format
        check(RP / "pages" / page["name"] / "page.json",
              "page/2.1.0/schema.json", f"{page['name']}/page.json")
        for v in page["visuals"]:
            vpath = (RP / "pages" / page["name"] / "visuals" / v["name"]
                     / "visual.json")
            if not vpath.exists():
                continue  # page kept from Desktop: its visuals are not ours
            check(vpath, "visualContainer/2.1.0/schema.json",
                  f"{page['name']}/visuals/{v['name']}")
    check(RP / "report.json", "report/3.3.0/schema.json", "report.json")

    sem_errors = semantic_checks(pages)
    if sem_errors:
        print(f"  FAIL semantic checks: {len(sem_errors)} error(s)")
        for e in sem_errors[:8]:
            print("      ", e)
        total_errors += len(sem_errors)
    else:
        print("  OK   semantic checks (relationships + visual projections)")

    if total_errors:
        print(f"\nSCHEMA VALIDATION FAILED: {total_errors} error(s)")
        return 1
    print("\nPBIP build complete - all authored JSON valid against "
          "Fabric PBIR schemas.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
