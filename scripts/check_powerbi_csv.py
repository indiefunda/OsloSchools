import sys
import pandas as pd

D = 'PowerBI/data/'
skoler = pd.read_csv(D + 'Skoler.csv', dtype={'school_key': str, 'kommunekode': str, 'postnummer': str})
kommuner = pd.read_csv(D + 'Kommuner.csv', dtype={'kommunekode': str, 'fylkeskode': str})
dato = pd.read_csv(D + 'Dato.csv')
fag = pd.read_csv(D + 'Fag.csv')
spors = pd.read_csv(D + 'Sporsmal.csv')

sk = set(skoler['school_key'])
yr = set(dato['year_key'])
sj = set(fag['subject_key'])          # all subjects (grades + national tests)
qk = set(spors['question_key'])

# name -> (columns to check, subject-key universe)
checks = [
    ('Karakterer', ['school_key', 'year_key', 'subject_key'], sj),
    ('Grunnskolepoeng', ['school_key', 'year_key'], None),
    ('NasjonaleProver', ['school_key', 'year_key', 'subject_key'], sj),
    ('Elevtall', ['school_key', 'year_key'], None),
    ('Ansatte', ['school_key', 'year_key'], None),
    ('Kompetanse', ['school_key', 'year_key'], None),
    ('Mobbetall', ['school_key', 'year_key', 'question_key'], None),
    ('Trivselstall', ['school_key', 'year_key', 'question_key'], None),
    ('Skolemiljo', ['school_key', 'year_key', 'question_key'], None),
]
ok = True
for name, cols, subject_universe in checks:
    df = pd.read_csv(D + name + '.csv',
                     dtype={'school_key': str, 'subject_key': str,
                            'question_key': str})
    bad = []
    if 'school_key' in cols:
        bad.append(('school_key', int((~df['school_key'].isin(sk)).sum())))
    if 'year_key' in cols:
        bad.append(('year_key', int((~df['year_key'].isin(yr)).sum())))
    if 'subject_key' in cols and subject_universe is not None:
        bad.append(('subject_key',
                    int((~df['subject_key'].isin(subject_universe)).sum())))
    if 'question_key' in cols:
        bad.append(('question_key', int((~df['question_key'].isin(qk)).sum())))
    good = all(n == 0 for _, n in bad)
    ok = ok and good
    status = 'OK  ' if good else 'FAIL'
    print(name.ljust(16), status, ' '.join(f'{k}:{n}' for k, n in bad))

# dimension PK uniqueness checks
for dname, ddf, pk in (
    ('Skoler(key)', skoler, 'school_key'),
    ('Skoler(unik)', skoler, 'navn_unik'),
    ('Kommuner', kommuner, 'kommunekode'),
    ('Dato', dato, 'year_key'),
    ('Fag', fag, 'subject_key'),
    ('Sporsmal', spors, 'question_key'),
):
    dups = int(ddf.duplicated(pk).sum())
    ok = ok and dups == 0
    print(f'PK {dname:13s}', 'OK  ' if dups == 0 else 'FAIL', f'dups:{dups}')

# dimension sanity: every subject is used by at least one fact
used = (set(pd.read_csv(D + 'Karakterer.csv', dtype={'subject_key': str})['subject_key'])
        | set(pd.read_csv(D + 'NasjonaleProver.csv', dtype={'subject_key': str})['subject_key']))
print('Fag unused  ', 'OK  ' if not (sj - used) else 'WARN',
      len(sj - used), 'of', len(sj))

n = int((~skoler['kommunekode'].isin(set(kommuner['kommunekode']))).sum())
print('Skoler->Kommuner', 'OK  ' if n == 0 else 'FAIL', 'unmatched:', n)
ok = ok and n == 0

print()
print('Skoler rows:', len(skoler),
      '| with coords:', int(skoler['latitude'].notna().sum()),
      '| fylker:', skoler['fylkesnavn'].value_counts().to_dict())
print('Dato years:', sorted(int(y) for y in dato['year_key'].tolist()))
print('INTEGRITY OK' if ok else 'INTEGRITY PROBLEMS FOUND')
sys.exit(0 if ok else 1)
