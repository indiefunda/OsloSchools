from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

# ---------------------------------------------------------------- weights
s = s.replace('VAR wR = 0.5 VAR wL = 0.4 VAR wE = 0.1',
              'VAR wR = 0.6 VAR wL = 0.3 VAR wE = 0.1')
print('weights 60/30/10:', s.count('VAR wR = 0.6 VAR wL = 0.3 VAR wE = 0.1'))

# ---------------------------------------------------------------- footnote texts
old_f = s[s.index('        dict(name="Forklaring akademisk indeks",'):
          s.index('             fmt=None),') + len('             fmt=None),')]
new_f = '''        dict(name="Forklaring akademisk indeks",
             dax="\\"* Akademisk indeks = vektet snitt av nasjonale pr\\u00f8ver \\""
                 " & \\"(regning 60 %, lesing 30 %, engelsk 10 %). \\""
                 " & \\"Hold musa over feltet for full forklaring.\\"",
             fmt=None),
        dict(name="Forklaring akademisk indeks detaljert",
             dax="\\"Saann regnes Akademisk indeks ut:\\u000a\\""
                 " & \\"Vektet snitt av nasjonale pr\\u00f8ver: regning 60 %, lesing 30 %, engelsk 10 %.\\u000a\\""
                 " & \\"Vektene normaliseres til pr\\u00f8vene skolen faktisk har, saa en skole uten engelsk ikke straffes.\\u000a\\""
                 " & \\"Barneskole 1-7: trinn 5-pr\\u00f8vene.\\u000a\\""
                 " & \\"Ungdomsskole 8-10: trinn 8/9-pr\\u00f8vene.\\u000a\\""
                 " & \\"Kombinert 1-10: gjennomsnittet av de to nivaaindeksene, slik at skolen blir sammenlignbar med begge.\\"",
             fmt=None),'''
s = s.replace(old_f, new_f)

# ---------------------------------------------------------------- tooltip support
old_vis = '''def visual(name, vtype, x, y, w, h, query_state, sort_desc=None, title=None):
    vis = {"visualType": vtype}'''
new_vis = '''def visual(name, vtype, x, y, w, h, query_state, sort_desc=None, title=None,
           tooltip_page=None):
    vis = {"visualType": vtype}'''
if old_vis not in s:
    print('MISSING visual signature')
s = s.replace(old_vis, new_vis)

old_tail_vis = '''    if title:
        vis["visualContainerObjects"] = title_objects(title)
    return {"$schema": SCHEMA_VC, "name": name,'''
new_tail_vis = '''    if title:
        vis["visualContainerObjects"] = title_objects(title)
    if tooltip_page:
        objs = vis.setdefault("objects", {})
        objs["tooltip"] = [{"properties": {"section": {
            "expr": {"Literal": {"Value": "' + tooltip_page + '"}}}}}]
    return {"$schema": SCHEMA_VC, "name": name,'''
if old_tail_vis not in s:
    print('MISSING visual tail')
s = s.replace(old_tail_vis, new_tail_vis)

# footnote visual gets the tooltip page and a compact height
old_fn = '''def footnote(name, x, y, w, h):
    """Small text panel (a one-row table over the explanation measure)."""
    return visual(name, "tableEx", x, y, w, h,
                  {"Values": {"projections": [
                      proj_meas("NasjonaleProver",
                                "Forklaring akademisk indeks")]}},
                  title="Hvordan leses indeksen?")'''
new_fn = '''def footnote(name, x, y, w, h):
    """Compact * marker; hovering it opens the explanation tooltip page."""
    return visual(name, "tableEx", x, y, w, h,
                  {"Values": {"projections": [
                      proj_meas("NasjonaleProver",
                                "Forklaring akademisk indeks")]}},
                  title="* Akademisk indeks",
                  tooltip_page="indeks_hjelp")'''
if old_fn not in s:
    print('MISSING footnote helper')
s = s.replace(old_fn, new_fn)

# tables that show the index also get the tooltip
s = s.replace('''                     title="Skoler – akademisk indeks*, elever og bemanning"),''',
              '''                     title="Skoler – akademisk indeks*, elever og bemanning",
                     tooltip_page="indeks_hjelp"),''')
s = s.replace('''                     title="Utvalgte skoler – akademisk indeks* og valgt fag"),''',
              '''                     title="Utvalgte skoler – akademisk indeks* og valgt fag",
                     tooltip_page="indeks_hjelp"),''')

# ---------------------------------------------------------------- page writer: type/size
old_pw = '''        (pdir / "page.json").write_text(json.dumps({
            "$schema": SCHEMA_PAGE,
            "name": pid,
            "displayName": page["display"],
            "displayOption": "FitToPage",
            "height": 1080,
            "width": 1920,
        }, indent=2, ensure_ascii=False), encoding="utf-8")'''
new_pw = '''        page_obj = {
            "$schema": SCHEMA_PAGE,
            "name": pid,
            "displayName": page["display"],
            "displayOption": "FitToPage",
            "height": page.get("height", 1080),
            "width": page.get("width", 1920),
        }
        if page.get("type"):
            page_obj["type"] = page["type"]
        (pdir / "page.json").write_text(json.dumps(
            page_obj, indent=2, ensure_ascii=False), encoding="utf-8")'''
if old_pw not in s:
    print('MISSING page writer')
s = s.replace(old_pw, new_pw)

# ---------------------------------------------------------------- tooltip page spec
anchor = '''    return [
        dict(name="kart", display="Skolekart", visuals=p1),'''
tip_page = '''    # ---------------- tooltip page: index explanation ----------------
    ptip = [
        visual("tip_forklaring", "tableEx", 8, 8, 344, 244,
               {"Values": {"projections": [
                   proj_meas("NasjonaleProver",
                             "Forklaring akademisk indeks detaljert")]}},
               title="Akademisk indeks – algoritmen"),
    ]

    return [
        dict(name="kart", display="Skolekart", visuals=p1),'''
if anchor not in s:
    print('MISSING return anchor')
s = s.replace(anchor, tip_page)

old_list = '''        dict(name="sammenligning", display="Skolesammenligning", visuals=p8),
    ]'''
new_list = '''        dict(name="sammenligning", display="Skolesammenligning", visuals=p8),
        dict(name="indeks_hjelp", display="Indeks – forklaring", visuals=ptip,
             type="Tooltip", width=360, height=260),
    ]'''
if old_list not in s:
    print('MISSING page list')
s = s.replace(old_list, new_list)

p.write_text(s, encoding='utf-8')
print('weights, tooltip page and hover popups patched')
