from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

# ------------------------------------------------------------------ helpers
# 1) measure-only table: no CSV, no columns
old_part = '''    lines.append(f"\\tpartition {spec['name']} = m")
    lines.append("\\t\\tmode: import")
    lines.append("\\t\\tsource =")
    for mline in m_expression(DATA / f"{spec['csv']}.csv", spec["cols"]):
        lines.append("\\t" * 4 + mline)
    lines.append("\\t\\tannotation PBI_ResultType = Table")
    return "\\n".join(lines) + "\\n"'''
new_part = '''    lines.append(f"\\tpartition {spec['name']} = m")
    lines.append("\\t\\tmode: import")
    lines.append("\\t\\tsource =")
    if spec.get("csv"):
        for mline in m_expression(DATA / f"{spec['csv']}.csv", spec["cols"]):
            lines.append("\\t" * 4 + mline)
    else:
        # measure-only table: one empty column, no rows
        lines.append("\\t" * 4 + "#table(type table [Dummy = text], {})")
    lines.append("\\t\\tannotation PBI_ResultType = Table")
    return "\\n".join(lines) + "\\n"'''
if old_part not in s:
    print('MISSING partition block')
s = s.replace(old_part, new_part)

# 2) displayFolder support
old_meas = '''        lines.append(f"\\tmeasure '{m['name']}' = {m['dax']}")
        if m.get("fmt"):
            lines.append(f"\\t\\tformatString: {m['fmt']}")'''
new_meas = '''        lines.append(f"\\tmeasure '{m['name']}' = {m['dax']}")
        if m.get("fmt"):
            lines.append(f"\\t\\tformatString: {m['fmt']}")
        if m.get("folder"):
            lines.append(f"\\t\\tdisplayFolder: {m['folder']}")'''
if old_meas not in s:
    print('MISSING measure writer')
s = s.replace(old_meas, new_meas)

# 3) the archive table spec, then move every measure into it
anchor = 'RELATIONSHIPS = ['
archive = '''# ---------------------------------------------------------------------------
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
    archive = {"name": "MeasuresArchive", "csv": None, "cols": [],
               "measures": []}
    for t in TABLES:
        if t["name"] in ("Fag",):
            continue
        for m in t.pop("measures", []):
            m["folder"] = MEASURE_FOLDERS.get(m["name"], "Annet")
            archive["measures"].append(m)
    TABLES.append(archive)


_build_archive()


RELATIONSHIPS = ['''
if anchor not in s:
    print('MISSING RELATIONSHIPS anchor')
s = s.replace(anchor, archive, 1)

p.write_text(s, encoding='utf-8')
print('MeasuresArchive table + folders wired')
