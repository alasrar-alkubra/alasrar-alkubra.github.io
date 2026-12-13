# -*- coding: utf-8 -*-
"""Install the verified photo library: the seven new frames, thumbnails, and the
one-line matcher fix. Idempotent: safe to run on every build."""
import hashlib, os, shutil, subprocess, urllib.request

FB = 'assets/fallback'
UA = {'User-Agent': 'asrar-library/1.0 (https://alasrar-alkubra.github.io)'}
IM = shutil.which('magick') or shutil.which('convert')
ITEMS = {
 'riyadh-skyline': ('https://upload.wikimedia.org/wikipedia/commons/6/6d/Riyadh_Skyline_New.jpg',
                    '25c821935cbc27993365cd2e8710f4490d63c7b8', (0.0, 0.0686, 1.0, 0.8347)),
 'riyadh-kafd-day': ('https://upload.wikimedia.org/wikipedia/commons/0/0e/KAFD_12.jpg',
                     '49c3f17735092f10229225668399417b1422037d', None),
 'riyadh-kafd-night': ('https://upload.wikimedia.org/wikipedia/commons/f/ff/KAFD_6.jpg',
                       '7492723e9181def13de9fc7a82ca8044824e0101', None),
 'jeddah-old-gate': ('https://upload.wikimedia.org/wikipedia/commons/9/9d/Old_Jeddah_Gate_November_2022.jpg',
                     '72a6537139aa1886842ac1ba4f9a104c607a03ad', None),
 'giza-pyramids-air': ('https://upload.wikimedia.org/wikipedia/commons/6/68/The_Great_Pyramid_of_Giza_as_Seen_From_Secretary_Kerry%27s_Plane_as_He_Travels_From_Vienna_to_Cairo_%2826824771360%29.jpg',
                       '30758218a2cfbeaa0feab1ea4b067dde91cf85f1', None),
 'aswan-philae': ('https://upload.wikimedia.org/wikipedia/commons/d/da/Philae_Temple_Complex%2C_Agilkia_Island%2C_Aswan%2C_AG%2C_EGY_%2848027052466%29.jpg',
                  '7871d87bce0ba8daa27ddd155087df45e31c4ca2', None),
 'suez-canal-sat': ('https://upload.wikimedia.org/wikipedia/commons/3/3f/Ever_Given_in_Suez_Canal_viewed_from_ISS.jpg',
                    'df4cb2bcb5f08e7fa38c56f44e0173533e10b4fd', None),
}
DROP = ['egypt-desert-2', 'egypt-hospital', 'energy-plant-2', 'health-hospital-2', 'money-market', 'nile']


def run(*a):
    return subprocess.run(a, capture_output=True, text=True)


def sha1(path):
    h = hashlib.sha1()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def frame(src, dst):
    small = '/tmp/_frame_src.jpg'
    r = run(IM, '-define', 'jpeg:size=2400x2400', src, '-resize', '2400x2400>', '-strip',
            '-quality', '92', small)
    if r.returncode != 0 or not os.path.exists(small):
        raise SystemExit('prescale failed %s: %s' % (src, r.stderr[-200:]))
    r = run(IM, small, '-resize', '800x450^', '-gravity', 'center', '-extent', '800x450',
            '-quality', '86', '-strip', dst)
    if r.returncode != 0:
        raise SystemExit('crop failed %s: %s' % (dst, r.stderr[-200:]))


def thumb(src, dst):
    run(IM, src, '-resize', '400x225^', '-gravity', 'center', '-extent', '400x225', '-quality', '84', '-strip', dst)


def main():
    os.makedirs(FB, exist_ok=True)
    for name, (url, want, frac) in ITEMS.items():
        out = os.path.join(FB, name + '.jpg')
        if not os.path.exists(out):
            tmp = '/tmp/%s.orig' % name
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r, open(tmp, 'wb') as f:
                shutil.copyfileobj(r, f)
            got = sha1(tmp)
            if got != want:
                raise SystemExit('sha1 mismatch for %s: %s != %s' % (name, got, want))
            frame(tmp, out)
            os.remove(tmp)
            print('installed', name)
        th = os.path.join(FB, name + '-thumb.jpg')
        if not os.path.exists(th):
            thumb(out, th)
    import json
    idx = os.path.join(FB, 'index.json')
    if os.path.exists(idx):
        for f in json.load(open(idx, encoding='utf-8'))['frames']:
            src = os.path.join(FB, f['file'])
            th = os.path.join(FB, f.get('thumb') or (f['id'] + '-thumb.jpg'))
            if os.path.exists(src) and not os.path.exists(th):
                thumb(src, th)
    for name in DROP:
        p = os.path.join(FB, name + '.jpg')
        if os.path.exists(p):
            run('git', 'rm', '-q', p)
            print('dropped', name)
    p = '17-build.py'
    s = open(p, encoding='utf-8').read()
    if "res.get('action') == 'frame'" in s:
        s = s.replace("res.get('action') == 'frame'", "res.get('action') in ('frame', 'photo')")
        open(p, 'w', encoding='utf-8').write(s)
        print('build accepts action=photo')


if __name__ == '__main__':
    main()
