from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

# ---------------- Elevtall: special education must use the SAME year as elever
old = '''        dict(name="Andel spesialundervisning",
             dax="DIVIDE(SUM(Elevtall[spesial]), SUM(Elevtall[elevtall])) * 100",
             fmt="0.0"),
        dict(name="Elever med spesialundervisning",
             dax="SUM(Elevtall[spesial])", fmt="#,##0"),
        dict(name="Andel forsterket norsk",
             dax="DIVIDE(SUM(Elevtall[forsterket]), SUM(Elevtall[elevtall])) * 100",
             fmt="0.0"),'''
new = '''        # NOTE: every one of these uses the selected school year (defaulting to
        # the latest). Summing the whole column added every year together -
        # that is what produced "79 students, 360 in special education".
        dict(name="Andel spesialundervisning",
             dax="DIVIDE("
                 "CALCULATE(SUM(Elevtall[spesial]), "
                 "Dato[year_key] = MAX(Dato[year_key])), "
                 "CALCULATE(SUM(Elevtall[elevtall]), "
                 "Dato[year_key] = MAX(Dato[year_key]))) * 100",
             fmt="0.0"),
        dict(name="Elever med spesialundervisning",
             dax="CALCULATE(SUM(Elevtall[spesial]), "
                 "Dato[year_key] = MAX(Dato[year_key]))", fmt="#,##0"),
        dict(name="Andel forsterket norsk",
             dax="DIVIDE("
                 "CALCULATE(SUM(Elevtall[forsterket]), "
                 "Dato[year_key] = MAX(Dato[year_key])), "
                 "CALCULATE(SUM(Elevtall[elevtall]), "
                 "Dato[year_key] = MAX(Dato[year_key]))) * 100",
             fmt="0.0"),'''
if old not in s:
    print('MISSING spesial measures')
s = s.replace(old, new)

# ---------------- Ansatte: all sums must be year-aware too
old2 = '''        dict(name="Lærerårsverk", dax="SUM(Ansatte[laererarsverk])",
             fmt="#,##0.0"),
        dict(name="Assistentårsverk", dax="SUM(Ansatte[assistentarsverk])",
             fmt="#,##0.0"),
        dict(name="Årsverk i alt",
             dax="[Lærerårsverk] + [Assistentårsverk]", fmt="#,##0.0"),
        # Udir's own published ratio (students per teaching FTE)
        dict(name="Elever per lærerårsverk",
             dax="AVERAGE(Ansatte[elever_per_laererarsverk])", fmt="0.0"),
        dict(name="Lærere (antall)", dax="SUM(Ansatte[laerere])",
             fmt="#,##0"),'''
new2 = '''        # all staff figures use the selected school year (default: latest)
        dict(name="Lærerårsverk",
             dax="CALCULATE(SUM(Ansatte[laererarsverk]), "
                 "Dato[year_key] = MAX(Dato[year_key]))", fmt="#,##0.0"),
        dict(name="Assistentårsverk",
             dax="CALCULATE(SUM(Ansatte[assistentarsverk]), "
                 "Dato[year_key] = MAX(Dato[year_key]))", fmt="#,##0.0"),
        dict(name="Årsverk i alt",
             dax="[Lærerårsverk] + [Assistentårsverk]", fmt="#,##0.0"),
        # Udir's own published ratio (students per teaching FTE)
        dict(name="Elever per lærerårsverk",
             dax="CALCULATE(AVERAGE(Ansatte[elever_per_laererarsverk]), "
                 "Dato[year_key] = MAX(Dato[year_key]))", fmt="0.0"),
        dict(name="Lærere (antall)",
             dax="CALCULATE(SUM(Ansatte[laerere]), "
                 "Dato[year_key] = MAX(Dato[year_key]))", fmt="#,##0"),'''
if old2 not in s:
    print('MISSING ansatte measures')
s = s.replace(old2, new2)

p.write_text(s, encoding='utf-8')
print('year-aware measures patched')
