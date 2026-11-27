from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

start = s.index('        # Akademisk indeks - explainable composite')
end = s.index('             fmt="0.0"),\n    ]),', start) + len('             fmt="0.0"),\n')

new = '''        # ------------------------------------------------------------------
        # Akademisk indeks* - explainable composite of the national tests.
        #
        # Weights: Regning 50 %, Lesing 40 %, Engelsk 10 %, re-normalised over
        # the tests a school actually has.
        #
        # Two sub-indices so mixed schools are handled explicitly:
        #   barnetrinn   -> trinn 5 tests (barneskole 1-7)
        #   ungdomstrinn -> trinn 8/9 tests (ungdomsskole 8-10)
        # The headline index is the MEAN OF THE AVAILABLE SUB-INDICES, so a
        # 1-10 school is comparable with a 1-7 or 8-10 school instead of being
        # dominated by whichever level happens to have more test rows.
        # Fag filters are removed so the index always uses all three tests.
        # ------------------------------------------------------------------
        dict(name="Indeks barnetrinn",
             dax="VAR wR = 0.5 VAR wL = 0.4 VAR wE = 0.1 "
                 "VAR bR = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Regning\\", "
                 "NasjonaleProver[trinn] = 5) "
                 "VAR bL = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Lesing\\", "
                 "NasjonaleProver[trinn] = 5) "
                 "VAR bE = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Engelsk\\", "
                 "NasjonaleProver[trinn] = 5) "
                 "VAR den = IF(NOT ISBLANK(bR), wR, 0) "
                 "+ IF(NOT ISBLANK(bL), wL, 0) + IF(NOT ISBLANK(bE), wE, 0) "
                 "RETURN DIVIDE("
                 "IF(NOT ISBLANK(bR), wR, 0) * COALESCE(bR, 0) "
                 "+ IF(NOT ISBLANK(bL), wL, 0) * COALESCE(bL, 0) "
                 "+ IF(NOT ISBLANK(bE), wE, 0) * COALESCE(bE, 0), den)",
             fmt="0.0"),
        dict(name="Indeks ungdomstrinn",
             dax="VAR wR = 0.5 VAR wL = 0.4 VAR wE = 0.1 "
                 "VAR uR = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Regning\\", "
                 "NasjonaleProver[trinn] IN {8, 9}) "
                 "VAR uL = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Lesing\\", "
                 "NasjonaleProver[trinn] IN {8, 9}) "
                 "VAR uE = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), Fag[test_fag] = \\"Engelsk\\", "
                 "NasjonaleProver[trinn] IN {8, 9}) "
                 "VAR den = IF(NOT ISBLANK(uR), wR, 0) "
                 "+ IF(NOT ISBLANK(uL), wL, 0) + IF(NOT ISBLANK(uE), wE, 0) "
                 "RETURN DIVIDE("
                 "IF(NOT ISBLANK(uR), wR, 0) * COALESCE(uR, 0) "
                 "+ IF(NOT ISBLANK(uL), wL, 0) * COALESCE(uL, 0) "
                 "+ IF(NOT ISBLANK(uE), wE, 0) * COALESCE(uE, 0), den)",
             fmt="0.0"),
        dict(name="Akademisk indeks",
             dax="VAR b = [Indeks barnetrinn] "
                 "VAR u = [Indeks ungdomstrinn] "
                 "RETURN DIVIDE(IF(NOT ISBLANK(b), b, 0) "
                 "+ IF(NOT ISBLANK(u), u, 0), "
                 "IF(NOT ISBLANK(b), 1, 0) + IF(NOT ISBLANK(u), 1, 0))",
             fmt="0.0"),
        dict(name="Forklaring akademisk indeks",
             dax="\\"Akademisk indeks* = vektet snitt av nasjonale pr\\u00f8ver: \\""
                 " & \\"regning 50 %, lesing 40 %, engelsk 10 % \\""
                 " & \\"(vektene normaliseres til pr\\u00f8vene skolen faktisk har). \\""
                 " & \\"Barneskole 1-7: trinn 5-pr\\u00f8vene. \\""
                 " & \\"Ungdomsskole 8-10: trinn 8/9-pr\\u00f8vene. \\""
                 " & \\"Kombinert 1-10: snittet av de to niv\\u00e5indeksene.\\"",
             fmt=None),
'''
s = s[:start] + new + s[end:]

# ---------------------------------------------------------------- Oversikt
old_tbl = '''        table_visual("table_oversikt", 280, 152, 1624, 816,'''
new_tbl = '''        table_visual("table_oversikt", 280, 152, 1624, 700,'''
if old_tbl not in s:
    print('MISSING oversikt table position')
s = s.replace(old_tbl, new_tbl)

old_note_anchor = '''                     title="Skoler – akademisk indeks*, elever og bemanning "
                           "(* regning 50 % · lesing 30 % · engelsk 20 %, "
                           "vekter normalisert)"),
    ]'''
new_note_anchor = '''                     title="Skoler – akademisk indeks*, elever og bemanning"),
        footnote("note_indeks", 280, 868, 1000, 180),
    ]'''
if old_note_anchor not in s:
    print('MISSING oversikt title anchor')
s = s.replace(old_note_anchor, new_note_anchor)

# ---------------------------------------------------------------- Sammenligning
old_sam = '''        table_visual("table_sam", 280, 452, 1624, 516,'''
new_sam = '''        table_visual("table_sam", 280, 452, 1624, 448,'''
if old_sam not in s:
    print('MISSING sammenligning table')
s = s.replace(old_sam, new_sam)

old_sam_tail = '''                     title="Utvalgte skoler – akademisk indeks* og valgt fag "
                           "(* regning 50 % · lesing 30 % · engelsk 20 %)"),
    ]'''
new_sam_tail = '''                     title="Utvalgte skoler – akademisk indeks* og valgt fag"),
        footnote("note_sammenligning", 280, 908, 1000, 150),
    ]'''
if old_sam_tail not in s:
    print('MISSING sammenligning title anchor')
s = s.replace(old_sam_tail, new_sam_tail)

# ---------------------------------------------------------------- helper
anchor = 'def line_chart('
helper = '''def footnote(name, x, y, w, h):
    """Small text panel (a one-row table over the explanation measure)."""
    return visual(name, "tableEx", x, y, w, h,
                  {"Values": {"projections": [
                      proj_meas("NasjonaleProver",
                                "Forklaring akademisk indeks")]}},
                  title="Hvordan leses indeksen?")


'''
if anchor not in s:
    print('MISSING line_chart anchor')
s = s.replace(anchor, helper + anchor, 1)

p.write_text(s, encoding='utf-8')
print('index split into two levels, footnote helper added')
