import collections
import csv
from pathlib import Path

D = Path('PowerBI/data')


def rows(name):
    with (D / f'{name}.csv').open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def pct(part, whole):
    return f'{100.0 * part / whole:5.1f}%' if whole else '  n/a'


def audit(name, keys, value_cols, ranges):
    r = rows(name)
    print(f'\n== {name} ({len(r)} rows) ==')
    dup = collections.Counter(tuple(x[k] for k in keys) for x in r)
    dups = sum(v - 1 for v in dup.values() if v > 1)
    print(f'  duplicate natural keys ({keys}): {dups}')
    for col, (lo, hi) in ranges.items():
        vals = [num(x[col]) for x in r]
        present = [v for v in vals if v is not None]
        bad = [v for v in present if not (lo <= v <= hi)]
        print(f'  {col:16s} present {pct(len(present), len(vals))} '
              f'range [{min(present) if present else "-"}, {max(present) if present else "-"}] '
              f'outside [{lo},{hi}]: {len(bad)}')
    years = sorted({x['year_key'] for x in r})
    print(f'  years: {years}')


audit('Karakterer', ['school_key', 'year_key', 'gradetype', 'subject_key'],
      ['snittkarakter'], {'snittkarakter': (1, 6)})
audit('Grunnskolepoeng', ['school_key', 'year_key'], ['grunnskolepoeng'],
      {'grunnskolepoeng': (0, 60)})
audit('NasjonaleProver', ['school_key', 'year_key', 'subject_key', 'trinn'],
      ['score', 'mastery'], {'score': (0, 100), 'mastery': (1, 5)})
audit('Elevtall', ['school_key', 'year_key'], ['elevtall'],
      {'elevtall': (0, 2000)})
audit('Mobbetall', ['school_key', 'year_key', 'trinn', 'question_key'],
      ['andel_mobbet', 'antall_besvart'],
      {'andel_mobbet': (0, 100), 'antall_besvart': (0, 2000)})
audit('Trivselstall', ['school_key', 'year_key', 'trinn', 'question_key'],
      ['score', 'andel_svar1', 'andel_svar5'],
      {'score': (1, 5), 'andel_svar1': (0, 100), 'andel_svar5': (0, 100)})

print('\n== dimensions ==')
for name, keys in [('Skoler', ['school_key']), ('Kommuner', ['kommunekode']),
                   ('Dato', ['year_key']), ('Fag', ['subject_key']),
                   ('Sporsmal', ['question_key'])]:
    r = rows(name)
    dup = collections.Counter(tuple(x[k] for k in keys) for x in r)
    dups = sum(v - 1 for v in dup.values() if v > 1)
    print(f'  {name:10s} rows={len(r):5d} dup keys={dups}')

print('\n== coverage (schools per fact) ==')
sk = {r['school_key'] for r in rows('Skoler')}
for name in ['Karakterer', 'Grunnskolepoeng', 'NasjonaleProver', 'Elevtall',
             'Mobbetall', 'Trivselstall']:
    schools = {r['school_key'] for r in rows(name)}
    print(f'  {name:16s} {len(schools):4d} of {len(sk)} schools '
          f'({pct(len(schools), len(sk))})')
