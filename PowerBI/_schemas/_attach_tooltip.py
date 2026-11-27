import glob
import json
from pathlib import Path

TARGETS = [
    'oversikt/visuals/note_indeks/visual.json',
    'sammenligning/visuals/note_sammenligning/visual.json',
    'oversikt/visuals/table_oversikt/visual.json',
    'sammenligning/visuals/table_sam/visual.json',
]
base = Path('PowerBI/Report.Report/definition/pages')

tooltip = [{
    "properties": {
        "type": {"expr": {"Literal": {"Value": "'ReportPage'"}}},
        "section": {"expr": {"Literal": {"Value": "'indeks_hjelp'"}}},
    }
}]

for rel in TARGETS:
    p = base / rel
    if not p.exists():
        print('missing:', rel)
        continue
    v = json.loads(p.read_text(encoding='utf-8'))
    vis = v['visual']
    objs = vis.setdefault('objects', {})
    objs['tooltip'] = tooltip
    p.write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding='utf-8')
    print('tooltip attached:', rel)

print()
for f in sorted(glob.glob(str(base / '*' / 'visuals' / '*' / 'visual.json'))):
    v = json.load(open(f, encoding='utf-8'))
    tp = (v['visual'].get('objects') or {}).get('tooltip')
    if tp:
        print('  has tooltip:', f.replace('\\', '/').split('/pages/')[-1])
