from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

old = '''def proj_meas(entity, prop, display=None, fmt=None):
    p = {"field": measure_field(entity, prop),
         "queryRef": f"{entity}.{prop}",
         "nativeQueryRef": display or prop,
         "displayName": display or prop}
    if fmt:
        p["format"] = fmt
    return p'''
new = '''MEASURE_ENTITY = "MeasuresArchive"


def proj_meas(entity, prop, display=None, fmt=None):
    """Every user-facing measure lives in MeasuresArchive."""
    p = {"field": measure_field(MEASURE_ENTITY, prop),
         "queryRef": f"{MEASURE_ENTITY}.{prop}",
         "nativeQueryRef": display or prop,
         "displayName": display or prop}
    if fmt:
        p["format"] = fmt
    return p'''
if old not in s:
    print('MISSING proj_meas block')
s = s.replace(old, new, 1)
p.write_text(s, encoding='utf-8')
print('proj_meas now points at MeasuresArchive')
