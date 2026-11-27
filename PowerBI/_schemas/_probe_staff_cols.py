import json
import urllib.request

BASE = 'https://statistikkportalen.udir.no/api/rapportering/rest/v1'
url = (f'{BASE}/Statistikk/GSK/GSI/1/1/data'
       '?filter=EnhetID(-785)_TidID(202510)_TrinnID(-10)_KjoennID(-10)'
       '_KommunalitetID(-10)_SpoersmaalID(6_7_8_9_10_11)&radSti=1.52.*.*')
obj = json.loads(urllib.request.urlopen(
    urllib.request.Request(url, headers={'User-Agent': 'dsh'}),
    timeout=90).read().decode('utf-8'))

cols = obj['metadata']['columns']
print('dimension sizes:', [len(c) for c in cols])
print('question columns (last dim):')
for i, c in enumerate(cols[-1]):
    print('   %2d  %s' % (i, c.get('name')))
print('last-dim columnCount total:', sum(c.get('columnCount', 0) for c in cols[-1]))

rows = [r for r in obj['rows'] if len(str(r['id']).split('.')) == 4]
print('\nrows:', len(rows))
for r in rows[:4]:
    print('\n', r['navn'].strip(), '| data:', r['data'])
