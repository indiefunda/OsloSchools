import glob
import json
from pathlib import Path

TARGETS = [
    'oversikt/visuals/note_indeks/visual.json',
    'sammenligning/visuals/note_sammenligning/visual.json',
    'oversikt/visuals/table_oversikt/visual.json',
    'sammenligning/visuals/table_sam/visual.json',
    'kart/visuals/table_topp_skoler/visual.json',
]
base = Path('PowerBI/Report.Report/definition/pages')

for rel in TARGETS:
    p = base / rel
    if not p.exists():
        print('missing:', rel)
        continue
    v = json.loads(p.read_text(encoding='utf-8'))
    vis = v['visual']

    # remove the wrong location if present
    objs = vis.get('objects') or {}
    if 'tooltip' in objs:
        objs.pop('tooltip')
        print('  removed objects.tooltip:', rel)

    vco = vis.setdefault('visualContainerObjects', {})
    vco['visualTooltip'] = [{
        "properties": {
            "type": {"expr": {"Literal": {"Value": "'ReportPage'"}}},
            "section": {"expr": {"Literal": {"Value": "'indeks_hjelp'"}}},
        }
    }]
    p.write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding='utf-8')
    print('  visualContainerObjects.visualTooltip set:', rel)

print('\nverification:')
for f in sorted(glob.glob(str(base / '*' / 'visuals' / '*' / 'visual.json'))):
    v = json.load(open(f, encoding='utf-8'))
    vt = (v['visual'].get('visualContainerObjects') or {}).get('visualTooltip')
    if vt:
        print('  ', f.replace('\\', '/').split('/pages/')[-1])
