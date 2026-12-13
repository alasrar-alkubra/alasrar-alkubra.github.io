# -*- coding: utf-8 -*-
"""Install the verified photo library v4: the seven new frames, their thumbnails,
and the removal of the six old frames. Pillow only, no ImageMagick."""
import hashlib, json, os, subprocess, urllib.request
from PIL import Image
Image.MAX_IMAGE_PIXELS = None

FB = 'assets/fallback'
UA = {'User-Agent': 'asrar-library/1.0 (https://alasrar-alkubra.github.io)'}
ITEMS = {
 'riyadh-skyline': ('https://upload.wikimedia.org/wikipedia/commons/6/6d/Riyadh_Skyline_New.jpg',
                    '25c821935cbc27993365cd2e8710f4490d63c7b8'),
 'riyadh-kafd-day': ('https://upload.wikimedia.org/wikipedia/commons/0/0e/KAFD_12.jpg',
                     '49c3f17735092f10229225668399417b1422037d'),
 'riyadh-kafd-night': ('https://upload.wikimedia.org/wikipedia/commons/f/ff/KAFD_6.jpg',
                       '7492723e9181def13de9fc7a82ca8044824e0101'),
 'jeddah-old-gate': ('https://upload.wikimedia.org/wikipedia/commons/9/9d/Old_Jeddah_Gate_November_2022.jpg',
                     '72a6537139aa1886842ac1ba4f9a104c607a03ad'),
 'giza-pyramids-air': ('https://upload.wikimedia.org/wikipedia/commons/6/68/The_Great_Pyramid_of_Giza_as_Seen_From_Secretary_Kerry%27s_Plane_as_He_Travels_From_Vienna_to_Cairo_%2826824771360%29.jpg',
                       '30758218a2cfbeaa0feab1ea4b067dde91cf85f1'),
 'aswan-philae': ('https://upload.wikimedia.org/wikipedia/commons/d/da/Philae_Temple_Complex%2C_Agilkia_Island%2C_Aswan%2C_AG%2C_EGY_%2848027052466%29.jpg',
                  '7871d87bce0ba8daa27ddd155087df45e31c4ca2'),
 'suez-canal-sat': ('https://upload.wikimedia.org/wikipedia/commons/3/3f/Ever_Given_in_Suez_Canal_viewed_from_ISS.jpg',
                    'df4cb2bcb5f08e7fa38c56f44e0173533e10b4fd'),
}
DROP = ['egypt-desert-2', 'egypt-hospital', 'energy-plant-2', 'health-hospital-2', 'money-market', 'nile']


def sha1(path):
    h = hashlib.sha1()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def cover(im, W, H):
    im = im.convert('RGB')
    w, h = im.size
    s = max(W / w, H / h)
    im = im.resize((max(W, int(w * s + 0.5)), max(H, int(h * s + 0.5))), Image.LANCZOS)
    w, h = im.size
    x = (w - W) // 2
    y = (h - H) // 2
    return im.crop((x, y, x + W, y + H))


def main():
    os.makedirs(FB, exist_ok=True)
    for name, (url, want) in ITEMS.items():
        out = os.path.join(FB, name + '.jpg')
        if not os.path.exists(out):
            tmp = '/tmp/%s.orig' % name
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=180) as r, open(tmp, 'wb') as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
            got = sha1(tmp)
            if got != want:
                raise SystemExit('sha1 mismatch for %s: %s' % (name, got))
            im = Image.open(tmp)
            im.draft('RGB', (1600, 1600))
            cover(im, 800, 450).save(out, 'JPEG', quality=86, optimize=True)
            os.remove(tmp)
            print('installed', name)
        th = os.path.join(FB, name + '-thumb.jpg')
        if not os.path.exists(th):
            cover(Image.open(out), 400, 225).save(th, 'JPEG', quality=84, optimize=True)
    idx = os.path.join(FB, 'index.json')
    if os.path.exists(idx):
        for f in json.load(open(idx, encoding='utf-8'))['frames']:
            src = os.path.join(FB, f['file'])
            th = os.path.join(FB, f.get('thumb') or (f['id'] + '-thumb.jpg'))
            if os.path.exists(src) and not os.path.exists(th):
                cover(Image.open(src), 400, 225).save(th, 'JPEG', quality=84, optimize=True)
    for name in DROP:
        p = os.path.join(FB, name + '.jpg')
        if os.path.exists(p):
            subprocess.run(['git', 'rm', '-q', p])
            print('dropped', name)


if __name__ == '__main__':
    main()
