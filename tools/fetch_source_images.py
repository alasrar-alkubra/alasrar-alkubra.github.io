#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""صور المصادر: صورة كل خبر من مقاله الأصلي، محفوظة محليًا، ومصدرها مسجّل.

قرار أشرف (١٢ ديسمبر، مثبّت في الذاكرة): «عايز صور حقيقية للاخبار مش اى صوره وخلاص»،
و«خده بدون دفع» عن صور الوكالات، ووافق على سطر كريدت صغير تحت الصورة.

قواعد الديسك (١٩ ديسمبر، /workspace/source-photo-rules.md):
- العرض ≥ ١٢٠٠ والارتفاع ≥ ٦٧٥ قبل أي قص. ممنوع أي تكبير.
- الملف النهائي ١٢٠٠×٦٧٥، جودة ٧٠، ≤ ١٨٠ ك.ب.
- og:image الأول؛ ولو أصغر من ١٢٠٠ ندوّر على أكبر صورة في المتن؛ ولو لسه صغيرة نرفض.
- ممنوع صورة عليها شريط جهة/موقع مطبوع (main 19/12 14:08).
- الصورة لازم تتأكد من العنوان مش من القسم: alt الصورة أو تعليقها أو مسارها
  لازم يشارك العنوان كلمة معنى، وإلا ترفض وترجع للمحايد (main 19/12 14:08).
- الكريدت ظاهر «الصورة: <المصدر>»، ولو الوكالة معروفة في رابط الصورة نكتبها هي.
- كل صورة ليها سطر في content/photo-sources.json وdocs/photo-source.log، وإلا مش موجودة.
- مصدر بيمنع إعادة الاستخدام (robots: noimageindex، أو ٤٠١/٤٠٣) بيتخطّى.

الاستخدام:
    python3 tools/fetch_source_images.py            # أحدث ٢٠ خبر بلا صورة مصدر
    python3 tools/fetch_source_images.py --limit 40
"""
from collections import Counter
import datetime
import glob
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def pending_edition_slugs():
    """سلَغات الدفعات اللي لسه في الطريق: صورتها لازم تبقى جاهزة من أول بناء."""
    out = set()
    for path in glob.glob(os.path.join(ROOT, 'content', 'ed', '*.json')):
        try:
            data = json.load(open(path, encoding='utf-8'))
        except Exception:
            continue
        for entry in data.get('entries') or []:
            slug = str((entry or {}).get('slug') or '').strip()
            if slug:
                out.add(slug)
    return out
WIRE = os.path.join(ROOT, 'docs', 'wire-state.json')
NEWS_DIR = os.path.join(ROOT, 'assets', 'news')
# وضع الانتظار (main 23/12 10:18): الفيتشر بيجيب ويقف، والصور بتستنى مراجعة عين
# قبل ما تتحول للموقع. الفلتر نفسه ما اتغيرش.
QUEUE_MODE = os.environ.get('PHOTO_QUEUE', '0') == '1'
# بوابة المانيفست بقت بنوع الصورة (main 25/12 20:38): صورة الخبر اللي الصفحة نفسها
# بتعلنها (og:image / JSON-LD) بتعدّي آلي بالفلتر والكريدت، وصور المكتبة/الكومنز
# تفضل مستنية عين الديسك. المراجعة بقت عيّنة يومية ١٠ صور في تقرير الصبح.
AUTO_OK = ('og', 'jsonld')
# حارس eg-on-foreign على الصور الآلية (main 25/12 20:45): البناء بيفحص الفريمات بس،
# فصورة خبر أجنبي جاية من og:image ومصدرها حاطط صورة مصرية أرشيفية كانت بتعدّي.
# اللي بيتوقف هنا بيروح الطابور للمراجعة بالعين، ومش بيتنشر آلي.
EG_SECTIONS = ('misr', 'mohafazat')
EG_TOKENS = (
    'القاهرة', 'الجيزة', 'النيل', 'الأهرام', 'الاهرام', 'الإسكندرية', 'الاسكندرية',
    'المنصورة', 'طنطا', 'أسوان', 'اسوان', 'الأقصر', 'الاقصر', 'بورسعيد', 'السويس',
    'شرم الشيخ', 'الغردقة', 'سيناء', 'حلوان', 'المعادي', 'الزمالك', 'مدينة نصر',
    'العاصمة الإدارية', 'العلمين', 'دمياط', 'الفيوم', 'بني سويف', 'المنيا', 'سوهاج',
    'قنا', 'أسيوط', 'اسيوط', 'كفر الشيخ', 'الشرقية', 'الدقهلية', 'البحيرة', 'مطروح',
    'cairo', 'giza', 'nile', 'pyramid', 'alexandria', 'sphinx', 'tahrir',
    'egypt', 'شبرا', 'الخصوص', 'المطرية', 'عين شمس',
)


def _eg_hit(text):
    """أول علامة مصرية في نص، أو None."""
    hay = str(text or '').lower()
    if not hay:
        return None
    for t in EG_TOKENS:
        _tl = t.lower()
        _bare = _tl[2:] if _tl.startswith('ال') else _tl
        if _tl in hay or (_bare and _bare in hay):
            return t
    return None


def is_egyptian_story(row):
    """الخبر مصري؟ القسم لوحده مش كفاية: حوادث سوهاج وتعليم المنيا أخبار مصرية
    ولو القسم مش «مصر». العنوان هو الحكم مع القسم."""
    row = row or {}
    sec = str(row.get('section') or '').strip()
    if sec in EG_SECTIONS:
        return True
    for _k in ('title', 'headline', 'standfirst'):
        if _eg_hit(row.get(_k)):
            return True
    _t = str(row.get('title') or '')
    if 'مصر' in _t or 'المصري' in _t:
        return True
    return False


def eg_image_suspicion(row, cand, alt, page_url):
    """صورة عليها علامة مصرية على خبر مش مصري = مش تنشر آلي.
    بيرجع سبب أو None. الفحص على alt/وصف الصورة ومسارها."""
    if is_egyptian_story(row):
        return None
    # مسار صفحة المصدر مش دليل، ومضيف الـCDN مش دليل كمان (cdn.cairo24.com صوره
    # ممكن تكون لأي خبر في العالم). اللي بيتفحص: alt/الوصف + مسار الصورة نفسه.
    try:
        _cpath = urllib.parse.urlsplit(str(cand or '')).path
    except Exception:
        _cpath = str(cand or '')
    hay = ' '.join([str(alt or ''), _cpath]).lower()
    for t in EG_TOKENS:
        _tl = t.lower()
        # «للقاهرة» و«بالقاهرة» مش هيتلقّطوا بالاسم اللي فيه «ال»، فبندوّر كمان من غيرها.
        _bare = _tl[2:] if _tl.startswith('ال') else _tl
        if _tl in hay or (_bare and _bare in hay):
            return 'eg-image-on-foreign: %s' % t
    return None


QUEUE_DIR = os.path.join(ROOT, 'assets', 'news-queue')
QUEUE_ITEMS = []
DUP_EXCLUDED = 0
QUEUE_SEEN = {}
QUEUE_BATCH = None
QUEUE_SEEN_FILE = os.path.join(ROOT, 'content', 'photo-queue-seen.json')
QUEUE_REJECT_DAYS = 7
QUEUE_STUCK_HOURS = 24
QUEUE_SEEN_STATE = {}
# ذاكرة الطابور (main 23/12 11:14): السلَغ اللي في الطابور أو مرفوضة، عشان ما تتجابش
# تاني كل تشغيلة. وضع الطابور مش بيكتب في source-photos.json، فالذاكرة دي هي العلامة.
QUEUE_SEEN_FILE = os.path.join(ROOT, 'content', 'photo-queue-seen.json')
QUEUE_REJECT_DAYS = 7
QUEUE_STUCK_HOURS = 24
CARDS = os.path.join(ROOT, 'content', 'source-photos.json')
PHOTO_CREDITS = os.path.join(ROOT, 'content', 'photo-credits.json')
_PC_MAP = None


def _pc_credit(slug):
    """كريدت مسجّل في photo-credits.json (main 31/12 07:53). سجل الديسك أولًا،
    و«صورة تعبيرية» مش كريدت أبدًا."""
    global _PC_MAP
    if _PC_MAP is None:
        try:
            _PC_MAP = json.load(open(PHOTO_CREDITS, encoding='utf-8')) or {}
        except (OSError, ValueError):
            _PC_MAP = {}
    _e = _PC_MAP.get(str(slug or '')) or {}
    _c = str((_e or {}).get('credit') or '').strip()
    if _c.startswith('الصورة:'):
        _c = _c[len('الصورة:'):].strip()
    if _c in ('صورة تعبيرية', 'صورة أرشيفية', 'أرشيفية', 'صورة عامة'):
        return ''
    return _c

PROV = os.path.join(ROOT, 'content', 'photo-sources.json')
LOG = os.path.join(ROOT, 'content', 'photo-source.log')

MIN_W, MIN_H = 1200, 675      # صفحة الخبر والخبر الرئيسي
CARD_W, CARD_H = 450, 250      # كارت: أرضية ٤٥٠×٢٥٠ (main 22/12 09:45: صورة صغيرة حقيقية أحسن من فريم)
#   التغيير من ٨٠٠ لـ٦٠٠: البلد نفسها مبتنشرش أكبر من ٦٠٠×٣٣٨، والأناضول ٧٢٩، وأرضية ٨٠٠
#   كانت بترفض أغلب الواير. على كارت ٤٠٠ بكسل الصورة ٦٠٠ لسه حادة.
# أرضية قابلة للتغيير من غير تعديل كود: SOURCE_MIN_W=600 python3 tools/fetch_source_images.py
try:
    CARD_W = int(os.environ.get('SOURCE_MIN_W') or CARD_W)
    CARD_H = int(os.environ.get('SOURCE_MIN_H') or CARD_H)
except ValueError:
    pass
OUT_W, OUT_H = 1200, 675
MAX_BYTES = 180 * 1024
UA = ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/122.0 Safari/537.36')

AGENCIES = (
    ('gettyimages', 'Getty Images'), ('reuters', 'رويترز'), ('apimages', 'أ ب'),
    ('afp.com', 'فرانس برس'), ('shutterstock', 'Shutterstock'), ('alamy', 'Alamy'),
    ('anadolu', 'الأناضول'), ('epa.eu', 'إ.ب.أ'),
)
# Hosts that only ever served thumbnails (owner decision 19 Dec 14:24): stop trying them.
SKIP_HOSTS = ('news.google.com',)  # elbalad.news كان هنا بالغلط: بيحجب، مش ميت (main 19/12 20:00)

# Stories whose source image is the wrong subject (owner decision 19 Dec 14:24: player is not Marmoush).
SKIP_SLUGS = ('fabryzyw-rwmanw-ykshf-shrt-antqal-amr-mrmwsh-nhaeya-ala-twtn-9920',
              # صورة فيها جثة ملفوفة على الأرض (main 20/12 13:41): ممنوعة نهائيًا
              'msyra-lljysh-alswdany-tqtl-mdnya-fy-mlab-kra-qdm-93a3')

# صورة بديلة عامة على الموقع، مش صورة الخبر: البلد بتحط /images/onerror/Large600x338.jpg
# كصورة احتياطية لنفس كل خبر (main 20/12 12:33: ٨ قبول من ١٢ كانوا نفس الملف ده).
PLACEHOLDER_PAT = re.compile(
    r'/onerror/|placeholder|/noimage|no-image|/blank\.|Large600x338|/default[-_]|'
    r'/share[-_]|share[-_]image|share\.(?:jpg|png)|/default\.|default[-_](?:share|image|og)', re.I)

# أول علامة على بلوك «اقرأ أيضا / أخبار ذات صلة»: الصور اللي بعده مش صور الخبر.
RELATED_MARK = re.compile(
    r'(اقرا\s*ايضا|اقرأ\s*أيضا|اخبار\s*ذات\s*صله|أخبار\s*ذات\s*صلة|قد\s*يعجبك|related|'
    r'most[-\s]?read|شاهد\s*ايضا|المزيد\s*من)', re.I)

# تعليقات عامة بتتكرر على أي خبر ومش دليل على تطابق
GENERIC_ALT = set('صورة صوره الصوره خبر اخبار الاخبار معرض معرض الصور الرئيسيه الصفحه الرئيسيه وكالات ارشيف'.split())

SITES = {
    'cairo24.com': 'القاهرة ٢٤', 'aawsat.com': 'الشرق الأوسط', 'elbalad.news': 'البلد',
    'youm7.com': 'اليوم السابع', 'masrawy.com': 'مصراوي', 'alarabiya.net': 'العربية',
    'skynewsarabia.com': 'سكاي نيوز عربية', 'bbc.com': 'بي بي سي', 'bbc.co.uk': 'بي بي سي',
    'cnn.com': 'سي إن إن', 'aljazeera.net': 'الجزيرة', 'reuters.com': 'رويترز',
    'apnews.com': 'أ ب', 'aa.com.tr': 'الأناضول', 'petra.gov.jo': 'بترا',
    'spa.gov.sa': 'واس', 'wam.ae': 'وام', 'middleeasteye.net': 'ميدل إيست آي',
    'theguardian.com': 'الغارديان', 'nytimes.com': 'نيويورك تايمز',
}

AR_DIAC = re.compile('[\u064B-\u0652\u0670]')
STOP = set('في من على الى عن مع بعد قبل بين هذا هذه ذلك التي الذي كما لكن حتى او ثم كل بعض غير حول ضد منذ خلال دون عبر ضمن'.split())


_LAST_HIT = {}


def _polite(host):
    """ثانية ونص بين الطلبات لنفس النطاق: 429/403 كانوا ٧٦ حالة رفض (main 19/12 17:55)."""
    import time as _t
    last = _LAST_HIT.get(host)
    if last is not None:
        wait = 1.5 - (_t.monotonic() - last)
        if wait > 0:
            _t.sleep(wait)
    _LAST_HIT[host] = _t.monotonic()


def _q(url):
    """روابط فيها عربي/مسافات بتكسر الهيدر ('ascii codec'). نرمّزها قبل الطلب."""
    try:
        parts = urllib.parse.urlsplit(url)
        path = urllib.parse.quote(parts.path, safe='/%:@!$&\'()*+,;=~-._')
        query = urllib.parse.quote(parts.query, safe='=&%:@!$\'()*+,;/?~-._')
        return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, query, ''))
    except Exception:
        return url


def resolve_google(url, timeout=8):
    """روابط news.google.com مش صفحات مصادر — نفكّ التحويل للرابط الأصلي."""
    if 'news.google.com' not in str(url):
        return url
    try:
        req = urllib.request.Request(_q(url), headers={'User-Agent': UA, 'Accept-Language': 'ar,en;q=0.8'})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            final = resp.geturl()
        if final and 'news.google.com' not in final:
            return final
    except Exception:
        pass
    return url


def get(url, timeout=10):
    url = _q(url)
    host = urllib.parse.urlparse(url).netloc.lower()
    _polite(host)
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'ar,en;q=0.8'})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


def norm(text):
    t = AR_DIAC.sub('', str(text or ''))
    t = (t.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
          .replace('ى', 'ي').replace('ة', 'ه'))
    t = re.sub(r'[^\w\s]', ' ', t)
    return [w for w in t.split() if len(w) >= 4 and w not in STOP]


def norm3(text):
    """زي norm بس بتقبل كلمة ٣ حروف: «تعز» اسم مكان ومهم ومش ممكن يتشال (main 20/12 04:18)."""
    t = AR_DIAC.sub('', str(text or ''))
    t = (t.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
          .replace('ى', 'ي').replace('ة', 'ه'))
    t = re.sub(r'[^\w\s]', ' ', t)
    return [w for w in t.split() if len(w) >= 3 and w not in STOP]


# كلمات بتتكرر في التعليقات والعناوين ومش دليل على تطابق (main 20/12 04:15)
CAP_STOP = set('قال وقال قالت وقالت وسط اضاف اضافت'.split())


def _stem(tokens):
    """توحيد آخر الكلمة: «ال» التعريف تتشال (الحرب = حرب)، و«ة/ه» و«ى/ي»
    في الآخر تتشال كمان (حوثية = حوثي) (main 20/12 04:15 و 04:18)."""
    out = set()
    for w in tokens:
        out.add(w)
        if w.startswith('ال') and len(w) >= 5:
            out.add(w[2:])
        if len(w) >= 5 and w[-1] in ('ه', 'ي'):
            out.add(w[:-1])
    return out


def caption_match(head, caption):
    """تطابق حقيقي بين تعليق الصورة والعنوان: كلمتين دلاليتين مشتركتين على الأقل بعد
    التطبيع وشيل «ال» وكلمات الحشو. مسار القبول ده بيتسجل في اللوج [caption-match]
    عشان الديسك يراجعه بعينه لو الرقم طلع غريب (main 20/12 04:15)."""
    if not head or not caption:
        return False
    h = _stem(set(head) - CAP_STOP)
    c = _stem(set(caption) - CAP_STOP)
    return len(h & c) >= 2


def upgrade_url(u):
    """أكبر نسخة من نفس الصورة: قاهرة ٢٤ بتخزّن /WxHo/ وووردبريس بيلزق -WxH قبل الامتداد."""
    m = re.search(r'/(\d{2,4})x(\d{2,4})o?/', u)
    if m and int(m.group(1)) < 1200:
        return re.sub(r'/\d{2,4}x\d{2,4}o?/', '/1200x675o/', u)
    if re.search(r'-\d{2,4}x\d{2,4}\.(?:jpe?g|png|webp)$', u, re.I):
        return re.sub(r'-\d{2,4}x\d{2,4}(\.(?:jpe?g|png|webp))$', r'\1', u, flags=re.I)
    # aa.com.tr: thumbs_b_c_<hash>.jpg هو ثامبنيل، والصورة الكاملة هي <hash>.jpg نفسها (main 19/12 20:53)
    if 'aa.com.tr' in u and 'thumbs_' in u:
        return re.sub(r'thumbs_[a-z]_c_', '', u)
    return u


def url_date(u):
    """تاريخ مكتوب في مسار الصورة: /2026/12/20/ أو /2026/12/ أو 20261220."""
    s = u or ''
    m = re.search(r'/(20\d{2})/(\d{1,2})/(\d{1,2})/', s)
    if m:
        try:
            return __import__('datetime').date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = re.search(r'/(20\d{2})/(\d{1,2})/', s)
    if m:
        try:
            return __import__('datetime').date(int(m.group(1)), int(m.group(2)), 15)
        except ValueError:
            return None
    m = re.search(r'/(20\d{2})(\d{2})(\d{2})', s)
    if m:
        try:
            return __import__('datetime').date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    return None


def date_gap_days(story_date, u):
    """فرق الأيام بين تاريخ الخبر وتاريخ في مسار الصورة (None لو مفيش تاريخ)."""
    d = url_date(u)
    if not d or not story_date:
        return None
    return (story_date - d).days


def page_image_candidates(html, base, scope=None):
    """يرجّع [(url, source)] بترتيب الأولوية (main 19/12 20:53):
    JSON-LD → og:image بعد upgrade_url → أكبر srcset → twitter:image → أكبر <img>.
    الـsource بيتسجل في اللوج عشان نعرف أنهي مصدر بينفع مع أنهي موقع.
    scope=(start,end) بيحدّ صور <img> على نافذة المتن (main 27/12 16:50)."""
    ranked = []

    def add(u, source):
        if not u:
            return
        # بلايسهولدر وأيقونات تتبع: البلد بتحط images/onerror/Large600x338.jpg (لوجو البلد)
        # والمواقع بتحط 1x1 أو spacer. مكانش لازم توصل لمرحلة التحميل (main 20/12 20:43).
        _low = u.lower()
        if any(k in _low for k in ('/onerror/', 'placeholder', 'noimage', 'no-image',
                                   'blank.gif', 'spacer.', 'pixel.gif', '1x1.')):
            return
        u = u.strip().replace('&amp;', '&').replace('\\', '/')
        # مسارات فيها حروف عربية أو مسافة (البلد بتحط اسم الملف عربي): لازم تتحول
        # لـpercent-encoding وإلا الطلب بيفشل (main 20/12 12:35)
        if re.search(r'[^\x00-\x7f\s]', u) or ' ' in u:
            _p = urllib.parse.urlsplit(u)
            u = urllib.parse.urlunsplit((
                _p.scheme, _p.netloc, urllib.parse.quote(_p.path, safe='/%'), _p.query, _p.fragment))
        if u.startswith('//'):
            u = 'https:' + u
        elif u.startswith('/'):
            u = urllib.parse.urljoin(base, u)
        if u.startswith('http'):
            ranked.append((u, source))

    # 1) JSON-LD
    for m in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S | re.I):
        blob = m.group(1)
        for im in re.findall(r'"image"\s*:\s*(?:\[[^\]]*?)?["\']([^"\']+\.(?:jpe?g|png|webp)[^"\']*)', blob, re.I):
            add(im, 'jsonld')
        for im in re.findall(r'"url"\s*:\s*["\']([^"\']+\.(?:jpe?g|png|webp)[^"\']*)', blob, re.I):
            if 'logo' not in im.lower():
                add(im, 'jsonld')

    # 2) og:image بعد upgrade_url
    for pat in (r'<meta[^>]+property=["\']og:image(?::url)?["\'][^>]+content=["\']([^"\']+)',
                r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image'):
        for m in re.finditer(pat, html, re.I):
            add(upgrade_url(m.group(1)), 'og')

    # 3) أكبر مرشح في srcset
    for m in re.finditer(r'srcset=["\']([^"\']+)["\']', html, re.I):
        best, bw = None, 0
        for part in m.group(1).split(','):
            bits = part.strip().split()
            if not bits:
                continue
            u = bits[0]
            w = 0
            if len(bits) > 1 and bits[1].endswith('w'):
                try:
                    w = int(bits[1][:-1])
                except ValueError:
                    w = 0
            if w >= bw:
                best, bw = u, w
        add(upgrade_url(best), 'srcset')

    # 4) twitter:image
    for m in re.finditer(r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)', html, re.I):
        add(upgrade_url(m.group(1)), 'twitter')

    # 5) <img> — من نافذة المتن بس لو اتبعتت (main 27/12 16:50): صور aside و«ذات صلة»
    # و«الأكثر قراءة» هي أغلب الرفض. النداء بيرجع للصفحة كلها لو المتن ما رجّعش حاجة.
    _ih = html
    if scope:
        try:
            _ih = html[int(scope[0]):int(scope[1])]
        except Exception:
            _ih = html
    for m in re.finditer(r'<img[^>]+(?:data-src|data-lazy-src|src)=["\']([^"\']+\.(?:jpe?g|png|webp)[^"\']*)', _ih, re.I):
        u = m.group(1)
        low = u.lower()
        if any(k in low for k in ('logo', '/themes/', 'icon', 'sprite', 'avatar', 'flag')):
            continue
        _full = upgrade_url(u)
        if scope and in_related_block(html, _full):
            continue
        add(_full, 'img')

    ranked.sort(key=lambda p: {'og':0,'jsonld':1,'srcset':2,'twitter':3,'img':4}.get(p[1],9)); seen, clean = set(), []
    for u, source in ranked:
        if u in seen:
            continue
        seen.add(u)
        clean.append((u, source))
    return clean


def article_scope_bounds(html):
    """حدود نافذة المتن كأرقام — نفس قاعدة article_scope بلا قص النص."""
    h = str(html or '')
    m = re.search(r'<h1\b[\s\S]{0,200}?</h1>', h, re.I)
    start = m.end() if m else 0
    a = h.find('</article>', start)
    end = a if a != -1 else min(len(h), start + 12000)
    return start, end


BODY_STAT = {'stories': 0, 'body': 0, 'page': 0, 'fallback': 0}


def body_first_candidates(html, base):
    """مرشحي المتن الأول، وبعدهم مرشحي الصفحة كلها (main 27/12 16:50).
    الدقة من المتن، والتغطية من الصفحة: مفيش خبر بيخسر مرشح كان هيلاقيه."""
    try:
        _scope = article_scope_bounds(html)
    except Exception:
        _scope = None
    _body = page_image_candidates(html, base, scope=_scope)
    _all = page_image_candidates(html, base)
    _seen = set(u for u, _s in _body)
    BODY_STAT['stories'] += 1
    BODY_STAT['body'] += len(_body)
    BODY_STAT['page'] += len(_all)
    if not _body:
        BODY_STAT['fallback'] += 1
    return _body + [x for x in _all if x[0] not in _seen]


GENERIC_ALTS = ('صورة أرشيفية', 'أرشيفية', 'صورة عامة', 'صورة تعبيرية', 'صورة',
                'photo', 'image', 'news', 'default', 'thumbnail',
                'أهم الأخبار', 'معرض الصور')
_QEYE = []
EYE_QUEUE = os.path.join(ROOT, 'content', 'photo-eye-queue.json')
APPROVALS_FILE = os.path.join(ROOT, 'content', 'photo-approvals.json')
URL_INDEX_FILE = os.path.join(ROOT, 'content', 'photo-url-index.json')


def eye_queue_init():
    """الملف بيتكتب من أول الجولة حتى لو فاضي — وإلا git add في الوركفلو بيفشل
    (تشغيلة 118 فشلت عند git add لملف مش موجود)."""
    try:
        if not os.path.exists(EYE_QUEUE):
            with open(EYE_QUEUE, 'w', encoding='utf-8') as fh:
                json.dump({'note': 'صور آلية مالهاش دليل نصي — محتاجة عين قبل النشر (main 26/12 05:40)',
                           'items': []}, fh, ensure_ascii=False, indent=1)
                fh.write('\n')
    except Exception:
        pass


def eye_queue_add(slug, headline, image, page, why):
    """main 26/12 05:40: طابور العين لازم يبقى ملف بيتكومّت، وفيه أربعة حقول:
    السلَغ، عنوان الخبر، رابط الصورة، ورابط صفحة المصدر. من غيرهم مش قابل للمراجعة."""
    try:
        try:
            with open(EYE_QUEUE, encoding='utf-8') as fh:
                doc = json.load(fh)
        except Exception:
            doc = {}
        items = doc.get('items') if isinstance(doc, dict) else None
        items = items if isinstance(items, list) else []
        key = (str(slug or ''), str(image or ''))
        if any((str(i.get('slug')), str(i.get('image'))) == key for i in items if isinstance(i, dict)):
            return
        import datetime as _dt
        items.append({'slug': str(slug or ''),
                      'headline': str(headline or ''),
                      'image': str(image or ''),
                      'page': str(page or ''),
                      'why': str(why or ''),
                      'added': _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=2))).isoformat(timespec='minutes')})
        # main 27/12 15:12: القطع الصامت عند ٤٠٠ صف ممنوع. الملف بيكبر، ومحدش بيقصّ صف
        # من غير ما يتعامل معاه.
        doc = {'note': 'صور آلية مالهاش دليل نصي — محتاجة عين قبل النشر (main 26/12 05:40)',
               'items': items}
        with open(EYE_QUEUE, 'w', encoding='utf-8') as fh:
            json.dump(doc, fh, ensure_ascii=False, indent=1)
            fh.write('\n')
    except Exception as exc:
        print('eye queue write failed: %r' % (exc,), file=sys.stderr)
_PH_HASH = {}


def url_index_load():
    """فهرس رابط الصورة -> السلَغات اللي استخدمته (main 27/12 15:17).

    القاعدة عامة مش قايمة دومينات: الصورة اللي بتتكرر على أخبار مختلفة من نفس المصدر
    هي صورة بديلة (بانر الموقع / صورة جوجل الافتراضية)، مش صورة خبر.
    """
    try:
        with open(URL_INDEX_FILE, encoding='utf-8') as fh:
            doc = json.load(fh)
    except Exception:
        return {}
    it = doc.get('urls') if isinstance(doc, dict) else None
    return {str(k): list(v) for k, v in (it or {}).items() if isinstance(v, list)}


def url_index_add(idx, img, slug):
    try:
        lst = idx.setdefault(str(img), [])
        if str(slug) not in lst:
            lst.append(str(slug))
        save_json(URL_INDEX_FILE, {'note': 'رابط الصورة -> السلَغات. أكتر من سلَغ = صورة بديلة مرفوضة (main 27/12 15:17).', 'urls': idx})
    except Exception:
        pass


_SECOND_BAD = ('news.google.com', 'googleusercontent', 'gstatic', 'alasrar-alkubra')


def second_outlet_image(slug, title, story_date, rows, idx, log_lines, row=None):
    """آخر طريق: نسخة تانية من نفس الحدث عند مخرج تاني، بتارِيخ متحقّق بس (main 27/12 15:17).

    بيرجع (url, bytes, w, h) أو None. مفيش تاريخ في رابط الصورة = مفيش استخدام،
    ومش بيدخل طابور العين — الصورة اللي جاية من مخرج تاني على نفس الحدث أخطر من إننا نستغنى.
    """
    import datetime as _dt
    _T = set(story_words(title or ''))
    if not _T:
        return None, ''
    _host = ''
    _cands = []
    for _r in rows:
        _ru = str(_r.get('url') or '')
        if not _ru.startswith('http'):
            continue
        if any(_b in _ru for _b in _SECOND_BAD):
            continue
        if str(_r.get('slug') or '') == slug:
            continue
        _ov = len(_T & set(story_words(str(_r.get('title') or ''))))
        if _ov >= 4:
            _cands.append((_ov, _ru))
    _cands.sort(reverse=True)
    _seen_host = set()
    _dups = 0
    for _ov, _ru in _cands[:12]:
        _h = urllib.parse.urlparse(_ru).netloc.lower().replace('www.', '')
        if _h in _seen_host:
            continue
        _seen_host.add(_h)
        if len(_seen_host) > 4:
            break
        try:
            _st, _body = get(_ru, timeout=15)
            _html = _body.decode('utf-8', 'replace')
        except Exception:
            continue
        _img = ''
        for _pat in (r'<meta[^>]+property=["\']og:image(?::url)?["\'][^>]+content=["\']([^"\']+)',
                     r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image'):
            _mm = re.search(_pat, _html, re.I)
            if _mm:
                _img = upgrade_url(_mm.group(1))
                break
        if not _img or any(_b in _img for _b in _SECOND_BAD):
            continue
        # main 27/12 15:31 (المكتب): og بيرجع ثمبنيل صغير في بعض الصفحات. بنجرّب
        # أكبر صورة في متن نفس الصفحة كمان، ونختار الأكبر — بشرط إنها موجودة في الصفحة.
        _page_imgs = []
        try:
            for _c in page_image_candidates(_html, _ru):
                _u = _c if isinstance(_c, str) else str((_c or {}).get('url') or '')
                if _u and _u not in _page_imgs:
                    _page_imgs.append(_u)
        except Exception:
            _page_imgs = []
        _best = None
        for _u in ([_img] + _page_imgs[:3]):
            if any(_b in _u for _b in _SECOND_BAD):
                continue
            try:
                _stx, _dx = get(_u, timeout=20)
                _ox, _wx, _hx, _whyx = prepare(_dx)
            except Exception:
                continue
            if not _ox:
                continue
            if _best is None or _wx * _hx > _best[1] * _best[2]:
                _best = (_u, _wx, _hx, _ox)
            if _wx >= 900:
                break
        if _best is not None:
            _img = _best[0]
        _d = image_url_date(_img)
        if not _d:
            continue
        if story_date and (_d - story_date).days > 30:
            continue
        if story_date and (story_date - _d).days > 30:
            continue
        _prev = [x for x in idx.get(_img, []) if x != slug]
        if _prev:
            _dups += 1
            continue
        # main 27/12 15:31 (المكتب): صورة مصرية على خبر مش مصري — الفلتر لازم يشتغل هنا كمان.
        if row is not None:
            try:
                if eg_image_suspicion(row, _img, '', _ru):
                    continue
            except Exception:
                pass
        if _best is not None and _best[0] == _img:
            _o, _w, _hh = _best[3], _best[1], _best[2]
        else:
            try:
                _st2, _data = get(_img, timeout=25)
            except Exception:
                continue
            _o, _w, _hh, _why = prepare(_data)
        if not _o or _w < 600 or _hh < 400:
            continue
        # فحص الأركان والحواف: الستامب ولوحة الإعلان مش بيبانوا في ٩٠٠ بكسل
        try:
            _imx = Image.open(io.BytesIO(_o))
            if looks_watermarked(_imx) or stamp_band(_imx):
                log_lines.append('%s | %s | %s | %dx%d | second outlet: edge/stamp check held it | - | rejected'
                                 % (slug, _ru, _img, _w, _hh))
                continue
        except Exception:
            pass
        log_lines.append('%s | %s | %s | %dx%d | second-outlet image (date %s) | - | accepted'
                         % (slug, _ru, _img, _w, _hh, _d.isoformat()))
        return (_img, _o, _w, _hh), _ru
    if _dups:
        log_lines.append('%s | - | - | - | - | - | second outlet: %d image(s) rejected as repeated across stories'
                         % (slug, _dups))
    return None, ''


def approvals_load():
    """قرارات مكتب الصور (main 27/12 15:12): content/photo-approvals.json مفتاحه السلَغ.

    قبل كده الملف ده كان بيتكتب بس ومحدش بيقراه، فقرار المكتب كان بيروح على الأرض.
    """
    try:
        with open(APPROVALS_FILE, encoding='utf-8') as fh:
            doc = json.load(fh)
    except Exception:
        return {}
    if isinstance(doc, dict) and isinstance(doc.get('items'), dict):
        items = doc['items']
    elif isinstance(doc, dict):
        items = {k: v for k, v in doc.items() if isinstance(v, dict)}
    else:
        items = {}
    return {str(k): v for k, v in (items or {}).items() if isinstance(v, dict)}


def apply_approvals(cards, prov, log_lines):
    """ينفّذ قرارات المكتب: accept = الصورة تتنزّل وتتكتب في الكارت، reject = الحالة تتحفظ."""
    import datetime as _dt
    _ap = approvals_load()
    if not _ap:
        return 0, 0
    _acc = _rej = _pc = _held = 0
    _now = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=2))).isoformat(timespec='minutes')
    for _slug, _rec in _ap.items():
        _slug = str(_slug or '').strip()
        if not _slug:
            continue
        _v = str(_rec.get('verdict') or '').strip().lower()
        _img = str(_rec.get('image') or '').strip()
        _page = str(_rec.get('page') or '').strip()
        if _v == 'reject':
            if _slug not in QUEUE_SEEN_STATE:
                QUEUE_SEEN_STATE[_slug] = {'batch': 'approvals', 'n': 0, 'at': _now,
                                           'verdict': 'rejected', 'w': 0, 'h': 0,
                                           'candidate_url': _img, 'source_page': _page, 'alt': '',
                                           'by': str(_rec.get('by') or ''),
                                           'approved_at': str(_rec.get('at') or '')}
                _rej += 1
            continue
        if _v != 'accept' or not _img:
            continue
        _dest = os.path.join(NEWS_DIR, _slug + '.jpg')
        if not (os.path.exists(_dest) and os.path.getsize(_dest) > 0):
            _tmp = _dest + '.part'
            try:
                _st, _data = get(_img, timeout=25)
                if not _data:
                    raise Exception('empty body')
                # main 27/12 15:31 (المكتب): og ثمبنيل صغير في بعض الصفحات. لو اللي
                # نزل صغير، بنجرّب أكبر صورة في متن صفحة الخبر قبل ما نقبله.
                try:
                    _o, _w, _h, _why = prepare(_data)
                except Exception:
                    _o = None
                if _o and _w < 900 and _page:
                    try:
                        _ph, _pb = get(_page, timeout=20)
                        _phtml = _pb.decode('utf-8', 'replace')
                        _bestu, _bestw, _besth, _bestb = '', _w, _h, _data
                        for _c in page_image_candidates(_phtml, _page)[:4]:
                            _u = _c if isinstance(_c, str) else str((_c or {}).get('url') or '')
                            if not _u or _u == _img:
                                continue
                            try:
                                _s2, _d2 = get(_u, timeout=20)
                                _o2, _w2, _h2, _y2 = prepare(_d2)
                            except Exception:
                                continue
                            if _o2 and _w2 * _h2 > _bestw * _besth:
                                _bestu, _bestw, _besth, _bestb = _u, _w2, _h2, _d2
                        if _bestu and _bestw >= 900:
                            _img, _data = _bestu, _bestb
                            log_lines.append('%s | %s | - | - | - | - | approval: og was %dx%d, took the larger in-page image %dx%d'
                                             % (_slug, _img, _w, _h, _bestw, _besth))
                    except Exception:
                        pass
                # فحص الأركان والحواف قبل الكتابة — الستامب مش بيبان في ٩٠٠ بكسل
                try:
                    _im = Image.open(io.BytesIO(_data))
                    if looks_watermarked(_im) or stamp_band(_im):
                        QUEUE_SEEN_STATE[_slug] = {'batch': 'approvals', 'n': 0, 'at': _now,
                                                   'verdict': 'hold_edge', 'w': 0, 'h': 0,
                                                   'candidate_url': _img, 'source_page': _page, 'alt': '',
                                                   'by': str(_rec.get('by') or ''),
                                                   'approved_at': str(_rec.get('at') or '')}
                        _held += 1
                        log_lines.append('%s | %s | - | - | - | - | approval: edge/stamp check held it'
                                         % (_slug, _img))
                        continue
                except Exception:
                    pass
                with open(_tmp, 'wb') as fh:
                    fh.write(_data)
                os.replace(_tmp, _dest)
            except Exception as exc:
                try:
                    if os.path.exists(_tmp):
                        os.remove(_tmp)
                except Exception:
                    pass
                log_lines.append('%s | %s | - | - | - | - | approval: download failed (%s)'
                                 % (_slug, _img, str(exc)[:50]))
                continue
        if not (os.path.exists(_dest) and os.path.getsize(_dest) > 0):
            log_lines.append('%s | %s | - | - | - | - | approval: file not written' % (_slug, _img))
            continue
        # main 27/12 15:14: صورة من غير كريدت متتحطش على صفحة. الكريدت الفاضي = pending_credit.
        _cr = str(_rec.get('credit') or '').strip()
        if not _cr:
            QUEUE_SEEN_STATE[_slug] = {'batch': 'approvals', 'n': 0, 'at': _now,
                                       'verdict': 'pending_credit', 'w': 0, 'h': 0,
                                       'candidate_url': _img, 'source_page': _page, 'alt': '',
                                       'by': str(_rec.get('by') or ''),
                                       'approved_at': str(_rec.get('at') or '')}
            _pc += 1
            continue
        _rel = '/assets/news/' + _slug + '.jpg'
        _credit = 'الصورة: ' + _cr
        cards['cards'][_slug] = {'image': _rel, 'thumb': _rel, 'file': _slug + '.jpg',
                                 'credit': _credit, 'note': 'source photo (eye approved)'}
        prov['photos'][_slug] = {'page': _page, 'image': _img, 'alt': '',
                                 'fetched': _dt.date.today().isoformat(), 'resolution': '',
                                 'credit': _credit}
        QUEUE_SEEN_STATE[_slug] = {'batch': 'approvals', 'n': 0, 'at': _now,
                                   'verdict': 'accepted', 'w': 0, 'h': 0,
                                   'candidate_url': _img, 'source_page': _page, 'alt': '',
                                   'by': str(_rec.get('by') or ''),
                                   'approved_at': str(_rec.get('at') or '')}
        _acc += 1
    if _acc or _rej or _pc or _held:
        queue_seen_save(QUEUE_SEEN_STATE)
        log_lines.append('- | - | - | - | - | - | photo approvals: %d accepted from the eye office, '
                         '%d rejected, %d pending credit, %d held by the edge check'
                         % (_acc, _rej, _pc, _held))
    return _acc, _rej


def _ph_load():
    """main 26/12 05:38: كاشف التكرار عبر الأخبار — hash لكل صورة اتربطت بخبر."""
    global _PH_HASH
    if _PH_HASH:
        return _PH_HASH
    for p in (os.path.join(ROOT, 'content', 'photo-hashes.json'),):
        try:
            with open(p, encoding='utf-8') as fh:
                d = json.load(fh)
            if isinstance(d, dict):
                _PH_HASH = {str(k): v for k, v in (d.get('hashes') or {}).items()}
                break
        except Exception:
            continue
    return _PH_HASH


def _ph_save():
    try:
        with open(os.path.join(ROOT, 'content', 'photo-hashes.json'), 'w', encoding='utf-8') as fh:
            json.dump({'note': 'hash لكل صورة مصدر اتربطت بخبر — كاشف التكرار (main 26/12 05:38)',
                       'hashes': _PH_HASH}, fh, ensure_ascii=False, indent=1)
            fh.write('\n')
    except Exception:
        pass


def ph_dup(out, slug):
    """نفس الصورة على خبر تاني من نفس المصدر في نفس اليوم = صورة عامة/سايدبار."""
    import hashlib as _hl
    import datetime as _dt
    h = _hl.sha1(out or b'').hexdigest()
    rec = _ph_load().get(h)
    day = _dt.date.today().isoformat()
    if isinstance(rec, dict) and rec.get('slug') and rec.get('slug') != slug and rec.get('day') == day:
        return 'same image already used for %s today' % str(rec.get('slug'))[:36]
    return ''


def ph_record(out, slug):
    import hashlib as _hl
    import datetime as _dt
    h = _hl.sha1(out or b'').hexdigest()
    _ph_load()[h] = {'slug': slug, 'day': _dt.date.today().isoformat()}
    _ph_save()


def article_scope(html):
    """نافذة نص المقال: من العنوان لحد نهاية <article> أو ١٢ ألف حرف بعده."""
    h = str(html or '')
    m = re.search(r'<h1\b[\s\S]{0,200}?</h1>', h, re.I)
    start = m.end() if m else 0
    a = h.find('</article>', start)
    end = a if a != -1 else min(len(h), start + 12000)
    return h[start:end]


def _file_of(url):
    return str(url or '').rsplit('/', 1)[-1].split('?')[0]


def story_words(headline):
    stop = {'في', 'من', 'على', 'إلى', 'عن', 'أن', 'إن', 'ما', 'لا', 'مع', 'بعد', 'قبل',
            'بين', 'هذا', 'هذه', 'الذي', 'التي', 'كما', 'أو', 'ثم', 'قد', 'يوم', 'خلال'}
    out = []
    for w in re.split(r'[^\w\u0600-\u06FF]+', str(headline or '')):
        if len(w) < 3 or w in stop:
            continue
        if w.startswith('ال') and len(w) > 4:
            w = w[2:]
        out.append(w)
    return out


def calibrated_verdict(html, cand, headline):
    """main 26/12 05:38: pass / queue / reject لكل صورة آلية.

    pass   = فيه دليل نصي: اسم الملف (أو جذره) في متن المقال، أو figcaption، أو alt
             متقاطع مع كلمة دالة من العنوان.
    queue  = مفيش أي دليل نصي → مراجعة بالعين، مش نشر.
    reject = alt/تعليق عام أو فاضي، أو الصورة مش في الصفحة أصلًا.
    """
    h = str(html or '')
    scope = article_scope(h)
    fn = _file_of(cand)
    if not fn:
        return 'reject', 'no filename'
    _u = urllib.parse.unquote(fn)
    variants = {fn, _u, re.sub(r'[-_]\d{2,4}x\d{2,4}$', '',
                               re.sub(r'\.(jpe?g|png|webp)$', '', _u, flags=re.I))}
    in_body = any(v and v in scope for v in variants)
    alt = ''
    for m in re.finditer(r'<img\b[^>]*>', h, re.I):
        tag = m.group(0)
        if any(v and v in tag for v in variants if v):
            a = re.search(r'alt=["\']([^"\']*)["\']', tag, re.I)
            if a:
                alt = a.group(1)
            break
    cap = ''
    for m in re.finditer(r'<figcaption[^>]*>(.*?)</figcaption>', scope, re.S | re.I):
        cap = re.sub('<[^>]+>', '', m.group(1)).strip()
        break
    hay = ' '.join([alt or '', cap or '', ' '.join(v for v in variants if v)])
    binds = any(w in hay for w in story_words(headline))
    generic = ((not (alt or cap)) or str(alt or cap).strip().lower() in GENERIC_ALTS)
    if generic and not binds:
        return 'reject', 'generic/empty caption'
    if in_body or binds:
        return 'pass', 'body=%s binds=%s' % (in_body, binds)
    return 'queue', 'no textual evidence'


# ===== قواعد فلتر وكيل الصور (main 26/12 05:48، ملف filter-rules-pq-2026-12-26) =====
_EN_STOP = ('cyber', 'security', 'breach', 'hack', 'attack', 'warning', 'breaking',
            'news', 'photo', 'image', 'exclusive')
_PERSON_HINT = ('الرئيس', 'الوزير', 'وزير', 'اللاعب', 'الفنان', 'الفنانة', 'الدكتور',
                'الشيخ', 'النجم', 'المدرب', 'النائب', 'السفير', 'القاضي', 'الجنرال',
                'العقيد', 'المخرج', 'الإعلامي', 'البطل', 'الأمير', 'الملك', 'الشهيد')


def image_url_date(url):
    """تاريخ من مسار الصورة أو من اسم الملف.

    (main 27/12 14:59) المسار لوحده كان بيضيع الحالة اللي شفناها بعيننا:
    img.youm7.com/xlarge/20251022032406246.jpg — تاريخ مضغوط في اسم الملف، مش في
    مسار /YYYY/MM/. الاتنين بيتقروا هنا.
    """
    u = str(url or '')
    m = re.search(r'/(20\d{2})[/-](\d{1,2})(?:[/-](\d{1,2}))?/', u)
    if m:
        try:
            return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3) or 1))
        except Exception:
            pass
    # تاريخ مضغوط yyyymmdd جوه اسم الملف (20261223010950 أو 20251022032406246)
    m2 = re.search(r'(20\d{2})(\d{2})(\d{2})\d{0,6}', u.rsplit('/', 1)[-1])
    if m2:
        try:
            d = datetime.date(int(m2.group(1)), int(m2.group(2)), int(m2.group(3)))
            if 2015 <= d.year <= 2030:
                return d
        except Exception:
            pass
    return None


def quant_colors(im, levels=16):
    """R2/R4: نسبة البكسلات في أعلى ٦ ألوان بعد التكميم."""
    try:
        g = im.convert('RGB').resize((120, 68))
    except Exception:
        return 0.0, 0
    px = list(g.getdata())
    n = len(px) or 1
    step = 256 // levels
    q = [((r // step), (gg // step), (b // step)) for r, gg, b in px]
    from collections import Counter as _C
    c = _C(q)
    top6 = sum(k for _, k in c.most_common(6)) / float(n)
    return top6, len(c)


def face_like_region(im):
    """الوش له شكل (main 26/12 06:02): منطقة بشرة متصلة في النص، أبعادها قريبة من ١:١.٣.
    علم أو حشد أو رمل بيدّي بشرة مفرّقة مش منطقة واحدة مركزية، فبيعدّي."""
    try:
        g = im.convert('YCbCr').resize((48, 27))
    except Exception:
        return False
    w, h = g.size
    px = g.load()
    skin = []
    for y in range(h):
        row = []
        for x in range(w):
            Y, cb, cr = px[x, y]
            row.append(70 <= Y <= 250 and 77 <= cb <= 135 and 133 <= cr <= 180)
        skin.append(row)
    seen = [[False] * w for _ in range(h)]
    total = w * h
    for y0 in range(h):
        for x0 in range(w):
            if not skin[y0][x0] or seen[y0][x0]:
                continue
            stack = [(x0, y0)]
            seen[y0][x0] = True
            area = 0
            minx, maxx, miny, maxy = x0, x0, y0, y0
            while stack:
                x, y = stack.pop()
                area += 1
                if x < minx:
                    minx = x
                if x > maxx:
                    maxx = x
                if y < miny:
                    miny = y
                if y > maxy:
                    maxy = y
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h and skin[ny][nx] and not seen[ny][nx]:
                        seen[ny][nx] = True
                        stack.append((nx, ny))
            if area / float(total) < 0.05:
                continue
            bw = maxx - minx + 1
            bh = maxy - miny + 1
            ar = bw / float(bh or 1)
            cx = (minx + maxx) / 2.0 / w
            cy = (miny + maxy) / 2.0 / h
            if 0.55 <= ar <= 1.9 and 0.2 <= cx <= 0.8 and 0.1 <= cy <= 0.85:
                return True
    return False


def skin_fraction(im):
    """R6 (بديل كشف الوش): نسبة بكسلات بلون بشرة في وسط الصورة."""
    try:
        g = im.convert('YCbCr').resize((100, 56))
    except Exception:
        return 0.0
    w, h = g.size
    box = g.crop((int(w * 0.1), int(h * 0.05), int(w * 0.9), int(h * 0.95)))
    px = list(box.getdata())
    n = len(px) or 1
    hit = 0
    for y, cb, cr in px:
        if 70 <= y <= 250 and 77 <= cb <= 135 and 133 <= cr <= 180:
            hit += 1
    return hit / float(n)


def has_person_name(text):
    """اسم شخص في العنوان/الكابشن: لقب وظيفي أو صيغة «فلان الفلاني».

    main 26/12 05:48 (R6): الوش من غير اسم متحقق = hold. الاعتماد على الألقاب
    الوظيفية بدل أي كلمتين متتاليتين، لأن أي عنوان عربي فيه كلمتين هيتحسب اسم.
    """
    t = str(text or '')
    return any(w in t for w in _PERSON_HINT)


def extra_rules(im, cand, headline, alt, story_date=None, today=None):
    """ترجع ('pass'|'hold'|'reject', السبب). hold = طابور عين، reject = مرفوضة."""
    # R5 — تاريخ الصورة في الرابط أقدم من الخبر بأكتر من ٣٠ يوم = رفض آلي (main 27/12 14:56).
    # صورة أرشيف على خبر جديد مش عيب شكلي، ده خبر غلط. المنطق تعبير نمطي على الرابط،
    # ومفيش أي تقدير: لو مفيش تاريخ في الرابط، القاعدة ما بتشتغلش والصورة تكمّل للعين.
    d = image_url_date(cand)
    base = story_date or today
    if d and base:
        try:
            if (base - d).days > 30:
                return 'reject', 'R5 image date %s older than 30 days' % d.isoformat()
        except Exception:
            pass
    top6, ncol = quant_colors(im)
    # R2/R4 — كارت جرافيك: ≤ ٦ ألوان بتغطي ≥ ٦٠٪
    if top6 >= 0.60:
        return 'reject', 'R2 graphic card: top6 colours %.0f%%' % (top6 * 100)
    if ncol < 5000 and top6 >= 0.55:
        return 'reject', 'R4 flat stock graphic: %d colours, top6 %.0f%%' % (ncol, top6 * 100)
    # R6 — وش غير متحقق: تنبيه، مش مانع (main 27/12 14:56).
    # معظم صور الأخبار فيها وشوش، والعنوان مش بيسمّي اللي في الصورة، فالقاعدة كانت
    # بتوقف أي صورة فيها إنسان (٣٦٧ من ٤٠٠ صف في قايمة العين). الصورة اللي المصدر
    # حاططها على الخبر نفسه بتنسب له بالكريدت، والكابشن هو الدليل — مش العنوان.
    sk = skin_fraction(im)
    if sk >= 0.05 and face_like_region(im):
        h = str(headline or '')
        a = str(alt or '')
        if not has_person_name(h) and not has_person_name(a):
            print('R6 note (not a hold): possible face skin %.0f%% | %s'
                  % (sk * 100, h[:50]), file=sys.stderr)
    return 'pass', ''


def blocked(html):
    if re.search(r'<meta[^>]+name=["\']robots["\'][^>]+content=["\'][^"\']*noimageindex', html, re.I):
        return 'robots noimageindex'
    return ''


def is_placeholder(u):
    """صورة بديلة عامة (onerror / placeholder) مش صورة الخبر."""
    return bool(PLACEHOLDER_PAT.search(u or ''))


def alt_binds(head, head3, alt):
    """الصورة مربوطة بعنوان الخبر؟ كلمة دلالية واحدة من العنوان في الـalt كفاية
    لو الـalt مش عام، أو تعليق بيشارك كلمتين (caption_match).
    مسار الصورة نفسه مبقاش دليل: كل صور البلد كانت بتتقبل بسببه (main 20/12 12:33)."""
    if not head:
        return False
    a5 = set(norm(alt)) - GENERIC_ALT
    if head & a5:
        return True
    return caption_match(head3, set(norm3(alt)) - GENERIC_ALT)


def in_related_block(html, u):
    """الصورة جاية بعد أول بلوك «اقرأ أيضا» في الصفحة: دي صورة خبر تاني."""
    tail = (u or '').split('/')[-1].split('?')[0]
    if not tail:
        return False
    i = html.find(tail)
    if i < 0:
        return False
    m = RELATED_MARK.search(html)
    return bool(m and m.start() < i)


def alt_for(html, img_url):
    """نص الصورة من المصدر: alt ثم data-caption ثم figcaption."""
    tail = img_url.split('/')[-1].split('?')[0]
    best = ''
    for m in re.finditer(r'<img[^>]+>', html, re.I):
        tag = m.group(0)
        if tail and tail not in tag:
            continue
        for attr in ('alt', 'title', 'data-caption'):
            a = re.search(r'%s=["\']([^"\']*)' % attr, tag, re.I)
            if a and a.group(1).strip():
                best = a.group(1)
                break
        if best:
            break
    if not best:
        m = re.search(r'<figcaption[^>]*>(.*?)</figcaption>', html, re.I | re.S)
        if m:
            best = re.sub(r'<[^>]+>', ' ', m.group(1))
    return best.strip()


def page_title(html):
    """عنوان صفحة المصدر: <title> ثم og:title ثم twitter:title ثم h1.
    دليل على إن الصفحة هي الخبر نفسه لما الـalt يبقى عديم الفايدة (main 20/12 03:08)."""
    out = []
    m = re.search(r'<title[^>]*>(.*?)</title>', html, re.I | re.S)
    if m:
        out.append(re.sub(r'<[^>]+>', ' ', m.group(1)))
    for pat in (r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']*)',
                r'<meta[^>]+content=["\']([^"\']*)["\'][^>]+property=["\']og:title',
                r'<meta[^>]+name=["\']twitter:title["\'][^>]+content=["\']([^"\']*)',
                r'<h1[^>]*>(.*?)</h1>'):
        m = re.search(pat, html, re.I | re.S)
        if m:
            out.append(re.sub(r'<[^>]+>', ' ', m.group(1)))
    return ' '.join(out).strip()


def stamp_band(im):
    """شريط جهة/موقع مطبوع أسفل الصورة: صف فاتح فيه حواف كتير (نص وأيقونات)."""
    g = im.convert('L')
    w, h = g.size
    strip = g.crop((0, int(h * 0.90), w, h))
    sw, sh = strip.size
    data = list(strip.getdata())
    if not data:
        return False
    mean = sum(data) / len(data)
    edges = 0
    for y in range(sh):
        row = data[y * sw:(y + 1) * sw]
        for x in range(1, sw):
            if abs(row[x] - row[x - 1]) > 25:
                edges += 1
    return mean > 120 and (edges / max(1, sh)) > 100


def flat_logo(im):
    """خلفية فاتحة جدًا + ألوان قليلة = لوجو أو جرافيك، مش صورة خبر (main 20/12 13:41).
    عيّنة من السايت: اللوجو اللي اتقبل غلط كان 95.9% فاتح و865 لون، وأعلى صورة حقيقية 32.7%."""
    try:
        g = im.convert('RGB').resize((80, 45))
    except Exception:
        return False
    px = list(g.getdata())
    n = len(px) or 1
    light = 0
    for r, gg, b in px:
        mx, mn = max(r, gg, b), min(r, gg, b)
        if mx / 255.0 > 0.75 and (0 if mx == 0 else (mx - mn) / float(mx)) < 0.12:
            light += 1
    return (100.0 * light / n) >= 85 and len(set(px)) < 1500


def purge_bad_saved(cards, prov):
    """صور اتقبلت قبل القواعد الجديدة (بديل عام أو لوجو مسطح) تتشال من الكروت والسجل
    ويتحذف ملفها، عشان تتجاب تاني بالقواعد الجديدة (main 20/12 13:41)."""
    gone = []
    for slug in list(cards.get('cards') or {}):
        path = os.path.join(NEWS_DIR, slug + '.jpg')
        if not os.path.exists(path):
            continue
        src = str(((prov.get('photos') or {}).get(slug) or {}).get('image') or '')
        bad = is_placeholder(src) or (slug in SKIP_SLUGS)
        if not bad:
            try:
                bad = flat_logo(Image.open(path))
            except Exception:
                bad = False
        if not bad:
            continue
        cards['cards'].pop(slug, None)
        (prov.get('photos') or {}).pop(slug, None)
        try:
            os.remove(path)
        except OSError:
            pass
        gone.append(slug)
    return gone


def looks_like_logo(im):
    """لوجو أو جرافيك مسطح، مش صورة: لوجو على كارت خبر أسوأ من صورة تعبيرية لأنه بيوحي
    بمصداقية مش موجودة (main 20/12 04:18). العتبات متعيّرة على ٧٠ صورة منشورة: أعلى
    «تسطّح» في صورة حقيقية 0.76، واللوجوهات 0.90+، وأقل عدد ألوان في صورة 94."""
    try:
        g = im.convert('RGB').resize((160, 90))
        px = list(g.getdata())
    except Exception:
        return False
    total = len(px) or 1
    q = [(r >> 4, gg >> 4, b >> 4) for r, gg, b in px]
    c = Counter(q)
    top3 = sum(n for _, n in c.most_common(3)) / total
    distinct = len(c)
    bw = sum(1 for r, gg, b in px
             if (r > 240 and gg > 240 and b > 240) or (r < 15 and gg < 15 and b < 15)) / total
    if distinct <= 40:
        return True
    if top3 >= 0.85 and distinct <= 80:
        return True
    if bw >= 0.80 and top3 >= 0.70:
        return True
    return False


_STOCK_HOSTS = ('pexels.com', 'unsplash.com', 'shutterstock.com', 'istockphoto.com',
                'gettyimages.com', 'dreamstime.com', 'alamy.com', 'depositphotos.com',
                '123rf.com', 'adobestock.com', 'stock.adobe.com', 'freepik.com',
                # أسماء ملفات الستوك لما الصورة تتحط على دومين تاني
                'pexels-photo', 'shutterstock_', 'istockphoto-', 'gettyimages-',
                'unsplash-photo', 'adobestock-', 'depositphotos_')


def stock_host(url):
    """main 26/12 06:59: صورة من موقع ستوك مش صورة الحدث — الرابط بيقولها صريح."""
    u = str(url or '').lower()
    for h in _STOCK_HOSTS:
        if h in u:
            return h
    return ''


def looks_watermarked(im):
    """علامة قناة مطبوعة في ركن الصورة (زي BBC NEWS عربي): نص فاتح على خلفية داكنة أو
    العكس، في آخر ١٥٪ من العرض والارتفاع. اسم مصدر مطبوع على صورة عندنا ممنوع
    (main 20/12 04:45). العتبات متعيّرة على ٧٦ صورة: صفر إنذار كاذب."""
    try:
        g = im.convert('L')
        w, h = g.size
    except Exception:
        return False
    boxes = [(0, int(h * 0.85), int(w * 0.15), h),
             (int(w * 0.85), int(h * 0.85), w, h),
             (0, 0, int(w * 0.15), int(h * 0.15)),
             (int(w * 0.85), 0, w, int(h * 0.15))]
    for box in boxes:
        c = g.crop(box).resize((80, 45))
        px = list(c.getdata())
        n = len(px) or 1
        white = sum(1 for x in px if x >= 200) / n
        dark = sum(1 for x in px if x <= 60) / n
        wpx = max(1, sum(1 for x in px if x >= 200))
        ew = 0
        for y in range(45):
            row = px[y * 80:(y + 1) * 80]
            for x in range(1, 80):
                a, b = row[x], row[x - 1]
                if (a >= 200 and b <= 60) or (b >= 200 and a <= 60):
                    ew += 1
        for x in range(80):
            for y in range(1, 45):
                a, b = px[y * 80 + x], px[(y - 1) * 80 + x]
                if (a >= 200 and b <= 60) or (b >= 200 and a <= 60):
                    ew += 1
        ratio = ew / wpx
        if dark >= 0.45 and 0.05 <= white <= 0.40 and ratio >= 0.06:
            return True
        if white >= 0.50 and 0.03 <= dark <= 0.30 and ratio >= 0.06:
            return True
    return False


def credit_for(img_url, page_url):
    low = img_url.lower()
    for key, name in AGENCIES:
        if key in low:
            return name
    host = urllib.parse.urlparse(page_url).netloc.lower().replace('www.', '')
    if host in SITES:
        return SITES[host]
    for key, name in SITES.items():
        if host.endswith('.' + key):
            return name
    return host


_HOME_OG = {}


def _urlkey(u):
    """مفتاح مقارنة للرابط: من غير كويري ولا فراجمنت ولا سلاش آخري."""
    u = str(u or '').strip().split('#')[0].split('?')[0]
    return u.rstrip('/').lower()


def host_default_og(host):
    """og:image بتاع الصفحة الرئيسية = بانر السوشيال الافتراضي. بيتجاب مرة واحدة لكل مضيف."""
    if host in _HOME_OG:
        return _HOME_OG[host]
    val = ''
    for _u in ('https://' + host + '/', 'https://www.' + host + '/'):
        try:
            _st, _raw = get(_u, timeout=8)
            _h = _raw.decode('utf-8', 'replace')
            for _pat in (r'<meta[^>]+property=["\']og:image(?::url)?["\'][^>]+content=["\']([^"\']+)',
                         r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image'):
                _m = re.search(_pat, _h, re.I)
                if _m:
                    val = _urlkey(_m.group(1))
                    break
        except Exception:
            pass
        if val:
            break
    _HOME_OG[host] = val
    return val


def prepare(data):
    """يقصّ لـ١٦:٩ ويحفظ ١٢٠٠×٦٧٥ ≤ ١٨٠ ك.ب. يرجّع (bytes, w, h) أو (None, w, h)."""
    if Image is None:
        return None, 0, 0, 'no-pillow'
    im = Image.open(io.BytesIO(data))
    w, h = im.size
    if w < CARD_W or h < CARD_H:
        return None, w, h, 'small'
    if stamp_band(im):
        return None, w, h, 'stamped'
    # ١٢٠٠ للصفحة لو متاح، وإلا ٨٠٠ كفاية للكارت — الشريط/الووترمارك يفضل مرفوض
    # الكارت بيتحفظ ٨٠٠×٤٥٠ دايمًا، والخبر الرئيسي/الصفحة ١٢٠٠×٦٧٥ لما المصدر يكفي (main 19/12 20:54)
    out_w, out_h = (OUT_W, OUT_H) if w >= MIN_W else (800, 450)
    im = im.convert('RGB')
    target = out_w / out_h
    src = w / h
    if src > target:
        nw = int(h * target)
        left = (w - nw) // 2
        im = im.crop((left, 0, left + nw, h))
    elif src < target:
        nh = int(w / target)
        top = (h - nh) // 3
        im = im.crop((0, top, w, top + nh))
    im = im.resize((out_w, out_h), Image.LANCZOS)
    for q in (70, 62, 55):
        buf = io.BytesIO()
        im.save(buf, 'JPEG', quality=q, optimize=True, progressive=True)
        if buf.tell() <= MAX_BYTES:
            return buf.getvalue(), w, h, ''
    return None, w, h, 'heavy'


def load_json(path, default):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except Exception:
        return default


def save_json(path, data):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def build_priority(root=None):
    """قايمة الأولوية من الصفحة المبنية في نفس التشغيل (main 19/12 19:17):
    الرئيسية بالترتيب، وبعدها الأقسام. مفيش سلَغ مش معروض."""
    root = root or os.path.join(ROOT, 'docs')
    order = []
    seen = set()

    def add_from(path):
        try:
            html = open(path, encoding='utf-8').read()
        except Exception:
            return
        for m in re.finditer(r'href="/news/([^"/]+)/"', html):
            slug = m.group(1).strip()
            if slug and slug not in seen:
                seen.add(slug)
                order.append(slug)

    add_from(os.path.join(root, 'index.html'))
    sec_dir = os.path.join(root, 'section')
    if os.path.isdir(sec_dir):
        for name in sorted(os.listdir(sec_dir)):
            p = os.path.join(sec_dir, name, 'index.html')
            if os.path.exists(p):
                add_from(p)
    out = os.path.join(ROOT, 'content', 'priority-slugs.json')
    try:
        json.dump({'note': 'من الصفحة المبنية في نفس التشغيل (main 19/12 19:17)',
                   'built_at': __import__('datetime').datetime.now().isoformat(timespec='minutes'),
                   'slugs': order}, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    except Exception:
        pass
    print('priority slugs built from built pages: %d' % len(order))
    return order


def _inv(s):
    """ترتيب تنازلي بالوقت مع نص فاضي في الآخر."""
    return tuple(-ord(ch) for ch in str(s or '')) if s else (0,)


def queue_seen_load():
    try:
        d = json.load(open(QUEUE_SEEN_FILE, encoding='utf-8'))
        return {str(k): v for k, v in (d.get('slugs') or {}).items() if isinstance(v, dict)}
    except Exception:
        return {}


def queue_seen_save(seen):
    try:
        save_json(QUEUE_SEEN_FILE, {
            'note': 'سلَغات الطابور: منتظرة أو مرفوضة. بتشيل نفسها لما الصورة تتنقل لـassets/news.',
            'slugs': seen})
    except Exception as exc:
        print('photo queue: seen file not saved (%r)' % (exc,), file=sys.stderr)


def _queue_age_h(rec):
    import datetime as _dt
    try:
        _at = _dt.datetime.fromisoformat(str(rec.get('at') or '').replace('Z', '+00:00'))
        if _at.tzinfo is None:
            _at = _at.replace(tzinfo=_dt.timezone.utc)
        return (_dt.datetime.now(_dt.timezone.utc) - _at.astimezone(_dt.timezone.utc)).total_seconds() / 3600.0
    except Exception:
        return -1.0


def queue_seen_load():
    try:
        d = json.load(open(QUEUE_SEEN_FILE, encoding='utf-8'))
        return {str(k): v for k, v in (d.get('slugs') or {}).items() if isinstance(v, dict)}
    except Exception:
        return {}


def queue_seen_save(seen):
    try:
        save_json(QUEUE_SEEN_FILE, {
            'note': 'سلَغات الطابور: منتظرة أو مرفوضة. بتشيل نفسها لما الصورة تتنقل لـassets/news.',
            'slugs': seen})
    except Exception as exc:
        print('photo queue: seen file not saved (%r)' % (exc,), file=sys.stderr)


def _queue_age_h(rec):
    import datetime as _dt
    try:
        _at = _dt.datetime.fromisoformat(str(rec.get('at') or '').replace('Z', '+00:00'))
        if _at.tzinfo is None:
            _at = _at.replace(tzinfo=_dt.timezone.utc)
        return (_dt.datetime.now(_dt.timezone.utc) - _at.astimezone(_dt.timezone.utc)).total_seconds() / 3600.0
    except Exception:
        return -1.0


def queue_batch_id():
    """معرّف الدفعة: يتحدد أول مرة ويتثبت لكل التشغيل."""
    global QUEUE_BATCH
    import datetime as _dt
    if QUEUE_BATCH is None:
        QUEUE_BATCH = 'pq-' + _dt.datetime.now().strftime('%Y-%m-%d-%H%M')
    return QUEUE_BATCH


# نفس الصورة على أكتر من مقال من نفس المضيف = مرفوضة تلقائيًا (main 26/12 13:49):
# قاهرة ٢٤ بتخدم نفس رابط الصورة لخمس مقالات ملهاش علاقة (نفس sha1)، فصورة لاعب
# أهلي كانت هتطلع على خبر الدولار. الرفض هنا قبل الطابور، مش في المراجعة.
_HOST_IMG = {}


def _host_of(url):
    _u = str(url or '')
    return _u.split('/')[2].lower() if '//' in _u else ''


def host_repeat(out, cand, page_url, slug=''):
    """يرجّع سبب الرفض لو الرابط أو الـsha1 اتكرر على مقال تاني من نفس المضيف."""
    import hashlib
    _h = _host_of(page_url)
    if not _h:
        return ''
    _sha = hashlib.sha1(out).hexdigest()
    for _k in (('url', str(cand or '').strip()), ('sha', _sha)):
        if not _k[1]:
            continue
        _prev = _HOST_IMG.get((_h,) + _k)
        if _prev and _prev != slug:
            return 'same %s on another article from %s (first: %s)' % (_k[0], _h, _prev)
    for _k in (('url', str(cand or '').strip()), ('sha', _sha)):
        if _k[1]:
            _HOST_IMG.setdefault((_h,) + _k, slug)
    return ''


def queue_add(slug, out, w, h, url, cand, alt, cand_src, cap_hit):
    """يحفظ المرشح في قائمة الانتظار بدل ما ينزله الموقع. بيرجع رقمه في الدفعة.
    الصور في مجلد باسم الدفعة (main 23/12 11:00): مفيش تصادم بين دفعتين،
    والمسار الكامل هو اللي بيمشي في ملف الانتظار."""
    import hashlib
    h_hash = hashlib.sha1(out).hexdigest()
    n = len(QUEUE_ITEMS) + 1
    bid = queue_batch_id()
    qdir = os.path.join(QUEUE_DIR, bid)
    os.makedirs(qdir, exist_ok=True)
    name = '%03d.jpg' % n
    with open(os.path.join(qdir, name), 'wb') as fh:
        fh.write(out)
    item = {'n': n, 'slug': slug, 'image_path': bid + '/' + name, 'w': w, 'h': h,
            'source_page': url, 'candidate_url': cand,
            'source_host': (url or '').split('/')[2] if '//' in (url or '') else '',
            'credit_html': '', 'auto_verdict': 'pass', 'sha1': h_hash,
            'from': cand_src, 'alt': alt, 'match': 'caption' if cap_hit else 'alt/title'}
    item['dup_of'] = QUEUE_SEEN.get(h_hash)
    if item['dup_of']:
        # صورة ظهرت على خبر تاني مش صورة للخبر ده (main 26/12 20:11): تخرج من
        # الطابور تلقائيًا ومتتعرضش للمراجعة — عرضها كمرشّح صالح هو الغلط نفسه.
        global DUP_EXCLUDED
        DUP_EXCLUDED += 1
        try:
            import datetime as _dt3
            QUEUE_SEEN_STATE[slug] = {'batch': bid, 'n': n,
                                      'at': _dt3.datetime.now().astimezone().isoformat(timespec='seconds'),
                                      'verdict': 'dup', 'w': w, 'h': h,
                                      'candidate_url': cand, 'source_page': url, 'alt': alt}
        except Exception:
            pass
        queue_flush()
        return n
    if h_hash not in QUEUE_SEEN:
        QUEUE_SEEN[h_hash] = n
    QUEUE_ITEMS.append(item)
    try:
        import datetime as _dt2
        QUEUE_SEEN_STATE[slug] = {'batch': bid, 'n': n,
                                  'at': _dt2.datetime.now().astimezone().isoformat(timespec='seconds'),
                                  'verdict': 'waiting', 'w': w, 'h': h,
                                  'candidate_url': cand, 'source_page': url, 'alt': alt}
    except Exception:
        pass
    # ملف الانتظار بيتكتب بعد كل صورة: لو التشغيل اتقطع في النص، الصور اللي على
    # القرص ليها مانيفست. صورة بلا صف في المانيفست = صورة مش موجودة (main 23/12 10:30).
    queue_flush()
    return n


def queue_flush(batch_id=None):
    global QUEUE_BATCH
    import datetime as _dt
    if batch_id:
        QUEUE_BATCH = batch_id
    bid = queue_batch_id()
    os.makedirs(QUEUE_DIR, exist_ok=True)
    data = {'batch_id': bid,
            'created_at': _dt.datetime.now().astimezone().isoformat(timespec='seconds'),
            'filter': 'floor 600 + stamp/logo/watermark (unchanged)',
            'items': QUEUE_ITEMS, 'sheets': []}
    path = os.path.join(QUEUE_DIR, 'photo-queue-%s.json' % bid)
    save_json(path, data)
    if QUEUE_MODE:
        queue_seen_save(QUEUE_SEEN_STATE)
    return path


def prune_batch(batch_id, rejected=0):
    """يمسح دفعة منتهية من الطابور في كومة واحدة (main 23/12 11:32).
    شرط الأمان (main 23/12 15:45): يمسح لما كل صورة تكون **اتحركت أو مرفوضة** —
    الصورة المرفوضة عمرها ما هتتحرك، فشرط «كله اتحرك» كان بيمنع المسح للأبد.
    المرفوض عدد مكتوب (--rejected)، مش استنتاج من غياب الملف. لو moved+rejected
    أقل من الإجمالي يرفض ويكتب الفرق."""
    import shutil
    bid = str(batch_id or '').strip()
    lines = []
    if not bid or '/' in bid or bid in ('.', '..'):
        print('photo queue prune: SKIPPED - batch id not valid (%r)' % (bid,))
        return 1
    bdir = os.path.join(QUEUE_DIR, bid)
    man = os.path.join(QUEUE_DIR, 'photo-queue-%s.json' % bid)
    if not os.path.isdir(bdir) and not os.path.exists(man):
        print('photo queue prune: SKIPPED - batch %s not found' % bid)
        return 0
    imgs = []
    if os.path.isdir(bdir):
        imgs = sorted(n for n in os.listdir(bdir) if n.lower().endswith('.jpg'))
    try:
        items = json.load(open(man, encoding='utf-8')).get('items') or []
    except Exception:
        items = []
    moved = [it for it in items
             if it.get('slug') and os.path.exists(os.path.join(NEWS_DIR, str(it['slug']) + '.jpg'))]
    try:
        _rej = int(rejected or 0)
    except Exception:
        _rej = 0
    _rej = max(0, _rej)
    pending = [it for it in items if it not in moved]
    _total = len(items)
    if len(moved) + _rej < _total:
        print('photo queue prune: SKIPPED - batch %s moved %d + rejected %d < total %d (diff %d: %s)'
              % (bid, len(moved), _rej, _total, _total - len(moved) - _rej,
                 ', '.join(str(it.get('slug')) for it in pending[:3])))
        lines.append('- | - | - | - | - | - | queue prune: SKIPPED - %s moved %d + rejected %d < total %d'
                     % (bid, len(moved), _rej, _total))
    else:
        if os.path.isdir(bdir):
            shutil.rmtree(bdir)
        if os.path.exists(man):
            os.remove(man)
        print('photo queue prune: removed %s (%d image(s), moved %d, rejected %d, total %d)'
              % (bid, len(imgs), len(moved), _rej, _total))
        lines.append('- | - | - | - | - | - | queue prune: removed %s (%d image(s), moved %d, rejected %d, total %d)'
                     % (bid, len(imgs), len(moved), _rej, _total))
    try:
        with open(LOG, 'a', encoding='utf-8') as fh:
            for line in lines:
                fh.write(line + '\n')
    except Exception:
        pass
    return 0


try:
    _HOST_CAP = int(os.environ.get('PHOTO_HOST_CAP') or 40)
except Exception:
    _HOST_CAP = 0
_HOST_FETCH = {}
_HOST_503 = {}
_CAP_STAT = {'skipped': 0}


def _host_cap_block(host, cap, counts):
    """هل نمنع طلب تاني للنطاق ده في التشغيل؟ أي غلط = نسمح (السقف ما يوقفش الجلب)."""
    try:
        cap = int(cap or 0)
        if cap <= 0:
            return False
        n = int(counts.get(host, 0))
        if n >= cap:
            return True
        counts[host] = n + 1
        return False
    except Exception:
        return False


def main():
    limit = 20
    budget = 150
    for i, a in enumerate(sys.argv):
        if a == '--limit' and i + 1 < len(sys.argv):
            limit = int(sys.argv[i + 1])
        if a == '--budget' and i + 1 < len(sys.argv):
            budget = int(sys.argv[i + 1])
    for _i, _a in enumerate(sys.argv):
        if _a == '--prune-batch' and _i + 1 < len(sys.argv):
            _rej = 0
            for _j, _b in enumerate(sys.argv):
                if _b == '--rejected' and _j + 1 < len(sys.argv):
                    try:
                        _rej = int(sys.argv[_j + 1])
                    except Exception:
                        _rej = 0
            return prune_batch(sys.argv[_i + 1], _rej)
    if Image is None:
        print('no Pillow; source images skipped')
        return 0
    wire = load_json(WIRE, {})
    rows = wire.get('wire') or []
    if not rows:
        print('no wire-state rows; nothing to fetch')
        return 0
    cards = load_json(CARDS, {'note': '', 'cards': {}})
    cards.setdefault('cards', {})
    prov = load_json(PROV, {'note': 'source photos, owner decision 12 Dec', 'photos': {}})
    prov.setdefault('photos', {})
    _gone = purge_bad_saved(cards, prov)
    if _gone:
        print('purged %d saved photo(s) that break the new rules' % len(_gone))
        save_json(CARDS, cards)
        save_json(PROV, prov)
    os.makedirs(NEWS_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    PENDING = pending_edition_slugs()
    # القايمة بتتبني من الصفحة المبنية في نفس التشغيل — مفيش شغل على سلَغات مش معروضة
    # روابط المصادر من الديسك (main 19/12 19:56): بتتقدّم على أي ترتيب تاني
    EXTRA = {}
    # ملفين (main 21/12 20:58): الأوتو اللي البناء بيكتبه من صفوف الطبعة كل بناء،
    # وبعده ملف الديسك اليدوي بيكمّل اللي ناقص — اليدوي ما يكتبش فوق الأوتو.
    for _fn in ('source-urls-auto.json', 'source-urls.json'):
        try:
            _su = json.load(open(os.path.join(ROOT, 'content', _fn), encoding='utf-8'))
            _n0 = len(EXTRA)
            for _r in _su.get('rows') or []:
                _s = str((_r or {}).get('slug') or '').strip()
                _u = str((_r or {}).get('source_url') or '').strip()
                if _s and _u.startswith('http') and _s not in EXTRA:
                    EXTRA[_s] = _u
            print('%s: +%d' % (_fn, len(EXTRA) - _n0))
        except Exception as _exc:
            print('%s unreadable (%r)' % (_fn, _exc))
    if EXTRA:
        print('desk source urls: %d' % len(EXTRA))
    _order = build_priority()
    # فلتر النشر قبل الجلب (main 20/12 09:03): ٦٢٪ من المحاولات كانت على سلَغات مش منشورة.
    # المجموعة بتتبني مرة واحدة من صفحات الموقع المنشورة، والشرط بيسبق أي طلب شبكة.
    _PUB = set()
    _nd = os.path.join(ROOT, 'docs', 'news')
    try:
        _PUB = set(_d for _d in os.listdir(_nd)
                   if os.path.exists(os.path.join(_nd, _d, 'index.html')))
    except OSError:
        _PUB = set()
    print('published slugs on disk: %d' % len(_PUB))
    _idx = {}
    _i0 = 0
    for _s in EXTRA:
        if _s not in _idx:
            _idx[_s] = _i0
            _i0 += 1
    for _s in _order:
        if _s not in _idx:
            _idx[_s] = _i0
            _i0 += 1
    PRIORITY = set(_idx)
    _have = set(str((r or {}).get('slug') or '').strip() for r in rows)
    for _s, _u in EXTRA.items():
        if _s not in _have:
            rows.append({'slug': _s, 'url': _u, 'title': ''})
    if PRIORITY:
        def _when(r):
            for k in ('dt', 'published_at', 'time', 'date'):
                v = str((r or {}).get(k) or '')
                if len(v) >= 10:
                    return v[:19]
            return ''
        def _rank(r):
            slug = str((r or {}).get('slug') or '').strip()
            have = bool(cards['cards'].get(slug)) and os.path.exists(os.path.join(NEWS_DIR, slug + '.jpg'))
            # الأحدث أولًا (main 20/12 09:03)، وبعدين المنشور، وبعدين اللي لسه بلا صورة
            return (0 if slug in _PUB else 1, 0 if not have else 1, _inv(_when(r)), _idx.get(slug, 10 ** 6))
        try:
            rows = sorted(rows, key=_rank)
        except Exception:
            rows = sorted(rows, key=lambda r: 0 if str((r or {}).get('slug') or '').strip() in PRIORITY else 1)
        limit = max(limit, 60)
        print('priority slugs: %d (limit %d)' % (len(PRIORITY), limit))
    print('pending edition slugs: %d' % len(PENDING))
    _need = sum(1 for _r in rows
                if str((_r or {}).get('slug') or '').strip()
                and not (os.path.exists(os.path.join(NEWS_DIR, str(_r.get('slug')).strip() + '.jpg'))))
    print('slugs still without a photo: %d of %d rows' % (_need, len(rows)))
    done = tried = 0
    _unpub = 0
    # نافذة ٤٨ ساعة (main 20/12 15:48): الطابور بيتصرف على الأخبار الجديدة بس.
    # الأقدم من كده بيتخطى بلا سطر فاشل وبلا وقت ضايع، وعددهم بيطلع في سطر واحد.
    _dtm = __import__('datetime')
    _FSMAP = {}
    try:
        _fsj = json.load(open(os.path.join(ROOT, 'content', 'page-first-seen.json'), encoding='utf-8'))
        _fsr = _fsj.get('slugs') if isinstance(_fsj, dict) else _fsj
        _FSMAP = {str(k): str(v) for k, v in (_fsr or {}).items() if k and v}
    except (OSError, ValueError):
        _FSMAP = {}
    _NOWDT = _dtm.datetime.now(_dtm.timezone.utc)
    _old = 0
    _prio_old = 0

    def _ptime(v):
        """وقت من نص ISO. ممنوع قص النص: dt في الواير شكله 2026-12-20T15:33+02:00
        وقصّه على ١٩ حرف يقطع الـ offset فيصير غير مقروء وكل الأخبار تبان قديمة."""
        _v = str(v or '').strip()
        if len(_v) < 10:
            return None
        for _c in (_v, _v[:19], _v[:16], _v[:10]):
            try:
                return _dtm.datetime.fromisoformat(_c)
            except ValueError:
                pass
        return None

    def _fresh(row):
        """جديد = وقت المصدر أو أول ظهور ليه على موقعنا داخل آخر ٤٨ ساعة."""
        _ts = []
        for _k in ('dt', 'published_at', 'time', 'date'):
            _t0 = _ptime((row or {}).get(_k))
            if _t0 is not None:
                _ts.append(_t0)
                break
        _fs = _ptime(_FSMAP.get(str((row or {}).get('slug') or '').strip()))
        if _fs is not None:
            _ts.append(_fs)
        for _t in _ts:
            if _t.tzinfo is None:
                _t = _t.replace(tzinfo=_dtm.timezone(_dtm.timedelta(hours=2)))
            if (_NOWDT - _t).total_seconds() <= 48 * 3600:
                return True
        return False
    log_lines = []
    _HOST403 = {}
    _EGSTOP = [0]
    _already = _rejected = _seen = 0
    _qstuck = 0
    _SMALL = {}
    _OK = {}
    # صورة اتقبلت قبل كده لخبر تاني = مش صورة الخبر ده (main 20/12 12:33)
    _USED = {}
    for _s, _p in (prov.get('photos') or {}).items():
        _u = str((_p or {}).get('image') or '')
        if _u:
            _USED[_u] = _s
    # الصورة اللي اتنقلت لـassets/news بتحول لكارت عادي ويتشال السلَغ من الطابور (main 23/12 11:14).
    global QUEUE_SEEN_STATE
    QUEUE_SEEN_STATE = queue_seen_load() if QUEUE_MODE else {}
    _qmoved = 0
    if QUEUE_MODE:
        for _qs, _qr in list(QUEUE_SEEN_STATE.items()):
            if not os.path.exists(os.path.join(NEWS_DIR, _qs + '.jpg')):
                continue
            if _qs not in cards['cards']:
                _rel = '/assets/news/' + _qs + '.jpg'
                _credit = 'الصورة: ' + credit_for(str(_qr.get('candidate_url') or ''),
                                                  str(_qr.get('source_page') or ''))
                cards['cards'][_qs] = {'image': _rel, 'thumb': _rel, 'file': _qs + '.jpg',
                                       'credit': _credit, 'note': 'source photo (queue approved)'}
                prov['photos'][_qs] = {
                    'page': str(_qr.get('source_page') or ''),
                    'image': str(_qr.get('candidate_url') or ''),
                    'alt': str(_qr.get('alt') or ''),
                    'fetched': __import__('datetime').date.today().isoformat(),
                    'resolution': '%sx%s' % (_qr.get('w'), _qr.get('h')),
                    'credit': _credit}
            QUEUE_SEEN_STATE.pop(_qs, None)
            _qmoved += 1
        if _qmoved:
            queue_seen_save(QUEUE_SEEN_STATE)
            log_lines.append('- | - | - | - | - | - | photo queue: %d approved item(s) moved into source-photos.json' % _qmoved)
    try:
        apply_approvals(cards, prov, log_lines)
    except Exception as exc:
        print('photo approvals: failed (%r)' % (exc,), file=sys.stderr)
    _t0 = time.monotonic()
    try:
        eye_queue_init()
        _ph_load()
        _ph_save()
    except Exception:
        pass
    _URLIDX = url_index_load()
    for row in rows:
        if done >= limit:
            break
        # ميزانية زمنية: الخطوة دي كانت بتقعد ٥+ دقايق وتأخّر كل بناء (main 19/12 16:10).
        # بنقف عند الحد وبنكمّل في الدورة اللي بعدها، واللي اتجرّب بيتسجل في اللوج.
        if time.monotonic() - _t0 > budget:
            print('budget %ss reached after %d rows; rest next run' % (budget, tried))
            break
        _seen += 1
        slug = str(row.get('slug') or '').strip()
        url = str(row.get('url') or '').strip() or EXTRA.get(slug, '')
        if not slug:
            continue
        # كل سلَغ ليه سطر: ممنوع صمت (main 19/12 19:17)
        if not url.startswith('http'):
            if slug in PRIORITY:
                log_lines.append('%s | - | - | - | - | - | skipped: no source url' % slug)
            continue
        if slug in cards['cards'] and os.path.exists(os.path.join(NEWS_DIR, slug + '.jpg')):
            _already += 1
            if slug in PRIORITY:
                log_lines.append('%s | %s | - | - | - | - | skipped: already have file' % (slug, url))
            continue
        # في الطابور؟ ما يتجابش تاني. المرفوض يرجع بعد ٧ أيام (main 23/12 11:14).
        _qrec = QUEUE_SEEN_STATE.get(slug) if QUEUE_MODE else None
        if _qrec is not None:
            _qage = _queue_age_h(_qrec)
            if str(_qrec.get('verdict') or '') == 'rejected' and _qage > QUEUE_REJECT_DAYS * 24:
                QUEUE_SEEN_STATE.pop(slug, None)
            else:
                if _qage > QUEUE_STUCK_HOURS:
                    _qstuck += 1
                if slug in PRIORITY:
                    log_lines.append('%s | %s | - | - | - | - | skipped: waiting in the photo queue (batch %s #%s)'
                                     % (slug, url, _qrec.get('batch'), _qrec.get('n')))
                continue
        # صور لسلَغات مش منشورة بتضيع: البناء بيرسم صفحات لمجموعة أصغر من الواير
        # (main 19/12 14:48: 20 صورة مقبولة وصفر منها على صفحة منشورة).
        if slug not in _PUB and slug not in PENDING and slug not in PRIORITY:
            # سلَغ مش منشور: يتخطى بلا سطر فاشل (main 20/12 10:13). سطر فاشل لكل سلَغ
            # كان بيخلي الأرقام تبان أسوأ من الحقيقة؛ العدّ بيطلع في سطر واحد آخر التشغيل.
            _unpub += 1
            continue
        # الرئيسية والأقسام هي تعريف «الجديد» عند main: اللي بيظهر دلوقتي بيتجرّب حتى لو ماله وقت
        if not _fresh(row) and slug not in PRIORITY:
            _old += 1
            if slug in PRIORITY:
                _prio_old += 1
            continue
        if slug in SKIP_SLUGS:
            log_lines.append('%s | %s | - | - | - | - | skipped: blocked slug' % (slug, url))
            continue
        url = resolve_google(url)
        host0 = urllib.parse.urlparse(url).netloc.lower().replace('www.', '')
        if 'news.google.com' in host0:
            if slug in PRIORITY:
                log_lines.append('%s | %s | - | - | - | - | skipped: google-news unresolved' % (slug, url))
            continue
        if any(host0 == d or host0.endswith('.' + d) for d in SKIP_HOSTS):
            log_lines.append('%s | %s | - | - | - | - | skipped: dead source (%s)' % (slug, url, host0))
            continue
        if _SMALL.get(host0, 0) >= 20 and not _OK.get(host0):
            log_lines.append('%s | %s | - | - | - | - | skipped: host served only small images (%s)' % (slug, url, host0))
            continue
        if _HOST403.get(host0, 0) >= 2:
            log_lines.append('%s | %s | - | - | - | - | skipped: host refused twice (%s)' % (slug, url, host0))
            continue
        if _host_cap_block(host0, _HOST_CAP, _HOST_FETCH):
            _CAP_STAT['skipped'] += 1
            log_lines.append('%s | %s | - | - | - | - | skipped: host cap %d reached (%s)'
                             % (slug, url, _HOST_CAP, host0))
            continue
        tried += 1
        reason = ''
        picked = None
        _tried_cands = 0
        _cand_reasons = []
        _best_cand = ''
        _best_area = 0
        # تاريخ الخبر: بيستخدم في رفض صورة أرشيف قديمة وقبول صورة من نفس اليوم
        _sdate = None
        for _k in ('published_at', 'dt', 'time', 'date'):
            _v = str(row.get(_k) or '')
            if len(_v) >= 10:
                try:
                    _sdate = __import__('datetime').date.fromisoformat(_v[:10])
                except ValueError:
                    _sdate = None
                break
        # لو المصدر الأول رجّع بديل عام أو صورة مرفوضة: جرّب مصادر الخبر التانية
        # (alt_urls من الواير — نفس الواقعة من مصدر تاني)، بسقف ٣ مصادر (main 20/12 12:38)
        _url0 = url
        _bypass = False
        _src_q = [url] + [u for u in (row.get('alt_urls') or [])
                          if isinstance(u, str) and u.startswith('http') and u != url][:2]
        for _src in _src_q:
            url = _src
            try:
                status, raw = get(url, timeout=8)
                html = raw.decode('utf-8', 'replace')
                reason = blocked(html)
                if reason:
                    raise ValueError(reason)
                head = set(norm(row.get('title') or ''))
                head3 = set(norm3(row.get('title') or ''))
                # عنوان صفحة المصدر دليل كافٍ: cairo24 بتحط alt="live" على صورها، فكانت صور
                # كويسة بترفض بحجة «no headline match» (main 20/12 03:08).
                _pt = norm(page_title(html))
                _t_ok = bool(head) and bool(_pt) and len(head & set(_pt)) >= 0.5 * len(head)
                cap_hit = False
                # ١٥ مرشح بدل ٨ (main 20/12 20:43): صفحات البلد وسكاي بتحط أيقونات
                # ٩٠×٢٣ قبل الصورة الحقيقية، فالقص عند ٨ كان بيخلي الصورة الحقيقية برة المدى.
                for cand, cand_src in body_first_candidates(html, url)[:15]:
                    _tried_cands += 1
                    try:
                        st, data = get(cand, timeout=8)
                    except Exception:
                        continue
                    out, w, h, _why = prepare(data)
                    if w * h > _best_area:
                        _best_area = w * h
                        _best_cand = '%dx%d %s' % (w, h, _why or 'ok')
                    if not out:
                        reason = ('too small: %dx%d' % (w, h)) if _why == 'small' else \
                                 ('stamped band: %dx%d' % (w, h) if _why == 'stamped' else
                                  'too heavy: %dx%d' % (w, h))
                        _cand_reasons.append(reason)
                        continue
                    if looks_like_logo(Image.open(io.BytesIO(out))):
                        reason = 'logo or flat graphic'
                        continue
                    if flat_logo(Image.open(io.BytesIO(out))):
                        reason = 'flat logo (light background)'
                        continue
                    _sh = stock_host(cand)
                    if _sh:
                        reason = 'stock photo source (%s)' % _sh
                        continue
                    if looks_watermarked(Image.open(io.BytesIO(out))):
                        reason = 'watermark in corner'
                        continue
                    # قواعد وكيل الصور (main 26/12 05:48): R2/R4 جرافيك، R5 تاريخ، R6 وش
                    _hl = row.get('title') or ''
                    _xv, _xw = extra_rules(Image.open(io.BytesIO(out)), cand, _hl,
                                           alt_for(html, cand) or '', _sdate)
                    if _xv == 'reject':
                        reason = _xw
                        continue
                    if _xv == 'hold':
                        _QEYE.append({'slug': slug, 'url': cand, 'why': _xw})
                        eye_queue_add(slug, _hl, cand, url, _xw)
                        reason = _xw
                        continue
                    # صورة بديلة عامة أو صورة اتقبلت قبل كده لخبر تاني: مش صورة الخبر ده
                    if is_placeholder(cand):
                        reason = 'placeholder image'
                        continue
                    if _USED.get(cand, slug) != slug:
                        reason = 'image used by another story: %s' % _USED[cand][:36]
                        continue
                    alt = alt_for(html, cand)
                    # تعليق الصورة دليل تاني: كلمتين دلاليتين من العنوان موجودين في التعليق
                    # كفاية، والتعليقات العامة («معرض الصور»، «أهم الأخبار») بتفضل مرفوضة
                    # لأنها مش بتشارك كلمتين (main 20/12 04:15).
                    _cap_ok = caption_match(head3, set(norm3(alt)))
                    # الصورة مربوطة بالعنوان؟ (main 20/12 12:33)
                    # - alt/تعليق فيه كلمة من العنوان: دليل كافٍ لأي صورة.
                    # - صورة الميتا (jsonld/og/twitter) + عنوان الصفحة مطابق: دليل كافٍ،
                    #   لأنها الصورة الرسمية للخبر نفسه.
                    # - صورة <img>/srcset من غير ربط بالعنوان: مرفوضة، لأنها غالبًا صورة
                    #   خبر جانبي في نفس الصفحة (ده كان مصدر «صورة الخبر الغلط»).
                    _alt_ok = alt_binds(head, head3, alt)
                    _canon = cand_src in ('jsonld', 'og', 'twitter')
                    # og:image مربوط بالمقال بحكم إننا سحبنا صفحة المقال نفسها (main 20/12 16:31):
                    # بنقبله من غير مطابقة عنوان، بشرط ما يكونش بانر الموقع الافتراضي.
                    _og_plain = (cand_src == 'og')
                    _og_default = False
                    if _og_plain:
                        _def_og = host_default_og(host0)
                        if _def_og and _urlkey(cand) == _def_og:
                            _og_default = True
                    _gap = date_gap_days(_sdate, cand)
                    _rel = in_related_block(html, cand)
                    # صورة أرشيف قديمة من ٢٠٢٤ على خبر النهاردة: بنرفضها إلا لو تعليقها بيرتبط
                    # بالعنوان (ساعتها دي صورة الموقع الرسمية للخبر مش صورة افتراضية)
                    if _og_default:
                        reason = 'default site banner (home og:image)'
                        continue
                    if _canon and _gap is not None and _gap > 120 and not _alt_ok:
                        reason = 'stale archive image (%d days)' % _gap
                        continue
                    # رابط جاي من الديسك لعنوان منشور: بنقبل أكبر صورة من غير شرط تطابق
                    # العنوان، لأن العنوان مش معانا في صف الواير (main 19/12 19:56).
                    # - صورة الميتا (jsonld/og/twitter) + عنوان الصفحة مطابق: دليل كافٍ.
                    # - صورة في متن المقال من نفس يوم الخبر (مساره فيه تاريخ النهاردة)
                    #   ومش بعد بلوك «اقرأ أيضا»: دي صورة الخبر نفسه (البلد: ArticleUpload).
                    _body_ok = (_t_ok and _gap is not None and 0 <= _gap <= 3 and not _rel)
                    if head and not (_alt_ok or (_t_ok and _canon) or _body_ok or _og_plain):
                        reason = 'no headline match: %s [%s]' % ((alt or 'no alt')[:40], cand_src)
                        continue
                    # main 26/12 05:36 + 05:38 — النسخة المعايرة: الصورة تنشر بس لو فيه
                    # دليل نصي. اللي مالهاش دليل تروح مراجعة بالعين والكارت ياخد فريم قسمه.
                    _verdict, _why_v = calibrated_verdict(html, cand, head3 or '')
                    if _verdict == 'reject':
                        reason = 'rejected (%s): %s' % (_why_v, _file_of(cand)[:36])
                        continue
                    if _verdict == 'queue':
                        _QEYE.append({'slug': slug, 'url': cand, 'why': _why_v})
                        eye_queue_add(slug, row.get('title') or row.get('headline') or '', cand, url, _why_v)
                        reason = 'needs eye review (no textual evidence): %s' % _file_of(cand)[:36]
                        continue
                    _bypass = bool(_og_plain and not (_alt_ok or _t_ok))
                    picked = (cand, out, w, h, alt, cand_src)
                    cap_hit = bool(_cap_ok)
                    break
            except urllib.error.HTTPError as exc:
                # 403/429 = حجب، مش مصدر ميت (main 19/12 20:00)
                reason = ('blocked: %s' % exc.code) if exc.code in (403, 429, 503) else ('http %s' % exc.code)
                if exc.code == 403:
                    _HOST403[host0] = _HOST403.get(host0, 0) + 1
                if exc.code == 503:
                    _HOST_503[host0] = _HOST_503.get(host0, 0) + 1
            except Exception as exc:
                reason = reason or str(exc)[:80]
            if picked:
                break

        # أفضل مرشّح في المتن أيقونة (٩٠×٢٣ مثلاً) → جرّب og:image بتاع نفس المقال قبل الرفض
        # (main 20/12 19:04). og على صفحة المقال بيتاع المقال نفسه، فبيتقبل من غير مطابقة
        # عنوان — نفس قاعدة تخفيف 16:31 — مع حارس البانر الافتراضي وحارس الشعار.
        if not picked and str(reason or '').startswith('too small'):
            _og_u = ''
            for _pat in (r'<meta[^>]+property=["\']og:image(?::url)?["\'][^>]+content=["\']([^"\']+)',
                         r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image'):
                _mm = re.search(_pat, html or '', re.I)
                if _mm:
                    _og_u = upgrade_url(_mm.group(1))
                    break
            if _og_u:
                try:
                    _st2, _d2 = get(_og_u, timeout=10)
                    _o2, _w2, _h2, _why2 = prepare(_d2)
                except Exception:
                    _o2 = None
                if _o2 and _w2 >= 200:
                    _def2 = host_default_og(host0)
                    if _def2 and _urlkey(_og_u) == _def2:
                        reason = 'default site banner (home og:image)'
                    elif looks_like_logo(Image.open(io.BytesIO(_o2))):
                        reason = 'logo or flat graphic'
                    else:
                        picked = (_og_u, _o2, _w2, _h2, '', 'og')
                        reason = ''
        # مدفون (main 27/12 16:15): قياس ٦٠ خبر على ٦ أقسام بشرط اليومين طلع ١ من ٦٠ = ٢٪.
        # المخرجين بيحطوا صورة أرشيف على تغطية النهاردة (٢٩ بلا تاريخ، ٣٠ أقدم من أسبوع)،
        # فالمسار ده مش بينتج صور حدث. الدالة second_outlet_image سايبة في مكانها
        # للتاريخ، بس مش موصولة بالمسار الرئيسي. ممنوع توصيلها من غير أمر جديد.
        if not picked:
            # سبب الرفض لازم يقول أحسن حاجة اتلقت، مش آخر مرشح اتجرب:
            # «too small: 90x23» كانت بتخفي إن فيه صورة ١٢٠٠×٦٧٥ عليها ووترمارك (main 20/12 20:43).
            _why_final = reason or 'no image'
            _strong = [r for r in _cand_reasons if not str(r).startswith('too small')]
            if _strong:
                _why_final = _strong[0]
            elif _cand_reasons:
                _why_final = _cand_reasons[-1]
            # أكبر مرشح اترفض وسببه: عشان يبان إن فيه صورة كبيرة كانت موجودة (main 23/12 10:00)
            if _best_cand:
                _why_final = '%s | best candidate: %s' % (_why_final, _best_cand)
            log_lines.append('%s | %s | - | - | - | - | rejected: %s (tried %d candidates)'
                             % (slug, _url0, _why_final, _tried_cands))
            _rejected += 1
            # مصدر بيعرض صور صغيرة بس: بعد ١٢ حالة (مش ٣) ونتخطاه لباقي التشغيل.
            # العتبة ٣ كانت بتحرم مواقع كبيرة (البلد ٣٠ صف، قاهرة ٢٤ ١٦، سكاي ١٥، الأناضول ١٥)
            # من المحاولة خالص (main 20/12 14:46). الصورة المطبوعة عليها شريط مش «صغيرة».
            if str(reason or '').startswith('too small'):
                _SMALL[host0] = _SMALL.get(host0, 0) + 1
            continue
        cand, out, w, h, alt, cand_src = picked
        _hrep = host_repeat(out, cand, url, slug)
        if _hrep:
            log_lines.append('%s | %s | %s | - | - | %dx%d | rejected (%s)'
                             % (slug, url, cand, w, h, _hrep))
            _rejected += 1
            continue
        _dup = ph_dup(out, slug)
        if _dup:
            log_lines.append('%s | %s | %s | - | - | %dx%d | rejected (duplicate image): %s'
                             % (slug, url, cand, w, h, _dup))
            _QEYE.append({'slug': slug, 'url': cand, 'why': _dup})
            eye_queue_add(slug, row.get('title') or row.get('headline') or '', cand, url, _dup)
            continue
        _egwhy = None
        if QUEUE_MODE and cand_src in AUTO_OK:
            _egwhy = eg_image_suspicion(row, cand, alt, url)
            if _egwhy:
                _EGSTOP[0] += 1
        # (main 2/1 12:00) الفلتر آلي والقرار آلي: صورة عدّت كل القواعد ومطابقة كابشنها
        # للعنوان بتتنشر بكريدتها. العين للغامض بس: اشتباه صورة مصرية على خبر أجنبي،
        # أو كابشن مش مطابق للعنوان. الطابور كان بيوقف ٥٢٣ صف على عين واحدة واحدة.
        if QUEUE_MODE and (_egwhy or (cand_src not in AUTO_OK and not cap_hit)):
            _n = queue_add(slug, out, w, h, url, cand, alt, cand_src, cap_hit)
            log_lines.append('%s | %s | %s | - | %s | %dx%d | queued #%d [%s]%s' % (
                slug, url, cand, __import__('datetime').date.today().isoformat(), w, h, _n, cand_src,
                (' ' + _egwhy) if _egwhy else ''))
            done += 1
            continue
        if not str(alt or '').strip():
            log_lines.append('%s | %s | - | - | - | - | rejected: card refused (no caption)' % (slug, url))
            _rejected += 1
            continue
        with open(os.path.join(NEWS_DIR, slug + '.jpg'), 'wb') as fh:
            fh.write(out)
        rel = '/assets/news/' + slug + '.jpg'
        credit = 'الصورة: ' + credit_for(cand, url)
        _USED[cand] = slug
        url_index_add(_URLIDX, cand, slug)
        ph_record(out, slug)
        _OK[host0] = _OK.get(host0, 0) + 1
        # (main 2/1 13:40) الكاتب يرفض يكتب كارت بلا كابشن. كارت ناقص بيتكتب بصمت
        # بيطبع فيج كابشن فاضي على صفحة حقيقية («حوادثالصورة: اليوم السابع»)، فالصف
        # يترفض بصوت عالي بدل ما يتكتب ناقص.
        if not str(alt or '').strip():
            raise ValueError('card refused: %s has no caption (alt empty)' % slug)
        cards['cards'][slug] = {'image': rel, 'thumb': rel, 'file': slug + '.jpg',
                                'credit': credit, 'note': 'source photo',
                                'caption': alt, 'source_page': url}
        prov['photos'][slug] = {'page': url, 'image': cand, 'alt': alt,
                                'fetched': __import__('datetime').date.today().isoformat(),
                                'resolution': '%dx%d' % (w, h), 'credit': credit}
        prov['photos'][slug]['from'] = cand_src
        prov['photos'][slug]['match'] = 'caption' if cap_hit else 'alt/title'
        log_lines.append('%s | %s | %s | %s | %s | %dx%d | %s [%s]%s%s%s' % (
            slug, url, cand, credit_for(cand, url), prov['photos'][slug]['fetched'], w, h, credit,
            cand_src, ' [caption-match]' if cap_hit else '',
            ' [og-no-title]' if _bypass else '',
            ' [auto]' if (QUEUE_MODE and cand_src in AUTO_OK) else ''))
        done += 1
    # صور جاهزة على الديسك ومش موصولة بالكارت (main 20/12 09:03): التصدير بيتكتب
    # من الملفات الموجودة فعلًا، والسلَغ المنشور بس، والكريدت من السجل أو اسم الموقع.
    _wired = 0
    try:
        _files = sorted(os.listdir(NEWS_DIR))
    except OSError:
        _files = []
    for _fn in _files:
        if not _fn.lower().endswith('.jpg'):
            continue
        _s = _fn[:-4]
        if _s in cards['cards'] or _s not in _PUB:
            continue
        _rel = '/assets/news/' + _fn
        _p = prov['photos'].get(_s) or {}
        _credit = str(_p.get('credit') or '')
        if not _credit:
            _u = str(_p.get('page') or '')
            _h = urllib.parse.urlparse(_u).netloc.lower().replace('www.', '') if _u else ''
            _nm = SITES.get(_h) or next((v for k, v in SITES.items() if _h and _h.endswith(k)), '')
            # main 31/12 07:53: سجل photo-credits أولًا، وبعده اسم الموقع، ولو مفيش
            # كريدت حقيقي يبقى فاضي — «صورة تعبيرية» مش كريدت على صورة مصدر.
            _pc = _pc_credit(_s)
            _credit = ('الصورة: ' + _pc) if _pc else (('الصورة: ' + _nm) if _nm else '')
        cards['cards'][_s] = {'image': _rel, 'thumb': _rel, 'file': _fn,
                              'credit': _credit, 'note': 'wired from disk'}
        _wired += 1
    if _wired:
        print('wired %d ready files from disk' % _wired)
        log_lines.append('- | - | - | - | - | - | wired: %d ready files' % _wired)

    # مدخلات كاذبة: صورة مسجّلة والملف مش موجود — تتشال (main 19/12 19:17)
    _dropped = []
    for _slug in list(cards['cards'].keys()):
        _e = cards['cards'].get(_slug) or {}
        _img = str(_e.get('image') or '')
        if '/assets/news/' in _img:
            _fn = _img.rsplit('/', 1)[-1]
            # main 31/12 07:53: ما نشيلش كارت موجود لمجرد إن الملف مش في assets/news
            # لحظة التشغيل — ممكن يكون في docs/assets/news.
            _here = [os.path.join(NEWS_DIR, _fn),
                     os.path.join(ROOT, 'docs', 'assets', 'news', _fn)]
            if not any(os.path.exists(_q) for _q in _here):
                cards['cards'].pop(_slug, None)
                prov['photos'].pop(_slug, None)
                _dropped.append(_slug)
    if _dropped:
        with open(LOG, 'a', encoding='utf-8') as fh:
            for _slug in _dropped:
                fh.write('%s | - | - | - | - | - | cleaned: entry without file\n' % _slug)
        print('dropped %d false entries' % len(_dropped))
    if QUEUE_MODE:
        _waiting = [s for s, r in QUEUE_SEEN_STATE.items() if str(r.get('verdict') or '') != 'rejected']
        _stuck = [s for s in _waiting if _queue_age_h(QUEUE_SEEN_STATE[s]) > QUEUE_STUCK_HOURS]
        log_lines.append('- | - | - | - | - | - | photo queue: %d waiting for review, %d stuck over %dh%s'
                         % (len(_waiting), len(_stuck), QUEUE_STUCK_HOURS,
                            (': ' + ', '.join(sorted(_stuck)[:5])) if _stuck else ''))
        _qpath = queue_flush()
    save_json(CARDS, cards)
    save_json(PROV, prov)
    with open(LOG, 'a', encoding='utf-8') as fh:
        for line in log_lines:
            fh.write(line + '\n')
            print(line)
    if _unpub:
        print('skipped %d slug(s) that have no published page' % _unpub)
    if _old:
        print('skipped %d slug(s) older than 48h with no photo (%d of them on the front)' % (_old, _prio_old))
    _unattempted = max(0, len(rows) - _seen)
    print('photos: %d fetched, %d already had file, %d rejected, %d unattempted (limit/time budget)'
          % (done, _already, _rejected, _unattempted))
    with open(LOG, 'a', encoding='utf-8') as _sfh:
        _sfh.write('- | - | - | - | - | - | summary: %d fetched, %d already had file, %d rejected, %d unattempted, %d auto stopped (eg-on-foreign)\n' % (done, _already, _rejected, _unattempted, _EGSTOP[0]))
    if QUEUE_MODE:
        _qpath = queue_flush()
        print('queue: %d item(s) -> %s' % (len(QUEUE_ITEMS), _qpath))
        print('photo dup excluded: %d' % DUP_EXCLUDED)
        with open(LOG, 'a', encoding='utf-8') as _qfh:
            _qfh.write('- | - | - | - | - | - | queue: %d item(s) waiting for eye review -> %s\n'
                       % (len(QUEUE_ITEMS), os.path.basename(_qpath)))
    _bstat = ('body scope: %d story(ies), %d candidate(s) in the article window first, '
              '%d used the whole page' % (BODY_STAT['stories'], BODY_STAT['body'], BODY_STAT['fallback']))
    print(_bstat)
    try:
        with open(LOG, 'a', encoding='utf-8') as _bfh:
            _bfh.write('- | - | - | - | - | - | %s\n' % _bstat)
    except Exception as _be:
        print('body scope log failed %r' % (_be,))
    _cap_line = 'host cap: %d per domain, %d row(s) skipped, %d domain(s) used' % (
        _HOST_CAP, _CAP_STAT['skipped'], len(_HOST_FETCH))
    print(_cap_line)
    if _HOST_FETCH:
        print('per-domain fetches: ' + ', '.join('%s=%d' % (k, v) for k, v in
              sorted(_HOST_FETCH.items(), key=lambda kv: -kv[1])[:12]))
    _s503 = sum(_HOST_503.values())
    print('503s this run: %d%s' % (_s503, ('' if not _s503 else ' (' + ', '.join(
        '%s=%d' % (k, v) for k, v in sorted(_HOST_503.items(), key=lambda kv: -kv[1])) + ')')))
    try:
        with open(LOG, 'a', encoding='utf-8') as _cfh:
            _cfh.write('- | - | - | - | - | - | %s; 503s: %d\n' % (_cap_line, _s503))
    except Exception:
        pass
    print('source photos: %d fetched, %d tried' % (done, tried))
    print('pillow: %s' % ('yes' if Image is not None else 'MISSING'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
