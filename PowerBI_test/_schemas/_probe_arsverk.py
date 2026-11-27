import json
import urllib.request

BASE = 'https://statistikkportalen.udir.no/api/rapportering/rest/v1'
url = (f'{BASE}/Statistikk/GSK/GSI/1/1/data'
       f'?filter=EnhetID(-785)_TidID(202510)_TrinnID(-10)_SpoersmaalID(6_7_8_9_10)'
       f'&radSti=1.52.*.*')
print(url)
req = urllib.request.Request(url, headers={'User-Agent': 'dsh'})
obj = json.loads(urllib.request.urlopen(req, timeout=90).read().decode('utf-8'))
print('top keys:', list(obj.keys())[:10])
rows = obj.get('rows', [])
print('rows:', len(rows), '| RaderTotalt:', obj.get('RaderTotalt'))
for r in rows[:4]:
    print(' id=', r.get('id'), '| navn=', r.get('navn'), '| verdier=', r.get('verdier'))
print()
print('4-part rows:', sum(1 for r in rows if len(str(r.get('id', '')).split('.')) == 4))
