from pathlib import Path

p = Path('scripts/build_pbip.py')
s = p.read_text(encoding='utf-8')

pairs = [
    ('for m in spec["measures"]:', 'for m in spec.get("measures", []):'),
    ('for m in t["measures"]', 'for m in t.get("measures", [])'),
]
for old, new in pairs:
    if old not in s:
        print('MISSING:', old)
    s = s.replace(old, new)

# any other direct indexing of .measures
import re
left = [m.group(0) for m in re.finditer(r'\["measures"\]', s)]
print('remaining ["measures"] refs:', left)

p.write_text(s, encoding='utf-8')
print('patched')
