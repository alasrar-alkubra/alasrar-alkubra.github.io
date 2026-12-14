import sys
P = '17-build.py'
OLD = "    incoming_keys = set((r['slot'], r['slug']) for r in rows)\n    for e in saved or []:\n        try:\n            slot = str(e.get('slot') or '').strip()\n            _slug = str(e.get('slug') or '').strip()\n            if not slot or not _slug or (slot, _slug) in incoming_keys:\n                continue\n            incoming_keys.add((slot, _slug))"
NEW = "    _retire = set()\n    for _e in entries:\n        try:\n            _r = _e.get('retire')\n            if isinstance(_r, list):\n                for _x in _r:\n                    _x = str(_x or '').strip()\n                    if _x:\n                        _retire.add(_x)\n            else:\n                _x = str(_r or '').strip()\n                if _x:\n                    _retire.add(_x)\n        except Exception:\n            continue\n    _retire -= set(r['slug'] for r in rows)\n    incoming_keys = set((r['slot'], r['slug']) for r in rows)\n    for e in saved or []:\n        try:\n            slot = str(e.get('slot') or '').strip()\n            _slug = str(e.get('slug') or '').strip()\n            if not slot or not _slug or (slot, _slug) in incoming_keys:\n                continue\n            if _slug in _retire:\n                continue\n            incoming_keys.add((slot, _slug))"
src = open(P, encoding='utf-8').read()
n = src.count(OLD)
if n != 1:
    print('REFUSING: block found %d times' % n)
    sys.exit(1)
open(P, 'w', encoding='utf-8').write(src.replace(OLD, NEW))
print('patched 17-build.py: retire field honoured before the slot/slug merge')
