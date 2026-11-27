from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

# ---------------------------------------------------------------- measure
old_np = '''    ], measures=[
        dict(name="Snitt nasjonal prøve", dax="AVERAGE(NasjonaleProver[score])",
             fmt="0.0"),
    ]),'''
new_np = '''    ], measures=[
        dict(name="Snitt nasjonal prøve", dax="AVERAGE(NasjonaleProver[score])",
             fmt="0.0"),
        # ------------------------------------------------------------------
        # Akademisk indeks* - explainable composite of the national tests.
        # Weights: Regning 50 %, Lesing 30 %, Engelsk 20 %. The weights are
        # re-normalised over the tests the school actually has, so a school
        # without Engelsk is not penalised. Fag filters are removed inside the
        # measure, so the index is always the composite (not "the selected
        # subject"), which keeps the synthetic trend line stable.
        # ------------------------------------------------------------------
        dict(name="Akademisk indeks*",
             dax="VAR sReg = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), "
                 "CONTAINSSTRING(Fag[subject_navn], \\"Regning\\")) "
                 "VAR sLes = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), "
                 "CONTAINSSTRING(Fag[subject_navn], \\"Lesing\\")) "
                 "VAR sEng = CALCULATE(AVERAGE(NasjonaleProver[score]), "
                 "REMOVEFILTERS(Fag), "
                 "CONTAINSSTRING(Fag[subject_navn], \\"Engelsk\\")) "
                 "VAR wR = 0.5 VAR wL = 0.3 VAR wE = 0.2 "
                 "VAR num = IF(NOT ISBLANK(sReg), wR) * COALESCE(sReg, 0) "
                 "+ IF(NOT ISBLANK(sLes), wL) * COALESCE(sLes, 0) "
                 "+ IF(NOT ISBLANK(sEng), wE) * COALESCE(sEng, 0) "
                 "VAR den = IF(NOT ISBLANK(sReg), wR, 0) "
                 "+ IF(NOT ISBLANK(sLes), wL, 0) "
                 "+ IF(NOT ISBLANK(sEng), wE, 0) "
                 "RETURN DIVIDE(num, den)",
             fmt="0.0"),
    ]),'''
if old_np not in s:
    print('MISSING NP measures block')
s = s.replace(old_np, new_np)

# ---------------------------------------------------------------- Oversikt
old_tbl = '''        table_visual("table_oversikt", 280, 152, 1624, 816,
                     [proj_col("Skoler", "navn"),
                      proj_col("Skoler", "kommunenavn"),
                      proj_col("Skoler", "skolekategori"),
                      proj_meas("Elevtall", "Antall elever", fmt="#,##0"),
                      proj_meas("Ansatte", "Lærerårsverk", fmt="#,##0.0"),
                      proj_meas("Ansatte", "Assistentårsverk", fmt="#,##0.0"),
                      proj_meas("Ansatte", "Elever per lærerårsverk",
                                fmt="0.0")],
                     proj_meas("Elevtall", "Antall elever", fmt="#,##0"),
                     title="Skoler – elever, lærerårsverk og assistenter"),'''
new_tbl = '''        table_visual("table_oversikt", 280, 152, 1624, 816,
                     [proj_col("Skoler", "navn"),
                      proj_col("Skoler", "kommunenavn"),
                      proj_col("Skoler", "skolekategori"),
                      proj_meas("NasjonaleProver", "Akademisk indeks*",
                                fmt="0.0"),
                      proj_meas("Elevtall", "Antall elever", fmt="#,##0"),
                      proj_meas("Ansatte", "Lærerårsverk", fmt="#,##0.0"),
                      proj_meas("Ansatte", "Assistentårsverk", fmt="#,##0.0"),
                      proj_meas("Ansatte", "Elever per lærerårsverk",
                                fmt="0.0")],
                     proj_meas("NasjonaleProver", "Akademisk indeks*",
                               fmt="0.0"),
                     title="Skoler – akademisk indeks*, elever og bemanning "
                           "(* regning 50 % · lesing 30 % · engelsk 20 %, "
                           "vekter normalisert)"),'''
if old_tbl not in s:
    print('MISSING oversikt table')
s = s.replace(old_tbl, new_tbl)

# ---------------------------------------------------------------- page 8
anchor = '''    return [
        dict(name="kart", display="Skolekart", visuals=p1),'''
new_page = '''    # ---------------- page 8: skolesammenligning ----------------
    p8 = [
        slicer("slicer_fylke", 16, 16, "Skoler", "fylkesnavn", "Fylke",
               w=250, h=120),
        slicer("slicer_kommune", 16, 150, "Skoler", "kommunenavn", "Kommune",
               w=250, h=120),
        slicer("slicer_skole", 16, 284, "Skoler", "navn", "Skole", w=250,
               h=300),
        slicer("slicer_fag_sam", 16, 598, "Fag", "subject_navn", "Fag",
               w=250, h=120,
               data_filter=fag_scope_filter("Fag treff prøve")),
        line_chart("line_indeks_sam", 280, 16, 800, 420,
                   "Dato", "skoleaar", "NasjonaleProver", "Akademisk indeks*",
                   "Skoler", "navn", "Akademisk indeks* per skole over tid"),
        line_chart("line_fag_sam", 1096, 16, 808, 420,
                   "Dato", "skoleaar", "NasjonaleProver",
                   "Snitt nasjonal prøve", "Skoler", "navn",
                   "Valgt fag – snitt score per skole over tid"),
        table_visual("table_sam", 280, 452, 1624, 516,
                     [proj_col("Skoler", "navn"),
                      proj_col("Skoler", "kommunenavn"),
                      proj_col("Skoler", "skolekategori"),
                      proj_meas("NasjonaleProver", "Akademisk indeks*",
                                fmt="0.0"),
                      proj_meas("NasjonaleProver", "Snitt nasjonal prøve",
                                fmt="0.0"),
                      proj_meas("Elevtall", "Antall elever", fmt="#,##0")],
                     proj_meas("NasjonaleProver", "Akademisk indeks*",
                               fmt="0.0"),
                     title="Utvalgte skoler – akademisk indeks* og valgt fag "
                           "(* regning 50 % · lesing 30 % · engelsk 20 %)"),
    ]

    return [
        dict(name="kart", display="Skolekart", visuals=p1),'''
if anchor not in s:
    print('MISSING return anchor')
s = s.replace(anchor, new_page)

old_tail = '''        dict(name="spesial", display="Spesialundervisning", visuals=p7),
    ]'''
new_tail = '''        dict(name="spesial", display="Spesialundervisning", visuals=p7),
        dict(name="sammenligning", display="Skolesammenligning", visuals=p8),
    ]'''
if old_tail not in s:
    print('MISSING page list tail')
s = s.replace(old_tail, new_tail)

p.write_text(s, encoding='utf-8')
print('index measure + oversikt column + comparison page written')
