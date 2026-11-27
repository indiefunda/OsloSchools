from pathlib import Path

# 1) stop exporting the coarse published ratio
p = Path('scripts/export_powerbi_csv.py')
s = p.read_text(encoding='utf-8')
old = '''    ans_cols = ["laerere", "laererarsverk", "laererarsverk_undervisning",
                "assistentarsverk", "elever_per_laererarsverk"]'''
new = '''    # NOTE: Udir's own "elever_per_laererarsverk" is NOT exported - it is
    # coarse (235 of 445 schools = 16.0) and inconsistent with elevtall/FTE.
    # The ratio is computed in DAX from elever and teaching FTE instead.
    ans_cols = ["laerere", "laererarsverk", "laererarsverk_undervisning",
                "assistentarsverk"]'''
if old not in s:
    print('MISSING ans_cols')
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')

# 2) drop the column from the semantic model
p2 = Path('scripts/build_pbip.py')
b = p2.read_text(encoding='utf-8')
old2 = '''        ("laererarsverk_undervisning", "double"),
        ("assistentarsverk", "double"),
        ("elever_per_laererarsverk", "double"),
    ], measures=['''
new2 = '''        ("laererarsverk_undervisning", "double"),
        ("assistentarsverk", "double"),
    ], measures=['''
if old2 not in b:
    print('MISSING ansatte cols')
b = b.replace(old2, new2)
p2.write_text(b, encoding='utf-8')
print('published ratio removed from CSV + model')
