#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""بيوقف ادعاء «مباشر» على صفحة ماتش خلص.

(main 1/1 14:39) صفحة بتقول «بث مباشر» على ماتش اتلعب من ١١ يوم أسوأ حاجة على
الموقع: القارئ ممكن يتصرف على أساسها. القاعدة: **صفحة ماتش مالهاش حق تقول
«مباشر» إلا لو الفيد اللي جابت منه اتحرّك في آخر ٢٤ ساعة.** مفيش فيد ⇒ مفيش
ادعاء، مهما كان تاريخ الصفحة.

اللي بتعمله على كل صفحة `/live/<id>/index.html` فيها ادعاء مباشر:
  ١) `<meta name="robots" content="noindex,follow">` لو مش موجود.
  ٢) «بث مباشر» بتتشال من العنوان.
  ٣) «مباشر الآن» بتبقى «انتهت».
  ٤) النتيجة والتاريخ بيفضلوا زي ما هما — مش بنشيل محتوى، بنشيل ادعاء.

متكررة: التشغيل التاني بيلاقي صفر ويكتب صفر. وبتطبع سطر لكل صفحة لمستها،
وبتطبع عمر الفيد قبل النتيجة (main 26/12 20:05: الغياب مش معلومة).

    python3 tools/live_stale_pass.py docs
"""
import datetime
import json
import os
import re
import sys

STAMP = re.compile(r'<meta name="robots" content="[^"]*">')
CHARSET = '<meta charset="utf-8">'
LIVE_WORDS = ('مباشر الآن', 'بث مباشر')


def feed_age_hours(root):
    """عمر الفيد بالساعات، أو None لو مفيش وقت في الملف."""
    try:
        d = json.load(open(os.path.join(root, 'content', 'live.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return None
    raw = d.get('updated') or d.get('generated_at') or d.get('generated_at_cairo')
    if not raw:
        return None
    s = str(raw).strip().replace('Z', '+00:00')
    try:
        dt = datetime.datetime.fromisoformat(s)
    except ValueError:
        try:
            dt = datetime.datetime.strptime(s[:16], '%Y-%m-%d %H:%M')
        except ValueError:
            return None
    now = datetime.datetime.now(dt.tzinfo) if dt.tzinfo else datetime.datetime.now()
    return (now - dt).total_seconds() / 3600.0


def match_facts(root):
    """حالة كل ماتش ونتيجته من الفيد: «انتهت» للّي ليه نتيجة، و«لم تُلعب» لغيره.

    (main 1/1 14:43) التمريرة ما تحوّلش مجهول لمعلوم: «مباشر الآن» على ماتش ليه
    نتيجة = «انتهت»، وعلى ماتش بلا نتيجة = «لم تُلعب». الاتنين مش زي بعض."""
    try:
        d = json.load(open(os.path.join(root, 'content', 'live.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    out = {}
    for m in (d.get('matches') or []):
        if not isinstance(m, dict):
            continue
        mid = str(m.get('id') or '')
        if not mid:
            continue
        sc = m.get('score')
        has = isinstance(sc, dict) and sc.get('home') is not None and sc.get('away') is not None
        out[mid] = ('انتهت' if (str(m.get('status') or '').lower() in ('ft', 'aet', 'pen') or has)
                    else 'لم تُلعب')
    return out


def main():
    docs = 'docs'
    for a in sys.argv[1:]:
        if not a.startswith('--'):
            docs = a
    root = os.path.dirname(os.path.abspath(docs)) or '.'
    age = feed_age_hours(root)
    if age is None:
        print('live stale: feed time غير مقيس (no updated in content/live.json) - nothing touched',
              file=sys.stderr)
        return 0
    print('live stale: feed age %.1fh (limit 24h)' % age, file=sys.stderr)
    if age <= 24:
        print('live stale: feed fresh - 0 page(s) touched', file=sys.stderr)
        return 0
    live_dir = os.path.join(docs, 'live')
    if not os.path.isdir(live_dir):
        print('live stale: no %s - 0 page(s) scanned' % live_dir, file=sys.stderr)
        return 0
    # الفهرس نفسه: القسم مش منشور، والحالة الصادقة لقسم مش منشور إنه مش موجود
    # (main 1/1 14:39: «التحويل المهذب كذبة، والأرشيف وعد بخدمة نتايج»).
    _idx = os.path.join(live_dir, 'index.html')
    if os.path.isfile(_idx):
        try:
            os.remove(_idx)
            print('live stale: /live/index.html removed (section not published)', file=sys.stderr)
        except OSError as exc:
            print('live stale: /live/index.html remove failed (%r)' % (exc,), file=sys.stderr)
    facts = match_facts(root)
    n_pages = n_claim = n_fixed = 0
    for name in sorted(os.listdir(live_dir)):
        pg = os.path.join(live_dir, name, 'index.html')
        if not os.path.isfile(pg):
            continue
        n_pages += 1
        try:
            html = open(pg, encoding='utf-8', errors='replace').read()
        except OSError:
            continue
        if not any(w in html for w in LIVE_WORDS):
            continue
        n_claim += 1
        out = html
        if STAMP.search(out):
            out = STAMP.sub('<meta name="robots" content="noindex,follow">', out, count=1)
        elif CHARSET in out:
            out = out.replace(CHARSET, CHARSET + '<meta name="robots" content="noindex,follow">', 1)
        else:
            print('live stale: %s no charset tag - robots not added' % name, file=sys.stderr)
        out = out.replace(' — بث مباشر |', ' |')
        out = out.replace('مباشر الآن', facts.get(name, 'لم تُلعب'))
        if out == html:
            continue
        try:
            open(pg, 'w', encoding='utf-8').write(out)
        except OSError as exc:
            print('live stale: %s write failed (%r)' % (name, exc), file=sys.stderr)
            continue
        back = open(pg, encoding='utf-8', errors='replace').read()
        if any(w in back for w in LIVE_WORDS) or 'noindex' not in back:
            print('live stale: %s still claims live after the write' % name, file=sys.stderr)
            continue
        n_fixed += 1
        print('live stale: %s (noindex, live claim removed)' % name, file=sys.stderr)
    print('live stale: pages=%d claiming=%d fixed=%d' % (n_pages, n_claim, n_fixed), file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
