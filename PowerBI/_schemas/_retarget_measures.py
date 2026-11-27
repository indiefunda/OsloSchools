import glob
import json
from pathlib import Path

ARCHIVE = 'MeasuresArchive'
changed = 0
files = 0

for f in sorted(glob.glob(
        'PowerBI/Report.Report/definition/pages/*/visuals/*/visual.json')):
    p = Path(f)
    v = json.loads(p.read_text(encoding='utf-8'))
    vis = v['visual']
    touched = False

    def fix_projection(pr):
        global touched
        field = pr.get('field') or {}
        if 'Measure' in field:
            m = field['Measure']
            src = m.get('Expression', {}).get('SourceRef', {})
            if src.get('Entity') != ARCHIVE:
                src['Entity'] = ARCHIVE
                if 'Source' in src:
                    src.pop('Source')
                pr['queryRef'] = f"{ARCHIVE}.{m.get('Property')}"
                touched = True

    for role, val in (vis.get('query', {}).get('queryState') or {}).items():
        for pr in val.get('projections', []):
            fix_projection(pr)
    for s in (vis.get('query', {}).get('sortDefinition') or {}).get('sort', []):
        field = s.get('field') or {}
        if 'Measure' in field:
            m = field['Measure']
            src = m.get('Expression', {}).get('SourceRef', {})
            if src.get('Entity') != ARCHIVE:
                src['Entity'] = ARCHIVE
                if 'Source' in src:
                    src.pop('Source')
                touched = True

    if touched:
        p.write_text(json.dumps(v, indent=2, ensure_ascii=False),
                     encoding='utf-8')
        changed += 1
    files += 1

print('visuals scanned:', files, '| rewritten:', changed)

# verify none still point at a data table
bad = []
for f in glob.glob(
        'PowerBI/Report.Report/definition/pages/*/visuals/*/visual.json'):
    v = json.load(open(f, encoding='utf-8'))
    vis = v['visual']
    for role, val in (vis.get('query', {}).get('queryState') or {}).items():
        for pr in val.get('projections', []):
            field = pr.get('field') or {}
            if 'Measure' in field:
                ent = (field['Measure'].get('Expression', {})
                       .get('SourceRef', {}).get('Entity'))
                if ent != ARCHIVE:
                    bad.append((f, ent, field['Measure'].get('Property')))
print('measure projections still on other tables:', len(bad))
for b in bad[:5]:
    print('  ', b)
