from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

# page 2: insert Skolenivå before Fag and push Fag/Skoleår down one slot
old_p2 = '''        slicer("slicer_fag", 16, 284, "Fag", "subject_navn", "Fag",
               w=250, h=120, data_filter=fag_scope_filter()),
        slicer("slicer_aar", 16, 418, "Dato", "skoleaar", "Skoleår",
               w=250, h=120),'''
new_p2 = '''        slicer("slicer_niva", 16, 284, "Skoler", "skolekategori", "Skolenivå",
               w=250, h=120),
        slicer("slicer_fag", 16, 418, "Fag", "subject_navn", "Fag",
               w=250, h=120, data_filter=fag_scope_filter()),
        slicer("slicer_aar", 16, 552, "Dato", "skoleaar", "Skoleår",
               w=250, h=120),'''

# page 4: same, with the Trinn slicer last
old_p4 = '''        slicer("slicer_provefag", 16, 284, "Fag", "subject_navn",
               "Fag", w=250, h=120, data_filter=fag_scope_filter()),
        slicer("slicer_trinn", 16, 418, "NasjonaleProver", "trinn", "Trinn",
               w=250, h=120),'''
new_p4 = '''        slicer("slicer_niva", 16, 284, "Skoler", "skolekategori", "Skolenivå",
               w=250, h=120),
        slicer("slicer_provefag", 16, 418, "Fag", "subject_navn",
               "Fag", w=250, h=120, data_filter=fag_scope_filter()),
        slicer("slicer_trinn", 16, 552, "NasjonaleProver", "trinn", "Trinn",
               w=250, h=120),'''

for old, new in ((old_p2, new_p2), (old_p4, new_p4)):
    if old not in s:
        print('MISSING block:', old.splitlines()[0].strip())
    s = s.replace(old, new)

p.write_text(s, encoding='utf-8')
print('page rails updated')
