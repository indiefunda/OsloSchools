import glob
import json
import re

for path in sorted(glob.glob(
        'PowerBI/Report.Report/definition/pages/*/visuals/note_*/visual.json')):
    v = json.load(open(path, encoding='utf-8'))
    page = path.split('\\')[-4] if '\\' in path else path.split('/')[-4]
    name = path.replace('\\', '/').split('/')[-2]
    print(page, '|', name, '| schema:', v.get('$schema', '').split('/')[-2])
    print('   objects:', list((v['visual'].get('objects') or {}).keys()))
    print('   tooltip:', json.dumps((v['visual'].get('objects') or {})
                                    .get('tooltip'), ensure_ascii=False))

raw = open('PowerBI/_schemas/visualConfiguration_2.1.0.json',
           encoding='utf-8').read()
print('\nvisualConfiguration keys containing "tooltip":',
      sorted(set(re.findall(r'"[a-zA-Z]*[Tt]ooltip[a-zA-Z]*"', raw))))
d = json.loads(raw)
print('visual properties:', list(d.get('properties', {}).keys()))
