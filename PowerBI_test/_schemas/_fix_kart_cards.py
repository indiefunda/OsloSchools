import json
from pathlib import Path

base = Path('PowerBI/Report.Report/definition/pages')

# --- Skolekart: cards the user added are both titled "Antall asnatte".
#     One shows the staff count, the other the students-per-employee ratio.
label_fix = {
    '5a0d441b3a2de89d18b4': 'Elever per ansatt',   # bound to Elever per ansatt
    'e487341ad85c03004d4b': 'Antall ansatte',      # bound to Antall ansatte
}
for name, label in label_fix.items():
    p = base / 'kart' / 'visuals' / name / 'visual.json'
    v = json.loads(p.read_text(encoding='utf-8'))
    title = v['visual']['visualContainerObjects']['title'][0]
    old = title['properties']['text']['expr']['Literal']['Value']
    title['properties']['text']['expr']['Literal']['Value'] = "'%s'" % label
    p.write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding='utf-8')
    print('kart/%s: %s -> %s' % (name, old, label))

# --- Ungdomsskole resultater: the Skoleår slicer was 251x149 at (15,417);
#     bring it to the same geometry as every other page's rail.
p = base / 'resultater' / 'visuals' / 'slicer_aar' / 'visual.json'
v = json.loads(p.read_text(encoding='utf-8'))
v['position'].update({'x': 16, 'y': 418, 'width': 250, 'height': 120})
p.write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding='utf-8')
print('resultater/slicer_aar: geometry normalised')
