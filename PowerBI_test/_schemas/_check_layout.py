import glob
import json
import os

PAGE_W, PAGE_H = 1920, 1080
pages = sorted(os.listdir('PowerBI/Report.Report/definition/pages'))
bad = 0
for pid in pages:
    if not os.path.isdir(f'PowerBI/Report.Report/definition/pages/{pid}'):
        continue
    boxes = []
    for f in glob.glob(
            f'PowerBI/Report.Report/definition/pages/{pid}/visuals/*/visual.json'):
        v = json.load(open(f, encoding='utf-8'))
        p = v.get('position') or {}
        boxes.append((os.path.basename(os.path.dirname(f)),
                      p.get('x', 0), p.get('y', 0),
                      p.get('width', 0), p.get('height', 0)))
    overlaps = []
    outside = []
    for i, (n, x, y, w, h) in enumerate(boxes):
        if x < 0 or y < 0 or x + w > PAGE_W or y + h > PAGE_H:
            outside.append(n)
        for (n2, x2, y2, w2, h2) in boxes[i + 1:]:
            if x < x2 + w2 and x2 < x + w and y < y2 + h2 and y2 < y + h:
                overlaps.append(f'{n} <-> {n2}')
    status = 'OK ' if not overlaps and not outside else 'WARN'
    print(f'{status} {pid:12s} visuals={len(boxes):2d} '
          f'overlaps={len(overlaps)} outside={outside}')
    for o in overlaps:
        print('      overlap:', o)
    bad += len(overlaps) + len(outside)
print('\nLAYOUT OK' if bad == 0 else f'\nLAYOUT ISSUES: {bad}')
