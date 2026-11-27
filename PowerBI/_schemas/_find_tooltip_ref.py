import json
import re

raw = open('PowerBI/_schemas/visualConfiguration_2.1.0.json',
           encoding='utf-8').read()

for m in re.finditer(r'"VisualTooltip"', raw):
    seg = raw[max(0, m.start() - 600):m.end() + 60]
    keys = re.findall(r'"([A-Za-z0-9_]+)"\s*:', seg)
    print('context keys:', keys[-6:])
    print(seg[-320:].replace('\n', ' '))
    print('---')

# where is the objects.tooltip shape defined? look for a property named tooltip
d = json.loads(raw)
for name, definition in d.get('definitions', {}).items():
    props = definition.get('properties', {}) if isinstance(definition, dict) else {}
    if 'tooltip' in props:
        print('definition with tooltip property:', name,
              '->', json.dumps(props['tooltip'])[:300])
