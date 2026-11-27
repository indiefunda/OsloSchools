from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

# --- card(): allow a smaller font for text cards
old_card = '''def card(name, x, y, entity, prop, title, fmt=None, w=340, h=120):
    v = visual(name, "card", x, y, w, h,
               {"Values": {"projections": [proj_meas(entity, prop, fmt=fmt)]}},
               title=title)
    # keep the callout small enough that the value never clips, and hide the
    # card's own category label - the container title already carries the name
    v["visual"]["objects"] = {
        "labels": [{"properties": {"fontSize": {
            "expr": {"Literal": {"Value": "24D"}}}}}],
        "categoryLabels": [{"properties": {"show": {
            "expr": {"Literal": {"Value": "false"}}}}}],
    }
    return v'''
new_card = '''def card(name, x, y, entity, prop, title, fmt=None, w=340, h=120, font=24,
         tooltip_page=None):
    v = visual(name, "card", x, y, w, h,
               {"Values": {"projections": [proj_meas(entity, prop, fmt=fmt)]}},
               title=title, tooltip_page=tooltip_page)
    # keep the callout small enough that the value never clips, and hide the
    # card's own category label - the container title already carries the name
    v["visual"]["objects"] = {
        "labels": [{"properties": {"fontSize": {
            "expr": {"Literal": {"Value": "%dD" % font}}}}}],
        "categoryLabels": [{"properties": {"show": {
            "expr": {"Literal": {"Value": "false"}}}}}],
    }
    return v'''
if old_card not in s:
    print('MISSING card()')
s = s.replace(old_card, new_card)

# --- footnote becomes a card (no header row), hovering opens the tooltip page
old_fn = s[s.index('def footnote(name, x, y, w, h):'):
           s.index('def line_chart(')]
new_fn = '''def footnote(name, x, y, w, h):
    """Compact * note as a CARD (no table header); hover opens the tooltip."""
    return card(name, x, y, "NasjonaleProver",
                "Forklaring akademisk indeks", None, w=w, h=h, font=9,
                tooltip_page="indeks_hjelp")


'''
s = s.replace(old_fn, new_fn)

# --- Oversikt: no title on the big table (the * lives in the column header)
s = s.replace('''                     title="Skoler – akademisk indeks*, elever og bemanning",
                     tooltip_page="indeks_hjelp"),''',
              '''                     tooltip_page="indeks_hjelp"),''')

# --- tooltip page visual: a card with the detailed text
old_tip = '''        visual("tip_forklaring", "tableEx", 8, 8, 344, 244,
               {"Values": {"projections": [
                   proj_meas("NasjonaleProver",
                             "Forklaring akademisk indeks detaljert")]}},
               title="Akademisk indeks – algoritmen"),'''
new_tip = '''        card("tip_forklaring", 8, 8, "NasjonaleProver",
             "Forklaring akademisk indeks detaljert",
             "Akademisk indeks – algoritmen", w=344, h=244, font=8),'''
if old_tip not in s:
    print('MISSING tooltip page visual')
s = s.replace(old_tip, new_tip)

p.write_text(s, encoding='utf-8')
print('footnote -> card, titles cleaned, tooltip page -> card')
