from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

old = (
    'def table_visual(name, x, y, w, h, projections, sort_projection,\n'
    '                 title=None):\n'
    '    qs = {"Values": {"projections": projections}}\n'
    '    return visual(name, "tableEx", x, y, w, h, qs,\n'
    '                  sort_desc=sort_projection["field"],\n'
    '                  title=title)'
)
new = (
    'def table_visual(name, x, y, w, h, projections, sort_projection,\n'
    '                 title=None, tooltip_page=None):\n'
    '    qs = {"Values": {"projections": projections}}\n'
    '    return visual(name, "tableEx", x, y, w, h, qs,\n'
    '                  sort_desc=sort_projection["field"],\n'
    '                  title=title, tooltip_page=tooltip_page)'
)

if old not in s:
    print('MISSING table_visual block')
else:
    s = s.replace(old, new)
    p.write_text(s, encoding='utf-8')
    print('table_visual patched')
