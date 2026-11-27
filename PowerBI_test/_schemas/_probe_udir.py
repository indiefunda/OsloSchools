import json
import urllib.request

BASE = 'https://statistikkportalen.udir.no/api/rapportering/rest/v1'


def get(url, timeout=60):
    req = urllib.request.Request(url, headers={'User-Agent': 'dsh-osloschools'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def probe(url):
    try:
        obj = get(url)
    except Exception as e:
        print(f'  {url} -> ERROR {type(e).__name__}: {str(e)[:120]}')
        return None
    print(f'  {url} -> OK')
    if isinstance(obj, dict):
        print('    keys:', list(obj.keys())[:12])
    return obj


print('=== GSI filterVerdier ===')
obj = probe(f'{BASE}/Statistikk/GSK/GSI/1/1/filterVerdier')
if isinstance(obj, dict):
    for key, vals in obj.items():
        if isinstance(vals, list) and vals:
            print(f'  {key}: {len(vals)} values, e.g. {vals[:2]}')
    sp = obj.get('SpoersmaalID') or obj.get('Spoersmaal') or []
    print('\n  question ids mentioning aarsverk/ansatte/personale:')
    for v in sp:
        name = str(v.get('navn', ''))
        if any(k in name.lower() for k in ('årsverk', 'aarsverk', 'ansatt',
                                           'personal', 'lærer', 'larer')):
            print('   ', v.get('id'), '|', name)

print('\n=== VGO probes ===')
for path in ('VGO/GSI/1/1/filterVerdier', 'VGO/VGO/1/1/filterVerdier',
             'VGO/Elevtall/1/1/filterVerdier'):
    probe(f'{BASE}/Statistikk/{path}')
