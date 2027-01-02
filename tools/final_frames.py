#!/usr/bin/env python3
"""تمريرة الفريمات الأخيرة — خطوة بعد حارس البدائل وقبل كوميت الدوكس (main 28/12 08:00).

الترتيب اللي البناء بقى يمشي عليه: build → ban_old_fallbacks → **final_frames** → commit.
الحارس بيرمي أي فيجور مصدره /assets/fallback/ على صفحة خبر، فتمريرة جوه build.py كانت
بتتكتب وتتمسح بعدها بدقايق. هنا بقت بعد الحارس، فالناتج هو اللي بيتنشر.

الترتيب لكل صفحة خبر:
  1) صورة الخبر نفسها (assets/news/<slug>.jpg) لو الصفحة مالهاش فيجور.
  2) فريم القسم من جدول gen/front.SECTION_PHOTO لو الصفحة مالهاش صورة.
  3) الختم (assets/lib/neutral.jpg) اللي على الصفحة يتبدل بفريم قسمها لو القسم مش حوادث.
الحوادث/الوفيات من غير صورة بتسيب زي ما هي (main 06:05: البحث في العنوان وأول ٢٠٠ حرف بس).

العدّاد بيعدّ اللي اتكتب فعلًا: بعد الكتابة الملف بيتقرا تاني والفيجور لازم يكون جواه
(main 08:00: عدّاد بيكدب أسوأ من مفيش عدّاد).
"""
import glob
import os
import re
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else 'docs'

try:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from gen import front as _F
    SECTION_PHOTO = dict(getattr(_F, 'SECTION_PHOTO', {}) or {})
except Exception as _exc:  # pragma: no cover
    SECTION_PHOTO = {}
    sys.stderr.write('frames pass: no section table (%r)\n' % (_exc,))

SEAL = '/assets/lib/neutral.jpg'
# قاعدة الموت من المشترك (main 1/1 14:18): نسخة واحدة، والاسم المقتبس مش ادعاء.
import death_rule as DR
FIG = re.compile(r'<figure class="pfig"[\s\S]*?</figure>')
IMG = re.compile(r'<img\b[^>]*src="([^"]+)"')
CAP = re.compile(r'<figcaption[^>]*>([\s\S]*?)</figcaption>')
SEC_OWN = re.compile(r'class="pmore pmore--sec" href="/section/([a-z]+)/"')
SEC_ANY = re.compile(r'/section/([a-z]+)/')
H1 = re.compile(r'<h1[^>]*>([\s\S]{0,300}?)</h1>')
DEK = re.compile(r'<p class="pdek"[^>]*>([\s\S]*?)</p>')
BODY = re.compile(r'<div class="pbody">([\s\S]{0,400})')


def _text(s):
    return re.sub(r'<[^>]+>', ' ', s or '')


def _section(html):
    m = SEC_OWN.search(html)
    if m:
        return m.group(1)
    m = SEC_ANY.search(html)
    return m.group(1) if m else ''


_RETIRED = None


def _norm_frame(n):
    """نفس تطبيع frame_retired في 17-build.py: بلا مجلد، بلا neutral-، بلا امتداد، بلا -thumb."""
    n = os.path.basename(str(n or '')).strip().lower()
    if n.startswith('neutral-'):
        n = n[len('neutral-'):]
    for ext in ('.jpg', '.jpeg', '.png', '.webp'):
        if n.endswith(ext):
            n = n[:-len(ext)]
            break
    if n.endswith('-thumb'):
        n = n[:-len('-thumb')]
    return n


def _retired_frames():
    """(main 2/1 14:08) الفريم المتاح = في الخريطة ∧ مش في frames-retired.json.
    التمريرة كانت بتقرا جدول الأقسام خام، فبتحط فريمات إحنا قررنا نشيلها."""
    global _RETIRED
    if _RETIRED is None:
        _RETIRED = set()
        try:
            import json
            with open(os.path.join('content', 'frames-retired.json'), encoding='utf-8') as _fh:
                for _r in (json.load(_fh).get('retired') or []):
                    _n = _norm_frame((_r or {}).get('frame'))
                    if _n:
                        _RETIRED.add(_n)
        except (OSError, ValueError) as _e:
            sys.stderr.write('frames pass: retired list unreadable (%r)\n' % (_e,))
    return _RETIRED


_BLOCKED = None


def _blocked_frames():
    """(main 2/1 14:21) فريمات ممنوعة بالاسم من مكتب الصور: في الخريطة، مش retired،
    ومرفوضة بقواعد قائمة (أبيض وأسود، كود إنجليزي، لوجو، اسم الملف 1200x675)."""
    global _BLOCKED
    if _BLOCKED is None:
        _BLOCKED = set()
        try:
            import json
            with open(os.path.join('content', 'frames-blocked.json'), encoding='utf-8') as _fh:
                for _b in (json.load(_fh).get('blocked') or []):
                    _n = _norm_frame((_b or {}).get('frame'))
                    if _n:
                        _BLOCKED.add(_n)
        except (OSError, ValueError) as _e:
            sys.stderr.write('frames pass: blocked list unreadable (%r)\n' % (_e,))
    return _BLOCKED


_CAPS = None


def _frame_captions():
    """{اسم مطبَّع: كابشن عربي} من content/frame-captions.json (مكتب الصور، ٢/١).
    الفريم المحايد بكابشن «صورة تعبيرية» كابشن غلط: الصورة بتقول حاجة، والكابشن لازم يقولها."""
    global _CAPS
    if _CAPS is None:
        _CAPS = {}
        try:
            import json
            with open(os.path.join('content', 'frame-captions.json'), encoding='utf-8') as _fh:
                for _k, _v in (json.load(_fh) or {}).items():
                    _n = _norm_frame(_k)
                    _c = re.sub(r'\s+', ' ', str(_v or '')).strip()
                    if _n and _c:
                        _CAPS[_n] = _c
        except (OSError, ValueError) as _e:
            sys.stderr.write('frames pass: frame captions unreadable (%r)\n' % (_e,))
    return _CAPS


def _cap_for(src):
    return _frame_captions().get(_norm_frame(src), '')


def _frame_for(slug, sec):
    _all = list(SECTION_PHOTO.get(sec) or ())
    _gone = _retired_frames() | _blocked_frames()
    names = [n for n in _all if _norm_frame(n) not in _gone]
    if not names:
        if _all:
            sys.stderr.write('frames pass: section %r has %d frame(s), all retired or blocked\n'
                             % (sec, len(_all)))
        return ''
    h = 0
    for ch in slug:
        h = (h * 131 + ord(ch)) % 1000003
    return '/assets/fallback/' + names[h % len(names)]


def _is_death(html):
    """قاعدة الموت من `tools/death_rule.py`: ٢٣ كلمة، العنوان والستاندفرست،
    وسياق الاسم مستثنى. بترجع الكلمة نفسها مش True."""
    return DR.death_word_html(html)


def _figure(src, credit='', caption='', cat=''):
    """(main 2/1 11:42) الكابشن بيقول اللي الصورة بتقوله + «الصورة: <المصدر>».
    كابشن ثابت «صورة تعبيرية» على صورة حقيقية كابشن غلط، والكابشن الغلط أسوأ من مفيش صورة."""
    cap = re.sub(r'\s+', ' ', str(caption or '')).strip()
    cr = re.sub(r'\s+', ' ', str(credit or '')).strip()
    if cr.startswith('الصورة:'):
        cr = cr.split(':', 1)[1].strip()
    if not cap:
        # (main 2/1 14:08) فريم من المكتبة ليه كابشن بيوصف اللي في الصورة.
        # «صورة تعبيرية» تفضل للحالة الوحيدة اللي مفيش فيها كابشن أصلًا.
        cap = _cap_for(src)
    if cr and cap:
        txt = '%s — الصورة: %s' % (cap, cr)
    elif cr:
        txt = 'الصورة: %s' % cr
    elif cap:
        txt = cap
    else:
        txt = 'صورة تعبيرية'
    alt = cap or txt
    return ('<figure class="pfig"><img src="%s" alt="%s" width="728" height="410" '
            'loading="eager" referrerpolicy="no-referrer">'
            '<figcaption class="pfig-cap">%s%s</figcaption></figure>'
            % (src, alt.replace('"', '&quot;'),
               ('<span class="pfig-cat">%s</span> ' % cat) if cat else '', txt))


_CREDITS = None


def _credit_for(slug):
    """(main 2/1 11:42) الكريدت من ملفات الصور نفسها: photo-credits.json أولًا،
    وبعده credit كارت source-photos.json. مفيش = ''."""
    global _CREDITS
    if _CREDITS is None:
        _CREDITS = {}
        try:
            import json
            d = json.load(open(os.path.join('content', 'photo-credits.json'), encoding='utf-8'))
            for k, v in (d or {}).items():
                if isinstance(v, dict):
                    _CREDITS[str(k)] = (str(v.get('caption') or ''), str(v.get('credit') or ''))
        except (OSError, ValueError):
            pass
        try:
            import json
            d = json.load(open(os.path.join('content', 'source-photos.json'), encoding='utf-8'))
            for k, v in ((d or {}).get('cards') or {}).items():
                if isinstance(v, dict) and str(k) not in _CREDITS:
                    _CREDITS[str(k)] = (str(v.get('caption') or ''), str(v.get('credit') or ''))
        except (OSError, ValueError):
            pass
    return _CREDITS.get(slug, ('', ''))


def _own_photo(slug):
    """(main 2/1 11:42) صورة الخبر بأي امتداد، مش .jpg بس — صورة .webp كانت بتضيع
    ويروح مكانها فريم قسم. و`yt-<id>.jpg` كادر يوتيوب مش صورة خبر."""
    for ext in ('jpg', 'jpeg', 'webp', 'png'):
        if os.path.exists(os.path.join('assets', 'news', slug + '.' + ext)):
            return '/assets/news/%s.%s' % (slug, ext)
    return ''


def _no_image_slugs():
    """(main 28/12 18:43) قايمة no_image: الصفحة تطلع بلا صورة خالص. من غير السطر ده
    التمريرة كانت بتحطّ فريم قسم بعد ما البناء يشيل الصورة، فالصفحة تفضل بصورة."""
    try:
        import json
        d = json.load(open(os.path.join('content', 'photo-exclusions.json'), encoding='utf-8'))
        return {str(x if isinstance(x, str) else (x or {}).get('slug') or '').strip()
                for x in (d.get('no_image') or [])} - {''}
    except (OSError, ValueError):
        return set()


def main():
    n_lib = n_sec = n_seal = n_skip = n_had = n_anchor = n_fail = n_noimg = n_cap = 0
    NO_IMAGE = _no_image_slugs()
    first = []
    for pg in sorted(glob.glob(os.path.join(ROOT, 'news', '*', 'index.html'))):
        try:
            html = open(pg, encoding='utf-8').read()
        except OSError:
            continue
        slug = os.path.basename(os.path.dirname(pg))
        if slug in NO_IMAGE:
            # `_write` بيتأكد من وجود pfig — وده عكس المطلوب هنا، فبنكتب ونتحقق
            # من الغياب (main 28/12 18:44: عدّاد بيقول صفر وهو شغال = عدّاد بيكدب).
            if FIG.search(html):
                _clean = FIG.sub('', html, count=1)
                try:
                    open(pg, 'w', encoding='utf-8').write(_clean)
                    _back = open(pg, encoding='utf-8').read()
                    if 'class="pfig"' not in _back:
                        n_noimg += 1
                    else:
                        n_fail += 1
                except OSError:
                    n_fail += 1
            continue
        sec = _section(html)
        fig = FIG.search(html)
        src = ''
        if fig:
            m = IMG.search(fig.group(0))
            src = m.group(1) if m else ''
        # (٣) الختم يتبدل بفريم القسم — بس لو مفيش صورة خبر حقيقية على الصفحة
        if fig and src == SEAL and sec and not _is_death(html):
            new_src = _frame_for(slug, sec)
            if new_src:
                html = (html[:fig.start()]
                        + _figure(new_src, '', _cap_for(new_src), sec)
                        + html[fig.end():])
                if _write(pg, html):
                    n_seal += 1
                    if len(first) < 3:
                        first.append(slug)
                else:
                    n_fail += 1
            else:
                n_skip += 1
            continue
        if fig:
            # (main 2/1 11:42) كادر يوتيوب (assets/news/yt-<id>.jpg) مش صورة خبر:
            # بيتبدل بفريم القسم بدل ما يعدّي كأنه صورة الخبر.
            if '/assets/news/yt-' in src and sec and not _is_death(html):
                new_src = _frame_for(slug, sec)
                if new_src:
                    html = html[:fig.start()] + _figure(new_src, '', '', sec) + html[fig.end():]
                    if _write(pg, html):
                        n_seal += 1
                    else:
                        n_fail += 1
                    continue
            # (main 2/1 14:29) فريم مكتبة بكابشن عام («صورة تعبيرية») أو كابشن مش بتاعه:
            # الكابشن بيتحدد من الصورة اللي على الصفحة دلوقتي، مش من سجل قديم.
            # الكابشن اللي فيه كريدت أو وصف حقيقي مايتلمسش.
            if '/assets/fallback/' in src:
                _cap = _cap_for(src)
                _m = CAP.search(fig.group(0))
                _cur = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', _m.group(1))).strip() if _m else ''
                if _cap and (_cur in ('', 'صورة تعبيرية') or _cur.endswith('صورة تعبيرية')):
                    html = html[:fig.start()] + _figure(src, '', _cap, sec) + html[fig.end():]
                    if _write(pg, html):
                        n_cap += 1
                        continue
                    n_fail += 1
                    continue
            n_had += 1
            continue
        # (١) صورة الخبر نفسها
        own = _own_photo(slug)
        if own:
            new_src = own
            kind = 'lib'
        else:
            # (٢) فريم القسم
            if not sec or _is_death(html):
                n_skip += 1
                continue
            new_src = _frame_for(slug, sec)
            if not new_src:
                n_skip += 1
                continue
            kind = 'sec'
        anchor = html.find('<div class="pbyline">')
        if anchor < 0:
            m = H1.search(html)
            anchor = m.end() if m else -1
        if anchor < 0:
            n_anchor += 1
            continue
        cap, cr = _credit_for(slug)
        new_html = html[:anchor] + _figure(new_src, cr, cap, sec) + html[anchor:]
        if not _write(pg, new_html):
            n_fail += 1
            continue
        if kind == 'lib':
            n_lib += 1
        else:
            n_sec += 1
        if len(first) < 3:
            first.append(slug)
    _gone = _retired_frames() | _blocked_frames()
    _avail = sum(1 for _n in (x for v in SECTION_PHOTO.values() for x in (v or ()))
                 if _norm_frame(_n) not in _gone)
    _allf = sum(len(v or ()) for v in SECTION_PHOTO.values())
    sys.stderr.write('frames available: %d of %d section frame(s) (%d retired, %d blocked)\n'
                     % (_avail, _allf, len(_retired_frames()), len(_blocked_frames())))
    total = n_lib + n_sec + n_seal
    sys.stderr.write(
        'frames pass: %d page(s) written (%d story photo, %d section frame, %d seal swapped '
        'to a section frame), %d left alone, %d already had one, %d no anchor, %d write failed, '
        '%d no_image figure(s) removed, %d caption(s) taken from the frame%s\n'
        % (total, n_lib, n_sec, n_seal, n_skip, n_had, n_anchor, n_fail, n_noimg, n_cap,
           (' e.g. ' + ', '.join(first)) if first else ''))


def _write(path, html):
    try:
        open(path, 'w', encoding='utf-8').write(html)
    except OSError:
        return False
    try:
        back = open(path, encoding='utf-8').read()
    except OSError:
        return False
    return 'class="pfig"' in back and len(back) > len(html) - 2


if __name__ == '__main__':
    main()
