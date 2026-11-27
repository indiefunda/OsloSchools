import collections
import csv

np_rows = list(csv.DictReader(open('PowerBI/data/NasjonaleProver.csv',
                                     encoding='utf-8')))
schools = {r['school_key']: r for r in csv.DictReader(
    open('PowerBI/data/Skoler.csv', encoding='utf-8'))}
subjects = {r['subject_key']: r['subject_navn'] for r in csv.DictReader(
    open('PowerBI/data/Fag.csv', encoding='utf-8'))}

# per school: mean score per test family for 2025
acc = collections.defaultdict(lambda: collections.defaultdict(list))
for r in np_rows:
    if r['year_key'] != '2025' or not r['score'].strip():
        continue
    name = subjects.get(r['subject_key'], '')
    fam = ('Regning' if 'Regning' in name else
           'Lesing' if 'Lesing' in name else
           'Engelsk' if 'Engelsk' in name else None)
    if fam:
        acc[r['school_key']][fam].append(float(r['score']))

W = {'Regning': 0.5, 'Lesing': 0.3, 'Engelsk': 0.2}
idx = {}
for key, fams in acc.items():
    num = sum(W[f] * sum(v) / len(v) for f, v in fams.items())
    den = sum(W[f] for f in fams)
    if den:
        idx[key] = num / den

vals = sorted(idx.values())
print('schools with an index (2025):', len(idx))
print('index  min %.1f  p25 %.1f  median %.1f  p75 %.1f  max %.1f'
      % (vals[0], vals[len(vals) // 4], vals[len(vals) // 2],
         vals[3 * len(vals) // 4], vals[-1]))

names = {r['school_key']: r['navn'] for r in schools.values()}
print('\ntop 5:')
for key, v in sorted(idx.items(), key=lambda kv: -kv[1])[:5]:
    print('  %-42s %.1f' % (names.get(key, '?')[:42], v))
print('\nbottom 5:')
for key, v in sorted(idx.items(), key=lambda kv: kv[1])[:5]:
    print('  %-42s %.1f' % (names.get(key, '?')[:42], v))
