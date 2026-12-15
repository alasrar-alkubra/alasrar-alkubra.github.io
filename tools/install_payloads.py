#!/usr/bin/env python3
"""يفكّ ملفات الحِمل في content/payloads/*.json إلى مساراتها ثم يحذفها.
كل ملف حِمل: {"files": [{"path": "assets/...", "b64": "...", "part": 1, "of": 2}]}
ملف كبير يُقسَّم إلى أجزاء: تُجمع أجزاؤه بالترتيب ثم تُفكّ مرة واحدة.
لا يُحذف حِمل قبل اكتمال كل أجزائه."""
import base64
import glob
import json
import os
import sys

def collect(paths):
    groups = {}
    sources = {}
    for p in paths:
        if not os.path.exists(p):
            continue
        try:
            d = json.load(open(p, encoding='utf-8'))
        except Exception as exc:
            print('payload unreadable: %s (%s)' % (p, exc))
            continue
        for item in (d.get('files') or []):
            path = str(item.get('path') or '').strip()
            b64 = str(item.get('b64') or '').strip()
            if not path or not b64:
                print('skip (missing path or data)')
                continue
            if path.startswith('/') or '..' in path.split('/'):
                print('refuse %s' % path)
                continue
            part = int(item.get('part') or 1)
            of = int(item.get('of') or 1)
            groups.setdefault(path, {})[part] = b64
            groups[path].setdefault('_of', of)
            sources.setdefault(path, set()).add(p)
    return groups, sources

def main(argv):
    paths = argv or sorted(glob.glob('content/payloads/*.json'))
    groups, sources = collect(paths)
    written = 0
    done_files = set()
    for path, parts in groups.items():
        of = parts.pop('_of', 1)
        have = sorted(parts)
        if len(have) != of or have != list(range(1, of + 1)):
            print('waiting for parts of %s: %d of %d' % (path, len(have), of))
            continue
        blob = base64.b64decode(''.join(parts[i] for i in have))
        os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
        with open(path, 'wb') as fh:
            fh.write(blob)
        print('wrote %s %d bytes' % (path, len(blob)))
        written += 1
        done_files.add(path)
    # لا يُحذف حِمل إلا إذا اكتملت كل ملفاته
    for p in paths:
        if not os.path.exists(p):
            continue
        try:
            d = json.load(open(p, encoding='utf-8'))
        except Exception:
            continue
        targets = [str(i.get('path') or '') for i in (d.get('files') or [])]
        if targets and all(t in done_files for t in targets):
            os.remove(p)
            print('consumed %s' % p)
    print('files written: %d' % written)
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
