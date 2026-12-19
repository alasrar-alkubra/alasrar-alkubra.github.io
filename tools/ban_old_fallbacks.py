#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""حماية دائمة (main 19/12 18:13 و18:44): أي صورة من مكتبة assets/fallback
مش من المجموعة المؤسسية بتتبدل ببديل مؤسسي قبل النشر، وalt بيبقى «صورة تعبيرية».
بيتشاف بعد البناء على docs/ نفسها، فمفيش مسار بيعدّي."""
import os
import re
import sys

INST = {
    'misr': 'parliament-of-egypt.jpg', 'akhbar': 'giza-street.jpg',
    'arabi': 'aleppo-city.jpg', 'alami': 'belgrade-city.jpg',
    'siyasa': 'parliament-of-egypt.jpg', 'iqtisad': 'trading-screen.jpg',
    'teknologia': 'data-center.jpg', 'riyada': 'sport-stadium-2.jpg',
    'fan': 'street-market-egypt.jpg', 'hawadeth': 'police-car-egypt.jpg',
    'sayarat': 'infra-road-2.jpg', 'sihha': 'hospital-egypt.jpg',
    'taelim': 'school-classroom.jpg', 'tarikh': 'street-market-egypt.jpg',
}
ROT = ('parliament-of-egypt.jpg', 'giza-street.jpg', 'belgrade-city.jpg',
       'street-market-egypt.jpg', 'united-states-state-department.jpg')
ALLOW = set(INST.values()) | set(ROT) | {
    'banha-nile.jpg', 'baghdad-city.jpg', 'us-flag.jpg', 'supreme-court-us.jpg',
    'dollar-note.jpg', 'european-central-bank.jpg', 'laboratory-work.jpg',
    'factory-machine.jpg', 'fb-sport-stadium-empty.jpg',
    'fb-sport-athletics-stadium.jpg', 'police-car-egypt-2.jpg',
    'hospital-emergency.jpg', 'lab-research.jpg', 'transport-train.jpg',
    'airport-apron.jpg', 'classroom-desks.jpg', 'power-pylon.jpg', 'infra-port.jpg',
}


def swap(name, sec):
    if name in ALLOW:
        return name
    return INST.get(sec) or ROT[sum(map(ord, name)) % len(ROT)]


def clean(html, sec):
    def rep(m):
        return m.group(0).replace(m.group(1), swap(m.group(1), sec))
    html = re.sub(r"/assets/fallback/([^\"'\s>)]+)", rep, html)
    html = re.sub(r'(<img\b[^>]*?src="/assets/fallback/[^"]*"[^>]*?)alt="[^"]*"',
                  r'\1alt="صورة تعبيرية"', html)
    return html


def main(root='docs'):
    changed = 0
    for base, _dirs, files in os.walk(root):
        for fn in files:
            if not fn.endswith('.html'):
                continue
            p = os.path.join(base, fn)
            rel = os.path.relpath(p, root).replace(os.sep, '/').split('/')
            sec = rel[1] if len(rel) > 2 and rel[0] == 'section' else ''
            try:
                t = open(p, encoding='utf-8').read()
            except Exception:
                continue
            if '/assets/fallback/' not in t:
                continue
            t2 = clean(t, sec)
            if t2 != t:
                open(p, 'w', encoding='utf-8').write(t2)
                changed += 1
    sys.stderr.write('fallback guard: %d page(s) cleaned\n' % changed)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'docs'))
