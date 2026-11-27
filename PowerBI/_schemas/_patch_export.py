from pathlib import Path

p = Path('scripts/export_powerbi_csv.py')
s = p.read_text(encoding='utf-8')
pairs = [
    ('write(karakterer, "Karakterer")',
     'write(keep(karakterer, kept), "Karakterer")'),
    ('write(poeng, "Grunnskolepoeng")',
     'write(keep(poeng, kept), "Grunnskolepoeng")'),
    ('write(np_, "NasjonaleProver")',
     'write(keep(np_, kept), "NasjonaleProver")'),
    ('write(elever, "Elevtall")', 'write(keep(elever, kept), "Elevtall")'),
    ('write(ans, "Ansatte")', 'write(keep(ans, kept), "Ansatte")'),
    ('write(mob, "Mobbetall")', 'write(keep(mob, kept), "Mobbetall")'),
    ('write(triv, "Trivselstall")',
     'write(keep(triv, kept), "Trivselstall")'),
]
for old, new in pairs:
    if old not in s:
        print('MISSING:', old)
    s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('patched')
