import glob
import json
import os

base = 'PowerBI/Report.Report/definition/pages'
rows = []
for f in sorted(glob.glob(f'{base}/*/visuals/*/visual.json')):
    v = json.load(open(f, encoding='utf-8'))
    vis = v['visual']
    page = f.replace('\\', '/').split('/pages/')[-1].split('/')[0]
    name = os.path.basename(os.path.dirname(f))
    t = vis.get('visualContainerObjects', {}).get('title') or []
    title = ''
    if t:
        title = (t[0].get('properties', {}).get('text', {})
                 .get('expr', {}).get('Literal', {}).get('Value', ''))
    if title:
        title = title.strip("'")
    rows.append((page, name, vis.get('visualType'), title))

print('=== all visual titles ===')
for page, name, kind, title in rows:
    print(f'{page:14s} {name:26s} {kind:20s} {title}')

print('\n=== suspicious titles ===')
KEYWORDS = ['30 %', '20 %', '(etter valgte filtre)', 'Skoletype',
            'mestringsniv', 'Antall asnatte', '60 %']
for page, name, kind, title in rows:
    for k in KEYWORDS:
        if k.lower() in title.lower():
            print(f'  {page}/{name}: {title}')
            break
