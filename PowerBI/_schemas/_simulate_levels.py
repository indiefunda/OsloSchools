import collections
import csv
import statistics

np_rows = list(csv.DictReader(open('PowerBI/data/NasjonaleProver.csv',
                                    encoding='utf-8')))
schools = {r['school_key']: r for r in csv.DictReader(
    open('PowerBI/data/Skoler.csv', encoding='utf-8'))}
subjects = {r['subject_key']: r for r in csv.DictReader(
    open('PowerBI/data/Fag.csv', encoding='utf-8'))}
W = {'Regning': 0.5, 'Lesing': 0.4, 'Engelsk': 0.1}


def level_index(rows, trinns):
    acc = collections.defaultdict(list)
    for r in rows:
        if not r['score'].strip():
            continue
        if int(r['trinn']) not in trinns:
            continue
        fam = subjects.get(r['subject_key'], {}).get('test_fag', '')
        if fam in W:
            acc[fam].append(float(r['score']))
    if not acc:
        return None
    num = sum(W[f] * statistics.mean(v) for f, v in acc.items())
    den = sum(W[f] for f in acc)
    return num / den


per_school = collections.defaultdict(list)
for r in np_rows:
    if r['year_key'] == '2025':
        per_school[r['school_key']].append(r)

out = {}
for key, rows in per_school.items():
    b = level_index(rows, {5})
    u = level_index(rows, {8, 9})
    parts = [x for x in (b, u) if x is not None]
    if parts:
        out[key] = (b, u, sum(parts) / len(parts))

print('schools with index (2025):', len(out))
print('combined index: median %.1f  min %.1f  max %.1f'
      % (statistics.median(v[2] for v in out.values()),
         min(v[2] for v in out.values()), max(v[2] for v in out.values())))

by_cat = collections.defaultdict(list)
for key, (b, u, c) in out.items():
    by_cat[schools.get(key, {}).get('skolekategori', '?')].append((b, u))

print('\nper level: n | barnetrinn available | ungdomstrinn available')
for cat, vals in sorted(by_cat.items()):
    nb = sum(1 for b, u in vals if b is not None)
    nu = sum(1 for b, u in vals if u is not None)
    both = sum(1 for b, u in vals if b is not None and u is not None)
    print('  %-18s %3d | %3d | %3d | both=%d' % (cat, len(vals), nb, nu, both))

mixed = [(k, v) for k, v in out.items()
         if v[0] is not None and v[1] is not None]
print('\nmixed 1-10 examples (barnetrinn, ungdomstrinn, indeks*):')
for k, (b, u, c) in sorted(mixed, key=lambda kv: -kv[1][2])[:5]:
    print('  %-38s %5.1f  %5.1f  -> %5.1f'
          % (schools[k]['navn'][:38], b, u, c))
