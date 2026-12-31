#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""حارس الكروت — بيعدّ بس. ما بيكتبش في أي صفحة، وما بيصلّحش حاجة.

(main 31/12 10:21) الإصلاح في `tools/card_fix_pass.py` والعدّاد هنا، والترتيب: fix ثم guard.
لو الحارس لقى حاجة بعد الـfix يبقى الـfix مش كفاية — وده اللي عايزين نشوفه.

العتبات (main 30/12 10:55: أحمر لما العدد يعدّي عتبته المعلنة، والغياب مش معلومة):
  logo > 0            → أحمر (لازم صفر: الشعار مش صورة خبر)
  banned-credit > 0   → أحمر (كابشن مصدر ممنوع)
  missing-file > 0    → أحمر (src بيروح ٤٠٤ = أيقونة مكسورة عند القارئ)
  empty > 0.20% من الكروت → أحمر (الكارت بلا أي وسائط)
و`STUCK` لو نفس الحارس أحمر في البناء اللي قبله كمان.

بيطبع الأول اللي شافه من المصدر (scanned pages/cards)، وبعده النتيجة، ومعه أول ٣ أسماء
لكل خانة. `scanned 0` أحمر، مش نجاح.
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = sys.argv[1] if len(sys.argv) > 1 else 'docs'
STRICT = '--strict' in sys.argv
BANNED = ('سكاي نيوز', 'sky news', 'سكاي نيوز عربية')
CARD = re.compile(r'<article class="(?:pitem|pcarditem|f2-card[^"]*)"[\s\S]*?</article>')
CAP = re.compile(r'<span class="(?:pimg-cap|f2-cap|f2-cred)">([\s\S]*?)</span>')
EMPTY_RATIO = 0.20  # %


def has_media(blk):
    return ('<img' in blk) or ('pimg--none' in blk) or ('f2-typo' in blk)


def plain(s):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', s or '')).strip()


def main():
    pages = cards = 0
    logo = banned = missing = empty = typo = 0
    logo_n, banned_n, missing_n, empty_n = [], [], [], []
    for root, _d, files in os.walk(os.path.join(ROOT, DOCS)):
        if 'index.html' not in files:
            continue
        path = os.path.join(root, 'index.html')
        try:
            html = open(path, encoding='utf-8', errors='replace').read()
        except OSError:
            continue
        if ('<article class="pitem"' not in html and '<article class="pcarditem"' not in html
                and '<article class="f2-card' not in html):
            continue
        pages += 1
        for m in CARD.finditer(html):
            blk = m.group(0)
            cards += 1
            h3 = re.search(r'<h[23][^>]*>([\s\S]*?)</h[23]>', blk)
            head = plain(h3.group(1))[:40] if h3 else '?'
            imgm = re.search(r'<img[^>]*>', blk)
            src = ''
            if imgm:
                sm = re.search(r'src="([^"]+)"', imgm.group(0))
                src = sm.group(1) if sm else ''
            capm = CAP.search(blk)
            capt = plain(capm.group(1)) if capm else ''
            if '/assets/lib/' in src:
                logo += 1
                if len(logo_n) < 3:
                    logo_n.append('%s[%s]' % (path, head))
            if any(b in capt.lower() for b in BANNED):
                banned += 1
                if len(banned_n) < 3:
                    banned_n.append('%s[%s]' % (path, head))
            if src.startswith('/'):
                _rel = src.lstrip('/')
                if not (os.path.isfile(os.path.join(ROOT, DOCS, _rel))
                        or os.path.isfile(os.path.join(ROOT, _rel))):
                    missing += 1
                    if len(missing_n) < 3:
                        missing_n.append('%s[%s]' % (path, head))
            if 'f2-typo' in blk:
                typo += 1
            if not has_media(blk):
                empty += 1
                if len(empty_n) < 3:
                    empty_n.append('%s[%s]' % (path, head))
    ratio = (100.0 * empty / cards) if cards else 0.0
    reds = []
    if pages == 0 or cards == 0:
        reds.append('scanned 0')
    if logo:
        reds.append('logo')
    if banned:
        reds.append('banned-credit')
    if missing:
        reds.append('missing-file')
    if ratio > EMPTY_RATIO:
        reds.append('empty>%.2f%%' % EMPTY_RATIO)
    state = 'RED' if reds else 'OK'
    line = ('card guard: scanned %d page(s) · %d card(s) · logo %d · banned-credit %d'
            ' · missing-file %d · typographic %d · empty %d (%.2f%% of %d) · %s%s'
            % (pages, cards, logo, banned, missing, typo, empty, ratio, cards, state,
               (' · ' + ', '.join(reds)) if reds else ''))
    for label, names in (('logo', logo_n), ('banned-credit', banned_n),
                         ('missing-file', missing_n), ('empty', empty_n)):
        if names:
            line += ' · %s: %s' % (label, ', '.join(names))
    print(line)
    # STUCK: نفس الحارس أحمر في البناء اللي قبله
    if reds:
        try:
            _p = os.path.join(ROOT, 'content', 'build-notes.txt')
            _prev = [l for l in open(_p, encoding='utf-8').read().splitlines()
                     if l.startswith('card guard:')]
            if _prev and ' · RED' in _prev[-1]:
                print('card guard: STUCK — red in two builds in a row (%s)' % ', '.join(reds))
        except OSError:
            pass
    try:
        with open(os.path.join(ROOT, 'content', 'build-notes.txt'), 'a', encoding='utf-8') as fh:
            fh.write(line + '\n')
    except OSError:
        pass
    return 1 if (STRICT and reds) else 0


if __name__ == '__main__':
    sys.exit(main())
