import collections
import csv
import statistics

np_rows = list(csv.DictReader(open('PowerBI/data/NasjonaleProver.csv',
                                    encoding='utf-8')))
schools = {r['school_key']: r for r in csv.DictReader(
    open('PowerBI/data/Skoler.csv', encoding='utf-8'))}
subjects = {r['subject_key']: r for r in csv.DictReader(
    open('PowerBI/data/Fag.csv', encoding='utf-8'))}
W = {'Regning': 0.6, 'Lesing': 0.3, 'Engelsk': 0.1}


def idx(rows, trinns):
    acc = collections.defaultdict(list)
    for r in rows:
        if not r['score'].strip() or int(r['trinn']) not in trinns:
            continue
        fam = subjects.get(r['subject_key'], {}).get('test_fag', '')
        if fam in W:
            acc[fam].append(float(r['score']))
    if not acc:
        return None
    return (sum(W[f] * statistics.mean(v) for f, v in acc.items())
            / sum(W[f] for f in acc))


target = [k for k, v in schools.items() if 'Rømskog' in v['navn']]
print('school:', [(k, schools[k]['navn'], schools[k]['skolekategori'])
                  for k in target])
for key in target:
    rows = [r for r in np_rows if r['school_key'] == key]
    by_year = collections.defaultdict(list)
    for r in rows:
        by_year[r['year_key']].append(r)
    print('\n  per year:')
    for y in sorted(by_year):
        b = idx(by_year[y], {5})
        u = idx(by_year[y], {8, 9})
        parts = [x for x in (b, u) if x is not None]
        print('   %s  barnetrinn=%s ungdomstrinn=%s -> %s'
              % (y, None if b is None else round(b, 1),
                 None if u is None else round(u, 1),
                 None if not parts else round(sum(parts) / len(parts), 1)))
    b = idx(rows, {5})
    u = idx(rows, {8, 9})
    parts = [x for x in (b, u) if x is not None]
    print('  ALL YEARS -> %s' % (None if not parts
                                 else round(sum(parts) / len(parts), 1)))
