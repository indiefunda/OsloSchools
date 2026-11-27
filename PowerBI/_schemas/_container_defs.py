import json

d = json.load(open('PowerBI/_schemas/visualConfiguration_2.1.0.json',
                   encoding='utf-8'))
defs = d.get('definitions', {})
for name in defs:
    if 'Container' in name or 'Object' in name:
        print('==', name)
        props = defs[name].get('properties', {})
        print('   properties:', list(props.keys())[:40])
