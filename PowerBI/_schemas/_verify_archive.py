import glob
import json
import re
from pathlib import Path

# measures present in the archive
tmdl = Path('PowerBI/Report.SemanticModel/definition/tables/'
            'MeasuresArchive.tmdl').read_text(encoding='utf-8')
have = set(re.findall(r"measure '([^']+)'", tmdl))
print('measures in archive:', len(have))

# measures referenced by visuals
refs = set()
for f in glob.glob('PowerBI/Report.Report/definition/pages/*/visuals/*/'
                   'visual.json'):
    v = json.load(open(f, encoding='utf-8'))
    for role, val in (v['visual'].get('query', {}).get('queryState') or {}).items():
        for pr in val.get('projections', []):
            field = pr.get('field') or {}
            if 'Measure' in field:
                refs.add(field['Measure'].get('Property'))
    for s in (v['visual'].get('query', {}).get('sortDefinition') or {}).get('sort', []):
        field = s.get('field') or {}
        if 'Measure' in field:
            refs.add(field['Measure'].get('Property'))

print('measures referenced:', len(refs))
missing = sorted(r for r in refs if r not in have)
print('MISSING from archive:', missing if missing else 'none')

# the Fag filter measures must still live on Fag
fag = Path('PowerBI/Report.SemanticModel/definition/tables/Fag.tmdl'
           ).read_text(encoding='utf-8')
print('Fag measures:', re.findall(r"measure '([^']+)'", fag))

# folders overview
folders = {}
cur = None
for line in tmdl.splitlines():
    m = re.match(r"\tmeasure '([^']+)'", line)
    if m:
        cur = m.group(1)
    f = re.match(r"\t\tdisplayFolder: (.+)", line)
    if f and cur:
        folders.setdefault(f.group(1).strip(), []).append(cur)
for folder, names in sorted(folders.items()):
    print(f'  [{folder}] {len(names)} measures')
