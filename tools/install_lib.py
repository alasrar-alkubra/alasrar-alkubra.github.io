# -*- coding: utf-8 -*-
"""Install photo library v5: every frame the index lists, fetched from its
recorded file_url and checked against the recorded sha256 before use, then
placed in a 16:9 box."""
import hashlib, json, os, subprocess, urllib.request
from PIL import Image
Image.MAX_IMAGE_PIXELS = None

FB = 'assets/fallback'
UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'}


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def fetch(url):
    """جلب مع إعادة محاولة عند 429 أو خطأ خادم: الحِمل لا يُسقَط لأن كومنز حدّ من المعدل."""
    import urllib.error, time as _t
    delays = (5, 20, 45, 90)
    last = None
    for i in range(len(delays) + 1):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=180) as r:
                return r.read()
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code in (429, 500, 502, 503, 504) and i < len(delays):
                print('fetch %s: HTTP %s, retry in %ds' % (url[:60], exc.code, delays[i]))
                _t.sleep(delays[i])
                continue
            raise
        except Exception as exc:
            last = exc
            if i < len(delays):
                _t.sleep(delays[i])
                continue
            raise
    raise last


def cover(im, W, H):
    im = im.convert('RGB')
    w, h = im.size
    s = max(W / w, H / h)
    im = im.resize((max(W, int(w * s + 0.5)), max(H, int(h * s + 0.5))), Image.LANCZOS)
    w, h = im.size
    x, y = (w - W) // 2, (h - H) // 2
    return im.crop((x, y, x + W, y + H))


def main():
    idx_path = os.path.join(FB, 'index.json')
    idx = json.load(open(idx_path, encoding='utf-8'))
    keep, dropped, made, pending = [], [], [], []
    for f in idx['frames']:
        name = f['id']
        out = os.path.join(FB, f['file'])
        if not os.path.exists(out):
            url = f.get('file_url')
            if not url:
                dropped.append((name, 'no file_url'))
                continue
            tmp = '/tmp/%s.orig' % name
            try:
                open(tmp, 'wb').write(fetch(url))
                want = f.get('source_sha256')
                if want and sha256(tmp) != want:
                    dropped.append((name, 'sha256 mismatch'))
                    os.remove(tmp)
                    continue
                W = int(f.get('w') or 800)
                H = int(f.get('h') or 450)
                im = Image.open(tmp)
                im.draft('RGB', (max(W, 1600), max(H, 1600)))
                cover(im, W, H).save(out, 'JPEG', quality=86, optimize=True)
                os.remove(tmp)
                made.append(name)
                print('installed', name)
            except Exception as exc:
                import urllib.error
                if isinstance(exc, (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError)):
                    pending.append((name, repr(exc)[:40]))
                    keep.append(f)
                    print('pending', name, repr(exc)[:60])
                    continue
                dropped.append((name, repr(exc)[:40]))
                continue
        th = os.path.join(FB, f.get('thumb') or (name + '-thumb.jpg'))
        if not os.path.exists(th):
            cover(Image.open(out), 400, 225).save(th, 'JPEG', quality=84, optimize=True)
        keep.append(f)
    if dropped:
        idx['frames'] = keep
        idx['count'] = len(keep)
        idx['dropped_at_install'] = [{'id': a, 'why': b} for a, b in dropped]
        json.dump(idx, open(idx_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    listed = {f['file'] for f in keep} | {f.get('thumb') or (f['id'] + '-thumb.jpg') for f in keep}
    # الحذف اتقفل (main 19/12 04:44): مكتبة الصور مش صور يتيمة، ومسح أي ملف مش في
    # index.json كان بيمسح صور الدفعات الجديدة لأنها متسجلة في index-extra*.json.
    try:
        import json as _jx
        for _xn in ('index-extra.json', 'index-extra-2.json', 'index-extra-3.json'):
            _xp = os.path.join(FB, _xn)
            if os.path.exists(_xp):
                for _xf in ((_jx.load(open(_xp, encoding='utf-8')) or {}).get('frames') or []):
                    if _xf.get('file'):
                        listed.add(_xf['file'])
                    listed.add(_xf.get('thumb') or (str(_xf.get('id')) + '-thumb.jpg'))
    except Exception as _xe:
        print('extra listing failed: %r' % (_xe,))
    _orphans = [n for n in os.listdir(FB) if n.endswith('.jpg') and n not in listed]
    if _orphans:
        print('orphan photos kept (deletion disabled): %d' % (len(_orphans),))
    print('installed %d, kept %d, dropped %d, pending %d' % (len(made), len(keep), len(dropped), len(pending)))
    for d in dropped:
        print('  dropped', d[0], d[1])


if __name__ == '__main__':
    main()
