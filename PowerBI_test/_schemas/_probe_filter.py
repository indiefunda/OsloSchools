import importlib.util
import json

spec = importlib.util.spec_from_file_location('bp', 'scripts/build_pbip.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

store, schemas = m.validator_store()
path = ('PowerBI/Report.Report/definition/pages/resultater/visuals/'
        'slicer_fag/visual.json')
inst = json.load(open(path, encoding='utf-8'))
errs = m.validate_json(inst, 'visualContainer/2.1.0/schema.json', store, schemas)
print('errors:', len(errs))
for e in errs:
    print('  path:', list(e.path))
    print('  msg :', e.message[:300])
    print('  ctx :', str(e.context)[:200])
