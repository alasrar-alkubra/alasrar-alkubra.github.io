import sys
P = '17-build.py'
OLD = "    incoming_slots = set(by_slot.keys())\n    for e in saved or []:\n        try:\n            slot = str(e.get('slot') or '').strip()\n            if not slot or slot in incoming_slots:\n                continue\n            if slot not in order:"
NEW = "    incoming_keys = set((r['slot'], r['slug']) for r in rows)\n    for e in saved or []:\n        try:\n            slot = str(e.get('slot') or '').strip()\n            _slug = str(e.get('slug') or '').strip()\n            if not slot or not _slug or (slot, _slug) in incoming_keys:\n                continue\n            incoming_keys.add((slot, _slug))\n            if slot not in order:"
src = open(P, encoding='utf-8').read()
n = src.count(OLD)
if n != 1:
    print('REFUSING: block found %d times' % n)
    sys.exit(1)
open(P, 'w', encoding='utf-8').write(src.replace(OLD, NEW))
print('patched 17-build.py: editorial merge key is now slot plus slug')
