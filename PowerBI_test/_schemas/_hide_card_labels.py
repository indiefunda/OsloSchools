import glob
import json
from pathlib import Path

SHOW_OFF = {'expr': {'Literal': {'Value': 'false'}}}
touched = 0

for f in glob.glob('PowerBI/Report.Report/definition/pages/*/visuals/*/'
                   'visual.json'):
    p = Path(f)
    v = json.loads(p.read_text(encoding='utf-8'))
    vis = v.get('visual', {})
    if vis.get('visualType') != 'card':
        continue
    objs = vis.setdefault('objects', {})
    objs['categoryLabels'] = [{'properties': {'show': SHOW_OFF}}]
    p.write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding='utf-8')
    touched += 1

print('cards updated:', touched)
