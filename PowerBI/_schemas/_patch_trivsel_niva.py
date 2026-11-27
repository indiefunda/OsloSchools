from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

old = '''    p3 = [
        slicer("slicer_fylke", 16, 16, "Skoler", "fylkesnavn", "Fylke",
               w=250, h=120),
        slicer("slicer_kommune", 16, 150, "Skoler", "kommunenavn", "Kommune",
               w=250, h=120),
        slicer("slicer_aar", 16, 284, "Dato", "skoleaar", "Skoleår",
               w=250, h=120),'''
new = '''    p3 = [
        slicer("slicer_fylke", 16, 16, "Skoler", "fylkesnavn", "Fylke",
               w=250, h=120),
        slicer("slicer_kommune", 16, 150, "Skoler", "kommunenavn", "Kommune",
               w=250, h=120),
        slicer("slicer_niva", 16, 284, "Skoler", "skolekategori", "Skolenivå",
               w=250, h=120),
        slicer("slicer_aar", 16, 418, "Dato", "skoleaar", "Skoleår",
               w=250, h=120),'''

if old not in s:
    print('MISSING p3 block')
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('p3 updated')
