from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

before = s.count('Dato[year_key] = MAX(Dato[year_key])')
# split the file at the Ansatte table spec so each block gets its own table
i = s.index('dict(name="Ansatte"')
head, tail = s[:i], s[i:]

head = head.replace('Dato[year_key] = MAX(Dato[year_key])',
                    'Elevtall[year_key] = MAX(Elevtall[year_key])')
tail = tail.replace('Dato[year_key] = MAX(Dato[year_key])',
                    'Ansatte[year_key] = MAX(Ansatte[year_key])')
s = head + tail

p.write_text(s, encoding='utf-8')
print('replaced', before, 'year filters with fact-specific MAX')
