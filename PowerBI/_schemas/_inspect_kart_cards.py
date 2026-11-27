import glob
import json
import os

for f in sorted(glob.glob(
        'PowerBI/Report.Report/definition/pages/kart/visuals/*/visual.json')):
    v = json.load(open(f, encoding='utf-8'))
    vis = v['visual']
    if vis.get('visualType') != 'card':
        continue
    qs = vis.get('query', {}).get('queryState', {})
    t = vis.get('visualContainerObjects', {}).get('title') or []
    title = ''
    if t:
        title = (t[0].get('properties', {}).get('text', {})
                 .get('expr', {}).get('Literal', {}).get('Value', ''))
    projs = []
    for role, val in qs.items():
        for p in val.get('projections', []):
            fld = p.get('field', {})
            kind = next(iter(fld), '?')
            inner = fld.get(kind, {})
            ent = (inner.get('Expression', {}).get('SourceRef', {})
                   .get('Entity'))
            projs.append('%s:%s.%s' % (kind, ent, inner.get('Property')))
    print('%-26s | %-22s | %s' % (
        os.path.basename(os.path.dirname(f)), title, projs))
