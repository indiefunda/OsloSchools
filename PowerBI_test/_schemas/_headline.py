import csv


def rows(name):
    return list(csv.DictReader(open(f'PowerBI/data/{name}.csv',
                                    encoding='utf-8')))


el = [r for r in rows('Elevtall') if r['year_key'] == '2025']
an = [r for r in rows('Ansatte') if r['year_key'] == '2025']

elev = sum(float(r['elevtall']) for r in el if r['elevtall'].strip())
spes = sum(float(r['spesial']) for r in el if r['spesial'].strip())
forst = sum(float(r['forsterket']) for r in el if r['forsterket'].strip())
laer = sum(float(r['laererarsverk']) for r in an if r['laererarsverk'].strip())
asst = sum(float(r['assistentarsverk']) for r in an
           if r['assistentarsverk'].strip())

print('2025-26 totals')
print('  students          : %.0f' % elev)
print('  special education : %.0f  (%.1f%%)' % (spes, 100 * spes / elev))
print('  forsterket norsk  : %.0f  (%.1f%%)' % (forst, 100 * forst / elev))
print('  teacher FTE       : %.0f  (%.1f per 100 students)'
      % (laer, 100 * laer / elev))
print('  assistant FTE     : %.0f  (%.1f per 100 students)'
      % (asst, 100 * asst / elev))
print('  assistants per 100 teacher FTE: %.1f' % (100 * asst / laer))
