import csv

el = {r['school_key']: r for r in csv.DictReader(
    open('PowerBI/data/Elevtall.csv', encoding='utf-8'))
    if r['year_key'] == '2025'}
an = [r for r in csv.DictReader(open('PowerBI/data/Ansatte.csv',
                                     encoding='utf-8'))
      if r['year_key'] == '2025']

print('%-38s %7s %8s %8s %9s %9s'
      % ('school', 'elever', 'laerFTE', 'published', 'ours', 'diff'))
n = 0
for r in an:
    e = el.get(r['school_key'])
    if not e or not e['elevtall'].strip():
        continue
    try:
        elev = float(e['elevtall'])
        fte = float(r['laererarsverk_undervisning'])
        pub = float(r['elever_per_laererarsverk'])
    except (ValueError, KeyError):
        continue
    if fte <= 0:
        continue
    ours = elev / fte
    if n < 12:
        print('%-38s %7.0f %8.1f %9.1f %9.1f %9.1f'
              % (r['school_key'], elev, fte, pub, ours, ours - pub))
    n += 1
print('\ncompared', n, 'schools')
