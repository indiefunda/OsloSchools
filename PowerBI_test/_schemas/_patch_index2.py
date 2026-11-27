from pathlib import Path

p = Path('scripts/export_powerbi_csv.py')
s = p.read_text(encoding='utf-8')
old = '    write(fag, "Fag")'
new = ('    fag = fag[["subject_key", "subject_navn", "subject_kategori",\n'
       '                "trinn", "test_fag"]]\n'
       '    write(fag, "Fag")')
if old not in s:
    print('MISSING write(fag)')
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')

p2 = Path('scripts/build_pbip.py')
b = p2.read_text(encoding='utf-8')

old_cols = '''    dict(name="Fag", csv="Fag", cols=[
        ("subject_key", "text"), ("subject_navn", "text"),
        ("subject_kategori", "text"), ("trinn", "int"),
    ], measures=['''
new_cols = '''    dict(name="Fag", csv="Fag", cols=[
        ("subject_key", "text"), ("subject_navn", "text"),
        ("subject_kategori", "text"), ("trinn", "int"),
        ("test_fag", "text"),
    ], measures=['''
if old_cols not in b:
    print('MISSING Fag cols')
b = b.replace(old_cols, new_cols)

# replace the whole index measure with a simpler, equality-based one
start = b.index("        # ------------------------------------------------------------------\n"
                "        # Akademisk indeks*")
end = b.index('             fmt="0.0"),\n    ]),', start) + len('             fmt="0.0"),\n')
new_meas = '''        # Akademisk indeks - explainable composite of the national tests:
        # Regning 50 %, Lesing 30 %, Engelsk 20 %, re-normalised over the tests
        # the school actually took (a school without Engelsk is not punished).
        # Fag filters are removed so the index always uses all tests.
        dict(name="Akademisk indeks",
             dax="VAR sReg = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Regning\\") "
                 "VAR sLes = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Lesing\\") "
                 "VAR sEng = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Engelsk\\") "
                 "VAR wR = 0.5 VAR wL = 0.3 VAR wE = 0.2 "
                 "VAR num = IF(NOT ISBLANK(sReg), wR, 0) * COALESCE(sReg, 0) "
                 "+ IF(NOT ISBLANK(sLes), wL, 0) * COALESCE(sLes, 0) "
                 "+ IF(NOT ISBLANK(sEng), wE, 0) * COALESCE(sEng, 0) "
                 "VAR den = IF(NOT ISBLANK(sReg), wR, 0) "
                 "+ IF(NOT ISBLANK(sLes), wL, 0) "
                 "+ IF(NOT ISBLANK(sEng), wE, 0) "
                 "RETURN DIVIDE(num, den)",
             fmt="0.0"),
'''
b = b[:start] + new_meas + b[end:]

# visuals: measure is now "Akademisk indeks"; show the * in the column header
b = b.replace('proj_meas("NasjonaleProver", "Akademisk indeks*",\n'
              '                                fmt="0.0")',
              'proj_meas("NasjonaleProver", "Akademisk indeks",\n'
              '                                display="Akademisk indeks*",\n'
              '                                fmt="0.0")')
b = b.replace('proj_meas("NasjonaleProver", "Akademisk indeks*",\n'
              '                               fmt="0.0")',
              'proj_meas("NasjonaleProver", "Akademisk indeks",\n'
              '                               display="Akademisk indeks*",\n'
              '                               fmt="0.0")')
b = b.replace('"NasjonaleProver", "Akademisk indeks*",',
              '"NasjonaleProver", "Akademisk indeks",')
p2.write_text(b, encoding='utf-8')
print('patched Fag column, measure and projections')
