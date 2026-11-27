from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

# --- 1. tooltip section value must be the page name, quoted
bad = '''        objs["tooltip"] = [{"properties": {"section": {
            "expr": {"Literal": {"Value": "' + tooltip_page + '"}}}}}]'''
good = '''        objs["tooltip"] = [{"properties": {"section": {
            "expr": {"Literal": {"Value": "'%s'" % tooltip_page}}}}}]'''
if bad not in s:
    print('MISSING tooltip block')
s = s.replace(bad, good)

# --- 2. rewrite both explanation measures with real Norwegian + UNICHAR(10)
start = s.index('        dict(name="Forklaring akademisk indeks",')
end = s.index('             fmt=None),', s.index(
    'dict(name="Forklaring akademisk indeks detaljert",')) + len('             fmt=None),')

new = '''        dict(name="Forklaring akademisk indeks",
             dax="\\"* Akademisk indeks – vektet snitt av nasjonale prøver \\""
                 " & \\"(regning 60 %, lesing 30 %, engelsk 10 %). \\""
                 " & \\"Hold musa over for full forklaring.\\"",
             fmt=None),
        dict(name="Forklaring akademisk indeks detaljert",
             dax="\\"* Akademisk indeks – slik regnes den ut:\\" & UNICHAR(10) "
                 "& \\"Vektet snitt av nasjonale prøver: regning 60 %, \\""
                 " & \\"lesing 30 %, engelsk 10 %.\\" & UNICHAR(10) "
                 "& \\"Vektene normaliseres til prøvene skolen faktisk har, \\""
                 " & \\"så en skole uten engelsk ikke straffes.\\" & UNICHAR(10) "
                 "& \\"Barneskole 1-7: trinn 5-prøvene.\\" & UNICHAR(10) "
                 "& \\"Ungdomsskole 8-10: trinn 8/9-prøvene.\\" & UNICHAR(10) "
                 "& \\"Kombinert 1-10: gjennomsnittet av de to nivåindeksene, \\""
                 " & \\"slik at skolen blir sammenlignbar med begge.\\"",
             fmt=None),'''
s = s[:start] + new + s[end:]
p.write_text(s, encoding='utf-8')
print('tooltip value and explanation text fixed')
