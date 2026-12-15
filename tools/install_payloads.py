#!/usr/bin/env python3
"""يفكّ ملفات الحِمل في content/payloads/*.json إلى مساراتها ثم يحذفها.
كل ملف حِمل: {"files": [{"path": "assets/...", "b64": "..."}]}"""
import base64
import json
import os
import sys

def main(argv):
    done = 0
    for p in argv:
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
            try:
                blob = base64.b64decode(b64)
            except Exception as exc:
                print('bad base64 for %s (%s)' % (path, exc))
                continue
            os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
            with open(path, 'wb') as fh:
                fh.write(blob)
            print('wrote %s %d bytes' % (path, os.path.getsize(path)))
            done += 1
        os.remove(p)
        print('consumed %s' % p)
    print('files written: %d' % done)
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
