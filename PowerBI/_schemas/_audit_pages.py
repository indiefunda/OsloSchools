import collections
import csv
import statistics


def rows(name):
    return list(csv.DictReader(open(f'PowerBI/data/{name}.csv',
                                    encoding='utf-8')))


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


sk = {r['school_key']: r for r in rows('Skoler')}
names = {k: r['navn'] for k, r in sk.items()}
YEAR = '2025'

print('=== page: Spesialundervisning (2025) ===')
el = [r for r in rows('Elevtall') if r['year_key'] == YEAR]
bad = [r for r in el if num(r['spesial']) is not None
       and num(r['elevtall']) is not None
       and num(r['spesial']) > num(r['elevtall'])]
print('  rows where spesial > elevtall :', len(bad))
tot_e = sum(num(r['elevtall']) or 0 for r in el)
tot_s = sum(num(r['spesial']) or 0 for r in el)
tot_f = sum(num(r['forsterket']) or 0 for r in el)
print('  students %d | special %d (%.1f%%) | forsterket %d (%.1f%%)'
      % (tot_e, tot_s, 100 * tot_s / tot_e, tot_f, 100 * tot_f / tot_e))
shares = [(num(r['spesial']) / num(r['elevtall']) * 100, r['school_key'])
          for r in el
          if num(r['spesial']) is not None and num(r['elevtall'])]
shares.sort(reverse=True)
print('  highest shares:')
for s, k in shares[:4]:
    print('     %-38s %5.1f%%' % (names.get(k, '?')[:38], s))

print('\n=== page: Ansatte (2025) ===')
an = [r for r in rows('Ansatte') if r['year_key'] == YEAR]
la = sum(num(r['laererarsverk']) or 0 for r in an)
asst = sum(num(r['assistentarsverk']) or 0 for r in an)
print('  teacher FTE %.0f | assistant FTE %.0f' % (la, asst))
per100 = 100 * la / tot_e
print('  laerere per 100 elever %.1f | assistenter per 100 elever %.1f'
      % (per100, 100 * asst / tot_e))
elev_by = {r['school_key']: num(r['elevtall']) for r in el}
w = [(100 * (num(r['laererarsverk']) or 0) / elev_by[r['school_key']],
      r['school_key'])
     for r in an
     if num(r['laererarsverk']) is not None
     and elev_by.get(r['school_key'])]
w.sort(reverse=True)
print('  extreme teacher ratios (teachers per 100 students):')
for v, k in w[:3]:
    print('     %-38s %6.1f' % (names.get(k, '?')[:38], v))
print('  schools with teachers but no students:',
      sum(1 for v, k in w if v == 0 or v != v))

print('\n=== page: Nasjonale prøver / indeks (2025) ===')
np_rows = [r for r in rows('NasjonaleProver') if r['year_key'] == YEAR]
scores = [num(r['score']) for r in np_rows if num(r['score']) is not None]
print('  rows %d | score min %.1f max %.1f mean %.1f'
      % (len(np_rows), min(scores), max(scores), statistics.mean(scores)))
print('  scores outside 0-100:', sum(1 for s in scores if s < 0 or s > 100))

print('\n=== page: Ungdomsskole Resultater ===')
gr = rows('Karakterer')
g = [num(r['snittkarakter']) for r in gr if num(r['snittkarakter']) is not None]
print('  grades n=%d min %.1f max %.1f' % (len(g), min(g), max(g)))
po = [num(r['grunnskolepoeng']) for r in rows('Grunnskolepoeng')]
po = [p for p in po if p is not None]
print('  poeng  n=%d min %.1f max %.1f' % (len(po), min(po), max(po)))

print('\n=== page: Trivsel og mobbing ===')
m = [num(r['andel_mobbet']) for r in rows('Mobbetall')]
m = [x for x in m if x is not None]
t = [num(r['score']) for r in rows('Trivselstall')]
t = [x for x in t if x is not None]
print('  mobbing n=%d min %.1f max %.1f' % (len(m), min(m), max(m)))
print('  trivsel n=%d min %.1f max %.1f' % (len(t), min(t), max(t)))

print('\n=== scope invariants ===')
print('  schools:', len(sk))
print('  categories:', dict(collections.Counter(
    r['skolekategori'] for r in sk.values())))
print('  with coordinates:', sum(1 for r in sk.values()
                                  if r['latitude'].strip()))
vgs = [r for r in sk.values()
       if 'videreg' in (r['navn'] + r['skoletype']).lower()
       or 'ukjent' in r['skolekategori'].lower()]
print('  videregaaende / ukjent rows:', len(vgs))
