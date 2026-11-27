from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

# --- barnetrinn: scope to the school's latest (or selected) test year
old_b = '''        dict(name="Indeks barnetrinn",
             dax="VAR wR = 0.6 VAR wL = 0.3 VAR wE = 0.1 "
                 "VAR bR = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Regning\\", "
                 "NasjonaleProver[trinn] = 5) "
                 "VAR bL = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Lesing\\", "
                 "NasjonaleProver[trinn] = 5) "
                 "VAR bE = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Engelsk\\", "
                 "NasjonaleProver[trinn] = 5) "'''
new_b = '''        dict(name="Indeks barnetrinn",
             dax="VAR wR = 0.6 VAR wL = 0.3 VAR wE = 0.1 "
                 "VAR y = MAX(NasjonaleProver[year_key]) "
                 "VAR bR = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Regning\\", "
                 "NasjonaleProver[trinn] = 5, NasjonaleProver[year_key] = y) "
                 "VAR bL = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Lesing\\", "
                 "NasjonaleProver[trinn] = 5, NasjonaleProver[year_key] = y) "
                 "VAR bE = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Engelsk\\", "
                 "NasjonaleProver[trinn] = 5, NasjonaleProver[year_key] = y) "'''
if old_b not in s:
    print('MISSING barnetrinn measure')
s = s.replace(old_b, new_b)

old_u = '''        dict(name="Indeks ungdomstrinn",
             dax="VAR wR = 0.6 VAR wL = 0.3 VAR wE = 0.1 "
                 "VAR uR = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Regning\\", "
                 "NasjonaleProver[trinn] IN {8, 9}) "
                 "VAR uL = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Lesing\\", "
                 "NasjonaleProver[trinn] IN {8, 9}) "
                 "VAR uE = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Engelsk\\", "
                 "NasjonaleProver[trinn] IN {8, 9}) "'''
new_u = '''        dict(name="Indeks ungdomstrinn",
             dax="VAR wR = 0.6 VAR wL = 0.3 VAR wE = 0.1 "
                 "VAR y = MAX(NasjonaleProver[year_key]) "
                 "VAR uR = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Regning\\", "
                 "NasjonaleProver[trinn] IN {8, 9}, "
                 "NasjonaleProver[year_key] = y) "
                 "VAR uL = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Lesing\\", "
                 "NasjonaleProver[trinn] IN {8, 9}, "
                 "NasjonaleProver[year_key] = y) "
                 "VAR uE = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Engelsk\\", "
                 "NasjonaleProver[trinn] IN {8, 9}, "
                 "NasjonaleProver[year_key] = y) "'''
if old_u not in s:
    print('MISSING ungdomstrinn measure')
s = s.replace(old_u, new_u)

# --- transparency: which test year the index refers to
anchor = '''        dict(name="Forklaring akademisk indeks",'''
add = '''        dict(name="Siste prøveår",
             dax="MAX(NasjonaleProver[year_key])", fmt="0"),
        dict(name="Forklaring akademisk indeks",'''
if anchor not in s:
    print('MISSING explanation anchor')
s = s.replace(anchor, add, 1)

p.write_text(s, encoding='utf-8')
print('index now uses the latest/selected test year; Siste prøveår added')
