import json
from pathlib import Path

base = Path('PowerBI/Report.Report/definition/pages')

YEAR_PROJ = {
    "field": {"Measure": {"Expression": {"SourceRef": {
        "Entity": "NasjonaleProver"}}, "Property": "Siste prøveår"}},
    "queryRef": "NasjonaleProver.Siste prøveår",
    "nativeQueryRef": "Siste prøveår",
    "displayName": "Siste prøveår",
    "format": "0",
}

for rel in ('kart/visuals/table_topp_skoler/visual.json',
            'sammenligning/visuals/table_sam/visual.json'):
    p = base / rel
    v = json.loads(p.read_text(encoding='utf-8'))
    projs = v['visual']['query']['queryState']['Values']['projections']
    if not any(pr.get('displayName') == 'Siste prøveår' for pr in projs):
        projs.append(dict(YEAR_PROJ))
    p.write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding='utf-8')
    print('added Siste prøveår to', rel,
          '| columns:', [pr.get('displayName') for pr in projs])
