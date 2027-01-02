#!/usr/bin/env python3
"""فريمات جديدة من مكتب الصور: بتتنزّل في البناء من مصدرها وبتتحقق بالـsha256 (main 2/1 14:36).

مفيش رفع باينري من صفحة الويب. الطريق الموجود هو اللي بيمشي عليه مسار الصور: الـworkflow
بينزّل الصورة ويكتبها في assets/fallback، وبعدها `git add -- assets/fallback` بيكومّتها.
كل صورة في المانيفست معاها sha256؛ الصورة اللي هاشها مش مطابق ما تتكتبش، والفرق بيطلع
في السطر — عشان «اسم مكتوب وقيمة مش متحمّلة» مايتكررش.

الاستخدام: python3 tools/install_frame_payload.py [--dry-run]
"""
import glob
import hashlib
import json
import os
import sys
import urllib.request

DEST = os.path.join('assets', 'fallback')
PAYLOAD_DIR = os.path.join('content', 'frames-payload')
UA = {'User-Agent': 'alasrar-frame-payload/1.0'}


def _get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=45) as r:
        return r.read()


def main():
    dry = '--dry-run' in sys.argv
    installed = verified = failed = 0
    fails = []
    files = sorted(glob.glob(os.path.join(PAYLOAD_DIR, '*.json')))
    if not files:
        print('frame payload: no manifest in %s' % PAYLOAD_DIR)
        return 0
    for mf in files:
        try:
            man = json.load(open(mf, encoding='utf-8'))
        except (OSError, ValueError) as exc:
            print('frame payload: %s unreadable (%r)' % (mf, exc))
            continue
        for e in (man.get('frames') or []):
            name = str((e or {}).get('file') or '').strip()
            want = str((e or {}).get('sha256') or '').strip().lower()
            url = str((e or {}).get('image_url') or '').strip()
            if not name or not want or not url:
                continue
            dest = os.path.join(DEST, name)
            if os.path.exists(dest):
                got = hashlib.sha256(open(dest, 'rb').read()).hexdigest()
                if got == want:
                    verified += 1
                    continue
                print('frame payload: %s exists with a different hash (%s != %s) — left alone'
                      % (name, got[:12], want[:12]))
                failed += 1
                fails.append(name)
                continue
            if dry:
                print('frame payload: would install %s' % name)
                continue
            try:
                blob = _get(url)
            except Exception as exc:
                failed += 1
                fails.append(name)
                print('frame payload: %s download failed (%r)' % (name, exc))
                continue
            got = hashlib.sha256(blob).hexdigest()
            if got != want:
                failed += 1
                fails.append(name)
                print('frame payload: %s hash mismatch (%s != %s) — not written'
                      % (name, got[:12], want[:12]))
                continue
            os.makedirs(DEST, exist_ok=True)
            with open(dest, 'wb') as fh:
                fh.write(blob)
            back = hashlib.sha256(open(dest, 'rb').read()).hexdigest()
            if back != want:
                failed += 1
                fails.append(name)
                print('frame payload: %s written but reads back different — not counted' % name)
                continue
            installed += 1
    print('frame payload: %d installed, %d already verified, %d failed%s'
          % (installed, verified, failed, (' e.g. ' + ', '.join(fails[:4])) if fails else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
