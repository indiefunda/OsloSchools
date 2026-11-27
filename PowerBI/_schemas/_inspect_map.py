import json
from pathlib import Path

p = Path('PowerBI/Report.Report/definition/pages/kart/visuals/map_skoler/visual.json')
raw = p.read_bytes()
print('bytes:', len(raw), 'mtime ok')
v = json.loads(raw.decode('utf-8'))
vis = v['visual']
print('visualType:', vis['visualType'])
print('visual keys:', list(vis.keys()))
qs = vis['query']['queryState']
print('roles:', list(qs.keys()))
for role, val in qs.items():
    for pr in val.get('projections', []):
        f = pr.get('field', {})
        kind = next(iter(f), '?')
        prop = f[kind].get('Property') if isinstance(f.get(kind), dict) else None
        print('  %-10s -> %-7s %-30s keys=%s' % (role, kind, prop, list(pr.keys())))
print()
print('objects:', json.dumps(vis.get('objects', {}), ensure_ascii=False)[:400])
