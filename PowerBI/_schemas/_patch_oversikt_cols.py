from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

old = '''                     [proj_col("Skoler", "navn"),
                      proj_col("Skoler", "kommunenavn"),
                      proj_col("Skoler", "skolekategori"),
                      proj_meas("NasjonaleProver", "Akademisk indeks",
                                display="Akademisk indeks*",
                                fmt="0.0"),
                      proj_meas("Elevtall", "Antall elever", fmt="#,##0"),
                      proj_meas("Ansatte", "Lærerårsverk", fmt="#,##0.0"),
                      proj_meas("Ansatte", "Assistentårsverk", fmt="#,##0.0"),
                      proj_meas("Ansatte", "Elever per lærerårsverk",
                                fmt="0.0")],'''
new = '''                     [proj_col("Skoler", "navn"),
                      proj_col("Skoler", "kommunenavn"),
                      proj_col("Skoler", "skolekategori"),
                      proj_meas("NasjonaleProver", "Akademisk indeks",
                                display="Akademisk indeks*",
                                fmt="0.0"),
                      proj_meas("NasjonaleProver", "Indeks barnetrinn",
                                fmt="0.0"),
                      proj_meas("NasjonaleProver", "Indeks ungdomstrinn",
                                fmt="0.0"),
                      proj_meas("Elevtall", "Antall elever", fmt="#,##0"),
                      proj_meas("Ansatte", "Lærerårsverk", fmt="#,##0.0"),
                      proj_meas("Ansatte", "Elever per lærerårsverk",
                                fmt="0.0")],'''

if old not in s:
    print('MISSING oversikt projections')
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('oversikt columns updated')
