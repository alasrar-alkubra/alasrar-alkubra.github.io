#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""مصفّاة طابور الصور (main 2/1 12:15).

الصفوف اللي كابشنها بيوصف الخبر بتتنشر بكريدت؛ اللي كابشنها مش بيوصف حاجة بتفضل في
الطابور بسببها المكتوب؛ 429 بتبقى «مؤجلة» بفاصل متزايد مش «مرفوضة»؛ والصورة اللي
المصدر سايب كابشنها فاضي بتتحط في قايمة لوحدها مش في المرفوض.

كل صف بيطبع سببه الحقيقي كامل، ولو فيه أكتر من سبب بيطبعهم كلهم.
"""
import os, sys, json, gzip, glob, re, time, datetime, mimetypes, html as _html

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_source_images as F

ROOT = F.ROOT
CARDS = os.path.join(ROOT, 'content', 'source-photos.json')
NEWS = os.path.join(ROOT, 'assets', 'news')


def headlines():
    """عنوان كل سلَغ: ملفات content/ed الأول (فيها كل صف وصل من الديسك)، وبعدها أرشيف الأيام."""
    out = {}
    for f in sorted(glob.glob(os.path.join(ROOT, 'content', 'ed', '*.json'))):
        try:
            d = json.load(open(f, encoding='utf-8'))
        except Exception:
            continue
        for r in (d.get('entries') or []):
            if isinstance(r, dict) and r.get('slug') and r.get('headline'):
                out.setdefault(str(r['slug']), str(r['headline']))
    for f in sorted(glob.glob(os.path.join(ROOT, 'content', 'archive', '*.json.gz')), reverse=True):
        try:
            d = json.load(gzip.open(f, 'rt', encoding='utf-8')).get('stories') or {}
        except Exception:
            continue
        for r in d.values():
            if isinstance(r, dict) and r.get('slug') and r.get('headline'):
                out.setdefault(str(r['slug']), str(r['headline']))
    return out


def load_cards():
    try:
        d = json.load(open(CARDS, encoding='utf-8'))
    except Exception:
        d = {}
    d.setdefault('cards', {})
    return d


def save_json(path, data):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, path)


# الاسم العربي للمصدر لما credit_for يرجّع دومين خام (main 2/1 11:42: الكريدت اسم المصدر).
CREDIT_NAME = {
    'almasryalyoum.com': 'المصري اليوم', 'youm7.com': 'اليوم السابع',
    'elbalad.news': 'صدى البلد', 'cairo24.com': 'القاهرة ٢٤', 'aawsat.com': 'الشرق الأوسط',
    'alarabiya.net': 'العربية', 'aljazeera.net': 'الجزيرة', 'skynewsarabia.com': 'سكاي نيوز عربية',
    'france24.com': 'فرانس ٢٤', 'dw.com': 'DW عربية', 'bbc.com': 'BBC عربي',
    'arabic.cnn.com': 'سي إن إن', 'cnn.com': 'سي إن إن', 'aa.com.tr': 'الأناضول',
    'reuters.com': 'رويترز', 'apnews.com': 'أسوشيتد برس', 'afp.com': 'فرانس برس',
    'argaam.com': 'أرقام', 'wam.ae': 'وام', 'spa.gov.sa': 'واس', 'alghad.com': 'الغد',
    'shorouknews.com': 'الشروق', 'alwatanvoice.com': 'وطن', 'maannews.net': 'معا',
    'independentarabia.com': 'إندبندنت عربية', 'alquds.co.uk': 'القدس العربي',
    'almodon.com': 'المدن', 'arab48.com': 'عرب ٤٨', 'panet.co.il': 'بانيت',
    'alkhaleej.ae': 'الخليج', 'alittihad.ae': 'الاتحاد', 'albayan.ae': 'البيان',
    'gulfnews.com': 'جلف نيوز', 'alroya.om': 'الرؤية', 'alayam.com': 'الأيام',
    'alwatan.com': 'الوطن', 'alraimedia.com': 'الراي', 'aljarida.com': 'الجريدة',
    'annahar.com': 'النهار', 'alkhaleejonline.net': 'الخليج أونلاين',
    'arabic.rt.com': 'RT عربية', 'trtarabi.com': 'عربي ٢١', 'alhurra.com': 'الحرة',
}


def ext_of(url, why):
    m = re.search(r'\.(jpe?g|png|webp)(?:$|\?)', url, re.I)
    return (m.group(1).lower().replace('jpeg', 'jpg') if m else 'jpg')


def backoff_hours(attempts):
    return min(24.0, 0.5 * (2 ** max(0, attempts - 1)))


def main():
    dry = '--dry-run' in sys.argv
    limit = 0
    offset = 0
    for i, a in enumerate(sys.argv):
        if a == '--limit' and i + 1 < len(sys.argv):
            limit = int(sys.argv[i + 1])
        if a == '--offset' and i + 1 < len(sys.argv):
            offset = int(sys.argv[i + 1])
    q = F.queue_seen_load()
    heads = headlines()
    cards = load_cards()
    # (main 2/1 13:35) كروت اتكتبت من مسار النشر التلقائي بلا كابشن، وده بيطبع فيج كابشن
    # فاضي على الصفحة. بنصلّحها من سجل الصور (photo-sources.json) قبل أي حاجة.
    _fixed = 0
    try:
        _prov = json.load(open(os.path.join(ROOT, 'content', 'photo-sources.json'), encoding='utf-8'))
        _prov = (_prov or {}).get('photos') or {}
        for _sl, _c in cards['cards'].items():
            if not str(_c.get('caption') or '').strip():
                _alt = str((_prov.get(_sl) or {}).get('alt') or '').strip()
                # «تعبيرية» و«أرشيفية» مش كابشن: الكابشن لازم يقول اللي الصورة بتقوله.
                if _alt in ('تعبيرية', 'صورة تعبيرية', 'أرشيفية', 'صورة أرشيفية', 'ارشيفية', 'صورة ارشيفية'):
                    _alt = ''
                if len(_alt) < 12:
                    _alt = ''
                if _alt:
                    _c['caption'] = _alt
                    if not _c.get('source_page'):
                        _c['source_page'] = str((_prov.get(_sl) or {}).get('page') or '')
                    _fixed += 1
    except Exception as _exc:
        print('drain: caption repair skipped (%r)' % (_exc,), file=sys.stderr)
    if _fixed:
        print('drain: caption repaired on %d existing card(s)' % _fixed)
    waiting = [(k, v) for k, v in q.items() if str(v.get('verdict')) == 'waiting']
    waiting.sort(key=lambda kv: str(kv[1].get('at') or ''))
    print('drain: %d صف منتظر، %d عنوان في الأرشيف، %d كارت%s'
          % (len(waiting), len(heads), len(cards['cards']), ' [dry-run]' if dry else ''))
    if offset:
        waiting = waiting[offset:]
    if limit:
        waiting = waiting[:limit]
    counts = {'published': 0, 'queued_caption': 0, 'deferred': 0, 'no_caption': 0,
              'no_headline': 0, 'rejected': 0, 'already_card': 0}
    now = datetime.datetime.now(datetime.timezone.utc)
    for slug, rec in waiting:
        alt = re.sub(r'\s+', ' ', _html.unescape(str(rec.get('alt') or ''))).strip()
        head = heads.get(slug, '')
        url = str(rec.get('candidate_url') or '')
        page = str(rec.get('source_page') or '')
        if not alt:
            counts['no_caption'] += 1
            print('%s | NO_CAPTION | المصدر سايب الكابشن فاضي (%s)' % (slug, page))
            if not dry:
                rec.update(verdict='no_caption', reason='caption empty at source')
            continue
        if not head:
            # آخر مصدر للعنوان: الصفحة الحيّة نفسها (h1) — سلَغات قديمة مش في الأرشيف ولا ed.
            try:
                _st, _raw = F.get('https://alasrar-alkubra.github.io/news/%s/' % slug, timeout=10)
                _h = _raw.decode('utf-8', 'ignore') if isinstance(_raw, bytes) else str(_raw or '')
                _m = re.search(r'<h1[^>]*>([\s\S]{0,300}?)</h1>', _h, re.I)
                if _m:
                    head = re.sub(r'<[^>]+>', '', _m.group(1)).strip()
                    heads[slug] = head
            except Exception:
                head = ''
        if not head:
            counts['no_headline'] += 1
            print('%s | NO_HEADLINE | مفيش عنوان للسلَغ في الأرشيف' % slug)
            if not dry:
                rec.update(verdict='no_caption', reason='no headline for slug')
            continue
        if not F.caption_match(set(F.norm3(head)), set(F.norm3(alt))):
            counts['queued_caption'] += 1
            print('%s | QUEUED | الكابشن «%s» مش بيوصف الخبر' % (slug, alt[:60]))
            if not dry:
                rec.update(verdict='waiting', reason='caption: %s' % alt[:80])
            continue
        # --- نشر
        reasons = []
        try:
            st, data = F.get(url, timeout=15)
        except Exception as exc:
            st, data = None, None
            reasons.append('fetch error: %s' % str(exc)[:60])
        if st == 429 or (st is not None and 500 <= int(st or 0) < 600):
            attempts = int(rec.get('attempts') or 0) + 1
            counts['deferred'] += 1
            nxt = now + datetime.timedelta(hours=backoff_hours(attempts))
            print('%s | DEFERRED | %s من المصدر (محاولة %d) — إعادة بعد %.1f ساعة'
                  % (slug, st, attempts, backoff_hours(attempts)))
            if not dry:
                rec.update(verdict='deferred', attempts=attempts,
                           next_try=nxt.isoformat(timespec='minutes'), reason='http %s' % st)
            continue
        if data:
            o, w, h, why = F.prepare(data)
            if not o:
                reasons.append('prepare: %s' % why)
            elif w < 400:
                reasons.append('small %dx%d' % (w, h))
            else:
                try:
                    im = F.Image.open(F.io.BytesIO(o))
                    if F.looks_like_logo(im):
                        reasons.append('logo/flat graphic')
                    if F.stamp_band(im):
                        reasons.append('stamped band %dx%d' % (w, h))
                except Exception as exc:
                    reasons.append('image read: %s' % str(exc)[:40])
                try:
                    if F.host_default_og(page) and F._urlkey(url) == F.host_default_og(page):
                        reasons.append('default site banner')
                except Exception:
                    pass
                if not reasons and F.is_placeholder(url):
                    reasons.append('placeholder url')
        else:
            reasons.append('no bytes (http %s)' % st)
        if reasons:
            counts['rejected'] += 1
            print('%s | REJECTED | %s' % (slug, ' + '.join(reasons)))
            if not dry:
                rec.update(verdict='rejected', reason=' + '.join(reasons))
            continue
        if slug in cards['cards']:
            # كارت موجود بالفعل = مش بنستبدله (قاعدة «متشلش حاجة»): الصف يخرج من الطابور
            # ويسيب صورته اللي على الموقع زي ما هي.
            counts['already_card'] = counts.get('already_card', 0) + 1
            print('%s | ALREADY_CARD | الصفحة عندها كارت صورة بالفعل — مش بنستبدله' % slug)
            if not dry:
                q.pop(slug, None)
            continue
        credit = CREDIT_NAME.get(F.credit_for(url, page) or '', F.credit_for(url, page) or '')
        ext = ext_of(url, why)
        fname = '%s.%s' % (slug, ext)
        if not dry:
            os.makedirs(NEWS, exist_ok=True)
            with open(os.path.join(NEWS, fname), 'wb') as fh:
                fh.write(o)
            cards['cards'][slug] = {
                'caption': alt, 'credit': credit, 'file': fname,
                'image': '/assets/news/%s' % fname, 'note': 'source photo',
                'source_page': page, 'thumb': '/assets/news/%s' % fname}
            q.pop(slug, None)
        counts['published'] += 1
        print('%s | PUBLISH | %s | %s | %dx%d' % (slug, credit, alt[:50], w, h))
    if not dry:
        F.queue_seen_save(q)
        save_json(CARDS, cards)
        # (main 2/1 12:52) اللي كابشن المصدر عنده مش بيوصف الخبر = محتاج مصدر تاني،
        # مش صف فاشل. القايمة دي بتقراها خطوة الصور عشان تجرب مصدر مختلف لنفس الخبر،
        # ولو مفيش، الفريم المحايد بالبلد.
        try:
            _nc = {}
            for _slug, _rec in q.items():
                if str(_rec.get('verdict')) == 'waiting' and str(_rec.get('reason') or '').startswith('caption:'):
                    _nc[_slug] = {'alt': str(_rec.get('alt') or '')[:160],
                                  'source_page': str(_rec.get('source_page') or ''),
                                  'candidate_url': str(_rec.get('candidate_url') or ''),
                                  'at': str(_rec.get('at') or '')}
            save_json(os.path.join(ROOT, 'content', 'photo-no-caption.json'),
                      {'note': 'صفوف كابشن مصدرها مش بيوصف الخبر: محتاجة مصدر تاني أو فريم محايد بالبلد',
                       'count': len(_nc), 'slugs': _nc})
        except Exception as _exc:
            print('drain: no-caption list not saved (%r)' % (_exc,), file=sys.stderr)
    print('drain summary: %d published, %d queued (caption), %d deferred (429/5xx), '
          '%d no caption, %d no headline, %d rejected (guards), %d already had a card'
          % (counts['published'], counts['queued_caption'], counts['deferred'],
             counts['no_caption'], counts['no_headline'], counts['rejected'],
             counts.get('already_card', 0)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
