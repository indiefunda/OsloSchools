import json

d = json.load(open('PowerBI/_schemas/visualConfiguration_2.1.0.json',
                   encoding='utf-8'))
defs = d.get('definitions', {})
for k in defs:
    if 'ooltip' in k:
        print('==', k)
        print(json.dumps(defs[k], indent=1)[:1200])
        print()

p = json.load(open('PowerBI/Report.Report/definition/pages/indeks_hjelp/'
                   'page.json', encoding='utf-8'))
print('tooltip page json:', json.dumps(p, ensure_ascii=False)[:500])
pages = json.load(open('PowerBI/Report.Report/definition/pages/pages.json',
                       encoding='utf-8'))
print('\npages.json order:', pages['pageOrder'])
print('active:', pages.get('activePageName'))
