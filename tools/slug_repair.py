#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""بيصلّح السلَغات اللي اتسرقت: كل خبر يرجّع لعنوانه.

(main 1/1 15:31) مفتاح `u:youtube.com/watch` خلّى ٢٠ خبر من دفعة واحدة يتقفلوا على
سلَغ واحد (صفحة تذاكر الأتوبيسات). المحتوى موجود كامل، بس العنوان غلط — والقارئ
اللي بيدوس على هرمز بيوصل لتذاكر الأتوبيسات.

القاعدة: السلَغ ملك خبر واحد. أي سلَغ مشترك بين صفّين عنوانهم مختلف = تلف. الصف
اللي مش جاي من يوتيوب بيفضل صاحب السلَغ (ده الخبر الأصلي)، وصفوف يوتيوب بتاخد
سلَغ من عنوانها هي، بنفس مولّد البناء (`gen/data.slug` + بادئة الهاش).

بتشتغل على:
  content/archive/*.json   → الصفوف اللي البناء بيقراها
  content/slugs.json       → خريطة المفتاح → السلَغ

متكررة: التشغيل التاني بيلاقي صفر. وبتطبع كل تغيير بالاسم، واللي فحصته قبل النتيجة.

    python3 tools/slug_repair.py
"""
import glob
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'gen'))
import data as D  # noqa: E402

YT = re.compile(r'youtube\.com/watch', re.I)


def _suffix(head):
    return hashlib.sha1(re.sub(r'\s+', ' ', str(head or '')).strip().encode('utf-8')).hexdigest()[:4]


def _fresh(row):
    head = str(row.get('headline') or row.get('first_headline') or '')
    if not head.strip():
        return ''
    return D.slug(head, _suffix(head))


def _is_yt(row):
    u = str(row.get('source_url') or row.get('url') or '')
    return bool(YT.search(u))


VIDEO_SLUG = {}


def repair_archive():
    changed = 0
    for path in sorted(glob.glob(os.path.join(ROOT, 'content', 'archive', '*.json'))):
        try:
            with open(path, encoding='utf-8') as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        stories = d.get('stories')
        if not isinstance(stories, dict):
            continue
        by_slug = {}
        for k, v in stories.items():
            if isinstance(v, dict) and v.get('slug'):
                by_slug.setdefault(str(v['slug']), []).append(k)
        touched = False
        _used = {str(v['slug']) for v in stories.values() if isinstance(v, dict) and v.get('slug')}
        for slug, keys in by_slug.items():
            if len(keys) < 2:
                continue
            heads = {str((stories[k] or {}).get('headline') or '') for k in keys}
            if len(heads) < 2:
                continue                      # نفس الخبر: مش تلف
            for k in keys:
                row = stories[k]
                if not _is_yt(row):
                    continue                  # صاحب السلَغ بيفضل
                new = _fresh(row)
                if not new or new == slug:
                    continue
                # (main 1/1 17:42) مفيش سلَغ جديد باللاحقة الرقمية: -2 و-3 بيفتحوا
                # عنوان جديد كل بناء، والخبر بيتكرر على أكتر من عنوان.
                # السلَغ اللي متاخد بيتساب زي ما هو وبيتطبع.
                if new in _used:
                    print('slug repair: left alone, slug taken: %s -> %s' % (slug, new[:50]),
                          file=sys.stderr)
                    continue
                _used.add(new)
                print('slug repair: %s %s -> %s' % (os.path.basename(path), slug, new), file=sys.stderr)
                row['slug'] = new
                VIDEO_SLUG[str(k)] = new
                seen = row.get('slugs_seen')
                if isinstance(seen, list) and slug not in seen:
                    seen.append(slug)
                touched = True
                changed += 1
        if touched:
            tmp = path + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as fh:
                json.dump(d, fh, ensure_ascii=False, separators=(',', ':'))
            os.replace(tmp, path)
    return changed


def repair_store():
    path = os.path.join(ROOT, 'content', 'slugs.json')
    try:
        with open(path, encoding='utf-8') as fh:
            d = json.load(fh)
    except (OSError, ValueError) as exc:
        print('slug repair: cannot read %s (%r)' % (path, exc), file=sys.stderr)
        return 0
    st = d.get('stories') or {}
    by_slug = {}
    for k, v in st.items():
        if isinstance(v, dict) and v.get('slug'):
            by_slug.setdefault(str(v['slug']), []).append(k)
    changed = 0
    for slug, keys in by_slug.items():
        if len(keys) < 2:
            continue
        heads = {str((st[k] or {}).get('first_headline') or '') for k in keys}
        if len(heads) < 2:
            continue
        yt_keys = [k for k in keys if k.lower().startswith('u:youtube.com')]
        if not yt_keys:
            continue                          # مفيش صاحب واضح: سيبها وبلّغ
        for k in yt_keys:
            ent = st[k]
            # نفس السلَغ اللي الأرشيف وصله للفيديو ده: مصدر واحد للحقيقة
            _vid = str(k).rsplit('v=', 1)[-1] if 'v=' in str(k) else ''
            # (main 1/1 17:42) من غير مصدر من الأرشيف مانبنيش سلَغ جديد: نسيبه زي ما هو.
            new = VIDEO_SLUG.get(_vid) or ''
            if not new or new == slug:
                continue
            print('slug repair: slugs.json %s %s -> %s' % (k[:40], slug, new), file=sys.stderr)
            ent['slug'] = new
            changed += 1
    if changed:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(d, fh, ensure_ascii=False, separators=(',', ':'))
        os.replace(tmp, path)
    return changed


def main():
    # (main 1/1 17:42) مفيش لاحقة رقمية تاني: المولّد اللي كان بيعمل -2 و-3 متوقف.
    print('slug repair: suffix scheme OFF (main 1/1 17:42)', file=sys.stderr)
    a = repair_archive()
    b = repair_store()
    print('slug repair: archive=%d store=%d' % (a, b), file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
