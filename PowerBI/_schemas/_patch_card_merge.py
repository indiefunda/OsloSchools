from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

# card(): MERGE objects instead of replacing them (was wiping the tooltip)
old = '''    v["visual"]["objects"] = {
        "labels": [{"properties": {"fontSize": {
            "expr": {"Literal": {"Value": "%dD" % font}}}}}],
        "categoryLabels": [{"properties": {"show": {
            "expr": {"Literal": {"Value": "false"}}}}}],
    }
    return v'''
new = '''    objs = v["visual"].setdefault("objects", {})
    objs["labels"] = [{"properties": {"fontSize": {
        "expr": {"Literal": {"Value": "%dD" % font}}}}}]
    objs["categoryLabels"] = [{"properties": {"show": {
        "expr": {"Literal": {"Value": "false"}}}}}]
    return v'''
if old not in s:
    print('MISSING card objects block')
s = s.replace(old, new)

s = s.replace('footnote("note_indeks", 280, 868, 1000, 180)',
              'footnote("note_indeks", 280, 868, 1000, 96)')
s = s.replace('footnote("note_sammenligning", 280, 908, 1000, 150)',
              'footnote("note_sammenligning", 280, 908, 1000, 96)')

p.write_text(s, encoding='utf-8')
print('card objects merge + note sizes patched')
