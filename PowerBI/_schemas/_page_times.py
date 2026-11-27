import glob
import os
import time

for p in ['kart', 'resultater', 'trivsel', 'prover', 'oversikt', 'ansatte']:
    files = glob.glob(
        f'PowerBI/Report.Report/definition/pages/{p}/**/*.json', recursive=True)
    if not files:
        continue
    newest = max(files, key=os.path.getmtime)
    m = os.path.getmtime(newest)
    print('%-12s %s  files=%d  newest=%s' % (
        p, time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(m)), len(files),
        os.path.basename(os.path.dirname(newest))))

print()
print('model Skoler.tmdl:', time.strftime(
    '%Y-%m-%d %H:%M:%S',
    time.localtime(os.path.getmtime(
        'PowerBI/Report.SemanticModel/definition/tables/Skoler.tmdl'))))
