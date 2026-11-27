from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

# declare the placeholder column in TMDL and hide it
old = '''    archive = {"name": "MeasuresArchive", "csv": None, "cols": [],
               "measures": []}'''
new = '''    archive = {"name": "MeasuresArchive", "csv": None,
               "cols": [("Dummy", "text")], "measures": []}'''
if old not in s:
    print('MISSING archive spec')
s = s.replace(old, new)

old_col = '''    for name, t in spec["cols"]:
        lines.append(f"\\tcolumn {name}")
        lines.append(f"\\t\\tdataType: {TYPES[t][0]}")
        lines.append(f"\\t\\tlineageTag: {uid()}")
        lines.append("\\t\\tsummarizeBy: none")
        lines.append(f"\\t\\tsourceColumn: {name}")
        lines.append("")'''
new_col = '''    for name, t in spec["cols"]:
        lines.append(f"\\tcolumn {name}")
        lines.append(f"\\t\\tdataType: {TYPES[t][0]}")
        lines.append(f"\\t\\tlineageTag: {uid()}")
        lines.append("\\t\\tsummarizeBy: none")
        lines.append(f"\\t\\tsourceColumn: {name}")
        if name == "Dummy":
            lines.append("\\t\\tisHidden")
        lines.append("")'''
if old_col not in s:
    print('MISSING column writer')
s = s.replace(old_col, new_col)

p.write_text(s, encoding='utf-8')
print('archive placeholder column hidden')
