# -*- coding: utf-8 -*-
"""Install photo library v5 (52 frames) from the source pages recorded in the
index. Commons frames are pinned by sha1. Unsplash frames are taken from the
picture the licence page publishes, and only when its shape matches the index.
Any frame that cannot be resolved to the exact picture is dropped from the
index, so the build never points at a file that is not there."""
import hashlib, json, os, re, subprocess, sys, urllib.request
from PIL import Image
Image.MAX_IMAGE_PIXELS = None

FB = 'assets/fallback'
UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'}
PINS = json.load(open('/tmp/pins5.json', encoding='utf-8')) if os.path.exists('/tmp/pins5.json') else {}


def sha1(path):
    h = hashlib.sha1()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def get(url, timeout=180):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def cover(im, W, H):
    im = im.convert('RGB')
    w, h = im.size
    s = max(W / w, H / h)
    im = im.resize((max(W, int(w * s + 0.5)), max(H, int(h * s + 0.5))), Image.LANCZOS)
    w, h = im.size
    x, y = (w - W) // 2, (h - H) // 2
    return im.crop((x, y, x + W, y + H))


def unsplash_image(page_url):
    """The picture the licence page publishes, from its og:image."""
    try:
        h = get(page_url, timeout=60).decode('utf-8', 'ignore')
    except Exception as exc:
        print('unsplash page failed', page_url, repr(exc)[:60])
        return None
    m = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', h)
    if not m:
        m = re.search(r'<meta[^>]+content="([^"]+)"[^>]+property="og:image"', h)
    return m.group(1) if m else None


def main():
    idx_path = os.path.join(FB, 'index.json')
    idx = json.load(open(idx_path, encoding='utf-8'))
    keep, dropped = [], []
    for f in idx['frames']:
        name = f['id']
        out = os.path.join(FB, f['file'])
        if not os.path.exists(out):
            # the index is the authority: a direct url and a checksum per frame
            src = f.get('source_url') or f.get('url') or f.get('download')
            want = f.get('sha1') or f.get('checksum') or f.get('hash')
            pin = PINS.get(name)
            if not src and pin:
                src, want = pin[0], pin[1]
            if not src and 'unsplash.com' in (f.get('licence_url') or ''):
                src, want = unsplash_image(f['licence_url']), None
            if not src:
                dropped.append((name, 'no source'))
                continue
            tmp = '/tmp/%s.orig' % name
            try:
                data = get(src)
                open(tmp, 'wb').write(data)
                if want and sha1(tmp) != want:
                    dropped.append((name, 'sha1 mismatch'))
                    os.remove(tmp)
                    continue
                im = Image.open(tmp)
                im.draft('RGB', (1600, 1600))
                if want is None and f.get('w') and f.get('h'):
                    got = im.size[0] / im.size[1]
                    exp = f['w'] / f['h']
                    if abs(got - exp) / exp > 0.03:
                        dropped.append((name, 'shape differs'))
                        os.remove(tmp)
                        continue
                cover(im, 800, 450).save(out, 'JPEG', quality=86, optimize=True)
                os.remove(tmp)
                print('installed', name)
            except Exception as exc:
                dropped.append((name, repr(exc)[:40]))
                continue
        th = os.path.join(FB, f.get('thumb') or (name + '-thumb.jpg'))
        if not os.path.exists(th):
            cover(Image.open(out), 400, 225).save(th, 'JPEG', quality=84, optimize=True)
        keep.append(f)
    idx['frames'] = keep
    idx['count'] = len(keep)
    idx['dropped_at_install'] = [{'id': a, 'why': b} for a, b in dropped]
    json.dump(idx, open(idx_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    listed = {f['file'] for f in keep} | {f.get('thumb') or (f['id'] + '-thumb.jpg') for f in keep}
    for name in os.listdir(FB):
        if name.endswith('.jpg') and name not in listed:
            subprocess.run(['git', 'rm', '-q', os.path.join(FB, name)])
    print('kept %d, dropped %d' % (len(keep), len(dropped)))
    for d in dropped:
        print('  dropped', d[0], d[1])


if __name__ == '__main__':
    main()
