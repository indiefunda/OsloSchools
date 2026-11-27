import collections
import csv
import pathlib

names = ['Trivselstall', 'Skoler', 'Dato', 'Elevtall', 'Fag',
         'Grunnskolepoeng', 'Karakterer', 'Kommuner', 'Mobbetall',
         'NasjonaleProver', 'Sporsmal']
for name in names:
    p = pathlib.Path('PowerBI/data/' + name + '.csv')
    raw = p.read_bytes()
    rows = list(csv.reader(p.open(encoding='utf-8', newline='')))
    header = rows[0]
    dupes = [h for h, c in collections.Counter(header).items() if c > 1]
    widths = collections.Counter(len(r) for r in rows)
    bom = raw[:3] == b'\xef\xbb\xbf'
    print(f'{name:16s} bytes={len(raw):7d} header={len(header)} dupes={dupes} '
          f'widths={dict(widths)} bom={bom}')
    print('    header:', header)
    print('    first data row:', rows[1] if len(rows) > 1 else None)
