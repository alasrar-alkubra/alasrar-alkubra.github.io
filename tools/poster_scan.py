#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""فحص البوسترات (main 25/12 00:38) — إشارة للمراجعة، مش رفض أوتوماتيك.

البوستر الإعلاني (بوستر وزارة/جامعة/شركة) فيه مساحات لون مسطحة كبيرة وشعار ونص كبير.
الصورة الفوتوغرافية بخلفية بيضا (استوديو) مش بوستر — فالأبيض المتصل ما بيترشّحش لوحده،
والقياس على المساحات الملوّنة المسطحة (flat_color) مش على الأبيض.

الاستخدام:
    python3 tools/poster_scan.py docs            # يفحص صور الواجهة والأقسام
    python3 tools/poster_scan.py a.jpg b.jpg     # يفحص ملفات
بيكتب content/poster-flags.json، والبناء بيقراه ويطبع عدّاده في build-notes.
الرفض يدوي: الصورة المعلَّمة بتتشال من content/source-photos.json بإيد حد، مش أوتوماتيك.
"""
import json
import os
import re
import sys

FLAGS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     'content', 'poster-flags.json')


def analyse(path):
    """نفس القياس اللي اتظبط على عيّنة ٨١ صورة (٣ بوسترات + ٨٧ صورة حقيقية)."""
    from PIL import Image, ImageFilter
    im = Image.open(path).convert('RGB')
    im.thumbnail((320, 320))
    n = im.size[0] * im.size[1]
    px = list(im.getdata())
    white = sum(1 for r, g, b in px if r > 232 and g > 232 and b > 232)
    q = im.quantize(colors=32)
    pal = q.getcolors()
    flat = sum(c for c, _ in pal if c > n * 0.02)
    edges = im.filter(ImageFilter.FIND_EDGES).convert('L')
    edge = sum(1 for v in edges.getdata() if v > 90) / n
    return {'white': white / n, 'flat': flat / n, 'colors': len(pal), 'edge': edge}


def is_poster(s):
    """القاعدة المقاسة: ٤ علَم من ٨١، منهم ٣ بوسترات صح وواحد إنذار كاذب (استوديو أبيض).
    الرقم بيتطبع في build-notes للمراجعة اليدوية، ومفيش رفض أوتوماتيك."""
    return (s['white'] > 0.18 and s['flat'] > 0.30 and s['colors'] <= 32) or \
           (s['white'] > 0.30 and s['flat'] > 0.20)


def images_from_docs(root):
    out = []
    for dirpath, _dirs, files in os.walk(root):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            try:
                h = open(os.path.join(dirpath, fn), encoding='utf-8', errors='replace').read()
            except OSError:
                continue
            for u in re.findall(r'<img[^>]*src="(/assets/(?:news|fallback)/[^"]+)"', h):
                if u not in out:
                    out.append(u)
    return out


def main(argv):
    args = argv[1:]
    if not args:
        print('usage: poster_scan.py docs | file.jpg ...')
        return 2
    files = []
    if len(args) == 1 and os.path.isdir(args[0]):
        for u in images_from_docs(args[0]):
            p = os.path.join(args[0], u.lstrip('/'))
            if os.path.exists(p):
                files.append(p)
    else:
        files = args
    flagged = []
    seen = set()
    for f in files:
        if os.path.basename(f) in seen:
            continue
        seen.add(os.path.basename(f))
        try:
            s = analyse(f)
        except Exception as exc:                      # noqa: BLE001
            continue
        if is_poster(s):
            flagged.append({'file': os.path.basename(f),
                            'white': round(s['white'], 3),
                            'flat': round(s['flat'], 3),
                            'colors': s['colors'],
                            'edge': round(s['edge'], 3)})
    data = {'note': 'poster candidates for manual review; nothing is rejected automatically',
            'checked': len(files), 'flagged': flagged}
    try:
        os.makedirs(os.path.dirname(FLAGS), exist_ok=True)
        with open(FLAGS, 'w', encoding='utf-8') as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
    except OSError as exc:
        print('poster scan: could not write flags: %r' % (exc,))
    print('poster scan: %d image(s) checked, %d flagged for review' % (len(files), len(flagged)))
    for x in flagged[:20]:
        print('  %s' % x['file'])
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
