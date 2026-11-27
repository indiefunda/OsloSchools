import json

for page, name in (('oversikt', 'note_indeks'),
                   ('sammenligning', 'note_sammenligning')):
    p = (f'PowerBI/Report.Report/definition/pages/{page}/visuals/{name}/'
         'visual.json')
    v = json.load(open(p, encoding='utf-8'))
    vis = v['visual']
    schema = v.get('$schema', '')
    print(page, name)
    print('  type   :', vis['visualType'])
    print('  schema :', schema.split('/')[-2] if schema else '?')
    print('  roles  :', list(vis.get('query', {}).get('queryState', {}).keys()))
    for role, val in vis.get('query', {}).get('queryState', {}).items():
        for pr in val.get('projections', []):
            f = pr.get('field', {})
            k = next(iter(f), '?')
            print('    ', role, '->', k, f[k].get('Property'))
    print('  objects:', list((vis.get('objects') or {}).keys()))
    tp = (vis.get('objects') or {}).get('tooltip')
    print('  tooltip:', json.dumps(tp, ensure_ascii=False)[:200])
    print('  pos    :', v['position'])
