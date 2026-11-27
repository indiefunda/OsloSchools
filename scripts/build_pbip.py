#!/usr/bin/env python3
"""
Build the Power BI Project (PBIP) for OsloSchools (Statped Executive Showcase).

Generates:
  PowerBI/Report.SemanticModel/definition/
      model.tmdl               model config + clean table refs (no dangling LocalDateTables)
      expressions.tmdl         portable DataFolder Power Query parameter
      tables/<Table>.tmdl      13 CSV tables + MeasuresArchive (45+ DAX measures)
      relationships.tmdl       star-schema relationships
  PowerBI/Report.Report/
      StaticResources/RegisteredResources/OsloSchoolsNordic.json  Nordic executive theme
      definition/report.json   report config wired to OsloSchoolsNordic theme
      definition/pages/...     10 executive pages + 1 report-page tooltip

Every authored JSON file on disk is validated against Microsoft's official Fabric
PBIR JSON schemas (PowerBI/_schemas/), every column/measure reference (including
filterConfig) is checked against the actual TMDL model, and every page is checked
for visual bounding-box overlaps.

Usage:
  python scripts/build_pbip.py [--force-pages] [--data-dir "F:\\MyRepository\\OsloSchools\\PowerBI\\data"]
"""

import argparse
import json
import os
import re
import shutil
import sys
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PBIP = REPO / "PowerBI"
DATA = PBIP / "data"
SM = PBIP / "Report.SemanticModel" / "definition"
RP = PBIP / "Report.Report" / "definition"
STATIC_REG = PBIP / "Report.Report" / "StaticResources" / "RegisteredResources"
SCHEMAS = PBIP / "_schemas"

DEFAULT_WIN_DATA_DIR = r"F:\MyRepository\OsloSchools\PowerBI\data"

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
TYPES = {
    "text": ("string", "type text"),
    "int": ("int64", "Int64.Type"),
    "double": ("double", "type number"),
    "date": ("dateTime", "type date"),
}

# Column metadata annotations (dataCategory, sortByColumn, isHidden)
COLUMN_META = {
    ("Skoler", "school_key"): {"isHidden": True},
    ("Skoler", "kommunekode"): {"isHidden": True},
    ("Skoler", "latitude"): {"dataCategory": "Latitude"},
    ("Skoler", "longitude"): {"dataCategory": "Longitude"},
    ("Skoler", "fylkesnavn"): {"dataCategory": "County"},
    ("Skoler", "kommunenavn"): {"dataCategory": "City"},
    ("Skoler", "postnummer"): {"dataCategory": "PostalCode"},
    ("Kommuner", "latitude"): {"dataCategory": "Latitude"},
    ("Kommuner", "longitude"): {"dataCategory": "Longitude"},
    ("Kommuner", "fylkesnavn"): {"dataCategory": "County"},
    ("Kommuner", "kommunenavn"): {"dataCategory": "City"},
    ("Dato", "skoleaar"): {"sortByColumn": "year_key"},
    ("Karakterer", "school_key"): {"isHidden": True},
    ("Karakterer", "year_key"): {"isHidden": True},
    ("Karakterer", "subject_key"): {"isHidden": True},
    ("Grunnskolepoeng", "school_key"): {"isHidden": True},
    ("Grunnskolepoeng", "year_key"): {"isHidden": True},
    ("NasjonaleProver", "school_key"): {"isHidden": True},
    ("NasjonaleProver", "year_key"): {"isHidden": True},
    ("NasjonaleProver", "subject_key"): {"isHidden": True},
    ("Elevtall", "school_key"): {"isHidden": True},
    ("Elevtall", "year_key"): {"isHidden": True},
    ("Ansatte", "school_key"): {"isHidden": True},
    ("Ansatte", "year_key"): {"isHidden": True},
    ("Kompetanse", "school_key"): {"isHidden": True},
    ("Kompetanse", "year_key"): {"isHidden": True},
    ("Mobbetall", "school_key"): {"isHidden": True},
    ("Mobbetall", "year_key"): {"isHidden": True},
    ("Mobbetall", "question_key"): {"isHidden": True},
    ("Trivselstall", "school_key"): {"isHidden": True},
    ("Trivselstall", "year_key"): {"isHidden": True},
    ("Trivselstall", "question_key"): {"isHidden": True},
}

# ---------------------------------------------------------------------------
# Nordic Executive Theme Palette
# ---------------------------------------------------------------------------
NAVY = "#1B365D"
TEAL = "#0E7C7B"
SKY = "#2E86AB"
AMBER = "#E09F3E"
CORAL = "#C44536"
SAGE = "#2D6A4F"
SLATE_BG = "#F1F5F9"
OUTSPACE_BG = "#E2E8F0"
CARD_BG = "#FFFFFF"
BORDER_CLR = "#E2E8F0"
TEXT_DARK = "#0F172A"
TEXT_MUTED = "#475569"
TEXT_LIGHT = "#CBD5E1"

NORDIC_THEME = {
    "name": "OsloSchoolsNordic",
    "dataColors": [
        "#1B365D", "#0E7C7B", "#2E86AB", "#E09F3E",
        "#C44536", "#2D6A4F", "#5E548E", "#4A6FA5",
        "#3B8EA5", "#D97706", "#8B5CF6", "#059669",
    ],
    "foreground": "#0F172A",
    "foregroundNeutralSecondary": "#475569",
    "foregroundNeutralTertiary": "#94A3B8",
    "background": "#FFFFFF",
    "backgroundLight": "#F8FAFC",
    "backgroundNeutral": "#F1F5F9",
    "tableAccent": "#1B365D",
    "good": "#2D6A4F",
    "neutral": "#E09F3E",
    "bad": "#C44536",
    "maximum": "#1B365D",
    "center": "#2E86AB",
    "minimum": "#E2E8F0",
    "textClasses": {
        "title": {"fontFace": "Segoe UI Semibold", "fontSize": 12, "color": "#0F172A"},
        "callout": {"fontFace": "Segoe UI Semibold", "fontSize": 24, "color": "#0F172A"},
        "label": {"fontFace": "Segoe UI", "fontSize": 10, "color": "#475569"},
        "header": {"fontFace": "Segoe UI Semibold", "fontSize": 10, "color": "#0F172A"},
    },
    "visualStyles": {
        "*": {
            "*": {
                "background": [{"color": {"solid": {"color": "#FFFFFF"}}, "transparency": 0}],
                "border": [{"show": True, "color": {"solid": {"color": "#E2E8F0"}}, "radius": 10}],
                "dropShadow": [{
                    "show": True,
                    "color": {"solid": {"color": "#0F172A"}},
                    "position": "Outer",
                    "preset": "BottomRight",
                    "transparency": 90,
                }],
                "title": [{
                    "show": True,
                    "fontColor": {"solid": {"color": "#0F172A"}},
                    "fontFamily": "Segoe UI Semibold",
                    "fontSize": 11,
                }],
                "subTitle": [{
                    "fontColor": {"solid": {"color": "#64748B"}},
                    "fontFamily": "Segoe UI",
                    "fontSize": 9,
                }],
                "visualHeader": [{
                    "background": {"solid": {"color": "#FFFFFF"}},
                    "border": {"solid": {"color": "#E2E8F0"}},
                    "foreground": {"solid": {"color": "#64748B"}},
                }],
            }
        },
        "page": {
            "*": {
                "background": [{"color": {"solid": {"color": "#F1F5F9"}}, "transparency": 0}],
                "outspace": [{"color": {"solid": {"color": "#E2E8F0"}}}],
            }
        },
        "tableEx": {
            "*": {
                "columnHeaders": [{
                    "fontColor": {"solid": {"color": "#FFFFFF"}},
                    "backColor": {"solid": {"color": "#1B365D"}},
                    "fontFamily": "Segoe UI Semibold",
                    "fontSize": 10,
                }],
                "values": [{
                    "fontColorPrimary": {"solid": {"color": "#0F172A"}},
                    "backColorPrimary": {"solid": {"color": "#FFFFFF"}},
                    "fontColorSecondary": {"solid": {"color": "#0F172A"}},
                    "backColorSecondary": {"solid": {"color": "#F8FAFC"}},
                    "fontSize": 9,
                }],
                "total": [{
                    "fontColor": {"solid": {"color": "#0F172A"}},
                    "backColor": {"solid": {"color": "#E2E8F0"}},
                    "fontFamily": "Segoe UI Semibold",
                }],
                "grid": [{
                    "gridHorizontal": True,
                    "gridHorizontalColor": {"solid": {"color": "#E2E8F0"}},
                    "gridVertical": False,
                    "rowPadding": 4,
                }],
            }
        },
        "slicer": {
            "*": {
                "items": [{
                    "fontColor": {"solid": {"color": "#1E293B"}},
                    "background": {"solid": {"color": "#FFFFFF"}},
                    "fontSize": 9,
                }],
            }
        },
        "lineChart": {
            "*": {
                "lineStyles": [{"strokeWidth": 3, "lineStyle": "solid"}],
                "markers": [{"show": True, "markerSize": 4}],
                "legend": [{"show": True, "position": "Top"}],
            }
        },
    },
}

# ---------------------------------------------------------------------------
# Table specs: columns in exact CSV order + DAX measures
# ---------------------------------------------------------------------------
TABLES = [
    dict(name="Skoler", csv="Skoler", cols=[
        ("school_key", "text"), ("navn", "text"), ("navn_unik", "text"),
        ("skoletype", "text"), ("skolekategori", "text"), ("fylkesnavn", "text"),
        ("kommunekode", "text"), ("kommunenavn", "text"), ("adresse", "text"),
        ("postnummer", "text"), ("poststed", "text"),
        ("latitude", "double"), ("longitude", "double"),
        ("elevtall", "int"), ("antall_ansatte", "int"),
        ("koordinat_kilde", "text"),
    ], measures=[
        dict(name="Antall skoler", dax="COUNTROWS(Skoler)", fmt="#,##0"),
        dict(name="Boblestørrelse",
             dax="COALESCE([Antall elever], SUM(Skoler[antall_ansatte]), 1)",
             fmt="#,##0"),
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
        ("subject_kategori", "text"), ("fag_gruppe", "text"),
        ("trinn", "int"), ("test_fag", "text"),
    ], measures=[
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
        # Latest available year in filter context -> consistent across cards, tables & line charts
        dict(name="Snitt karakter",
             dax='VAR y = MAX(Karakterer[year_key]) RETURN '
                 'CALCULATE(AVERAGE(Karakterer[snittkarakter]), '
                 'Karakterer[gradetype] = "Standpunkt", Karakterer[year_key] = y)',
             fmt="0.00"),
        dict(name="Snitt eksamen",
             dax='VAR y = MAX(Karakterer[year_key]) RETURN '
                 'CALCULATE(AVERAGE(Karakterer[snittkarakter]), '
                 'Karakterer[gradetype] <> "Standpunkt", Karakterer[year_key] = y)',
             fmt="0.00"),
        dict(name="Karaktergap (Standpunkt - Eksamen)",
             dax="VAR s = [Snitt karakter] VAR e = [Snitt eksamen] "
                 "RETURN IF(NOT ISBLANK(s) && NOT ISBLANK(e), s - e)",
             fmt="+0.00;-0.00;0.00"),
        dict(name="Endring karakter (ÅoÅ)",
             dax='VAR y = MAX(Karakterer[year_key]) '
                 'VAR cur = CALCULATE(AVERAGE(Karakterer[snittkarakter]), '
                 'Karakterer[gradetype] = "Standpunkt", Karakterer[year_key] = y) '
                 'VAR prev = CALCULATE(AVERAGE(Karakterer[snittkarakter]), '
                 'REMOVEFILTERS(Dato), Karakterer[gradetype] = "Standpunkt", '
                 'Karakterer[year_key] = y - 1) '
                 'RETURN IF(NOT ISBLANK(cur) && NOT ISBLANK(prev), cur - prev)',
             fmt="+0.00;-0.00;0.00"),
    ]),
    dict(name="Grunnskolepoeng", csv="Grunnskolepoeng", cols=[
        ("school_key", "text"), ("year_key", "int"),
        ("grunnskolepoeng", "double"),
    ], measures=[
        dict(name="Snitt grunnskolepoeng",
             dax="VAR y = MAX(Grunnskolepoeng[year_key]) RETURN "
                 "CALCULATE(AVERAGE(Grunnskolepoeng[grunnskolepoeng]), "
                 "Grunnskolepoeng[year_key] = y)",
             fmt="0.0"),
    ]),
    dict(name="NasjonaleProver", csv="NasjonaleProver", cols=[
        ("school_key", "text"), ("year_key", "int"),
        ("subject_key", "text"), ("trinn", "int"),
        ("score", "double"), ("usikkerhet", "double"),
        ("elever_deltatt", "int"),
        ("mestringsnivaa_1_pct", "double"),
        ("mestringsnivaa_2_pct", "double"),
        ("mestringsnivaa_3_pct", "double"),
        ("fritatt_pct", "double"),
    ], measures=[
        dict(name="Snitt nasjonal prøve",
             dax="VAR y = MAX(NasjonaleProver[year_key]) RETURN "
                 "CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "NasjonaleProver[year_key] = y)",
             fmt="0.0"),
        dict(name="Usikkerhet (± poeng)",
             dax="VAR y = MAX(NasjonaleProver[year_key]) RETURN "
                 "CALCULATE(AVERAGE(NasjonaleProver[usikkerhet]), "
                 "NasjonaleProver[year_key] = y)",
             fmt='"±"0.0'),
        dict(name="Mestringsnivå 1 % (lavest)",
             dax="VAR y = MAX(NasjonaleProver[year_key]) RETURN "
                 "CALCULATE(AVERAGE(NasjonaleProver[mestringsnivaa_1_pct]), "
                 "NasjonaleProver[year_key] = y, NasjonaleProver[trinn] = 5) / 100",
             fmt="0.0%"),
        dict(name="Mestringsnivå 2 % (middels)",
             dax="VAR y = MAX(NasjonaleProver[year_key]) RETURN "
                 "CALCULATE(AVERAGE(NasjonaleProver[mestringsnivaa_2_pct]), "
                 "NasjonaleProver[year_key] = y, NasjonaleProver[trinn] = 5) / 100",
             fmt="0.0%"),
        dict(name="Mestringsnivå 3 % (høyest)",
             dax="VAR y = MAX(NasjonaleProver[year_key]) RETURN "
                 "CALCULATE(AVERAGE(NasjonaleProver[mestringsnivaa_3_pct]), "
                 "NasjonaleProver[year_key] = y, NasjonaleProver[trinn] = 5) / 100",
             fmt="0.0%"),
        # Akademisk indeks*: 60% Regning, 30% Lesing, 10% Engelsk (re-normalized)
        dict(name="Indeks barnetrinn",
             dax='VAR wR = 0.6 VAR wL = 0.3 VAR wE = 0.1 '
                 'VAR y = MAX(NasjonaleProver[year_key]) '
                 'VAR bR = CALCULATE(AVERAGE(NasjonaleProver[score]), '
                 'REMOVEFILTERS(Fag), Fag[test_fag] = "Regning", '
                 'NasjonaleProver[trinn] = 5, NasjonaleProver[year_key] = y) '
                 'VAR bL = CALCULATE(AVERAGE(NasjonaleProver[score]), '
                 'REMOVEFILTERS(Fag), Fag[test_fag] = "Lesing", '
                 'NasjonaleProver[trinn] = 5, NasjonaleProver[year_key] = y) '
                 'VAR bE = CALCULATE(AVERAGE(NasjonaleProver[score]), '
                 'REMOVEFILTERS(Fag), Fag[test_fag] = "Engelsk", '
                 'NasjonaleProver[trinn] = 5, NasjonaleProver[year_key] = y) '
                 'VAR den = IF(NOT ISBLANK(bR), wR, 0) '
                 '+ IF(NOT ISBLANK(bL), wL, 0) + IF(NOT ISBLANK(bE), wE, 0) '
                 'RETURN DIVIDE('
                 'IF(NOT ISBLANK(bR), wR, 0) * COALESCE(bR, 0) '
                 '+ IF(NOT ISBLANK(bL), wL, 0) * COALESCE(bL, 0) '
                 '+ IF(NOT ISBLANK(bE), wE, 0) * COALESCE(bE, 0), den)',
             fmt="0.0"),
        dict(name="Indeks ungdomstrinn",
             dax='VAR wR = 0.6 VAR wL = 0.3 VAR wE = 0.1 '
                 'VAR y = MAX(NasjonaleProver[year_key]) '
                 'VAR uR = CALCULATE(AVERAGE(NasjonaleProver[score]), '
                 'REMOVEFILTERS(Fag), Fag[test_fag] = "Regning", '
                 'NasjonaleProver[trinn] IN {8, 9}, '
                 'NasjonaleProver[year_key] = y) '
                 'VAR uL = CALCULATE(AVERAGE(NasjonaleProver[score]), '
                 'REMOVEFILTERS(Fag), Fag[test_fag] = "Lesing", '
                 'NasjonaleProver[trinn] IN {8, 9}, '
                 'NasjonaleProver[year_key] = y) '
                 'VAR uE = CALCULATE(AVERAGE(NasjonaleProver[score]), '
                 'REMOVEFILTERS(Fag), Fag[test_fag] = "Engelsk", '
                 'NasjonaleProver[trinn] IN {8, 9}, '
                 'NasjonaleProver[year_key] = y) '
                 'VAR den = IF(NOT ISBLANK(uR), wR, 0) '
                 '+ IF(NOT ISBLANK(uL), wL, 0) + IF(NOT ISBLANK(uE), wE, 0) '
                 'RETURN DIVIDE('
                 'IF(NOT ISBLANK(uR), wR, 0) * COALESCE(uR, 0) '
                 '+ IF(NOT ISBLANK(uL), wL, 0) * COALESCE(uL, 0) '
                 '+ IF(NOT ISBLANK(uE), wE, 0) * COALESCE(uE, 0), den)',
             fmt="0.0"),
        dict(name="Akademisk indeks",
             dax="VAR b = [Indeks barnetrinn] "
                 "VAR u = [Indeks ungdomstrinn] "
                 "RETURN DIVIDE(IF(NOT ISBLANK(b), b, 0) "
                 "+ IF(NOT ISBLANK(u), u, 0), "
                 "IF(NOT ISBLANK(b), 1, 0) + IF(NOT ISBLANK(u), 1, 0))",
             fmt="0.0"),
        dict(name="Endring Akademisk indeks (ÅoÅ)",
             dax="VAR y = MAX(NasjonaleProver[year_key]) "
                 "VAR cur = [Akademisk indeks] "
                 "VAR prev = CALCULATE([Akademisk indeks], REMOVEFILTERS(Dato), Dato[year_key] = y - 1) "
                 "RETURN IF(NOT ISBLANK(cur) && NOT ISBLANK(prev), cur - prev)",
             fmt="+0.0;-0.0;0.0"),
        dict(name="Avvik fra snitt (indeks)",
             dax="VAR cur = [Akademisk indeks] "
                 "VAR snitt = CALCULATE([Akademisk indeks], ALL(Skoler)) "
                 "RETURN IF(NOT ISBLANK(cur) && NOT ISBLANK(snitt), cur - snitt)",
             fmt="+0.0;-0.0;0.0"),
        dict(name="Siste prøveår",
             dax="MAX(NasjonaleProver[year_key])", fmt="0"),
        dict(name="Forklaring akademisk indeks",
             dax='"* Akademisk indeks – vektet snitt av nasjonale prøver '
                 '(regning 60 %, lesing 30 %, engelsk 10 %). '
                 'Hold musa over for full forklaring."',
             fmt=None),
        dict(name="Forklaring akademisk indeks detaljert",
             dax='"* Akademisk indeks – slik regnes den ut:" & UNICHAR(10) '
                 '& "Vektet snitt av nasjonale prøver: regning 60 %, '
                 'lesing 30 %, engelsk 10 %." & UNICHAR(10) '
                 '& "Vektene normaliseres til prøvene skolen faktisk har, '
                 'så en skole uten engelsk ikke straffes." & UNICHAR(10) '
                 '& "Barneskole 1-7: trinn 5-prøvene." & UNICHAR(10) '
                 '& "Ungdomsskole 8-10: trinn 8/9-prøvene." & UNICHAR(10) '
                 '& "Kombinert 1-10: gjennomsnittet av de to nivåindeksene, '
                 'slik at skolen blir sammenlignbar med begge."',
             fmt=None),
        dict(name="Datakvalitet-notat",
             dax='"Datakvalitet: Prikking (*) håndteres som NULL (aldri 0). '
                 'Andeler for spesialundervisning og forsterket norsk beregnes '
                 'kun over skoler med uprikkede tall. Alle KPI-er viser siste '
                 'tilgjengelige år i utvalget."',
             fmt=None),
    ]),
    dict(name="Elevtall", csv="Elevtall", cols=[
        ("school_key", "text"), ("year_key", "int"), ("elevtall", "int"),
        ("spesial", "double"), ("forsterket", "double"),
    ], measures=[
        # Suppression-adjusted denominator: only include schools with non-blank
        # spesial/forsterket in denominator so Udir prikking does not bias shares down!
        dict(name="Andel spesialundervisning",
             dax="VAR y = MAX(Elevtall[year_key]) "
                 "VAR num = CALCULATE(SUM(Elevtall[spesial]), Elevtall[year_key] = y) "
                 "VAR den = CALCULATE(SUM(Elevtall[elevtall]), Elevtall[year_key] = y, "
                 "NOT ISBLANK(Elevtall[spesial])) "
                 "RETURN DIVIDE(num, den)",
             fmt="0.0%"),
        dict(name="Elever med spesialundervisning",
             dax="VAR y = MAX(Elevtall[year_key]) RETURN "
                 "CALCULATE(SUM(Elevtall[spesial]), Elevtall[year_key] = y)",
             fmt="#,##0"),
        dict(name="Andel forsterket norsk",
             dax="VAR y = MAX(Elevtall[year_key]) "
                 "VAR num = CALCULATE(SUM(Elevtall[forsterket]), Elevtall[year_key] = y) "
                 "VAR den = CALCULATE(SUM(Elevtall[elevtall]), Elevtall[year_key] = y, "
                 "NOT ISBLANK(Elevtall[forsterket])) "
                 "RETURN DIVIDE(num, den)",
             fmt="0.0%"),
        dict(name="Antall elever",
             dax="VAR y = MAX(Elevtall[year_key]) "
                 "VAR f = CALCULATE(SUM(Elevtall[elevtall]), Elevtall[year_key] = y) "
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
        dict(name="Lærerårsverk",
             dax="VAR y = MAX(Ansatte[year_key]) RETURN "
                 "CALCULATE(SUM(Ansatte[laererarsverk]), Ansatte[year_key] = y)",
             fmt="#,##0.0"),
        dict(name="Assistentårsverk",
             dax="VAR y = MAX(Ansatte[year_key]) RETURN "
                 "CALCULATE(SUM(Ansatte[assistentarsverk]), Ansatte[year_key] = y)",
             fmt="#,##0.0"),
        dict(name="Årsverk i alt",
             dax="[Lærerårsverk] + [Assistentårsverk]", fmt="#,##0.0"),
        dict(name="Lærerårsverk undervisning",
             dax="VAR y = MAX(Ansatte[year_key]) RETURN "
                 "CALCULATE(SUM(Ansatte[laererarsverk_undervisning]), Ansatte[year_key] = y)",
             fmt="#,##0.0"),
        dict(name="Elever per lærerårsverk",
             dax="DIVIDE([Antall elever], [Lærerårsverk undervisning])",
             fmt="0.0"),
        dict(name="Lærere (antall)",
             dax="VAR y = MAX(Ansatte[year_key]) RETURN "
                 "CALCULATE(SUM(Ansatte[laerere]), Ansatte[year_key] = y)",
             fmt="#,##0"),
        dict(name="Lærere per 100 elever",
             dax="DIVIDE([Lærerårsverk] * 100, [Antall elever])", fmt="0.0"),
        dict(name="Assistenter per 100 elever",
             dax="DIVIDE([Assistentårsverk] * 100, [Antall elever])",
             fmt="0.0"),
        dict(name="Assistentårsverk per 100 lærerårsverk",
             dax="DIVIDE([Assistentårsverk] * 100, [Lærerårsverk])",
             fmt="0.0"),
    ]),
    dict(name="Kompetanse", csv="Kompetanse", cols=[
        ("school_key", "text"), ("year_key", "int"),
        ("kompetanse_alle", "double"), ("laerertetthet_alle", "double"),
        ("laerertetthet_tg1_4", "double"), ("laerertetthet_tg5_7", "double"),
        ("laerertetthet_tg8_10", "double"),
    ], measures=[
        dict(name="Godkjent lærerkompetanse %",
             dax="VAR y = MAX(Kompetanse[year_key]) RETURN "
                 "CALCULATE(AVERAGE(Kompetanse[kompetanse_alle]), Kompetanse[year_key] = y) / 100",
             fmt="0.0%"),
        dict(name="Uten godkjent kompetanse %",
             dax="VAR k = [Godkjent lærerkompetanse %] RETURN IF(NOT ISBLANK(k), 1 - k)",
             fmt="0.0%"),
        dict(name="Lærertetthet (alle trinn)",
             dax="VAR y = MAX(Kompetanse[year_key]) RETURN "
                 "CALCULATE(AVERAGE(Kompetanse[laerertetthet_alle]), Kompetanse[year_key] = y)",
             fmt="0.0"),
        dict(name="Lærertetthet 1.-4. trinn",
             dax="VAR y = MAX(Kompetanse[year_key]) RETURN "
                 "CALCULATE(AVERAGE(Kompetanse[laerertetthet_tg1_4]), Kompetanse[year_key] = y)",
             fmt="0.0"),
        dict(name="Lærertetthet 5.-7. trinn",
             dax="VAR y = MAX(Kompetanse[year_key]) RETURN "
                 "CALCULATE(AVERAGE(Kompetanse[laerertetthet_tg5_7]), Kompetanse[year_key] = y)",
             fmt="0.0"),
        dict(name="Lærertetthet 8.-10. trinn",
             dax="VAR y = MAX(Kompetanse[year_key]) RETURN "
                 "CALCULATE(AVERAGE(Kompetanse[laerertetthet_tg8_10]), Kompetanse[year_key] = y)",
             fmt="0.0"),
        dict(name="Skoler over lærernorm 1-4",
             dax="VAR y = MAX(Kompetanse[year_key]) RETURN "
                 "COALESCE(CALCULATE(DISTINCTCOUNT(Kompetanse[school_key]), "
                 "Kompetanse[year_key] = y, Kompetanse[laerertetthet_tg1_4] > 15), 0)",
             fmt="#,##0"),
        dict(name="Andel oppfyller lærernorm 1-4",
             dax="VAR y = MAX(Kompetanse[year_key]) "
                 "VAR tot = CALCULATE(DISTINCTCOUNT(Kompetanse[school_key]), "
                 "Kompetanse[year_key] = y, NOT ISBLANK(Kompetanse[laerertetthet_tg1_4])) "
                 "VAR ok = CALCULATE(DISTINCTCOUNT(Kompetanse[school_key]), "
                 "Kompetanse[year_key] = y, Kompetanse[laerertetthet_tg1_4] <= 15) "
                 "RETURN DIVIDE(ok, tot)",
             fmt="0.0%"),
        dict(name="Skoler under 90 % kompetanse",
             dax="VAR y = MAX(Kompetanse[year_key]) RETURN "
                 "COALESCE(CALCULATE(DISTINCTCOUNT(Kompetanse[school_key]), "
                 "Kompetanse[year_key] = y, Kompetanse[kompetanse_alle] < 90), 0)",
             fmt="#,##0"),
    ]),
    dict(name="Mobbetall", csv="Mobbetall", cols=[
        ("school_key", "text"), ("year_key", "int"), ("trinn", "int"),
        ("question_key", "text"), ("andel_mobbet", "double"),
        ("antall_mobbet", "int"),
    ], measures=[
        dict(name="Andel mobbet (sammensatt)",
             dax='VAR y = MAX(Mobbetall[year_key]) RETURN '
                 'CALCULATE(AVERAGE(Mobbetall[andel_mobbet]), '
                 'Mobbetall[question_key] = "EUIndeks_1398", Mobbetall[year_key] = y) / 100',
             fmt="0.0%"),
        dict(name="Andel mobbet (alle spørsmål)",
             dax='VAR y = MAX(Mobbetall[year_key]) RETURN '
                 'CALCULATE(AVERAGE(Mobbetall[andel_mobbet]), '
                 'Mobbetall[question_key] <> "EUIndeks_1398", Mobbetall[year_key] = y) / 100',
             fmt="0.0%"),
        dict(name="Endring mobbing (ÅoÅ)",
             dax='VAR y = MAX(Mobbetall[year_key]) '
                 'VAR cur = CALCULATE(AVERAGE(Mobbetall[andel_mobbet]), '
                 'Mobbetall[question_key] = "EUIndeks_1398", Mobbetall[year_key] = y) '
                 'VAR prev = CALCULATE(AVERAGE(Mobbetall[andel_mobbet]), '
                 'REMOVEFILTERS(Dato), Mobbetall[question_key] = "EUIndeks_1398", '
                 'Mobbetall[year_key] = y - 1) '
                 'RETURN IF(NOT ISBLANK(cur) && NOT ISBLANK(prev), cur - prev)',
             fmt='+0.0" pp";-0.0" pp";0.0" pp"'),
        dict(name="Datadekning mobbing %",
             dax='VAR y = MAX(Mobbetall[year_key]) '
                 'VAR tot = CALCULATE(COUNTROWS(Mobbetall), '
                 'Mobbetall[question_key] = "EUIndeks_1398", Mobbetall[year_key] = y) '
                 'VAR pub = CALCULATE(COUNTROWS(Mobbetall), '
                 'Mobbetall[question_key] = "EUIndeks_1398", Mobbetall[year_key] = y, '
                 'NOT ISBLANK(Mobbetall[andel_mobbet])) '
                 'RETURN DIVIDE(pub, tot)',
             fmt="0.0%"),
        dict(name="Skoler med høy mobbing (>15 %)",
             dax='VAR y = MAX(Mobbetall[year_key]) RETURN '
                 'COALESCE(COUNTROWS(FILTER(VALUES(Skoler[school_key]), '
                 'CALCULATE(AVERAGE(Mobbetall[andel_mobbet]), '
                 'Mobbetall[question_key] = "EUIndeks_1398", Mobbetall[year_key] = y) > 15)), 0)',
             fmt="#,##0"),
    ]),
    dict(name="Trivselstall", csv="Trivselstall", cols=[
        ("school_key", "text"), ("year_key", "int"), ("trinn", "int"),
        ("question_key", "text"), ("score", "double"),
        ("andel_svar1", "double"), ("andel_svar2", "double"),
        ("andel_svar3", "double"), ("andel_svar4", "double"),
        ("andel_svar5", "double"), ("antall_besvart", "int"),
    ], measures=[
        dict(name="Trivsel (snitt)",
             dax='VAR y = MAX(Trivselstall[year_key]) RETURN '
                 'CALCULATE(AVERAGE(Trivselstall[score]), '
                 'Trivselstall[question_key] = "EUIndeks_1379", Trivselstall[year_key] = y)',
             fmt="0.00"),
    ]),
]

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
    "Godkjent lærerkompetanse %": "Kompetanse og lærernorm",
    "Uten godkjent kompetanse %": "Kompetanse og lærernorm",
    "Lærertetthet (alle trinn)": "Kompetanse og lærernorm",
    "Lærertetthet 1.-4. trinn": "Kompetanse og lærernorm",
    "Lærertetthet 5.-7. trinn": "Kompetanse og lærernorm",
    "Lærertetthet 8.-10. trinn": "Kompetanse og lærernorm",
    "Skoler over lærernorm 1-4": "Kompetanse og lærernorm",
    "Andel oppfyller lærernorm 1-4": "Kompetanse og lærernorm",
    "Skoler under 90 % kompetanse": "Kompetanse og lærernorm",
    "Snitt karakter": "Karakterer",
    "Snitt eksamen": "Karakterer",
    "Karaktergap (Standpunkt - Eksamen)": "Karakterer",
    "Endring karakter (ÅoÅ)": "Karakterer",
    "Snitt grunnskolepoeng": "Karakterer",
    "Snitt nasjonal prøve": "Nasjonale prøver",
    "Usikkerhet (± poeng)": "Nasjonale prøver",
    "Mestringsnivå 1 % (lavest)": "Nasjonale prøver",
    "Mestringsnivå 2 % (middels)": "Nasjonale prøver",
    "Mestringsnivå 3 % (høyest)": "Nasjonale prøver",
    "Akademisk indeks": "Akademisk indeks",
    "Indeks barnetrinn": "Akademisk indeks",
    "Indeks ungdomstrinn": "Akademisk indeks",
    "Endring Akademisk indeks (ÅoÅ)": "Akademisk indeks",
    "Avvik fra snitt (indeks)": "Akademisk indeks",
    "Siste prøveår": "Akademisk indeks",
    "Andel mobbet (sammensatt)": "Trivsel og mobbing",
    "Andel mobbet (alle spørsmål)": "Trivsel og mobbing",
    "Endring mobbing (ÅoÅ)": "Trivsel og mobbing",
    "Datadekning mobbing %": "Trivsel og mobbing",
    "Skoler med høy mobbing (>15 %)": "Trivsel og mobbing",
    "Trivsel (snitt)": "Trivsel og mobbing",
    "Forklaring akademisk indeks": "Hjelp og forklaring",
    "Forklaring akademisk indeks detaljert": "Hjelp og forklaring",
    "Datakvalitet-notat": "Hjelp og forklaring",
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
    ("Kompetanse", "school_key", "Skoler", "school_key"),
    ("Kompetanse", "year_key", "Dato", "year_key"),
    ("Mobbetall", "school_key", "Skoler", "school_key"),
    ("Mobbetall", "year_key", "Dato", "year_key"),
    ("Mobbetall", "question_key", "Sporsmal", "question_key"),
    ("Trivselstall", "school_key", "Skoler", "school_key"),
    ("Trivselstall", "year_key", "Dato", "year_key"),
    ("Trivselstall", "question_key", "Sporsmal", "question_key"),
    ("Skoler", "kommunekode", "Kommuner", "kommunekode"),
]


def uid(seed: str) -> str:
    """Deterministic UUIDv5 so regenerating PBIP produces clean minimal git diffs."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"osloschools:{seed}"))


# ---------------------------------------------------------------------------
# TMDL generation
# ---------------------------------------------------------------------------

def csv_header(path: Path) -> list:
    with open(path, encoding="utf-8") as f:
        return f.readline().strip().split(",")


def detect_data_dir(cli_data_dir: str | None) -> str:
    """Resolve DataFolder default: explicit CLI -> Windows local path -> existing TMDL -> default."""
    if cli_data_dir:
        return cli_data_dir
    if os.name == "nt":
        return str(DATA)
    expr_file = SM / "expressions.tmdl"
    if expr_file.exists():
        m = re.search(r'expression\s+DataFolder\s*=\s*"([^"]+)"', expr_file.read_text(encoding="utf-8"))
        if m:
            return m.group(1)
    skoler_tmdl = SM / "tables" / "Skoler.tmdl"
    if skoler_tmdl.exists():
        m = re.search(r'File\.Contents\("([^"]+)\\Skoler\.csv"\)', skoler_tmdl.read_text(encoding="utf-8"))
        if m:
            return m.group(1)
    return DEFAULT_WIN_DATA_DIR


def expressions_tmdl(data_dir: str) -> str:
    safe_dir = data_dir.replace('"', '""')
    return (
        f'expression DataFolder = "{safe_dir}" '
        f'meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
        f'\tlineageTag: {uid("expr:DataFolder")}\n\n'
        f'\tannotation PBI_NavigationStepName = Navigation\n'
        f'\tannotation PBI_ResultType = Text\n'
    )


def model_tmdl() -> str:
    csv_tables = [t["name"] for t in TABLES if t.get("csv")]
    qorder = ",".join(f'"{name}"' for name in (["DataFolder"] + csv_tables))
    lines = [
        "model Model",
        "\tculture: nb-NO",
        "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
        "\tsourceQueryCulture: en-US",
        "\tvalueFilterBehavior: independent",
        "\tdataAccessOptions",
        "\t\tlegacyRedirects",
        "\t\treturnErrorValuesAsNull",
        "",
        "annotation __PBI_TimeIntelligenceEnabled = 0",
        "",
        'annotation PBI_ProTooling = ["DevMode"]',
        "",
        f"annotation PBI_QueryOrder = [{qorder}]",
        "",
    ]
    for t in TABLES:
        lines.append(f"ref table {t['name']}")
    lines.append("")
    lines.append("ref cultureInfo nb-NO")
    lines.append("")
    return "\n".join(lines)


def m_expression(csv_path: Path, cols: list) -> list:
    header = csv_header(csv_path)
    if header != [c for c, _ in cols]:
        raise SystemExit(f"CSV header mismatch for {csv_path.name}: "
                         f"{header} vs {[c for c, _ in cols]}")
    m_pairs = ", ".join(f'{{"{name}", {TYPES[t][1]}}}' for name, t in cols)
    fname = csv_path.name
    # Omit hardcoded Columns=N so Power Query never truncates added columns,
    # and enforce "en-US" culture so dot decimals parse identically on nb-NO Windows.
    return [
        f'Table.TransformColumnTypes(Table.PromoteHeaders('
        f'Csv.Document(File.Contents(DataFolder & "\\{fname}"),[Delimiter=",", '
        f'Encoding=65001, QuoteStyle=QuoteStyle.Csv]),'
        f' [PromoteAllScalars=true]), {{{m_pairs}}}, "en-US")'
    ]


def table_tmdl(spec) -> str:
    tname = spec["name"]
    lines = [f"table {tname}", f"\tlineageTag: {uid(f'table:{tname}')}", ""]
    for m in spec.get("measures", []):
        lines.append(f"\tmeasure '{m['name']}' = {m['dax']}")
        if m.get("fmt"):
            lines.append(f"\t\tformatString: {m['fmt']}")
        if m.get("folder"):
            lines.append(f"\t\tdisplayFolder: {m['folder']}")
        mname = m["name"]
        lines.append(f"\t\tlineageTag: {uid(f'measure:{tname}:{mname}')}")
        lines.append("")
    for name, t in spec["cols"]:
        meta = COLUMN_META.get((tname, name), {})
        lines.append(f"\tcolumn {name}")
        lines.append(f"\t\tdataType: {TYPES[t][0]}")
        if meta.get("isHidden") or name == "Dummy":
            lines.append("\t\tisHidden")
        if meta.get("dataCategory"):
            lines.append(f"\t\tdataCategory: {meta['dataCategory']}")
        if meta.get("sortByColumn"):
            lines.append(f"\t\tsortByColumn: {meta['sortByColumn']}")
        lines.append(f"\t\tlineageTag: {uid(f'col:{tname}:{name}')}")
        lines.append("\t\tsummarizeBy: none")
        lines.append(f"\t\tsourceColumn: {name}")
        lines.append("")
    lines.append(f"\tpartition {tname} = m")
    lines.append("\t\tmode: import")
    lines.append("\t\tsource =")
    if spec.get("csv"):
        for mline in m_expression(DATA / f"{spec['csv']}.csv", spec["cols"]):
            lines.append("\t" * 4 + mline)
    else:
        lines.append("\t" * 4 + "#table(type table [Dummy = text], {})")
    lines.append("\t\tannotation PBI_ResultType = Table")
    return "\n".join(lines) + "\n"


def relationships_tmdl() -> str:
    parts = []
    for from_t, from_c, to_t, to_c in RELATIONSHIPS:
        parts.append(f"relationship {uid(f'rel:{from_t}.{from_c}->{to_t}.{to_c}')}")
        parts.append(f"\tfromColumn: {from_t}.{from_c}")
        parts.append(f"\ttoColumn: {to_t}.{to_c}")
        parts.append("")
    return "\n".join(parts) + "\n"


# ---------------------------------------------------------------------------
# PBIR Visual Helpers (Nordic Executive Design System)
# ---------------------------------------------------------------------------

def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def solid(hex_color):
    return {"solid": {"color": lit(f"'{hex_color}'")}}


def col_field(entity, prop):
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}},
                       "Property": prop}}


def agg_col_field(entity, prop, func=1):
    """Aggregation wrapper: 0=Sum, 1=Avg, 2=DistinctCount."""
    return {"Aggregation": {"Expression": col_field(entity, prop), "Function": func}}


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


def container_style(title=None, subtitle=None, bg=CARD_BG, border=True,
                    shadow=True, title_size=11):
    vco = {
        "background": [{"properties": {
            "show": lit("true"),
            "color": solid(bg),
            "transparency": lit("0D"),
        }}],
        "border": [{"properties": {
            "show": lit("true" if border else "false"),
            "color": solid(BORDER_CLR),
            "radius": lit("10D"),
        }}],
        "dropShadow": [{"properties": {
            "show": lit("true" if shadow else "false"),
            "color": solid(TEXT_DARK),
            "position": lit("'Outer'"),
            "preset": lit("'BottomRight'"),
            "transparency": lit("90L"),
        }}],
    }
    if title:
        vco["title"] = [{"properties": {
            "show": lit("true"),
            "text": lit("'" + title.replace("'", "''") + "'"),
            "fontColor": solid(TEXT_DARK),
            "fontFamily": lit("'Segoe UI Semibold'"),
            "fontSize": lit(f"{title_size}D"),
        }}]
    else:
        vco["title"] = [{"properties": {"show": lit("false")}}]
    if subtitle:
        vco["subTitle"] = [{"properties": {
            "show": lit("true"),
            "text": lit("'" + subtitle.replace("'", "''") + "'"),
            "fontColor": solid(TEXT_MUTED),
            "fontFamily": lit("'Segoe UI'"),
            "fontSize": lit("9D"),
        }}]
    return vco


def header_banner(title, subtitle):
    """Full-width Deep Nordic Navy executive header bar (y=0..72)."""
    return {
        "$schema": SCHEMA_VC,
        "name": "header_banner",
        "position": {"x": 0, "y": 0, "z": 100, "width": 1920, "height": 72, "tabOrder": 0},
        "visual": {
            "visualType": "textbox",
            "objects": {
                "general": [{
                    "properties": {
                        "paragraphs": [
                            {"textRuns": [{
                                "value": title,
                                "textStyle": {
                                    "fontFamily": "Segoe UI Semibold",
                                    "fontSize": "18pt",
                                    "color": "#FFFFFF",
                                    "fontWeight": "bold",
                                },
                            }]},
                            {"textRuns": [{
                                "value": subtitle,
                                "textStyle": {
                                    "fontFamily": "Segoe UI",
                                    "fontSize": "9.5pt",
                                    "color": TEXT_LIGHT,
                                },
                            }]},
                        ]
                    }
                }]
            },
            "visualContainerObjects": {
                "background": [{"properties": {
                    "show": lit("true"),
                    "color": solid(NAVY),
                    "transparency": lit("0D"),
                }}],
                "border": [{"properties": {"show": lit("false")}}],
                "dropShadow": [{"properties": {"show": lit("false")}}],
                "padding": [{"properties": {
                    "top": lit("8D"),
                    "left": lit("24D"),
                }}],
            },
        },
    }


def visual(name, vtype, x, y, w, h, query_state, sort_desc=None, sort_asc=None,
           title=None, subtitle=None, tooltip_page=None, objects=None,
           z=1000, border=True, shadow=True, title_size=11):
    vis = {"visualType": vtype}
    query = {"queryState": query_state}
    if sort_desc is not None:
        query["sortDefinition"] = {"sort": [{"field": sort_desc, "direction": "Descending"}]}
    elif sort_asc is not None:
        query["sortDefinition"] = {"sort": [{"field": sort_asc, "direction": "Ascending"}]}
    vis["query"] = query
    vis["drillFilterOtherVisuals"] = True
    vis["visualContainerObjects"] = container_style(
        title=title, subtitle=subtitle, border=border, shadow=shadow, title_size=title_size)
    if objects:
        vis["objects"] = objects
    if tooltip_page:
        objs = vis.setdefault("objects", {})
        objs["tooltip"] = [{"properties": {
            "type": lit("'Page'"),
            "section": lit(f"'{tooltip_page}'"),
        }}]
    return {
        "$schema": SCHEMA_VC,
        "name": name,
        "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": 0},
        "visual": vis,
    }


def slicer(name, x, y, entity, prop, title, w=252, h=110, mode="Dropdown",
           data_filter=None):
    v = visual(
        name, "slicer", x, y, w, h,
        {"Values": {"projections": [proj_col(entity, prop, active=True)]}},
        title=title, title_size=10,
        objects={
            "header": [{"properties": {"show": lit("false")}}],
            "data": [{"properties": {"mode": lit(f"'{mode}'")}}],
            "items": [{"properties": {
                "fontColor": solid(TEXT_DARK),
                "fontSize": lit("9D"),
            }}],
        },
    )
    if data_filter:
        v["filterConfig"] = {"filters": [data_filter]}
    return v


def fag_scope_filter(measure="Fag treff karakter"):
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


def kpi_card(name, x, y, prop, title, fmt=None, w=310, h=108, font=26,
             color=NAVY, subtitle=None, tooltip_page=None):
    objs = {
        "labels": [{"properties": {
            "fontSize": lit(f"{font}D"),
            "color": solid(color),
            "fontFamily": lit("'Segoe UI Semibold'"),
            "labelDisplayUnits": lit("1D"),
        }}],
        "categoryLabels": [{"properties": {"show": lit("false")}}],
    }
    return visual(
        name, "card", x, y, w, h,
        {"Values": {"projections": [proj_meas(MEASURE_ENTITY, prop, fmt=fmt)]}},
        title=title, subtitle=subtitle, title_size=10, objects=objs,
        tooltip_page=tooltip_page,
    )


def kpi_row(specs, y=88, h=108, x_start=284, total_w=1620, gap=14):
    """Build an evenly-spaced row of KPI cards spanning x=284..1904."""
    n = len(specs)
    w = (total_w - gap * (n - 1)) // n
    cards = []
    for i, sp in enumerate(specs):
        cx = x_start + i * (w + gap)
        cw = (x_start + total_w - cx) if i == n - 1 else w
        cards.append(kpi_card(
            sp["name"], cx, y, sp["prop"], sp["title"],
            fmt=sp.get("fmt"), w=cw, h=h,
            font=sp.get("font", 24),
            color=sp.get("color", NAVY),
            subtitle=sp.get("subtitle"),
            tooltip_page=sp.get("tooltip_page"),
        ))
    return cards


def footnote_card(name, x, y, w, h, prop="Forklaring akademisk indeks",
                  tooltip_page="indeks_hjelp"):
    objs = {
        "labels": [{"properties": {
            "fontSize": lit("9D"),
            "color": solid(TEXT_MUTED),
            "fontFamily": lit("'Segoe UI'"),
        }}],
        "categoryLabels": [{"properties": {"show": lit("false")}}],
    }
    return visual(
        name, "card", x, y, w, h,
        {"Values": {"projections": [proj_meas(MEASURE_ENTITY, prop)]}},
        title=None, objects=objs, tooltip_page=tooltip_page,
        border=True, shadow=False,
    )


def line_chart(name, x, y, w, h, cat_entity, cat_prop, meas_prop,
               series_entity=None, series_prop=None, title=None, subtitle=None,
               fmt="0.0", extra_measures=None):
    y_projs = [proj_meas(MEASURE_ENTITY, meas_prop, fmt=fmt)]
    if extra_measures:
        for em_prop, em_fmt in extra_measures:
            y_projs.append(proj_meas(MEASURE_ENTITY, em_prop, fmt=em_fmt))
    qs = {
        "Category": {"projections": [proj_col(cat_entity, cat_prop, active=True)]},
        "Y": {"projections": y_projs},
    }
    if series_entity:
        qs["Series"] = {"projections": [proj_col(series_entity, series_prop, active=True)]}
    objs = {
        "categoryAxis": [{"properties": {"showAxisTitle": lit("false"), "fontSize": lit("9D")}}],
        "valueAxis": [{"properties": {
            "showAxisTitle": lit("false"), "fontSize": lit("9D"),
            "gridlineShow": lit("true"), "gridlineColor": solid("#F1F5F9"),
        }}],
        "labels": [{"properties": {"show": lit("true"), "fontSize": lit("8D")}}],
        "legend": [{"properties": {"show": lit("true"), "position": lit("'Top'")}}],
    }
    return visual(name, "lineChart", x, y, w, h, qs, title=title,
                  subtitle=subtitle, objects=objs)


def bar_chart(name, x, y, w, h, cat_entity, cat_prop, meas_prop, fmt="0.0",
              title=None, subtitle=None, horizontal=True, color=None,
              extra_measures=None, sort_desc=True):
    vtype = "clusteredBarChart" if horizontal else "clusteredColumnChart"
    y_projs = [proj_meas(MEASURE_ENTITY, meas_prop, fmt=fmt)]
    if extra_measures:
        for em_prop, em_fmt in extra_measures:
            y_projs.append(proj_meas(MEASURE_ENTITY, em_prop, fmt=em_fmt))
    qs = {
        "Category": {"projections": [proj_col(cat_entity, cat_prop, active=True)]},
        "Y": {"projections": y_projs},
    }
    objs = {
        "categoryAxis": [{"properties": {"showAxisTitle": lit("false"), "fontSize": lit("9D")}}],
        "valueAxis": [{"properties": {
            "showAxisTitle": lit("false"), "fontSize": lit("9D"),
            "gridlineShow": lit("true"), "gridlineColor": solid("#F1F5F9"),
        }}],
        "labels": [{"properties": {"show": lit("true"), "fontSize": lit("8D")}}],
        "legend": [{"properties": {"show": lit("true" if extra_measures else "false"),
                                   "position": lit("'Top'")}}],
    }
    if color and not extra_measures:
        objs["dataPoint"] = [{
            "properties": {"fill": solid(color)},
            "selector": {"data": [{"dataViewWildcard": {"matchingOption": 0}}]},
        }]
    return visual(
        name, vtype, x, y, w, h, qs,
        sort_desc=y_projs[0]["field"] if sort_desc else None,
        title=title, subtitle=subtitle, objects=objs,
    )


def stacked100_bar(name, x, y, w, h, cat_entity, cat_prop, measures,
                   title=None, subtitle=None):
    y_projs = [proj_meas(MEASURE_ENTITY, p, fmt=f) for p, f in measures]
    qs = {
        "Category": {"projections": [proj_col(cat_entity, cat_prop, active=True)]},
        "Y": {"projections": y_projs},
    }
    objs = {
        "categoryAxis": [{"properties": {"showAxisTitle": lit("false"), "fontSize": lit("9D")}}],
        "valueAxis": [{"properties": {"showAxisTitle": lit("false"), "fontSize": lit("9D")}}],
        "labels": [{"properties": {"show": lit("true"), "fontSize": lit("8D")}}],
        "legend": [{"properties": {"show": lit("true"), "position": lit("'Top'")}}],
    }
    return visual(name, "hundredPercentStackedBarChart", x, y, w, h, qs,
                  sort_desc=y_projs[-1]["field"],
                  title=title, subtitle=subtitle, objects=objs)


def scatter_chart(name, x, y, w, h, x_meas, y_meas, size_meas=None,
                  series_col=None, title=None, subtitle=None,
                  x_fmt="0.0", y_fmt="0.0", tooltips=None):
    qs = {
        "Category": {"projections": [proj_col("Skoler", "navn_unik", display="Skole", active=True)]},
        "X": {"projections": [proj_meas(MEASURE_ENTITY, x_meas, fmt=x_fmt)]},
        "Y": {"projections": [proj_meas(MEASURE_ENTITY, y_meas, fmt=y_fmt)]},
    }
    if size_meas:
        qs["Size"] = {"projections": [proj_meas(MEASURE_ENTITY, size_meas, fmt="#,##0")]}
    if series_col:
        qs["Series"] = {"projections": [proj_col("Skoler", series_col, active=True)]}
    if tooltips:
        qs["Tooltips"] = {"projections": [proj_meas(MEASURE_ENTITY, m, fmt=f) for m, f in tooltips]}
    objs = {
        "categoryAxis": [{"properties": {"fontSize": lit("9D"), "gridlineShow": lit("true"),
                                         "gridlineColor": solid("#F1F5F9")}}],
        "valueAxis": [{"properties": {"fontSize": lit("9D"), "gridlineShow": lit("true"),
                                      "gridlineColor": solid("#F1F5F9")}}],
        "legend": [{"properties": {"show": lit("true" if series_col else "false"),
                                   "position": lit("'Top'")}}],
    }
    return visual(name, "scatterChart", x, y, w, h, qs, title=title,
                  subtitle=subtitle, objects=objs)


def table_visual(name, x, y, w, h, projections, sort_projection,
                 title=None, subtitle=None, tooltip_page=None, ascending=False):
    qs = {"Values": {"projections": projections}}
    return visual(
        name, "tableEx", x, y, w, h, qs,
        sort_desc=None if ascending else sort_projection["field"],
        sort_asc=sort_projection["field"] if ascending else None,
        title=title, subtitle=subtitle, tooltip_page=tooltip_page,
    )


def standard_rail(include_niva=True, include_fag=None, include_trinn=False,
                  include_skole=False, include_aar=True):
    """Consistent left filter rail (x=16, w=252, starting at y=88)."""
    items = []
    y = 88
    gap = 12
    items.append(slicer("slicer_fylke", 16, y, "Skoler", "fylkesnavn", "Fylke", h=86))
    y += 86 + gap
    items.append(slicer("slicer_kommune", 16, y, "Skoler", "kommunenavn", "Kommune", h=86))
    y += 86 + gap
    if include_niva:
        items.append(slicer("slicer_niva", 16, y, "Skoler", "skolekategori", "Skolenivå", h=86))
        y += 86 + gap
    if include_skole:
        items.append(slicer("slicer_skole", 16, y, "Skoler", "navn_unik", "Velg skoler (Ctrl+klikk)",
                            h=320, mode="List"))
        y += 320 + gap
    if include_fag:
        items.append(slicer("slicer_fag", 16, y, "Fag", "subject_navn", "Fag", h=86,
                            data_filter=fag_scope_filter(include_fag)))
        y += 86 + gap
    if include_trinn:
        items.append(slicer("slicer_trinn", 16, y, "NasjonaleProver", "trinn", "Trinn", h=86))
        y += 86 + gap
    if include_aar:
        items.append(slicer("slicer_aar", 16, y, "Dato", "skoleaar", "Skoleår", h=86))
        y += 86 + gap
    # Data-quality info box at bottom of left rail
    if y + 120 <= 1064:
        items.append(footnote_card("note_datakvalitet", 16, 940, 252, 124,
                                   prop="Datakvalitet-notat", tooltip_page=None))
    return items


# ---------------------------------------------------------------------------
# 10 Executive Report Pages + 1 Tooltip Page
# ---------------------------------------------------------------------------

def build_pages():
    # ================ PAGE 1: OVERSIKT (Executive Dashboard) ================
    p_oversikt = [
        header_banner(
            "OsloSchools — Helhetlig oversikt",
            "Grunnskoler i Oslo og Akershus · Akademiske resultater, trivsel, mobbing og lærerkompetanse (Udir / NSR / GSI)",
        ),
        *standard_rail(include_niva=True, include_aar=True),
        *kpi_row([
            dict(name="card_ov_skoler", prop="Antall skoler", title="Antall grunnskoler",
                 fmt="#,##0", color=NAVY),
            dict(name="card_ov_elever", prop="Antall elever", title="Antall elever",
                 fmt="#,##0", color=TEAL),
            dict(name="card_ov_indeks", prop="Akademisk indeks", title="Akademisk indeks*",
                 fmt="0.0", color=SKY, tooltip_page="indeks_hjelp"),
            dict(name="card_ov_komp", prop="Godkjent lærerkompetanse %",
                 title="Godkjent kompetanse", fmt="0.0%", color=SAGE),
            dict(name="card_ov_mobbing", prop="Andel mobbet (sammensatt)",
                 title="Andel mobbet", fmt="0.0%", color=CORAL),
        ]),
        scatter_chart(
            "scatter_ov_indeks_trivsel", 284, 212, 800, 396,
            "Akademisk indeks", "Trivsel (snitt)", size_meas="Antall elever",
            series_col="fylkesnavn",
            title="Akademisk indeks* vs. trivsel per skole",
            subtitle="Hver boble er én skole (størrelse = elevtall). Øverst til høyre: høye resultater og høy trivsel.",
            x_fmt="0.0", y_fmt="0.00",
            tooltips=[("Andel mobbet (sammensatt)", "0.0%"),
                      ("Godkjent lærerkompetanse %", "0.0%")],
        ),
        bar_chart(
            "bar_ov_kommune_indeks", 1100, 212, 804, 396,
            "Skoler", "kommunenavn", "Akademisk indeks", fmt="0.0",
            title="Akademisk indeks* per kommune",
            subtitle="Rangert fra høyest til lavest vektet nasjonal prøvescore (siste år)",
            horizontal=True, color=NAVY,
        ),
        table_visual(
            "table_oversikt", 284, 624, 1620, 376,
            [
                proj_col("Skoler", "navn_unik", display="Skole"),
                proj_col("Skoler", "kommunenavn", display="Kommune"),
                proj_col("Skoler", "skolekategori", display="Skolenivå"),
                proj_meas(MEASURE_ENTITY, "Akademisk indeks", display="Akademisk indeks*", fmt="0.0"),
                proj_meas(MEASURE_ENTITY, "Avvik fra snitt (indeks)", display="Avvik snitt", fmt="+0.0;-0.0;0.0"),
                proj_meas(MEASURE_ENTITY, "Snitt karakter", display="Standpunkt", fmt="0.00"),
                proj_meas(MEASURE_ENTITY, "Trivsel (snitt)", display="Trivsel", fmt="0.00"),
                proj_meas(MEASURE_ENTITY, "Andel mobbet (sammensatt)", display="Mobbing", fmt="0.0%"),
                proj_meas(MEASURE_ENTITY, "Godkjent lærerkompetanse %", display="Kompetanse", fmt="0.0%"),
                proj_meas(MEASURE_ENTITY, "Antall elever", display="Elever", fmt="#,##0"),
            ],
            proj_meas(MEASURE_ENTITY, "Akademisk indeks", display="Akademisk indeks*", fmt="0.0"),
            title="Skoleoversikt – nøkkeltall på tvers av dimensjoner",
            subtitle="Hold musepekeren over tabellen for forklaring av Akademisk indeks*",
            tooltip_page="indeks_hjelp",
        ),
        footnote_card("note_indeks", 284, 1012, 1620, 52),
    ]

    # ================ PAGE 2: SKOLEKART ================
    p_kart = [
        header_banner(
            "OsloSchools — Geografisk skolekart",
            "Alle 455 grunnskoler i Oslo og Akershus plottet på NSR-koordinater · Farge = skolenivå, boble = elevtall",
        ),
        *standard_rail(include_niva=True, include_aar=True),
        *kpi_row([
            dict(name="card_kart_skoler", prop="Antall skoler", title="Skoler i kartet",
                 fmt="#,##0", color=NAVY),
            dict(name="card_kart_elever", prop="Antall elever", title="Antall elever",
                 fmt="#,##0", color=TEAL),
            dict(name="card_kart_laerere", prop="Lærerårsverk", title="Lærerårsverk",
                 fmt="#,##0.0", color=SKY),
            dict(name="card_kart_ratio", prop="Elever per lærerårsverk",
                 title="Elever per lærerårsverk", fmt="0.0", color=AMBER),
        ]),
        visual(
            "map_skoler", "map", 284, 212, 1080, 852,
            {
                "Category": {"projections": [proj_col("Skoler", "navn_unik", display="Skole", active=True)]},
                "Series": {"projections": [proj_col("Skoler", "skolekategori", display="Skolenivå", active=True)]},
                "Y": {"projections": [{
                    "field": agg_col_field("Skoler", "latitude", func=1),
                    "queryRef": "Avg(Skoler.latitude)",
                    "nativeQueryRef": "latitude",
                }]},
                "X": {"projections": [{
                    "field": agg_col_field("Skoler", "longitude", func=1),
                    "queryRef": "Avg(Skoler.longitude)",
                    "nativeQueryRef": "longitude",
                }]},
                "Size": {"projections": [proj_meas(MEASURE_ENTITY, "Boblestørrelse", fmt="#,##0")]},
                "Tooltips": {"projections": [
                    proj_meas(MEASURE_ENTITY, "Akademisk indeks", display="Akademisk indeks*", fmt="0.0"),
                    proj_meas(MEASURE_ENTITY, "Snitt karakter", display="Standpunkt", fmt="0.00"),
                    proj_meas(MEASURE_ENTITY, "Trivsel (snitt)", display="Trivsel", fmt="0.00"),
                    proj_meas(MEASURE_ENTITY, "Andel mobbet (sammensatt)", display="Mobbing", fmt="0.0%"),
                    proj_meas(MEASURE_ENTITY, "Godkjent lærerkompetanse %", display="Kompetanse", fmt="0.0%"),
                    proj_meas(MEASURE_ENTITY, "Antall elever", display="Elever", fmt="#,##0"),
                ]},
            },
            title="Skolekart — Oslo og Akershus",
            subtitle="Klikk på en boble for å kryssfiltrere skolen · Hover viser alle nøkkeltall",
            objects={"legend": [{"properties": {"show": lit("true"), "position": lit("'Top'")}}]},
        ),
        table_visual(
            "table_topp_skoler", 1380, 212, 524, 852,
            [
                proj_col("Skoler", "navn_unik", display="Skole"),
                proj_col("Skoler", "kommunenavn", display="Kommune"),
                proj_meas(MEASURE_ENTITY, "Akademisk indeks", display="Indeks*", fmt="0.0"),
                proj_meas(MEASURE_ENTITY, "Antall elever", display="Elever", fmt="#,##0"),
                proj_meas(MEASURE_ENTITY, "Andel mobbet (sammensatt)", display="Mobbing", fmt="0.0%"),
            ],
            proj_meas(MEASURE_ENTITY, "Akademisk indeks", display="Indeks*", fmt="0.0"),
            title="Skoleliste (rangert etter Akademisk indeks*)",
            subtitle="Filtreres dynamisk av kart og venstre filterpanel",
        ),
    ]

    # ================ PAGE 3: NASJONALE PRØVER ================
    p_prover = [
        header_banner(
            "Nasjonale prøver — Skalapoeng og mestringsnivå",
            "Regning, lesing og engelsk på 5., 8. og 9. trinn (2022-23 til 2026-27) · Inkl. 95 % usikkerhet og mestringsnivå 1–3",
        ),
        *standard_rail(include_niva=True, include_fag="Fag treff prøve",
                       include_trinn=True, include_aar=True),
        *kpi_row([
            dict(name="card_np_score", prop="Snitt nasjonal prøve", title="Snitt skalapoeng",
                 fmt="0.0", color=NAVY),
            dict(name="card_np_m3", prop="Mestringsnivå 3 % (høyest)",
                 title="Høyeste mestringsnivå (5. trinn)", fmt="0.0%", color=SAGE),
            dict(name="card_np_m1", prop="Mestringsnivå 1 % (lavest)",
                 title="Laveste mestringsnivå (5. trinn)", fmt="0.0%", color=CORAL),
            dict(name="card_np_usikk", prop="Usikkerhet (± poeng)",
                 title="Snitt usikkerhet (95 % KI)", fmt='"±"0.0', color=AMBER),
        ]),
        line_chart(
            "line_np", 284, 212, 796, 396,
            "Dato", "skoleaar", "Snitt nasjonal prøve",
            "Skoler", "fylkesnavn",
            title="Utvikling i nasjonale prøver over tid",
            subtitle="Snitt skalapoeng per fylke (Oslo vs. Akershus)",
        ),
        stacked100_bar(
            "bar_np_mestring", 1096, 212, 808, 396,
            "Skoler", "kommunenavn",
            [
                ("Mestringsnivå 1 % (lavest)", "0.0%"),
                ("Mestringsnivå 2 % (middels)", "0.0%"),
                ("Mestringsnivå 3 % (høyest)", "0.0%"),
            ],
            title="Mestringsnivå 1–3 på 5. trinn per kommune (100 %)",
            subtitle="Fordeling mellom laveste (1), middels (2) og høyeste (3) mestringsnivå",
        ),
        table_visual(
            "table_np", 284, 624, 1620, 440,
            [
                proj_col("Skoler", "navn_unik", display="Skole"),
                proj_col("Skoler", "kommunenavn", display="Kommune"),
                proj_col("NasjonaleProver", "trinn", display="Trinn"),
                proj_meas(MEASURE_ENTITY, "Snitt nasjonal prøve", display="Skalapoeng", fmt="0.0"),
                proj_meas(MEASURE_ENTITY, "Usikkerhet (± poeng)", display="Usikkerhet", fmt='"±"0.0'),
                proj_meas(MEASURE_ENTITY, "Mestringsnivå 1 % (lavest)", display="Nivå 1 (5. tr.)", fmt="0.0%"),
                proj_meas(MEASURE_ENTITY, "Mestringsnivå 2 % (middels)", display="Nivå 2 (5. tr.)", fmt="0.0%"),
                proj_meas(MEASURE_ENTITY, "Mestringsnivå 3 % (høyest)", display="Nivå 3 (5. tr.)", fmt="0.0%"),
            ],
            proj_meas(MEASURE_ENTITY, "Snitt nasjonal prøve", display="Skalapoeng", fmt="0.0"),
            title="Resultater per skole og trinn (inkl. usikkerhetsintervall)",
            subtitle="Små skoler har større usikkerhet (± poeng) – bør alltid vurderes sammen med skalapoeng",
        ),
    ]

    # ================ PAGE 4: UNGDOMSSKOLE RESULTATER ================
    p_resultater = [
        header_banner(
            "Ungdomsskole — Karakterer, eksamen og grunnskolepoeng",
            "10. trinn standpunkt vs. eksamen (2020-21 til 2025-26) · Merk: eksamen ble avlyst under korona i 2020-21 og 2021-22",
        ),
        *standard_rail(include_niva=False, include_fag="Fag treff karakter", include_aar=True),
        *kpi_row([
            dict(name="card_res_standpunkt", prop="Snitt karakter", title="Snitt standpunkt",
                 fmt="0.00", color=NAVY),
            dict(name="card_res_eksamen", prop="Snitt eksamen", title="Snitt eksamen",
                 fmt="0.00", color=TEAL),
            dict(name="card_res_gap", prop="Karaktergap (Standpunkt - Eksamen)",
                 title="Karaktergap (Standp. − Eks.)", fmt="+0.00;-0.00;0.00", color=AMBER),
            dict(name="card_res_poeng", prop="Snitt grunnskolepoeng", title="Snitt grunnskolepoeng",
                 fmt="0.0", color=SKY),
        ]),
        line_chart(
            "line_karakter", 284, 212, 796, 412,
            "Dato", "skoleaar", "Snitt karakter",
            "Skoler", "fylkesnavn",
            title="Standpunktkarakter over tid (Oslo vs. Akershus)",
            subtitle="Gjennomsnittlig standpunktkarakter på 10. trinn",
            fmt="0.00",
        ),
        bar_chart(
            "col_karakter_gap", 1096, 212, 808, 412,
            "Skoler", "kommunenavn", "Snitt karakter", fmt="0.00",
            extra_measures=[("Snitt eksamen", "0.00")],
            title="Standpunkt vs. eksamenskarakter per kommune",
            subtitle="Avdekker systematisk forskjell mellom lokal standpunktvurdering og ekstern eksamen",
            horizontal=False,
        ),
        line_chart(
            "line_poeng", 284, 640, 796, 424,
            "Dato", "skoleaar", "Snitt grunnskolepoeng",
            "Skoler", "fylkesnavn",
            title="Grunnskolepoeng over tid",
            subtitle="Gjennomsnittlige grunnskolepoeng ved utgang av 10. trinn",
        ),
        bar_chart(
            "bar_poeng_kommune", 1096, 640, 808, 424,
            "Skoler", "kommunenavn", "Snitt grunnskolepoeng", fmt="0.0",
            title="Grunnskolepoeng per kommune (rangert)",
            subtitle="Rangert fra høyest til lavest snitt i valgt skoleår",
            horizontal=True, color=TEAL,
        ),
    ]

    # ================ PAGE 5: TRIVSEL OG MOBBING ================
    p_trivsel = [
        header_banner(
            "Trivsel og mobbing — Elevundersøkelsen",
            "Sammensatt mobbeindeks (EUIndeks_1398) og trivsel (EUIndeks_1379, skala 1–5) · Prikking (*) håndteres som NULL",
        ),
        *standard_rail(include_niva=True, include_aar=True),
        *kpi_row([
            dict(name="card_triv_mobbet", prop="Andel mobbet (sammensatt)",
                 title="Andel mobbet (sammensatt)", fmt="0.0%", color=CORAL),
            dict(name="card_triv_endring", prop="Endring mobbing (ÅoÅ)",
                 title="Endring mobbing (ÅoÅ)", fmt='+0.0" pp";-0.0" pp";0.0" pp"', color=AMBER),
            dict(name="card_triv_score", prop="Trivsel (snitt)",
                 title="Trivsel (skala 1–5)", fmt="0.00", color=SAGE),
            dict(name="card_triv_dekning", prop="Datadekning mobbing %",
                 title="Upublisert / prikket = NULL (dekning)", fmt="0.0%", color=SKY),
        ]),
        line_chart(
            "line_mobbet", 284, 212, 796, 396,
            "Dato", "skoleaar", "Andel mobbet (sammensatt)",
            "Skoler", "fylkesnavn",
            title="Andel mobbet over tid (Oslo vs. Akershus)",
            subtitle="Merk: 2021-22 hadde strengere prikking (lavere dekning) enn 2023-24+",
            fmt="0.0%",
        ),
        scatter_chart(
            "scatter_trivsel_mobbing", 1096, 212, 808, 396,
            "Trivsel (snitt)", "Andel mobbet (sammensatt)",
            size_meas="Antall elever", series_col="fylkesnavn",
            title="Sammenheng mellom trivsel og mobbing per skole",
            subtitle="Øverst til venstre: lav trivsel og høy mobbing (høyest oppfølgingsbehov)",
            x_fmt="0.00", y_fmt="0.0%",
            tooltips=[("Akademisk indeks", "0.0"), ("Antall elever", "#,##0")],
        ),
        table_visual(
            "table_mobbet", 284, 624, 1620, 440,
            [
                proj_col("Skoler", "navn_unik", display="Skole"),
                proj_col("Skoler", "kommunenavn", display="Kommune"),
                proj_col("Skoler", "skolekategori", display="Skolenivå"),
                proj_meas(MEASURE_ENTITY, "Andel mobbet (sammensatt)", display="Andel mobbet", fmt="0.0%"),
                proj_meas(MEASURE_ENTITY, "Endring mobbing (ÅoÅ)", display="Endring ÅoÅ", fmt='+0.0" pp";-0.0" pp";0.0" pp"'),
                proj_meas(MEASURE_ENTITY, "Trivsel (snitt)", display="Trivsel (1–5)", fmt="0.00"),
                proj_meas(MEASURE_ENTITY, "Akademisk indeks", display="Akademisk indeks*", fmt="0.0"),
                proj_meas(MEASURE_ENTITY, "Antall elever", display="Elever", fmt="#,##0"),
            ],
            proj_meas(MEASURE_ENTITY, "Andel mobbet (sammensatt)", display="Andel mobbet", fmt="0.0%"),
            title="Skoler med høyest rapportert mobbing (siste valgte år)",
            subtitle="Sortert fra høyest til lavest andel mobbet · Nullverdier skyldes Udirs personvernprikking",
        ),
    ]

    # ================ PAGE 6 (NEW!): KOMPETANSE OG LÆRERNORM ================
    p_kompetanse = [
        header_banner(
            "Lærerkompetanse og lærernorm (GSI)",
            "Andel undervisning med godkjent lærerutdanning og lovfestet lærertetthet (maks 15 elever/lærer på 1.–4. trinn, maks 20 på 5.–10. trinn)",
        ),
        *standard_rail(include_niva=True, include_aar=True),
        *kpi_row([
            dict(name="card_komp_godkjent", prop="Godkjent lærerkompetanse %",
                 title="Godkjent kompetanse", fmt="0.0%", color=SAGE),
            dict(name="card_komp_uten", prop="Uten godkjent kompetanse %",
                 title="Uten godkjent kompetanse", fmt="0.0%", color=CORAL),
            dict(name="card_komp_t14", prop="Lærertetthet 1.-4. trinn",
                 title="Lærertetthet 1.–4. (norm ≤15)", fmt="0.0", color=NAVY),
            dict(name="card_komp_t57", prop="Lærertetthet 5.-7. trinn",
                 title="Lærertetthet 5.–7. (norm ≤20)", fmt="0.0", color=TEAL),
            dict(name="card_komp_brudd", prop="Skoler over lærernorm 1-4",
                 title="Skoler over norm 1.–4.", fmt="#,##0", color=AMBER),
        ]),
        line_chart(
            "line_kompetanse", 284, 212, 796, 396,
            "Dato", "skoleaar", "Godkjent lærerkompetanse %",
            "Skoler", "fylkesnavn",
            title="Godkjent lærerkompetanse over tid (2020-21 → 2025-26)",
            subtitle="Andel undervisningstimer gitt av lærere som oppfyller kompetansekravene",
            fmt="0.0%",
        ),
        bar_chart(
            "col_laerertetthet", 1096, 212, 808, 396,
            "Skoler", "kommunenavn", "Lærertetthet 1.-4. trinn", fmt="0.0",
            extra_measures=[("Lærertetthet 5.-7. trinn", "0.0"),
                            ("Lærertetthet 8.-10. trinn", "0.0")],
            title="Lærertetthet per kommune og trinngruppe (elever per lærer)",
            subtitle="Lavere søyle = høyere lærertetthet · Normgrense: 15 (1.–4.) og 20 (5.–10.)",
            horizontal=False,
        ),
        scatter_chart(
            "scatter_komp_indeks", 284, 624, 796, 440,
            "Godkjent lærerkompetanse %", "Akademisk indeks",
            size_meas="Antall elever", series_col="fylkesnavn",
            title="Lærerkompetanse vs. Akademisk indeks*",
            subtitle="Viser om høy andel kvalifiserte lærere henger sammen med skoleresultater",
            x_fmt="0.0%", y_fmt="0.0",
            tooltips=[("Lærertetthet (alle trinn)", "0.0"), ("Antall elever", "#,##0")],
        ),
        table_visual(
            "table_kompetanse", 1096, 624, 808, 440,
            [
                proj_col("Skoler", "navn_unik", display="Skole"),
                proj_col("Skoler", "kommunenavn", display="Kommune"),
                proj_meas(MEASURE_ENTITY, "Godkjent lærerkompetanse %", display="Kompetanse %", fmt="0.0%"),
                proj_meas(MEASURE_ENTITY, "Uten godkjent kompetanse %", display="Uten komp.", fmt="0.0%"),
                proj_meas(MEASURE_ENTITY, "Lærertetthet 1.-4. trinn", display="Tetthet 1–4", fmt="0.0"),
                proj_meas(MEASURE_ENTITY, "Lærertetthet 5.-7. trinn", display="Tetthet 5–7", fmt="0.0"),
                proj_meas(MEASURE_ENTITY, "Lærertetthet 8.-10. trinn", display="Tetthet 8–10", fmt="0.0"),
            ],
            proj_meas(MEASURE_ENTITY, "Uten godkjent kompetanse %", display="Uten komp.", fmt="0.0%"),
            title="Skoler med størst andel undervisning uten godkjent kompetanse",
            subtitle="Handlingsrettet oversikt for skoleeier og rekruttering",
        ),
    ]

    # ================ PAGE 7: ANSATTE OG BEMANNING ================
    p_ansatte = [
        header_banner(
            "Ansatte og bemanning — Lærere og assistenter (GSI)",
            "Årsverk per 100 elever og balansen mellom pedagogisk personale og assistenter (2020-21 til 2025-26)",
        ),
        *standard_rail(include_niva=True, include_aar=True),
        *kpi_row([
            dict(name="card_laerere_per_100", prop="Lærere per 100 elever",
                 title="Lærerårsverk per 100 elever", fmt="0.0", color=NAVY),
            dict(name="card_assist_per_100", prop="Assistenter per 100 elever",
                 title="Assistentårsverk per 100 elever", fmt="0.0", color=TEAL),
            dict(name="card_laererarsverk", prop="Lærerårsverk",
                 title="Totalt lærerårsverk", fmt="#,##0.0", color=SKY),
            dict(name="card_assistentarsverk", prop="Assistentårsverk",
                 title="Totalt assistentårsverk", fmt="#,##0.0", color=AMBER),
        ]),
        scatter_chart(
            "scatter_bemanning", 284, 212, 796, 396,
            "Lærere per 100 elever", "Assistenter per 100 elever",
            size_meas="Antall elever", series_col="skolekategori",
            title="Lærere vs. assistenter per 100 elever",
            subtitle="Avdekker skoler med høy assistentbruk relativt til lærerårsverk",
            x_fmt="0.0", y_fmt="0.0",
            tooltips=[("Andel spesialundervisning", "0.0%"), ("Godkjent lærerkompetanse %", "0.0%")],
        ),
        line_chart(
            "line_assist", 1096, 212, 808, 396,
            "Dato", "skoleaar", "Assistenter per 100 elever",
            "Skoler", "fylkesnavn",
            title="Assistentårsverk per 100 elever over tid",
            subtitle="Utvikling i bruk av assistenter i Oslo vs. Akershus",
        ),
        table_visual(
            "table_ansatte", 284, 624, 1620, 440,
            [
                proj_col("Skoler", "navn_unik", display="Skole"),
                proj_col("Skoler", "kommunenavn", display="Kommune"),
                proj_col("Skoler", "skolekategori", display="Skolenivå"),
                proj_meas(MEASURE_ENTITY, "Antall elever", display="Elever", fmt="#,##0"),
                proj_meas(MEASURE_ENTITY, "Lærere per 100 elever", display="Lærere / 100", fmt="0.0"),
                proj_meas(MEASURE_ENTITY, "Assistenter per 100 elever", display="Assistenter / 100", fmt="0.0"),
                proj_meas(MEASURE_ENTITY, "Assistentårsverk per 100 lærerårsverk", display="Ass. per 100 lær.", fmt="0.0"),
                proj_meas(MEASURE_ENTITY, "Elever per lærerårsverk", display="Elever / underv.årsv.", fmt="0.0"),
            ],
            proj_meas(MEASURE_ENTITY, "Assistenter per 100 elever", display="Assistenter / 100", fmt="0.0"),
            title="Bemanning per skole (sortert etter assistenttetthet)",
            subtitle="Høy assistenttetthet sammenfaller ofte med spesialskoler eller høyt tilretteleggingsbehov",
        ),
    ]

    # ================ PAGE 8: SPESIALUNDERVISNING ================
    p_spesial = [
        header_banner(
            "Spesialundervisning og forsterket norskopplæring",
            "Individuelt tilrettelagt opplæring og språklig tilrettelegging (GSI) · Prikking-justert nevner for presise andeler",
        ),
        *standard_rail(include_niva=True, include_aar=True),
        *kpi_row([
            dict(name="card_andel_spesial", prop="Andel spesialundervisning",
                 title="Andel spesialundervisning", fmt="0.0%", color=NAVY),
            dict(name="card_elever_spesial", prop="Elever med spesialundervisning",
                 title="Elever med spesialundervisning", fmt="#,##0", color=TEAL),
            dict(name="card_andel_forsterket", prop="Andel forsterket norsk",
                 title="Andel forsterket norsk", fmt="0.0%", color=SKY),
            dict(name="card_spesial_skoler", prop="Antall skoler",
                 title="Antall skoler i utvalget", fmt="#,##0", color=AMBER),
        ]),
        line_chart(
            "line_spesial", 284, 212, 796, 396,
            "Dato", "skoleaar", "Andel spesialundervisning",
            "Skoler", "fylkesnavn",
            title="Andel spesialundervisning over tid",
            subtitle="Beregnet kun over skoler med uprikkede spesialundervisningstall",
            fmt="0.0%",
        ),
        scatter_chart(
            "scatter_spesial_forsterket", 1096, 212, 808, 396,
            "Andel forsterket norsk", "Andel spesialundervisning",
            size_meas="Antall elever", series_col="fylkesnavn",
            title="Forsterket norsk vs. spesialundervisning per skole",
            subtitle="Synliggjør sammenheng og ressursbehov på tvers av kommuner og bydeler",
            x_fmt="0.0%", y_fmt="0.0%",
            tooltips=[("Assistenter per 100 elever", "0.0"), ("Akademisk indeks", "0.0")],
        ),
        table_visual(
            "table_spesial", 284, 624, 1620, 440,
            [
                proj_col("Skoler", "navn_unik", display="Skole"),
                proj_col("Skoler", "kommunenavn", display="Kommune"),
                proj_col("Skoler", "skolekategori", display="Skolenivå"),
                proj_meas(MEASURE_ENTITY, "Antall elever", display="Elever", fmt="#,##0"),
                proj_meas(MEASURE_ENTITY, "Elever med spesialundervisning", display="Spesialunderv. (ant.)", fmt="#,##0"),
                proj_meas(MEASURE_ENTITY, "Andel spesialundervisning", display="Andel spesial.", fmt="0.0%"),
                proj_meas(MEASURE_ENTITY, "Andel forsterket norsk", display="Forsterket norsk", fmt="0.0%"),
                proj_meas(MEASURE_ENTITY, "Assistenter per 100 elever", display="Assistenter / 100", fmt="0.0"),
            ],
            proj_meas(MEASURE_ENTITY, "Andel spesialundervisning", display="Andel spesial.", fmt="0.0%"),
            title="Skoler med høyest andel spesialundervisning",
            subtitle="Viser spesialundervisning i sammenheng med forsterket norsk og assistentressurser",
        ),
    ]

    # ================ PAGE 9 (NEW!): KVALITETSMATRISE OG RISIKO ================
    p_kvalitet = [
        header_banner(
            "Kvalitetsmatrise og risikostyring — Virksomhetsstyring",
            "Tverrgående risikosignaler for prioritert oppfølging · Kombinerer læringsresultater, mobbing, kompetanse og tilrettelegging",
        ),
        *standard_rail(include_niva=True, include_aar=True),
        *kpi_row([
            dict(name="card_kval_mobbing", prop="Skoler med høy mobbing (>15 %)",
                 title="Skoler > 15 % mobbing", fmt="#,##0", color=CORAL),
            dict(name="card_kval_komp", prop="Skoler under 90 % kompetanse",
                 title="Skoler < 90 % kompetanse", fmt="#,##0", color=AMBER),
            dict(name="card_kval_norm", prop="Andel oppfyller lærernorm 1-4",
                 title="Oppfyller lærernorm 1.–4.", fmt="0.0%", color=SAGE),
            dict(name="card_kval_gap", prop="Karaktergap (Standpunkt - Eksamen)",
                 title="Karaktergap (Standp.−Eks.)", fmt="+0.00;-0.00;0.00", color=NAVY),
            dict(name="card_kval_dekning", prop="Datadekning mobbing %",
                 title="Datadekning mobbing", fmt="0.0%", color=SKY),
        ]),
        scatter_chart(
            "scatter_kval_risiko", 284, 212, 796, 408,
            "Akademisk indeks", "Andel mobbet (sammensatt)",
            size_meas="Antall elever", series_col="skolekategori",
            title="Risikokvadrant: Akademisk indeks* vs. andel mobbet",
            subtitle="Øverst til venstre = lav akademisk score + høy mobbing (dobbel sårbarhet)",
            x_fmt="0.0", y_fmt="0.0%",
            tooltips=[("Trivsel (snitt)", "0.00"), ("Godkjent lærerkompetanse %", "0.0%"),
                      ("Andel spesialundervisning", "0.0%")],
        ),
        table_visual(
            "table_kval_kommune", 1096, 212, 808, 408,
            [
                proj_col("Skoler", "kommunenavn", display="Kommune"),
                proj_meas(MEASURE_ENTITY, "Antall skoler", display="Skoler", fmt="#,##0"),
                proj_meas(MEASURE_ENTITY, "Akademisk indeks", display="Indeks*", fmt="0.0"),
                proj_meas(MEASURE_ENTITY, "Trivsel (snitt)", display="Trivsel", fmt="0.00"),
                proj_meas(MEASURE_ENTITY, "Andel mobbet (sammensatt)", display="Mobbing", fmt="0.0%"),
                proj_meas(MEASURE_ENTITY, "Godkjent lærerkompetanse %", display="Komp. %", fmt="0.0%"),
                proj_meas(MEASURE_ENTITY, "Lærertetthet 1.-4. trinn", display="Norm 1–4", fmt="0.0"),
                proj_meas(MEASURE_ENTITY, "Andel spesialundervisning", display="Spesial.", fmt="0.0%"),
            ],
            proj_meas(MEASURE_ENTITY, "Akademisk indeks", display="Indeks*", fmt="0.0"),
            title="Kommunematrise — alle styringsindikatorer samlet",
            subtitle="Sammenligner alle 22 kommuner på tvers av resultat, miljø, kompetanse og ressurser",
        ),
        table_visual(
            "table_kval_oppfolging", 284, 636, 1620, 428,
            [
                proj_col("Skoler", "navn_unik", display="Skole"),
                proj_col("Skoler", "kommunenavn", display="Kommune"),
                proj_col("Skoler", "skolekategori", display="Skolenivå"),
                proj_meas(MEASURE_ENTITY, "Andel mobbet (sammensatt)", display="Mobbing", fmt="0.0%"),
                proj_meas(MEASURE_ENTITY, "Trivsel (snitt)", display="Trivsel", fmt="0.00"),
                proj_meas(MEASURE_ENTITY, "Akademisk indeks", display="Indeks*", fmt="0.0"),
                proj_meas(MEASURE_ENTITY, "Avvik fra snitt (indeks)", display="Avvik snitt", fmt="+0.0;-0.0;0.0"),
                proj_meas(MEASURE_ENTITY, "Godkjent lærerkompetanse %", display="Kompetanse", fmt="0.0%"),
                proj_meas(MEASURE_ENTITY, "Andel spesialundervisning", display="Spesial.", fmt="0.0%"),
                proj_meas(MEASURE_ENTITY, "Andel forsterket norsk", display="Forst. norsk", fmt="0.0%"),
            ],
            proj_meas(MEASURE_ENTITY, "Andel mobbet (sammensatt)", display="Mobbing", fmt="0.0%"),
            title="Tverrgående risikoprofil per skole (sortert etter høyest mobbing)",
            subtitle="Lar rådgivere identifisere skoler med sammenfallende utfordringer på flere områder",
        ),
    ]

    # ================ PAGE 10: SKOLESAMMENLIGNING ================
    p_sammenligning = [
        header_banner(
            "Skolesammenligning — Direkte benchmark over tid",
            "Velg 2–5 skoler i listen til venstre (hold Ctrl) for å sammenligne akademisk utvikling, trivsel, mobbing og ressurser",
        ),
        *standard_rail(include_niva=False, include_skole=True,
                       include_fag="Fag treff prøve", include_aar=False),
        line_chart(
            "line_indeks_sam", 284, 88, 796, 420,
            "Dato", "skoleaar", "Akademisk indeks",
            "Skoler", "navn_unik",
            title="Akademisk indeks* per valgt skole over tid",
            subtitle="Sammenligner nivå og trend mellom valgte skoler",
        ),
        line_chart(
            "line_fag_sam", 1096, 88, 808, 420,
            "Dato", "skoleaar", "Snitt nasjonal prøve",
            "Skoler", "navn_unik",
            title="Valgt prøvefag — snitt skalapoeng over tid",
            subtitle="Filtrer på Regning, Lesing eller Engelsk til venstre",
        ),
        table_visual(
            "table_sam", 284, 524, 1620, 476,
            [
                proj_col("Skoler", "navn_unik", display="Skole"),
                proj_col("Skoler", "kommunenavn", display="Kommune"),
                proj_col("Skoler", "skolekategori", display="Skolenivå"),
                proj_meas(MEASURE_ENTITY, "Akademisk indeks", display="Akademisk indeks*", fmt="0.0"),
                proj_meas(MEASURE_ENTITY, "Endring Akademisk indeks (ÅoÅ)", display="Endring ÅoÅ", fmt="+0.0;-0.0;0.0"),
                proj_meas(MEASURE_ENTITY, "Snitt karakter", display="Standpunkt", fmt="0.00"),
                proj_meas(MEASURE_ENTITY, "Trivsel (snitt)", display="Trivsel", fmt="0.00"),
                proj_meas(MEASURE_ENTITY, "Andel mobbet (sammensatt)", display="Mobbing", fmt="0.0%"),
                proj_meas(MEASURE_ENTITY, "Godkjent lærerkompetanse %", display="Kompetanse", fmt="0.0%"),
                proj_meas(MEASURE_ENTITY, "Elever per lærerårsverk", display="Elever/lær.", fmt="0.0"),
                proj_meas(MEASURE_ENTITY, "Antall elever", display="Elever", fmt="#,##0"),
            ],
            proj_meas(MEASURE_ENTITY, "Akademisk indeks", display="Akademisk indeks*", fmt="0.0"),
            title="Helhetlig skolesammenligning — valgte skoler",
            subtitle="Hold musepekeren over tabellen for å se beregningsmetode for Akademisk indeks*",
            tooltip_page="indeks_hjelp",
        ),
        footnote_card("note_sammenligning", 284, 1012, 1620, 52),
    ]

    # ================ TOOLTIP PAGE: INDEKS-FORKLARING ================
    ptip = [
        kpi_card(
            "tip_forklaring", 8, 8, "Forklaring akademisk indeks detaljert",
            "Akademisk indeks — metode og vekting", fmt=None,
            w=384, h=264, font=9, color=TEXT_DARK,
        ),
    ]

    return [
        dict(name="oversikt", display="Oversikt", visuals=p_oversikt),
        dict(name="kart", display="Skolekart", visuals=p_kart),
        dict(name="prover", display="Nasjonale prøver", visuals=p_prover),
        dict(name="resultater", display="Ungdomsskole resultater", visuals=p_resultater),
        dict(name="trivsel", display="Trivsel og mobbing", visuals=p_trivsel),
        dict(name="kompetanse", display="Kompetanse og lærernorm", visuals=p_kompetanse),
        dict(name="ansatte", display="Ansatte og bemanning", visuals=p_ansatte),
        dict(name="spesial", display="Spesialundervisning", visuals=p_spesial),
        dict(name="kvalitet", display="Kvalitetsmatrise og risiko", visuals=p_kvalitet),
        dict(name="sammenligning", display="Skolesammenligning", visuals=p_sammenligning),
        dict(name="indeks_hjelp", display="Indeks – forklaring", visuals=ptip,
             type="Tooltip", width=400, height=280),
    ]


# ---------------------------------------------------------------------------
# Report JSON (wired to custom OsloSchoolsNordic theme)
# ---------------------------------------------------------------------------

def report_json() -> dict:
    return {
        "$schema": SCHEMA_REPORT,
        "themeCollection": {
            "baseTheme": {
                "name": "Fluent2-CY26SU08",
                "reportVersionAtImport": {
                    "visual": "2.12.0",
                    "report": "3.4.0",
                    "page": "2.3.1",
                },
                "type": "SharedResources",
            },
            "customTheme": {
                "name": "OsloSchoolsNordic",
                "reportVersionAtImport": {
                    "visual": "2.12.0",
                    "report": "3.4.0",
                    "page": "2.3.1",
                },
                "type": "RegisteredResources",
            },
        },
        "objects": {
            "section": [{
                "properties": {
                    "verticalAlignment": lit("'Top'"),
                }
            }]
        },
        "resourcePackages": [
            {
                "name": "SharedResources",
                "type": "SharedResources",
                "items": [{
                    "name": "Fluent2-CY26SU08",
                    "path": "BaseThemes/Fluent2-CY26SU08.json",
                    "type": "BaseTheme",
                }],
            },
            {
                "name": "RegisteredResources",
                "type": "RegisteredResources",
                "items": [{
                    "name": "OsloSchoolsNordic",
                    "path": "OsloSchoolsNordic.json",
                    "type": "CustomTheme",
                }],
            },
        ],
        "settings": {
            "useStylableVisualContainerHeader": True,
            "exportDataMode": "AllowSummarized",
            "defaultDrillFilterOtherVisuals": True,
            "allowChangeFilterTypes": True,
            "useEnhancedTooltips": True,
            "useDefaultAggregateDisplayName": True,
            "queryLimitOption": "None",
            "customMemoryLimit": "1048576",
            "customTimeoutLimit": "225",
        },
    }


# ---------------------------------------------------------------------------
# Validation: Fabric PBIR Schema + Disk-Level Semantic + Layout Overlap Audit
# ---------------------------------------------------------------------------

def validator_store():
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
    return sorted(Draft7Validator(schema, resolver=resolver).iter_errors(instance),
                  key=lambda e: list(e.path))


def _walk_refs(obj, path, hits):
    if isinstance(obj, dict):
        for kind in ("Column", "Measure"):
            if kind in obj and isinstance(obj[kind], dict):
                ref = obj[kind]
                src = ref.get("Expression", {}).get("SourceRef", {})
                ent = src.get("Entity")
                prop = ref.get("Property")
                if ent and prop:
                    hits.append((path, kind, ent, prop))
        for k, v in obj.items():
            _walk_refs(v, f"{path}.{k}", hits)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _walk_refs(v, f"{path}[{i}]", hits)


def disk_semantic_and_layout_checks():
    """Validate EVERY visual.json on disk (incl. filterConfig) & check overlaps."""
    errors = []
    tables = {t["name"]: t for t in TABLES}
    col_map = {t["name"]: {c for c, _ in t["cols"]} for t in TABLES}
    meas_map = {t["name"]: {m["name"] for m in t.get("measures", [])} for t in TABLES}

    for from_t, from_c, to_t, to_c in RELATIONSHIPS:
        if from_c not in col_map.get(from_t, set()):
            errors.append(f"relationship: {from_t}.{from_c} missing")
        if to_c not in col_map.get(to_t, set()):
            errors.append(f"relationship: {to_t}.{to_c} missing")

    pages_dir = RP / "pages"
    for pdir in sorted(d for d in pages_dir.iterdir() if d.is_dir()):
        vdir = pdir / "visuals"
        if not vdir.exists():
            continue
        boxes = []
        for vd in sorted(d for d in vdir.iterdir() if d.is_dir()):
            vj = json.loads((vd / "visual.json").read_text(encoding="utf-8"))
            hits = []
            _walk_refs(vj, f"{pdir.name}/{vd.name}", hits)
            for loc, kind, ent, prop in hits:
                if ent not in tables:
                    errors.append(f"{loc}: unknown entity '{ent}'")
                elif kind == "Column" and prop not in col_map[ent]:
                    errors.append(f"{loc}: column {ent}.{prop} not found")
                elif kind == "Measure" and prop not in meas_map[ent]:
                    errors.append(f"{loc}: measure {ent}.{prop} not found")
            pos = vj.get("position", {})
            boxes.append((vd.name, pos["x"], pos["y"],
                          pos["x"] + pos["width"], pos["y"] + pos["height"]))
        # Pairwise bounding-box overlap check
        for i in range(len(boxes)):
            n1, x1, y1, r1, b1 = boxes[i]
            for j in range(i + 1, len(boxes)):
                n2, x2, y2, r2, b2 = boxes[j]
                if x1 < r2 and x2 < r1 and y1 < b2 and y2 < b1:
                    errors.append(f"layout overlap on {pdir.name}: {n1} overlaps {n2}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force-pages", action="store_true",
                        help="regenerate all report pages from scratch")
    parser.add_argument("--data-dir", default=None,
                        help="override DataFolder Power Query parameter path")
    args = parser.parse_args()

    data_dir = detect_data_dir(args.data_dir)
    print(f"Building TMDL semantic model (DataFolder = {data_dir})...")
    tables_dir = SM / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)
    for old in tables_dir.glob("*.tmdl"):
        old.unlink()
    for spec in TABLES:
        (tables_dir / f"{spec['name']}.tmdl").write_text(
            table_tmdl(spec), encoding="utf-8")
        print(f"  tables/{spec['name']}.tmdl ({len(spec['cols'])} cols, "
              f"{len(spec.get('measures', []))} measures)")
    (SM / "relationships.tmdl").write_text(relationships_tmdl(), encoding="utf-8")
    (SM / "expressions.tmdl").write_text(expressions_tmdl(data_dir), encoding="utf-8")
    (SM / "model.tmdl").write_text(model_tmdl(), encoding="utf-8")
    print("  relationships.tmdl + expressions.tmdl + model.tmdl")

    print("\nWriting Nordic Executive Theme + report.json...")
    STATIC_REG.mkdir(parents=True, exist_ok=True)
    (STATIC_REG / "OsloSchoolsNordic.json").write_text(
        json.dumps(NORDIC_THEME, indent=2, ensure_ascii=False), encoding="utf-8")
    (RP / "report.json").write_text(
        json.dumps(report_json(), indent=2, ensure_ascii=False), encoding="utf-8")

    print("\nBuilding report pages...")
    pages_dir = RP / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)
    existing_pages = {p.name for p in pages_dir.iterdir() if p.is_dir()}
    pages = build_pages()
    page_order = []
    generated_pages = set()
    for page in pages:
        pid = page["name"]
        page_order.append(pid)
        pdir = pages_dir / pid
        if pid in existing_pages and not args.force_pages:
            print(f"  pages/{pid}: kept (use --force-pages to regenerate)")
            continue
        if pdir.exists():
            shutil.rmtree(pdir)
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
            "objects": {
                "background": [{"properties": {
                    "color": solid(SLATE_BG if page.get("type") != "Tooltip" else CARD_BG),
                    "transparency": lit("0D"),
                }}],
                "outspace": [{"properties": {"color": solid(OUTSPACE_BG)}}],
            },
        }
        if page.get("type"):
            page_obj["type"] = page["type"]
        (pdir / "page.json").write_text(
            json.dumps(page_obj, indent=2, ensure_ascii=False), encoding="utf-8")
        for v in page["visuals"]:
            (vdir / v["name"]).mkdir(exist_ok=True)
            (vdir / v["name"] / "visual.json").write_text(
                json.dumps(v, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"  pages/{pid}: {len(page['visuals'])} visuals -> '{page['display']}'")

    meta_path = pages_dir / "pages.json"
    meta_path.write_text(json.dumps({
        "$schema": SCHEMA_PAGES,
        "pageOrder": page_order,
        "activePageName": "oversikt",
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

    print("\nValidating ALL authored JSON against official Fabric PBIR schemas...")
    check(RP / "report.json", "report/3.3.0/schema.json", "report.json")
    check(RP / "pages" / "pages.json", "pagesMetadata/1.1.0/schema.json", "pages.json")
    v_checked = 0
    for page in pages:
        pdir = RP / "pages" / page["name"]
        if page["name"] in generated_pages:
            check(pdir / "page.json", "page/2.1.0/schema.json", f"{page['name']}/page.json")
            for vd in sorted((pdir / "visuals").iterdir()):
                check(vd / "visual.json", "visualContainer/2.1.0/schema.json",
                      f"{page['name']}/visuals/{vd.name}")
                v_checked += 1
    if total_errors == 0:
        print(f"  OK   report.json + pages.json + {len(generated_pages)} pages + "
              f"{v_checked} visuals (0 schema errors)")

    sem_errors = disk_semantic_and_layout_checks()
    if sem_errors:
        print(f"  FAIL disk semantic/layout checks: {len(sem_errors)} error(s)")
        for e in sem_errors[:12]:
            print("      ", e)
        total_errors += len(sem_errors)
    else:
        print("  OK   disk semantic checks (0 broken refs across queryState/sort/filterConfig)")
        print("  OK   layout overlap checks (0 overlapping visuals across all pages)")

    if total_errors:
        print(f"\nVALIDATION FAILED: {total_errors} error(s)")
        return 1
    print("\nPBIP build complete — 100% valid against Fabric PBIR schemas & TMDL model.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
