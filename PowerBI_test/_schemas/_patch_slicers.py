from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

old1 = ('        slicer("slicer_fag", 16, 284, "Fag", "subject_navn", "Fag",\n'
        '               w=250, h=120),')
new1 = ('        slicer("slicer_fag", 16, 284, "Fag", "subject_navn", "Fag",\n'
        '               w=250, h=120, data_filter=fag_scope_filter()),')

old2 = ('        slicer("slicer_provefag", 16, 284, "Fag", "subject_navn",\n'
        '               "Fag", w=250, h=120),')
new2 = ('        slicer("slicer_provefag", 16, 284, "Fag", "subject_navn",\n'
        '               "Fag", w=250, h=120, data_filter=fag_scope_filter()),')

for old, new in ((old1, new1), (old2, new2)):
    if old not in s:
        print('MISSING:', old.splitlines()[0].strip())
    s = s.replace(old, new)

p.write_text(s, encoding='utf-8')
print('patched slicers')
