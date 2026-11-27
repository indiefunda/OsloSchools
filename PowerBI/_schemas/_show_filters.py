import json

for page, vis in (('resultater', 'slicer_fag'), ('prover', 'slicer_provefag')):
    p = (f'PowerBI/Report.Report/definition/pages/{page}/visuals/{vis}/'
         'visual.json')
    v = json.load(open(p, encoding='utf-8'))
    f = v['filterConfig']['filters'][0]
    src_field = f['field']['Measure']['Expression']['SourceRef']
    left = f['filter']['Where'][0]['Condition']['Comparison']['Left']
    src_where = left['Measure']['Expression']['SourceRef']
    print(f'{page}/{vis}')
    print('   field SourceRef:', src_field)
    print('   where SourceRef:', src_where)
    print('   From          :', f['filter']['From'][0])
