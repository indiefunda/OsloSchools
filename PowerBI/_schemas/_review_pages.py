import glob
import json
import os

base = 'PowerBI/Report.Report/definition/pages'
order = json.load(open(f'{base}/pages.json', encoding='utf-8'))['pageOrder']
for pid in order:
    pj = json.load(open(f'{base}/{pid}/page.json', encoding='utf-8'))
    print(f'\n=== {pid}  "{pj.get("displayName")}" ===')
    for f in sorted(glob.glob(f'{base}/{pid}/visuals/*/visual.json')):
        v = json.load(open(f, encoding='utf-8'))
        pos = v.get('position', {})
        title = ''
        t = (v.get('visual', {}).get('visualContainerObjects', {})
             .get('title') or [{}])
        if t and 'properties' in t[0]:
            title = (t[0]['properties'].get('text', {})
                     .get('expr', {}).get('Literal', {}).get('Value', ''))
        kind = v['visual'].get('visualType')
        roles = ','.join(v['visual'].get('query', {}).get('queryState', {}))
        print(f'  {os.path.basename(os.path.dirname(f)):24s} {kind:20s} '
              f'{int(pos.get("width",0))}x{int(pos.get("height",0))} '
              f'@({int(pos.get("x",0))},{int(pos.get("y",0))}) '
              f'| {title} | roles={roles}')
