import json
import re

v = json.load(open('PowerBI/_schemas/visualConfiguration_2.1.0.json', encoding='utf-8'))
d = v.get('definitions', {})
print('=== VisualQueryOptions ===')
print(json.dumps(d.get('VisualQueryOptions', {}), indent=1)[:3000])
print()
raw = json.dumps(v)
print('=== strings containing DataReduction ===')
for m in re.finditer(r'"([^"]*[Dd]ataReduction[^"]*)"', raw):
    print(' ', m.group(1))
