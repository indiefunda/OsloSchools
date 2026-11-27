from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

# 1) replace the published (coarse, inconsistent) ratio with a computed one
old = '''        # Udir's own published ratio (students per teaching FTE)
        dict(name="Elever per lærerårsverk",
             dax="CALCULATE(AVERAGE(Ansatte[elever_per_laererarsverk]), "
                 "Dato[year_key] = MAX(Dato[year_key]))", fmt="0.0"),'''
new = '''        # teaching FTE, and the ratio CALCULATED from our own numbers.
        # Udir's published "elever per lærerårsverk" column is coarse (235 of
        # 445 schools are exactly 16.0) and does not match elevtall/FTE, so it
        # is not used.
        dict(name="Lærerårsverk undervisning",
             dax="CALCULATE(SUM(Ansatte[laererarsverk_undervisning]), "
                 "Dato[year_key] = MAX(Dato[year_key]))", fmt="#,##0.0"),
        dict(name="Elever per lærerårsverk",
             dax="DIVIDE([Antall elever], [Lærerårsverk undervisning])",
             fmt="0.0"),'''
if old not in s:
    print('MISSING ratio measure')
s = s.replace(old, new)

p.write_text(s, encoding='utf-8')
print('computed ratio patched')
