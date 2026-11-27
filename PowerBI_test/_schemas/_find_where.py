import glob
import json

found = []


def walk(o, path):
    if isinstance(o, dict):
        if 'Where' in o and 'From' in o:
            found.append((path, o))
        for v in o.values():
            walk(v, path)
    elif isinstance(o, list):
        for v in o:
            walk(v, path)


for p in glob.glob(r'F:\PowerBI\Reports\**\*.json', recursive=True):
    try:
        obj = json.load(open(p, encoding='utf-8'))
    except Exception:
        continue
    walk(obj, p)

print('documents with Where+From:', len(found))
for path, o in found[:4]:
    print('---', path.split('\\')[-2])
    print(json.dumps(o, indent=1, ensure_ascii=False)[:900])
