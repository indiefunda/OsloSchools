from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

# ---------------------------------------------------------------- Elevtall
old_el = '''    dict(name="Elevtall", csv="Elevtall", cols=[
        ("school_key", "text"), ("year_key", "int"), ("elevtall", "int"),
    ], measures=['''
new_el = '''    dict(name="Elevtall", csv="Elevtall", cols=[
        ("school_key", "text"), ("year_key", "int"), ("elevtall", "int"),
        ("spesial", "double"), ("forsterket", "double"),
    ], measures=[
        # share of students with special education - a strong signal about the
        # school. Both parts come from the same GSI report, so the ratio is
        # valid whether or not a year is selected.
        dict(name="Andel spesialundervisning",
             dax="DIVIDE(SUM(Elevtall[spesial]), SUM(Elevtall[elevtall])) * 100",
             fmt="0.0"),
        dict(name="Elever med spesialundervisning",
             dax="SUM(Elevtall[spesial])", fmt="#,##0"),
        dict(name="Andel forsterket norsk",
             dax="DIVIDE(SUM(Elevtall[forsterket]), SUM(Elevtall[elevtall])) * 100",
             fmt="0.0"),'''
if old_el not in s:
    print('MISSING Elevtall block')
s = s.replace(old_el, new_el)

# ---------------------------------------------------------------- Ansatte
old_ans = '''        dict(name="Lærere (antall)", dax="SUM(Ansatte[laerere])",
             fmt="#,##0"),'''
new_ans = '''        dict(name="Lærere (antall)", dax="SUM(Ansatte[laerere])",
             fmt="#,##0"),
        # staff per 100 students: low teacher ratio + high assistant ratio is
        # the pattern of covering lessons with (cheaper) support staff
        dict(name="Lærere per 100 elever",
             dax="DIVIDE([Lærerårsverk] * 100, [Antall elever])", fmt="0.0"),
        dict(name="Assistenter per 100 elever",
             dax="DIVIDE([Assistentårsverk] * 100, [Antall elever])",
             fmt="0.0"),
        dict(name="Assistentårsverk per 100 lærerårsverk",
             dax="DIVIDE([Assistentårsverk] * 100, [Lærerårsverk])",
             fmt="0.0"),'''
if old_ans not in s:
    print('MISSING Ansatte measures')
s = s.replace(old_ans, new_ans)

# ---------------------------------------------------------------- pages 6/7
start = s.index('    # ---------------- page 6: ansatte (staffing) ----------------')
end = s.index('    return [', start)

new_pages = '''    # ---------------- page 6: ansatte (staffing) ----------------
    p6 = [
        slicer("slicer_fylke", 16, 16, "Skoler", "fylkesnavn", "Fylke",
               w=250, h=120),
        slicer("slicer_kommune", 16, 150, "Skoler", "kommunenavn", "Kommune",
               w=250, h=120),
        slicer("slicer_niva", 16, 284, "Skoler", "skolekategori", "Skolenivå",
               w=250, h=120),
        slicer("slicer_aar", 16, 418, "Dato", "skoleaar", "Skoleår",
               w=250, h=120),
        card("card_laerere_per_100", 280, 16, "Ansatte",
             "Lærere per 100 elever", "Lærere per 100 elever"),
        card("card_assist_per_100", 636, 16, "Ansatte",
             "Assistenter per 100 elever", "Assistenter per 100 elever"),
        card("card_laererarsverk", 992, 16, "Ansatte", "Lærerårsverk",
             "Lærerårsverk"),
        card("card_assistentarsverk", 1348, 16, "Ansatte",
             "Assistentårsverk", "Assistentårsverk"),
        visual("scatter_bemanning", "scatterChart", 280, 152, 800, 400,
               {"Category": {"projections": [proj_col("Skoler", "navn", active=True)]},
                "X": {"projections": [proj_meas("Ansatte",
                                                "Lærere per 100 elever",
                                                fmt="0.0")]},
                "Y": {"projections": [proj_meas("Ansatte",
                                                "Assistenter per 100 elever",
                                                fmt="0.0")]},
                "Size": {"projections": [proj_meas("Elevtall",
                                                   "Antall elever", fmt="#,##0")]}},
               title="Lærere vs. assistenter per 100 elever"),
        line_chart("line_assist", 1096, 152, 808, 400,
                   "Dato", "skoleaar", "Ansatte", "Assistenter per 100 elever",
                   "Skoler", "fylkesnavn", "Assistenter per 100 elever over tid"),
        table_visual("table_ansatte", 280, 568, 1624, 400,
                     [proj_col("Skoler", "navn"),
                      proj_col("Skoler", "kommunenavn"),
                      proj_col("Skoler", "skolekategori"),
                      proj_meas("Elevtall", "Antall elever", fmt="#,##0"),
                      proj_meas("Ansatte", "Lærere per 100 elever", fmt="0.0"),
                      proj_meas("Ansatte", "Assistenter per 100 elever",
                                fmt="0.0"),
                      proj_meas("Ansatte", "Assistentårsverk per 100 lærerårsverk",
                                fmt="0.0")],
                     proj_meas("Ansatte", "Assistenter per 100 elever",
                               fmt="0.0"),
                     title="Skoler – bemanning per 100 elever"),
    ]

    # ---------------- page 7: spesialundervisning ----------------
    p7 = [
        slicer("slicer_fylke", 16, 16, "Skoler", "fylkesnavn", "Fylke",
               w=250, h=120),
        slicer("slicer_kommune", 16, 150, "Skoler", "kommunenavn", "Kommune",
               w=250, h=120),
        slicer("slicer_niva", 16, 284, "Skoler", "skolekategori", "Skolenivå",
               w=250, h=120),
        slicer("slicer_aar", 16, 418, "Dato", "skoleaar", "Skoleår",
               w=250, h=120),
        card("card_andel_spesial", 280, 16, "Elevtall",
             "Andel spesialundervisning", "Andel spesialundervisning"),
        card("card_elever_spesial", 636, 16, "Elevtall",
             "Elever med spesialundervisning", "Elever med spesialundervisning"),
        card("card_andel_forsterket", 992, 16, "Elevtall",
             "Andel forsterket norsk", "Andel forsterket norsk"),
        card("card_spesial_skoler", 1348, 16, "Skoler", "Antall skoler",
             "Antall skoler"),
        line_chart("line_spesial", 280, 152, 800, 400,
                   "Dato", "skoleaar", "Elevtall", "Andel spesialundervisning",
                   "Skoler", "fylkesnavn", "Andel spesialundervisning over tid"),
        column_chart("col_spesial", 1096, 152, 808, 400,
                     "Skoler", "kommunenavn", "Elevtall",
                     "Andel spesialundervisning",
                     title="Andel spesialundervisning per kommune"),
        table_visual("table_spesial", 280, 568, 1624, 400,
                     [proj_col("Skoler", "navn"),
                      proj_col("Skoler", "kommunenavn"),
                      proj_col("Skoler", "skolekategori"),
                      proj_meas("Elevtall", "Antall elever", fmt="#,##0"),
                      proj_meas("Elevtall", "Elever med spesialundervisning",
                                fmt="#,##0"),
                      proj_meas("Elevtall", "Andel spesialundervisning",
                                fmt="0.0")],
                     proj_meas("Elevtall", "Andel spesialundervisning",
                               fmt="0.0"),
                     title="Skoler med høyest andel spesialundervisning"),
    ]

    return [
        dict(name="kart", display="Skolekart", visuals=p1),
        dict(name="resultater", display="Ungdomsskole resultater", visuals=p2),
        dict(name="trivsel", display="Trivsel og mobbing", visuals=p3),
        dict(name="prover", display="Nasjonale prøver", visuals=p4),
        dict(name="oversikt", display="Oversikt", visuals=p5),
        dict(name="ansatte", display="Ansatte", visuals=p6),
        dict(name="spesial", display="Spesialundervisning", visuals=p7),
    ]

'''
s = s[:start] + new_pages + s[end:]
p.write_text(s, encoding='utf-8')
print('pages 6/7 and measures written')
