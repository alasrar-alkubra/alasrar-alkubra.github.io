#!/usr/bin/env python3
"""يبني موقع الأسرار للأنباء: HTML ثابت، بلا أطر عمل.
التشغيل:  python3 build.py [--check]
"""
import json, os, sys, re, glob, shutil, tempfile, datetime, urllib.parse, hashlib, time, random
from concurrent.futures import ThreadPoolExecutor, as_completed


def _plain_credit(s):
    """سطر حقوق صافٍ: مكتبة الصور تعطيه بوسوم HTML، والصفحة تعرضه نصًّا."""
    import html as _h
    return re.sub(r'<[^>]+>', '', _h.unescape(str(s or ''))).strip()


def _credit_ok(pk):
    """إطار لا يُنشر إلا إذا كانت حقوقه مكتملة: رخصة ورابط، واسم مؤلف نصّي حين تشترط الرخصة الإسناد.
    الإطار الذي لا يُتحقق من إسناده يُرفض ولا يُنشر، والقصة تأخذ البطاقة المصممة."""
    lic = str(pk.get('licence') or '').strip()
    url = str(pk.get('licence_url') or '').strip()
    auth = str(pk.get('author') or '').strip()
    if not lic or not url.startswith('http'):
        return False
    if '<' in auth or '>' in auth:
        return False
    if lic.upper().startswith('CC BY') and len(auth) < 2:
        return False
    return True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gen'))
_T0 = time.time()

import data as D
import render as R
from data import ar, clock, day, rel, iso
from html import escape as e

ROOT = os.path.dirname(os.path.abspath(__file__))

# نسخة القالب (main 22/12 2:14): تعديل في القالب مش بيوصل صفحة قديمة، لأن الصفحة بتتكتب
# مرة واحدة وقت النشر وبعدها بتتخطى. الرقم ده يخلي كل الصفحات اللي ليها صفحة تتكتب من
# جديد مرة واحدة لما يتغيّر — ومش بيدخل في هاش النص، فـ«آخر تحديث» ما بيتحركش.
TPL_VER = 3
_TPL_WAS = {}
_TPL_DONE = set()
_TPL_BUDGET = 300  # صفحات القالب في البناء الواحد: البناء الكامل بيتلغي لو طال

# مكتبة الصور: photo_pick.py وindex.json وsubjects.json في assets/fallback نفسها
EVENT_DATES = {}
SECTION_LEAD = {}
# صدارة قسم مثبتة صريحة (main 21/12 12:01): صف الطبعة اللي معاه section_lead:true
# يغلب أي صف قسم تاني، مهما كان ترتيب الملفات — عشان «فن» تتصدّر بالخبر المطلوب.
SECTION_LEAD_X = {}

PHOTO_LIB = os.path.join(ROOT, 'assets/fallback')
# إضافات إطارات من مكتب الصور: تُدمج في الفهرس وقت البناء (ملف 244KB لا يمرّ من المحرر)
try:
    _fr_pdir = os.path.join(ROOT, 'content/payloads')
    _fr_files = sorted(os.path.join(_fr_pdir, _n) for _n in os.listdir(_fr_pdir) if 'frames-add' in _n and _n.endswith('.json')) if os.path.isdir(_fr_pdir) else []
    for _fr_add in _fr_files:
        _fr_doc = json.load(open(_fr_add, encoding='utf-8'))
        _fr_new = _fr_doc.get('merge_frames') if isinstance(_fr_doc, dict) else _fr_doc
        _fr_idx_p = os.path.join(PHOTO_LIB, 'index.json')
        _fr_base = json.load(open(_fr_idx_p, encoding='utf-8'))
        _fr_rows = _fr_base.get('frames') if isinstance(_fr_base, dict) else _fr_base
        if isinstance(_fr_rows, list) and isinstance(_fr_new, list):
            _fk = lambda r: (r.get('id') or r.get('file'))
            _fpos = {_fk(r): i for i, r in enumerate(_fr_rows)}
            _fn = 0
            for _r in _fr_new:
                _k = _fk(_r)
                if not _k:
                    continue
                if _k in _fpos:
                    if _fr_rows[_fpos[_k]] != _r:
                        _fr_rows[_fpos[_k]] = _r
                        _fn += 1
                else:
                    _fr_rows.append(_r)
                    _fpos[_k] = len(_fr_rows) - 1
                    _fn += 1
            if _fn:
                json.dump(_fr_base, open(_fr_idx_p, 'w', encoding='utf-8'), ensure_ascii=False)
                print('photo frames merged: %d (index %d)' % (_fn, len(_fr_rows)), file=sys.stderr)
except Exception as _exc:
    print('photo frames merge failed: %r' % (_exc,), file=sys.stderr)
try:
    if PHOTO_LIB not in sys.path:
        sys.path.insert(0, PHOTO_LIB)
    import photo_pick as PHOTO_PICK
except Exception as _exc:  # بلا مكتبة يبقى البناء كما هو بالبطاقة
    PHOTO_PICK = None
    print('photo library unavailable: %r' % (_exc,), file=sys.stderr)
DIST = os.environ.get('DIST_DIR') or os.path.join(ROOT, 'docs')
NOW = datetime.datetime.now(D.TZ)

# ===== تحقق الحملات الإعلانية: صورة مفقودة أو مقاس غلط يوقف البناء =====
def _check_ads():
    _p = os.path.join(ROOT, 'data/ads.json')
    if not os.path.exists(_p):
        return
    try:
        _c = json.load(open(_p, encoding='utf-8')).get('campaigns') or []
    except Exception as exc:
        raise SystemExit('ads.json invalid: %r' % (exc,))
    _today = NOW.date().isoformat()
    for c in _c:
        if not (str(c.get('start') or '') <= _today <= str(c.get('end') or '9999-12-31')):
            continue
        src = str(c.get('src') or '')
        full = os.path.join(ROOT, src.lstrip('/'))
        if not src or not os.path.exists(full):
            raise SystemExit('ad campaign %r: image missing: %s' % (c.get('slot'), src))
        try:
            from PIL import Image
            with Image.open(full) as im:
                if (int(c.get('w') or 0), int(c.get('h') or 0)) != im.size:
                    raise SystemExit('ad campaign %r: %s is %dx%d, campaign says %sx%s'
                                     % (c.get('slot'), src, im.size[0], im.size[1], c.get('w'), c.get('h')))
        except ImportError:
            pass
    print('ads: %d campaign(s) checked' % len(_c), file=sys.stderr)


# العنوان الأساسي هو اللي بيتحدّث فعلًا (main 18/12 15:27): github.io بيبني كل ٥–٨ دقايق،
# وpages.dev مرآة مقيَّدة بحد ٩٠ دقيقة لحماية رصيد بناء Cloudflare. فالكانونيكال والـog:url
# وأول <loc> في الـsitemap كلهم على github.io، وpages.dev بيفضل شغال كمرآة خارج الخريطة.
BASE = os.environ.get('SITE_BASE', 'https://alasrar-alkubra.github.io').rstrip('/')
R.SITE['base'] = BASE
R.SITE['lockup'] = True

SEC_SLUG = {'مصر': 'misr', 'عربي': 'arabi', 'عالمي': 'alami', 'اقتصاد': 'iqtisad', 'سياسة': 'siyasa',
            'رياضة': 'riyada', 'تكنولوجيا': 'teknologia', 'صحة': 'sihha', 'تاريخ وجغرافيا': 'tarikh',
            'محافظات': 'mohafazat', 'حوادث': 'hawadeth', 'فن': 'fan', 'أحدث الأخبار': 'akhbar',
            'تعليم': 'taelim', 'سيارات': 'sayarat'}
SEC_NAME = {v: k for k, v in SEC_SLUG.items()}


class _SecName(dict):
    """اسم القسم: قسم غير معروف يُعرض بمعرّفه ويُسجَّل تحذيرًا — لا يوقف البناء."""
    def __missing__(self, key):
        print('unknown section in SEC_NAME: %r' % (key,), file=sys.stderr)
        return str(key)


SEC_NAME = _SecName(SEC_NAME)

pages = json.load(open(os.path.join(ROOT, 'content/pages.json'), encoding='utf-8'))
# أقسام أُضيفت في الكود: إن غاب وصفها من pages.json نضع وصفها هنا بدل أن يفشل البناء
SEC_DEFAULTS = {
    'mohafazat': {'name': 'محافظات', 'desc': 'ما يجري في محافظات مصر: قرارات المحافظين، الخدمات، الأسعار المحلية، والتعليم والصحة خارج القاهرة.'},
    'hawadeth': {'name': 'حوادث', 'desc': 'الحوادث والجنايات كما تعلنها الجهات: تفاصيل الواقعة، وما قررته النيابة أو المحكمة.'},
    'fan': {'name': 'فن', 'desc': 'الفنون في مصر والعالم العربي: معارض ومتاحف ومزادات، سينما ودراما ومسرح وموسيقى.'},
    'akhbar': {'name': 'أحدث الأخبار', 'desc': 'أحدث ما وصل من الأخبار، كل مادة بوقتها. وما لم ينتمِ إلى قسم بعينه يظهر هنا بلا وسم قسم.'},
    'taelim': {'name': 'تعليم', 'desc': 'التعليم في مصر: قرارات الوزارة والجامعات، الامتحانات، والمعلمون والمناهج.'},
    'sayarat': {'name': 'سيارات', 'desc': 'السيارات في مصر والعالم: طرازات جديدة، أسعار ووكالات، وقرارات تنظيم المرور والترخيص.'},
}
for _k, _v in SEC_DEFAULTS.items():
    pages['sections'].setdefault(_k, _v)
curated = json.load(open(os.path.join(ROOT, 'content/curated.json'), encoding='utf-8'))


def wire_file():
    files = sorted(glob.glob('/downloads/wire*.json'), key=os.path.getmtime, reverse=True)
    for f in files:
        try:
            d = json.load(open(f, encoding='utf-8'))
        except Exception:
            continue
        if isinstance(d, list) and d and {'headline', 'section', 'source_url'} <= set(d[0]):
            return f, d
        if isinstance(d, dict) and isinstance(d.get('items'), list):
            return f, d['items']
    return None, []



GN = 'https://news.google.com/rss/search?q=site:%s+when:1d&hl=ar&gl=EG&ceid=EG:ar'
# قاعدة المصادر (قرار المالك 16/12 15:37): لو الناشر عنده فيد RSS استخدمه هو.
# بحث جوجل نيوز (GN) للحالات اللي مفيش فيها فيد للناشر بس - لأنه بيرجّع صفحة تحويل
# مش صفحة ناشرة، ومش بيفهرس كل الناشرين بسرعة (خمسة مصادر كانت ساكتة بسببه).
FEEDS = [
    ('https://feeds.bbci.co.uk/arabic/rss.xml', 'بي بي سي عربي'),
    ('https://www.aljazeera.net/rss', 'الجزيرة نت'),
    ('https://arabic.cnn.com/api/v1/rss/rss.xml', 'CNN بالعربية'),
    ('https://www.skynewsarabia.com/web/rss/', 'سكاي نيوز عربية'),
    ('https://www.france24.com/ar/rss', 'فرانس ٢٤ عربي'),
    ('https://rss.dw.com/xml/rss-ar-all', 'DW عربية'),
    ('https://www.alhurra.com/rss', 'الحرة'),
    ('https://www.aa.com.tr/ar/rss/default?cat=guncel', 'الأناضول عربي'),
    ('https://www.almasryalyoum.com/rss/rssfeed', 'المصري اليوم'),
    ('https://aawsat.com/feed', 'الشرق الأوسط'),
    # (main 30/12 20:46) العربي الجديد رجع لجوجل نيوز: فيدهم العام بيرجّع 403 لعميل
    # البناء (feed failed … HTTP Error 403) فهو غير قابل للاستخدام عندنا، ومش هنلف
    # الحجب. عناوين جوجل نيوز ليها فايدة حتى وصفحاتهم مقفولة: بتقول للديسك إن الخبر
    # موجود فيدوّر عليه عند مصدر تاني بجسم. متشيلهاش وتستخدم الفيد من غير ما تعرف ده.
    (GN % 'alaraby.co.uk', 'العربي الجديد'),
    ('https://www.almodon.com/rss', 'المدن'),
    ('https://www.noonpost.com/rss', 'نون بوست'),
    ('https://www.independentarabia.com/rss.xml', 'اندبندنت عربية'),
    ('https://www.masrawy.com/rss/feed/25/%D8%A3%D8%AE%D8%A8%D8%A7%D8%B1', 'مصراوي'),
    (GN % 'youm7.com', 'اليوم السابع'),
    ('https://www.elbalad.news/rss.aspx', 'صدى البلد'),
    ('https://www.cairo24.com/rss.aspx', 'القاهرة ٢٤'),
]

# أقسام جديدة: خلاصة مخصّصة لكل قسم من مصادره، والقسم مفروض لا مُخمَّن
def _gnq(domain, term):
    return ('https://news.google.com/rss/search?q='
            + urllib.parse.quote('site:%s %s when:1d' % (domain, term))
            + '&hl=ar&gl=EG&ceid=EG:ar')

# خلاصات أقسام مباشرة من الناشر: رابط الصفحة الحقيقي، لا تحويل جوجل.
# البحث في جوجل لا يعطي صفحة ناشرة، فكل ما جاء منه كان بلا صفحة تُقرأ.
SEC_FEEDS = [
    (_gnq('aljazeera.net', 'رياضة'), 'الجزيرة نت', 'riyada'),
    (_gnq('youm7.com', 'فن'), 'اليوم السابع', 'fan'),
    (_gnq('almasryalyoum.com', 'فن'), 'المصري اليوم', 'fan'),
    (_gnq('youm7.com', 'محافظات'), 'اليوم السابع', 'mohafazat'),
    (_gnq('almasryalyoum.com', 'محافظات'), 'المصري اليوم', 'mohafazat'),
    (_gnq('youm7.com', 'حوادث'), 'اليوم السابع', 'hawadeth'),
    (_gnq('almasryalyoum.com', 'حوادث'), 'المصري اليوم', 'hawadeth'),
    ('https://www.cairo24.com/rss.aspx', 'القاهرة ٢٤', 'hawadeth'),
    # سيارات (main 24/12 14:15): القسم كان بلا مصدر خالص - ٤ كروت وصفر مادة في نافذة
    # الواير. مصدرين بنفس نمط باقي الأقسام، ونافذة يوم واحد عشان مايتغذاش بخبر قديم.
    (_gnq('cairo24.com', 'سيارات'), 'القاهرة ٢٤', 'sayarat'),
    (_gnq('youm7.com', 'سيارات'), 'اليوم السابع', 'sayarat'),
]
# القسم المفروض لا يقبل إلا عنوانًا يخصّه: مطابقة جوجل الفضفاضة تجلب مواد ليست من القسم
SEC_TERM = {
    'fan': re.compile(r'(?:^|[^\u0621-\u064A])(?:وال|بال|كال|فال|لل|ال|وب|ول|فل|بل|كل|و|ف|ب|ك|ل)?(?:فن|فنون|فني|فنية|فنان|فنانة|فنانين|معرض|معارض|متحف|متاحف|مزاد|مزادات|لوحة|لوحات|سينما|سينمائي|سينمائية|فيلم|أفلام|مسلسل|مسلسلات|مسرح|مسرحية|موسيقى|موسيقي|دراما|ممثل|ممثلة|أوبرا|جوجنهايم|سوثبي|بينالي|أوسكار)(?![\u0621-\u064A])'),
    'mohafazat': re.compile('محافظ|محافظة'),
    'hawadeth': re.compile('حادث|حوادث|مصرع|إصابة|أصيب|ضبط|حبس|جريمة|حريق|غرق|النيابة|محكمة|جنح|جنايات|سجن|مخدرات|قتل|قتيل|مشاجرة'),
    # سيارات: العنوان نفسه لازم يحمل كلمة سيارة (main 24/12 14:15).
    'sayarat': re.compile(r'(?:^|[^\u0621-\u064A])(?:سيارة|سيارات|السيارات|طراز|طرازات|وكيل|وكلاء|مركبة|مرور|ترخيص|رخصة|بنزين|وقود|كهربائية|تسلا|تويوتا|هيونداي|كيا|نيسان|مرسيدس|بي إم دبليو|شيفروليه|فيات|سكودا|رينو|بيجو|أوتو)(?![\u0621-\u064A])'),
    # تعليم (main 23/12 13:19): القسم الجديد. الشرط على العنوان نفسه — مدرسة/جامعة/امتحان/طلاب.
    'taelim': re.compile(r'(?:^|[^\u0621-\u064A])(?:التعليم|تعليم|المدارس|مدارس|المدرسة|مدرسة|الجامعات|جامعات|جامعة(?!\s+الدول)|الطلاب|طلاب|الطالبات|امتحان|امتحانات|الامتحانات|الثانوية|الإعدادية|الابتدائية|كنترول|المعلمين|المدرسين|المناهج|المنهج الدراسي|الفصل الدراسي|هيئة التدريس|التعليم العالي|مصروفات)(?![\u0621-\u064A])'),
}
# القاعدة نفسها على كل الأقسام: العنوان نفسه يجب أن يحمل كلمة القسم، لا النص وحده
for _sec, _pat in D.KEY:
    SEC_TERM.setdefault(_sec, D._rx(_pat))


# عمل عسكري أو أمني خارج مصر = عالمي، مش حوادث (main 20/12 09:23).
# «مصرع ٤ أشخاص بضربة أمريكية لقارب في الكاريبي» وصل في قسم حوادث لأن خلاصة
# القاهرة ٢٤ مفروضة على حوادث والعنوان فيه «مصرع». القسم هنا معناه حوادث محلية.
FOREIGN_OP = D._rx('ضربة|ضربات|غارة|غارات|هجوم|هجمات|قصف|إسقاط|أسقطت|مسيّرة|مسيرات|'
                   'صاروخ|صواريخ|سفينة|قارب|ناقلة|مدمّرة|فرقاطة|قوات|جيش|بحرية|'
                   'عملية عسكرية|اغتيال|اشتباك|اشتباكات|غواصة|طوربيد')
# فاعل أو مكان أجنبي بصيغة الصفة والمدينة: D.FOREIGN مكتوب بصيغة البلد («أمريكا»)
# فمش بيلاقي «الأميركية» ولا «الكاريبي» ولا «بيلجورود». البادئة هنا مسموحة بدون
# شرط نهاية الكلمة، لأن «أميرك» جزء من «الأميركية».
FOREIGN_ACTOR = re.compile(
    '(?<![\w])(?:ال|وال|بال|لل)?(?:أميرك|اميرك|إسرائيل|اسرائيل|روسي|أوكران|اوكران|صيني|تركي|سوداني|ليبي|يمني|سوري|عراقي|فلسطيني|لبناني|'
    'إيراني|فرنسي|بريطاني|ألماني|هندي|باكستاني|ياباني|كوري|كاريبي|أوروبي|الناتو|'
    'بيلجورود|كييف|موسكو|غزة|تل أبيب|بيروت|دمشق|بغداد|طهران|أنقرة|إسطنبول|'
    'صنعاء|الخرطوم|بنغازي|كابول|إسلام آباد|دلهي|بكين|تايبيه|سيول|طوكيو|'
    'برلين|باريس|لندن|مدريد|روما|بروكسل|وارسو|فيينا|بوخارست|بلغراد|أثينا|'
    'واشنطن|نيويورك|لوس أنجلوس|شيكاغو|ميامي|أوتاوا|مكسيكو|بوغوتا|كراكاس|هافانا)'
    '(?:ة|ية|يون|ين|ان|ات|ي)?(?![\w])')
# خبر جوهره مصري: مصري متورط أو بين الضحايا، أو جهة مصرية — يفضل في مكانه
CIVIL_TOLL = D._rx('مدني|مدنيين|مدنية|ضحايا|قتلى|قتيل|قتل|مصرع|جرحى|مصابين|مصاب')


EG_CORE = re.compile('(?:^|[\s،:.\-])(?:مصر|مصري|مصرية|المصري|المصرية|مصريون|مصريين|'
                     'المصريون|المصريين|السيسي|مدبولي|الأزهر)(?:[\s،:.\-]|$)')
_LOCAL_SECS = ('hawadeth', 'mohafazat', 'misr', 'akhbar', 'sihha', 'riyada', 'fan',
               'tarikh', 'teknologia', 'iqtisad', 'taelim', 'sayarat')


def eg_core(title):
    """الخبر جوهره مصري: مصري متورط أو بين الضحايا، أو جهة مصرية، أو مكان مصري."""
    t = str(title or '')
    if not t:
        return False
    if EG_CORE.search(t):
        return True
    try:
        if D.egypt_subject(t):
            return True
        if D.GEO_EG.search(t):
            return True
    except Exception:
        return False
    return False


def foreign_op(title):
    """فعل عسكري/أمني في مكان أجنبي: مكانه عالمي. خبر مصري يفضل زي ما هو."""
    t = str(title or '')
    if not t or not FOREIGN_OP.search(t):
        return False
    if eg_core(t):
        return False
    # فاعل أو مكان أجنبي صريح: بيمنع «قوات الأمن تغلق طريقًا» من إنها تروح عالمي
    if D.FOREIGN.search(t) or FOREIGN_ACTOR.search(t):
        return True
    # ضحايا مدنيين من عمل عسكري خارج مصر = عالمي، حتى لو المصدر حاططه رياضة أو فن
    return bool(CIVIL_TOLL.search(t))


def section_ok(sec, title):
    """هل يحمل العنوان كلمة القسم؟ وعالمي لا يقبل إلا فعلًا خارجيًا."""
    if sec == 'akhbar':
        return True
    if sec == 'alami':
        return bool(D.FOREIGN.search(title or ''))
    rx = SEC_TERM.get(sec)
    if rx is not None and rx.search(title or ''):
        return True
    return sec == 'misr' and bool(D.egypt_subject(title or ''))

# توحيد الأقسام (main 20/12 12:32): التعليم كله في «تعليم»، وبيانات وزارة الخارجية في «سياسة».
# الشرط على العنوان وحده، وممنوع يلمس صف كتبه المحرر أو خبر فيه قتال/ضحايا.
_EDU_RX = re.compile(r'(?:^|[\s«"(\-])(?:التعليم|المدارس|المدرسة|الجامعات|الطلاب|الطالبات|'
                     r'الثانوية|الإعدادية|الابتدائية|امتحانات|الامتحانات|امتحان|كنترول|'
                     r'الفصل الدراسي|المعلمين|المدرسين|هيئة التدريس|التعليم العالي|'
                     r'التربية والتعليم|المناهج|المنهج الدراسي|مصروفات|جامعة)')
_WAR_RX = re.compile(r'(الحوثي|غارة|غارات|قصف|هجوم|مقتل|قتلى|اشتباكات|إرهابي|انفجار|'
                     r'ضحايا|معارك|جيش|مليشيا)')
_FM_RX = re.compile(r'(?:^|[\s«"])(?:وزار[ةه]|وزير|المتحدث\s+باسم|بيان)\s+(?:ال)?خارجية'
                    r'|^الخارجية(?:[\s:،»]|$)')


def sec_unify(sec, title):
    """قسم واحد ثابت للتعليم وبيانات الخارجية. بيرجّع القسم الصح، ومبيلمسش حاجة تانية."""
    _t = str(title or '')
    _s = str(sec or '')
    if not _t:
        return _s
    if _s != 'taelim' and _EDU_RX.search(_t) and not _WAR_RX.search(_t):
        return 'taelim'
    if _s != 'siyasa' and _FM_RX.search(_t):
        return 'siyasa'
    return _s


# عناوين صفحات الأقسام نفسها التي تصل من جوجل كلقطة خبر: ليست أخبارًا
DROP_TITLES = {'حوادث', 'حوادثومخالفات', 'أخبارالحوادثوالقضاء', 'فن', 'فنون', 'محافظات',
               'أخبارالمحافظات', 'ثقافة', 'أخبارفنية'}

# سقف لكل مصدر حتى لا يبتلع مصدر واحد الصفحة، والوكالات تبقى متوازنة
PER_FEED_CAP = 40

# كل المصادر تُقرأ في كل تشغيل، بالتوازي، بمهلة قصيرة ثابتة لكل مصدر (main 18 Dec 19:59).
# لا مصدر يُتخطى لأن غيره كان بطيئًا؛ المصدر البطيء يُقطع عند مهلته ولا يعطّل الباقي.
FEED_TIMEOUT = 10
FEED_WORKERS = 3
# ميزانية معالجة الصفوف بعد وصولها (ليست ميزانية جلب): لا تُستخدم لتخطي مصدر.
WIRE_BUDGET = 900
FEED_FAILURES = {}
# المصادر التي لم تُقرأ: تجاوزتها الميزانية، أو فشلت، أو عادت فارغة.
# حارس السحب الناقص يقرأ هذه القائمة، فمصدر يسقط لا يمر صامتًا.
SKIPPED_FEEDS = []
GN_DROPPED = []  # صفوف وصلت برابط جوجل ولم نُدخلها


def first_sentence(text, limit=210):
    text = (text or '').strip()
    if not text:
        return ''
    cut = text
    for sep in ('\n', '. ', '؟ ', '! '):
        i = text.find(sep)
        if 40 < i < limit:
            cut = text[:i + (1 if sep == '. ' else 0)]
            break
    if len(cut) > limit:
        cut = cut[:limit].rsplit(' ', 1)[0]
    return cut.strip()


# ===== فك إعادة توجيه جوجل نيوز (main 21/12 09:20) =====
# ١٠٠ من ٢٩٢ صف على الواير كان رابطها news.google.com/rss/... — مش صفحة ناشرة،
# فالصف مش قابل للفتح وصورته مش قابلة للسحب. هنا بنفك الرابط وقت السحب ونخزّن
# الرابط النهائي في الواير نفسه؛ ولو مش قابل للاستخراج نعلّم الصف unresolved.
GN_CACHE = os.path.join(ROOT, 'content/url-resolve.json')


def _gn_cache():
    try:
        with open(GN_CACHE, encoding='utf-8') as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _gn_save_cache(cache):
    try:
        tmp = GN_CACHE + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(cache, fh, ensure_ascii=False)
        os.replace(tmp, GN_CACHE)
    except Exception as exc:
        print('url-resolve cache not saved: %r' % (exc,), file=sys.stderr)


def _gn_resolve_one(url):
    import urllib.request as _u
    ua = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0 Safari/537.36')

    def _get(u, data=None, extra=None):
        h = {'User-Agent': ua, 'Accept-Language': 'en-US,en;q=0.9'}
        if extra:
            h.update(extra)
        return _u.urlopen(_u.Request(u, data=data, headers=h), timeout=20).read().decode('utf-8', 'replace')

    m = re.search(r'/articles/([^?]+)', url)
    if not m:
        return None
    aid = m.group(1)
    page = _get(url)
    ts = re.search(r'data-n-a-ts="(\d+)"', page)
    sg = re.search(r'data-n-a-sg="([^"]+)"', page)
    if not (ts and sg):
        return None
    inner = ["garturlreq",
             [["X", "X", ["X", "X"], None, None, 1, 1, "US:en", None, 1,
               None, None, None, None, None, 0, 1],
              "X", "X", 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0],
             aid, int(ts.group(1)), sg.group(1)]
    freq = [[["Fbv4je", json.dumps(inner)]]]
    body = _get('https://news.google.com/_/DotsSplashUi/data/batchexecute',
                data=('f.req=' + urllib.parse.quote(json.dumps(freq, separators=(',', ':')))).encode(),
                extra={'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8'})
    try:
        for row in json.loads(body.split('\n\n', 1)[-1]):
            if isinstance(row, list) and len(row) > 2 and row[1] == 'Fbv4je':
                payload = json.loads(row[2])
                if isinstance(payload, list) and len(payload) > 1 and str(payload[1]).startswith('http'):
                    return payload[1]
    except Exception:
        pass
    for u2 in re.findall(r'https?://[^\s"\\\]]+', body):
        if 'google' not in u2 and 'gstatic' not in u2:
            return u2
    return None


def gn_resolve(links, budget=45):
    """يفك روابط جوجل نيوز دفعة واحدة. يرجع {google_url: final_url or ''}."""
    cache = _gn_cache()
    uniq = list(dict.fromkeys([u for u in links if u and 'news.google.com/rss/articles' in u]))
    out = {u: cache[u] for u in uniq if u in cache}
    todo = [u for u in uniq if u not in cache]
    if todo:
        deadline = time.time() + budget
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = {ex.submit(_gn_resolve_one, u): u for u in todo[:200]}
            for f in as_completed(futs):
                u = futs[f]
                if time.time() > deadline:
                    continue
                try:
                    out[u] = f.result() or ''
                except Exception:
                    out[u] = ''
                cache[u] = out[u]
        _gn_save_cache(cache)
    print('google-news links resolved: %d of %d (cache %d)' % (
        sum(1 for v in out.values() if v), len(out), len(cache)), file=sys.stderr)
    return out


def wait_for_older_harvest():
    """Two harvests must never run at once: wait for any older refresh run to finish."""
    import urllib.request as _u
    rid = os.environ.get('GITHUB_RUN_ID'); repo = os.environ.get('GITHUB_REPOSITORY'); tok = os.environ.get('GITHUB_TOKEN')
    if not (rid and repo and tok):
        # main 24/12 18:30: كود بيقرا من الـAPI وبيفشل بصمت = وهم إنه شغال. كل خروج بيتطبع.
        print('api read skipped: no GITHUB_TOKEN - older-run wait is off in this run', file=sys.stderr)
        return
    try:
        mine = int(rid)
    except Exception:
        print('api read skipped: GITHUB_RUN_ID is not a number (%r)' % (rid,), file=sys.stderr)
        return
    url = 'https://api.github.com/repos/%s/actions/runs?status=in_progress&per_page=50' % repo
    # main 24/12 17:59: ٦٠ ثانية كفاية. النوم ٨ دقايق مستني تشغيل أقدم = الموقع بيقف مستني نفسه.
    for _ in range(4):
        try:
            req = _u.Request(url, headers={'Authorization': 'Bearer ' + tok,
                                           'Accept': 'application/vnd.github+json', 'User-Agent': 'alasrar-wire'})
            data = json.loads(_u.urlopen(req, timeout=15).read().decode('utf-8'))
            older = [r.get('id') for r in data.get('workflow_runs', [])
                     if r.get('name') == 'refresh' and int(r.get('id') or 0) < mine]
        except Exception as _exc:
            print('api read failed: run list (%r) - older-run wait off' % (_exc,), file=sys.stderr)
            return
        if not older:
            return
        print('waiting for older refresh run(s):', older, file=sys.stderr)
        time.sleep(15)
    print('build: older run still live after 60s - going ahead', file=sys.stderr)

def _run_queue_seconds():
    """دقايق الطابور: من إنشاء التشغيل لحد ما الـjob بدأ. الوقت ده بيتحسب هنا
    لأن البناء نفسه مش حاسس بيه (main 24/12 17:59)."""
    import urllib.request as _u
    rid = os.environ.get('GITHUB_RUN_ID'); repo = os.environ.get('GITHUB_REPOSITORY'); tok = os.environ.get('GITHUB_TOKEN')
    if not (rid and repo and tok):
        # «غير مقيس» مش صفر (main 23/12 10:09): من غير توكن الرقم مش موجود، ما نقلش 0.
        print('api read skipped: no GITHUB_TOKEN - queue is unmeasured', file=sys.stderr)
        return None
    try:
        req = _u.Request('https://api.github.com/repos/%s/actions/runs/%s' % (repo, rid),
                         headers={'Authorization': 'Bearer ' + tok,
                                  'Accept': 'application/vnd.github+json', 'User-Agent': 'alasrar-wire'})
        d = json.loads(_u.urlopen(req, timeout=15).read().decode('utf-8'))
        c = datetime.datetime.fromisoformat(str(d['created_at']).replace('Z', '+00:00'))
        # من إنشاء التشغيل لحد ما البناء نفسه بدأ: ده اللي فيه طابور الـjob.
        # run_started_at بيساوي created_at في كل التشغيلات، فمش بيقيس حاجة (main 24/12 18:16).
        return max(0.0, _WALL_T0 - c.timestamp())
    except Exception as _exc:
        print('api read failed: run %s (%r) - queue is unmeasured' % (rid, _exc), file=sys.stderr)
        return None

def _fetch_feed(url):
    """قراءة خلاصة واحدة بمهلة قصيرة. تُعيد (entries, err)."""
    ua = 'Mozilla/5.0' if 'youm7.com' in url else None
    last = ''
    for attempt in (1, 2):
        try:
            # خلاصات اليوم السابع ترفض وكيل الجوال وتعيد خلاصة فارغة
            return (D.rss(url, ua=ua, timeout=FEED_TIMEOUT), '')
        except TypeError:
            try:
                return (D.rss(url, ua=ua), '')
            except Exception as exc:
                last = str(exc)
                break
        except Exception as exc:
            last = str(exc)
            print('feed failed', url, exc, file=sys.stderr)
            if attempt == 1 and ('429' in last or '503' in last):
                # 503 على ٩ مصادر في دورة واحدة = حجب/تحديد معدل مش عطل (main 26/12 11:24)
                time.sleep(30 if '503' in last else 3)
                continue
            break
    return (None, last or 'failed')


def live_wire(now):
    _tw = time.time()
    wait_for_older_harvest()
    _PH['wait'] = time.time() - _tw
    """يسحب المصادر العامة بنفسه: لا يعتمد على أي ملف محلي."""
    items, seen = [], set()
    contrib = {}
    SKIPPED_FEEDS.clear()
    FEED_FAILURES.clear()
    plan = SEC_FEEDS + [(u, n, None) for u, n in FEEDS]
    # كل المصادر في تشغيل واحد، بالتوازي: مصدر بطيء لا يمنع قراءة غيره
    fetched = {}
    _tf = time.time()
    with ThreadPoolExecutor(max_workers=FEED_WORKERS) as ex:
        futs = {ex.submit(_fetch_feed, u): i for i, (u, _n, _f) in enumerate(plan)}
        for fut in as_completed(futs):
            i = futs[fut]
            try:
                fetched[i] = fut.result()
            except Exception as exc:
                fetched[i] = (None, str(exc))
    _PH['feeds'] = time.time() - _tf
    started = time.time()
    for i, (url, name, force) in enumerate(plan):
        if time.time() - started > WIRE_BUDGET:
            if name not in SKIPPED_FEEDS:
                SKIPPED_FEEDS.append(name)
            continue
        entries, err = fetched.get(i, (None, 'not fetched'))
        if not entries:
            # فشل حقيقي (429 أو مهلة أو خلاصة فارغة): يُسجَّل بسببه ويُعاد في التشغيل التالي
            FEED_FAILURES[name] = err or 'empty'
            if name not in SKIPPED_FEEDS:
                SKIPPED_FEEDS.append(name)
            continue
        capk = name if force is None else name + '/' + force
        for en in entries:
            if contrib.get(capk, 0) >= PER_FEED_CAP:
                break
            if (now - en['dt']).total_seconds() > 48 * 3600:
                continue
            # صفحات الأقسام والأرشيف التي قد تصل من جوجل كلقطة خبر: ليست أخبارًا
            if re.search(r'(?:^|\s)(الصفحة|الدفعة|أرشيف|ارشيف)\s*[٠-٩0-9]+', en['title']):
                continue
            # عناوين جوجل تنتهي باسم الموقع بعد شرطة: نزيلها
            t = en['title']
            for suf in (' - ' + name, ' | ' + name, ' – ' + name):
                if t.endswith(suf):
                    t = t[:-len(suf)].strip()
            # لاحقة بوابة/موقع قبل اسم المصدر: « - بوابة الشروق»
            t = re.sub(r'\s*[-–|]\s*(?:بوابة|موقع|صحيفة|جريدة)\s+[^-–|]{2,25}$', '', t).strip()
            t = clean_headline(t, name)
            en['title'] = t
            if re.sub(r'\W+', '', t) in DROP_TITLES:
                continue
            if force and force in SEC_TERM and not SEC_TERM[force].search(t):
                continue
            contrib[capk] = contrib.get(capk, 0) + 1
            key = re.sub(r'\W+', '', en['title'])[:60]
            if key in seen:
                continue
            seen.add(key)
            sec = force or D.classify(en['title'], en['desc'], en['cat'])
            if force is None and not section_ok(sec, en['title']):
                sec = 'akhbar'
            # عمل عسكري خارجي في قسم محلي = عالمي (main 20/12 09:23)
            if sec in _LOCAL_SECS and foreign_op(en['title']):
                sec = 'alami'
            # الخارجي الذي لم ينتمِ لقسم آخر يذهب إلى عالمي، لا إلى الأخبار العامة
            if sec == 'akhbar' and D.FOREIGN.search(en['title'] or '') and not eg_core(en['title']):
                sec = 'alami'
            # عنوان فيه كلمة فن حقيقية لا يبقى في «أخبار» العامة (main 17 Dec 01:46)
            if sec == 'akhbar' and SEC_TERM.get('fan') is not None and SEC_TERM['fan'].search(en['title'] or ''):
                sec = 'fan'
            sec = sec_unify(sec, en['title'])
            full = en.get('body') or ''
            if len(full) < 250:
                full = en['desc'] if len(en['desc']) > len(full) else full
            paras = [p.strip() for p in re.split(r'(?<=[.؟!])\s+', full) if len(p.strip()) > 40]
            gn = 'news.google.com/rss/articles' in (en['link'] or '')
            # رابط جوجل ليس صفحة ناشرة. نُبقيه الآن موسومًا حتى تجهز خلاصات
            # مباشرة لكل قسم، ونسجّل عدده لنعرف حجم المشكلة في كل بناء.
            if gn:
                GN_DROPPED.append(sec)
            items.append({'id': 'l' + hashlib.sha1(en['link'].encode()).hexdigest()[:8],
                          'gn_unresolved': gn,
                          'kind': 'text', 'section': sec, 'headline': en['title'],
                          'standfirst': first_sentence(en['desc']),
                          'source_name': name, 'source_url': en['link'], 'dt': en['dt'],
                          'body': paras[:40], 'body_chars': len(full), 'sources': [],
                          'video_id': None, 'image': en.get('img') or ''})
    _gn_links = [it['source_url'] for it in items if it.get('gn_unresolved')]
    if _gn_links:
        _gn_map = gn_resolve(_gn_links)
        for _it in items:
            if not _it.get('gn_unresolved'):
                continue
            _fin = _gn_map.get(_it['source_url']) or ''
            if _fin:
                _it['source_url'] = _fin
                _it['gn_unresolved'] = False
                _it['url_resolved'] = True
        _left = sum(1 for _it in items if _it.get('gn_unresolved'))
        print('google-news rows: %d unresolved of %d pulled' % (_left, len(_gn_links)), file=sys.stderr)
    print('feed contribution:', ', '.join('%s=%d' % kv for kv in sorted(contrib.items(), key=lambda kv: -kv[1])), file=sys.stderr)
    if FEED_FAILURES:
        print('feeds failed (will retry next run):',
              ', '.join('%s=%s' % kv for kv in sorted(FEED_FAILURES.items())), file=sys.stderr)
    print('feeds read: %d of %d' % (len(plan) - len(SKIPPED_FEEDS), len(plan)), file=sys.stderr)
    if SKIPPED_FEEDS:
        print('feeds skipped (%ds budget or failed):' % WIRE_BUDGET, ', '.join(SKIPPED_FEEDS), file=sys.stderr)
    if GN_DROPPED:
        from collections import Counter as _C
        print('google-news rows dropped:', dict(_C(GN_DROPPED)), file=sys.stderr)
    return items


IMG_CACHE = os.path.join(ROOT, 'content/images.json')
BAD_HINTS = ('1x1', 'blank', 'placeholder', 'default', 'logo', 'spacer', 'grey', 'gray', 'transparent')


def img_dims(b):
    if b[:8] == b'\x89PNG\r\n\x1a\n':
        return int.from_bytes(b[16:20], 'big'), int.from_bytes(b[20:24], 'big')
    if b[:2] == b'\xff\xd8':
        i = 2
        while i < len(b) - 9:
            if b[i] != 0xFF:
                i += 1
                continue
            m = b[i + 1]
            if m in (0xC0, 0xC1, 0xC2, 0xC3):
                return int.from_bytes(b[i + 7:i + 9], 'big'), int.from_bytes(b[i + 5:i + 7], 'big')
            if m in (0xD8, 0xD9):
                i += 2
                continue
            i += 2 + int.from_bytes(b[i + 2:i + 4], 'big')
    return 0, 0


def good_image(url):
    """صورة تصلح للنشر: ليست صغيرة ولا شبحًا رماديًا."""
    if not url or any(h in url.lower() for h in BAD_HINTS):
        return ''
    try:
        b = D.fetch(url, timeout=12)
    except Exception:
        return ''
    if len(b) < 6000:
        return ''
    w, h = img_dims(b[:200000])
    if w and h and (w < 200 or h < 130):
        return ''
    return url


def load_cache():
    try:
        return json.load(open(IMG_CACHE, encoding='utf-8'))
    except Exception:
        return {}


def enrich_images(items, cache, page_budget=6, img_budget=20):
    """نقرأ og:image لما لا صورة له، ونتحقق من كل صورة مرة واحدة، والنتيجة تُحفظ."""
    for it in items:
        if it.get('image'):
            k = 'i:' + it['image']
            if k in cache:
                it['image'] = cache[k]
            elif img_budget > 0:
                img_budget -= 1
                cache[k] = good_image(it['image'])
                it['image'] = cache[k]
            continue
        u = it.get('source_url') or ''
        if not u:
            continue
        if 'p:' + u in cache:
            it['image'] = cache['p:' + u] or ''
            continue
        if page_budget <= 0:
            continue
        page_budget -= 1
        img = ''
        try:
            page = D.fetch(u, timeout=15).decode('utf-8', 'replace')
            m = (re.search(r'property=["\']og:image["\'][^>]*content=["\']([^"\']+)', page)
                 or re.search(r'content=["\']([^"\']+)["\'][^>]*property=["\']og:image', page))
            if m:
                img = urllib.parse.urljoin(u, html.unescape(m.group(1)).strip())
        except Exception:
            pass
        cache['p:' + u] = good_image(img) if img else ''
        it['image'] = cache['p:' + u]
    return cache


def build_items():
    src, wire = wire_file()
    if not wire:
        print('no local wire: fetching live feeds', file=sys.stderr)
        wire = live_wire(NOW)
        src = 'live'
    items = []
    for w in wire:
        sec = SEC_SLUG.get(w.get('section', ''), '') or (w.get('section') if w.get('section') in SEC_NAME else '')
        if not sec:
            continue
        dt = w['dt'] if isinstance(w.get('dt'), datetime.datetime) else D.pub_dt(w.get('published_at'))
        if dt is None:
            continue
        items.append({'id': w.get('id') or 'w' + str(len(items)), 'kind': 'text', 'section': sec,
                      'headline': w['headline'].strip(), 'standfirst': (w.get('standfirst') or '').strip(),
                      'source_name': w.get('source_name') or 'المصدر', 'source_url': w['source_url'],
                      'dt': dt, 'time_real': True, 'body': w.get('body') or [], 'body_chars': w.get('body_chars', 0),
                      'sources': [], 'video_id': None, 'image': w.get('image') or ''})
    vids = curated.get('videos', {})
    try:
        feed = D.fetch('https://www.youtube.com/feeds/videos.xml?channel_id=' + D.YT_CHANNEL).decode('utf-8', 'replace')
    except Exception:
        feed = ''
    for ent in re.findall(r'<entry>(.*?)</entry>', feed, re.S):
        vid = re.search(r'<yt:videoId>(.*?)</yt:videoId>', ent).group(1)
        title = re.search(r'<title>(.*?)</title>', ent, re.S).group(1).strip()
        pub = re.search(r'<published>(.*?)</published>', ent).group(1)
        vw = re.search(r'views="(\d+)"', ent)
        desc = re.search(r'<media:description>(.*?)</media:description>', ent, re.S)
        desc = desc.group(1) if desc else ''
        c = vids.get(vid, {})
        _pdt = D.pub_dt(pub)
        dt = _pdt or NOW
        items.append({'id': vid, 'kind': 'video', 'time_real': bool(_pdt), 'section': c.get('section') or 'alami', 'own': True,
                      'headline': c.get('headline') or title, 'standfirst': c.get('standfirst', ''),
                      'source_name': 'قناة الأسرار', 'source_url': 'https://www.youtube.com/watch?v=' + vid,
                      'dt': dt, 'body': D.clean_paras(desc), 'sources': D.urls_in(desc), 'video_id': vid,
                      'views': int(vw.group(1)) if vw else None,
                      'yt_title': title})
    # خبر واحد لكل حدث: ندمج تغطية مصدرين في مادة واحدة تحمل المصدرين، ثم نرتب بالوقت
    out = []
    for it in sorted(items, key=lambda x: x['dt'], reverse=True):
        it['src_all'] = [{'name': it['source_name'], 'url': it['source_url']}]
        it['src_blocks'] = [{'name': it['source_name'], 'url': it['source_url'], 'paras': it.get('body') or []}]
        words = event_words(it['headline'])
        twin = None
        for prev in out:
            if not words or not prev.get('_w'):
                continue
            overlap = len(words & prev['_w']) / min(len(words), len(prev['_w']))
            if overlap >= 0.5:
                twin = prev
                break
        if twin is not None:
            if all(x['url'] != it['source_url'] for x in twin['src_all']):
                twin['src_all'].append({'name': it['source_name'], 'url': it['source_url']})
                twin['src_blocks'].append({'name': it['source_name'], 'url': it['source_url'],
                                           'paras': it.get('body') or []})
            if it['source_url'] not in twin['sources'] and it['source_url'] != twin['source_url']:
                twin['sources'].append(it['source_url'])
            continue
        it['_w'] = words
        # (main 28/12 11:07) السلَغ الجديد lowercase دايمًا. الصفحات القديمة اللي سلَغها
        # فيه حروف كابيتال بتفضل زي ما هي — كسر لينك منشور أسوأ من حرف كبير.
        it['slug'] = D.slug(it['headline'], it['id'][-4:].lower()).lower()
        out.append(it)
    for it in out:
        it.pop('_w', None)
        # مصدر واحد قد ينشر الخبر نفسه مرتين: نجمع فقراته في كتلة واحدة باسمه
        merged_blocks = []
        index = {}
        for blk in it.get('src_blocks') or []:
            key = blk['name']
            if key in index:
                index[key]['paras'] = index[key]['paras'] + [x for x in blk['paras'] if x not in index[key]['paras']]
            else:
                copy = {'name': blk['name'], 'url': blk['url'], 'paras': list(blk['paras'])}
                index[key] = copy
                merged_blocks.append(copy)
        if merged_blocks:
            it['src_blocks'] = merged_blocks
    return out


STOP = set('في من على الى عن ان ان مع هذا هذه التي الذي بعد قبل بين خلال حول ضد عند قد لم لن ما لا هو هي كما او و ثم كل بعض ايها اي هؤلاء الذي التي هناك هنا الان اليوم امس غدا'.split())


def event_words(title):
    t = re.sub(r'[\u064B-\u0652\u0640]', '', title or '')
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه'), ('ؤ', 'و'), ('ئ', 'ي')):
        t = t.replace(a, b)
    t = re.sub(r'[^\w\s]', ' ', t)
    return {w for w in t.split() if len(w) > 2 and w not in STOP}


def egypt_items(items):
    """مصدر واحد للحقيقة: الخبر الذي تكون مصر موضوعه، أيًا كان قسمه التحريري، عدا الرياضة."""
    return [i for i in items if i['section'] != 'riyada'
            and (i['section'] == 'misr' or D.egypt_subject(i['headline']))]


# عناوين تحتاج توضيحًا لأنّ الاسم وحده يلتبس: محمد صلاح لاعب طرابزون ليس محمد صلاح لاعب ليفربول
HEADLINE_FIX = [
    ('https://www.cairo24.com/2545219',
     'إصابة محمد صلاح لاعب طرابزون.. الفريق يفقد نصف قوته الهجومية قبل مواجهة فنربخشة'),
    ('https://www.skynewsarabia.com/sport/1910658',
     'طرابزون سبور يكشف تفاصيل إصابة لاعبه المصري محمد صلاح'),
]


def fix_headlines(items):
    for it in items:
        for prefix, headline in HEADLINE_FIX:
            if (it.get('source_url') or '').startswith(prefix):
                it['headline'] = headline


def archive_path():
    """ملف أرشيف الأخبار: يُقرأ أي ملف content/*archive*.json موجود، ويُكتب في نفس الملف."""
    found = sorted(glob.glob(os.path.join(ROOT, 'content', '*archive*.json')))
    return found[0] if found else os.path.join(ROOT, 'content', 'archive.json')


ARCHIVE = archive_path()
EXCLUDE_HEADLINES = (
    # موجز بلا نص ومصدره غير مقروء، والعنوان يلتبس فيه اسم صلاح: لا ننشره
    'وتطورات إصابة صلاح',
    # تكرار لخبر أبل نفسه: الصفحة المعتمدة نقص-المهندسين-يهدد (181b)
    'نقص المهندسين في الهند يهدد خطة أبل',
)

# إلغاء نشر: صفحات يقرر المالك سحبها من الموقع. لا تُبنى ولا تُعرض ولا يُكتب لها تحويل.
UNPUBLISH = set()


UNPUBLISH_TARGETS = {}


def _norm_slug(s):
    """مفتاح موحّد: بعض المدخلات متخزّنة كمسار /news/<slug>/ فما كانتش تطابق السلَغ المجرّد."""
    s = str(s or '').strip().strip('/')
    if s.startswith('news/'):
        s = s[5:]
    return s.strip('/')


_SLUG_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]{1,120}$')


def _slug_ok(s):
    """سلَغ يصلح يكون URL. main 26/12 17:07: سلَغ فيه حروف عربية أو مسافة أو / مش
    صفحة على الموقع أصلًا — الصفحة دي تتشال لوحدها بسطر واضح والبناء يكمل.
    الحروف الكبيرة مسموحة لأن صفحات منشورة بالفعل شايلاها."""
    return bool(_SLUG_RE.match(s or ''))


def _load_retract():
    """سحب سريع للديسك: كل ملف في content/retract/ فيه {"slug","reason"} أو قائمة منهم.

    unpublish.json بقى ٥.٥ كيلو ومحرر جيت هاب مش بيفعّل الكوميت عليه، والسحب بيحصل
    في وقت حرج (خبر غلط على الحية) — فملف صغير في المجلد ده بيتدمج وقت البناء
    (main 22/12 1:31)."""
    d = os.path.join(ROOT, 'content', 'retract')
    try:
        names = sorted(n for n in os.listdir(d) if n.endswith('.json'))
    except OSError:
        names = []
    out = {}
    for n in names:
        try:
            data = json.load(open(os.path.join(d, n), encoding='utf-8'))
        except Exception as exc:
            print('retract: SKIPPED %s (%r)' % (n, exc), file=sys.stderr)
            continue
        rows = data if isinstance(data, list) else [data]
        for x in rows:
            if not isinstance(x, dict):
                continue
            s = _norm_slug(str(x.get('slug') or '').strip())
            if s:
                out[s] = str(x.get('reason') or '').strip()
                # redirect_to في ملف السحب كان بيتجاهَل (main 24/12 16:56): الملف بيتقرا
                # هنا بس، والتحويل بيتقرا من UNPUBLISH_TARGETS اللي بيتعبّى من unpublish.json
                # وحده — فكل سحب من content/retract كان بيطلع 404 حتى لو فيه redirect_to.
                _tg = str(x.get('redirect_to') or '').strip()
                if _tg:
                    UNPUBLISH_TARGETS[s] = _tg
    print('retract: %d file(s), %d slug(s) from content/retract' % (len(names), len(out)),
          file=sys.stderr)
    return out


def _alias_map():
    """سلَغ قديم → سلَغ حي: من slug-aliases.json + من أي redirect_to في ملفات السحب.

    main 26/12 15:44: أي redirect_to في content/retract يتكتب alias أوتوماتيك وقت البناء.
    خطوة يدوية بتتنسى، والنسيان هنا = سلَغ قديم يتعاد استخدامه بصفحة تانية (هرمز).
    """
    out = {}
    try:
        out.update(json.load(open(os.path.join(ROOT, 'content/slug-aliases.json'), encoding='utf-8')) or {})
    except Exception:
        pass
    try:
        for _s, _t in (UNPUBLISH_TARGETS or {}).items():
            _n = str(_t or '').strip().strip('/')
            if _n.startswith('news/'):
                _n = _n[len('news/'):]
            _n = _n.strip('/')
            if _s and _n and _n != _s:
                out.setdefault(str(_s).strip().strip('/'), _n)
    except Exception:
        pass
    return out



_REDIR_DISK = None
_ALIAS_ALL = None
SLUG_RESCUE = {}


def redirect_map_from_disk():
    """سلَغ صفحة ريدايركت على القرص → السلَغ الحيّ اللي بتشاور عليه.
    الريدايركت بيتولّد من أكتر من مسار في البناء (الأرشيف، التطابق التلقائي،
    slug-aliases). قراءة الصفحات اللي على القرص بتجمعهم كلهم في خريطة واحدة، فأي مسار
    بيكتب ريدايركت بيوصل هنا تلقائيًا من غير ما نضيفه في مكان تاني."""
    global _REDIR_DISK
    if _REDIR_DISK is not None:
        return _REDIR_DISK
    _m = {}
    try:
        _d = os.path.join(DIST, 'news')
        for _n in sorted(os.listdir(_d)):
            try:
                with open(os.path.join(_d, _n, 'index.html'), encoding='utf-8') as _fh:
                    _head = _fh.read(900)
            except OSError:
                continue
            if 'http-equiv="refresh"' not in _head:
                continue
            _mt = re.search(r'url=/news/([^/"\'>\s]+)/', _head)
            if _mt and _mt.group(1) != _n:
                _m[_n] = _mt.group(1)
    except OSError as _exc:
        print('redirect map from disk failed: %r' % (_exc,), file=sys.stderr)
    _REDIR_DISK = _m
    return _m


def all_slug_aliases():
    """خريطة سلَغ قديم → سلَغ حيّ من كل المصادر: slug-aliases.json، ريدايركت على
    القرص، وslugs_seen في الأرشيف. مصدر واحد للريدايركت ونقل الصفوف مع بعض."""
    global _ALIAS_ALL
    if _ALIAS_ALL is not None:
        return _ALIAS_ALL
    _m = {}
    try:
        _m.update({str(k): str(v) for k, v in (_alias_map() or {}).items()
                   if k and v and str(k) != str(v)})
    except Exception as _exc:
        print('slug aliases json failed: %r' % (_exc,), file=sys.stderr)
    try:
        _m.update(redirect_map_from_disk() or {})
    except Exception as _exc:
        print('slug aliases disk failed: %r' % (_exc,), file=sys.stderr)
    try:
        _seen = 0
        for _sid, _rec in (load_archive() or {}).items():
            _live = str((_rec or {}).get('slug') or '').strip()
            if not _live:
                continue
            for _old in ((_rec or {}).get('slugs_seen') or []):
                _old = str(_old or '').strip()
                if _old and _old != _live and _old not in _m:
                    _m[_old] = _live
                    _seen += 1
        if _seen:
            print('slug aliases from the archive: %d' % _seen, file=sys.stderr)
    except Exception as _exc:
        print('slug aliases archive failed: %r' % (_exc,), file=sys.stderr)
    _ALIAS_ALL = _m
    return _m


_SLUG_HEAD_CACHE = None
SLUG_ALIAS_REFUSED = [0]
SLUG_PIN_KEPT = [0]
_PIN_ED_CACHE = None


def _pinned_ed_slugs():
    """سلَغ عليه صف محرر مكتوب `authored` وبمتن معتبر: ده صفحته هو، مش سلَغ قديم
    يتحوّل لغيره. (main 2/1 08:22) التحويلة اللي البناء بيكتبها على القرص بترجع
    مدخل في نفس الدورة، والـalias بينقل صف المحرر على صفحة تانية: ملف البناء بيكتبه
    هو مدخل مش نتيجة."""
    global _PIN_ED_CACHE
    if _PIN_ED_CACHE is not None:
        return _PIN_ED_CACHE
    out = set()
    n = 0
    files = [os.path.join(ROOT, 'content', 'editorial.json')]
    try:
        _ed = os.path.join(ROOT, 'content', 'ed')
        files += sorted(os.path.join(_ed, _nm) for _nm in os.listdir(_ed) if _nm.endswith('.json'))
    except OSError:
        pass
    for _fp in files:
        try:
            _d = json.load(open(_fp, encoding='utf-8'))
        except Exception:
            continue
        n += 1
        for _r in ((_d.get('entries') or _d.get('rows') or []) if isinstance(_d, dict) else []):
            if not isinstance(_r, dict):
                continue
            _sl = str(_r.get('slug') or '').strip()
            if not _sl:
                continue
            _au = str(_r.get('authored')).strip().lower() if _r.get('authored') is not None else ''
            if _au in ('', 'false', '0', 'no', 'none'):
                continue
            _b = _r.get('body') or []
            if isinstance(_b, str):
                _b = _b.split('\n')
            if len([_x for _x in _b if str(_x).strip()]) >= 5:
                out.add(_sl)
    _PIN_ED_CACHE = out
    print('ed pins: %d authored slug(s) keep their own page · scanned %d part file(s)'
          % (len(out), n), file=sys.stderr)
    return out


def _slug_owner_headline(slug):
    """عنوان الخبر اللي بيملك السلَغ ده، من المتجر. '' يعني مش معروف."""
    _s = str(slug or '').strip()
    if not _s:
        return ''
    global _SLUG_HEAD_CACHE
    try:
        if _SLUG_HEAD_CACHE is None:
            _SLUG_HEAD_CACHE = {}
            for _k, _v in (slug_store().get('stories') or {}).items():
                if isinstance(_v, dict) and _v.get('slug'):
                    _sl = str(_v['slug'])
                    if _sl and _sl not in _SLUG_HEAD_CACHE:
                        _SLUG_HEAD_CACHE[_sl] = str(_v.get('first_headline') or '')
        return _SLUG_HEAD_CACHE.get(_s, '')
    except Exception:
        return ''


def _live_slug(slug, aliases=None):
    """السلَغ الحيّ لسلَغ قديم، بفك السلاسل (قديم → قديم → حيّ).
    (main 2/1 07:10) تحويلة بتغيّر الخبر كذبة: كل خطوة لازم تكون لنفس الخبر،
    وإلا بنقف عند السلَغ الحالي. اللي ما نقدرش نحكم عليه بيكتب step note ويكمّل."""
    _s = str(slug or '').strip()
    _m = aliases if aliases is not None else all_slug_aliases()
    _guard = 0
    while _s and _m and _s in _m and _m[_s] and str(_m[_s]) != _s and _guard < 6:
        _nx = str(_m[_s]).strip()
        if _s in _pinned_ed_slugs():
            print('step note: pin kept %s (authored ed row with its own body) instead of -> %s'
                  % (_s[-26:], _nx[-26:]), file=sys.stderr)
            SLUG_PIN_KEPT[0] += 1
            break
        _ho = _slug_owner_headline(_s)
        _hn = _slug_owner_headline(_nx)
        if _ho and _hn and not _same_story(_ho, _hn):
            print('step note: redirect refused %s -> %s (different story)'
                  % (_s[-26:], _nx[-26:]), file=sys.stderr)
            SLUG_ALIAS_REFUSED[0] += 1
            break
        _s = _nx
        _guard += 1
    return _s

def _load_unpublish():
    p = os.path.join(ROOT, 'content', 'unpublish.json')
    try:
        d = json.load(open(p, encoding='utf-8'))
    except Exception:
        return set()
    rows = d.get('slugs') if isinstance(d, dict) else d
    out = set()
    for x in rows or []:
        s = _norm_slug(str((x.get('slug') if isinstance(x, dict) else x) or '').strip())
        if s:
            out.add(s)
            if isinstance(x, dict):
                _t = str(x.get('redirect_to') or '').strip()
                if _t:
                    UNPUBLISH_TARGETS[s] = _t
    # سحب الديسك السريع: ملف صغير في content/retract بيتدمج هنا
    out |= set(_load_retract())
    return out


UNPUBLISH = _load_unpublish()

# لاحقات أسماء المواقع والأقسام التي تصل ملتصقة بآخر العنوان من خلاصات جوجل.
# لا نقصّ أي شرطة عشوائية: العنوان قد يحمل شرطة أصلية («الأميركي - الصيني»).
OUTLET_TAIL = {
    'يلاكورة', 'Masrawy', 'وكالة الأنباء السعودية', 'ضفة ثالثة', 'بريد اندبندنت',
    'فيديو', 'صور', 'مقال في الغارديان',
}


def clean_headline(h, source_name=''):
    """نزيل اسم الموقع الملتصق بآخر العنوان فقط، ولا نمسّ بقية النص."""
    h = (h or '').strip()
    for _ in range(2):
        m = re.search(r'\s+[-–|]\s+(.{2,45})$', h)
        if not m:
            break
        tail = m.group(1).strip()
        if tail in OUTLET_TAIL or (source_name and tail == source_name.strip()):
            h = h[:m.start()].strip()
        else:
            break
    return h


def headline_fixes():
    """(main 2/1 13:10) تصحيحات عنوان الواير لما عنوان المصدر يخالف متنه.
    كل مدخل لازم معاه نص الجملة من البيان وسبب التصحيح. الملف مش مفتوح على مصراعيه:
    لو عدّى ٢٠ مدخل، المشكلة في المصدر مش في العنوان، والقرار إسقاطه أو تنزيله."""
    try:
        d = json.load(open(os.path.join(ROOT, 'content', 'headline-fixes.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    out = {}
    for k, v in ((d or {}).get('fixes') or {}).items():
        if isinstance(v, dict) and str(v.get('headline') or '').strip() and str(v.get('evidence') or '').strip():
            out[str(k).strip()] = v
    if len(out) > 20:
        print('headline fixes: %d entries (>20) - the source is the problem, not the headline'
              % len(out), file=sys.stderr)
    return out


HEADLINE_FIXES = headline_fixes()


def wire_headline(rec):
    """عنوان الصف للعرض: clean_headline، وبعده تصحيح مسجّل بدليله لو رابط المصدر عنده تصحيح."""
    rec = rec or {}
    h = clean_headline(rec.get('headline') or '', rec.get('source_name') or '')
    fx = HEADLINE_FIXES.get(str(rec.get('source_url') or '').strip())
    if fx:
        return str(fx.get('headline') or h).strip() or h
    return h


ARCHIVE_GZ = ARCHIVE + '.gz'
ARCHIVE_LIMIT_MB = 80


def load_archive():
    # The workflow publishes the gzip archive to Git. The raw working copy
    # can be a tracked legacy snapshot and must not hide the persisted record.
    try:
        import gzip
        with gzip.open(ARCHIVE_GZ, 'rt', encoding='utf-8') as fh:
            d = json.load(fh)
        if isinstance(d.get('stories'), dict):
            return d['stories']
    except (OSError, ValueError, AttributeError, EOFError):
        pass
    try:
        with open(ARCHIVE, encoding='utf-8') as fh:
            d = json.load(fh)
        return d.get('stories') or {}
    except (OSError, ValueError, AttributeError):
        return {}


def save_archive(stories):
    os.makedirs(os.path.dirname(ARCHIVE), exist_ok=True)
    tmp = ARCHIVE + '.tmp'
    json.dump({'stories': stories}, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, sort_keys=True)
    os.replace(tmp, ARCHIVE)
    try:
        import gzip
        payload = json.dumps({'stories': stories}, ensure_ascii=False, sort_keys=True).encode('utf-8')
        with open(ARCHIVE_GZ, 'wb') as raw:
            with gzip.GzipFile(fileobj=raw, mode='wb', mtime=0) as gz:
                gz.write(payload)
    except Exception as exc:
        print('archive gzip failed: ' + str(exc), file=sys.stderr)
    _archive_size_guard()


def _archive_size_guard():
    for _p in (ARCHIVE, ARCHIVE_GZ):
        try:
            mb = os.path.getsize(_p) / (1024.0 * 1024.0)
        except Exception:
            continue
        if mb > ARCHIVE_LIMIT_MB:
            print('ARCHIVE TOO LARGE: ' + os.path.basename(_p) + ' is ' + ('%.1f' % mb)
                  + ' MB (limit ' + str(ARCHIVE_LIMIT_MB) + ' MB, GitHub rejects over 100 MB)',
                  file=sys.stderr)
            raise SystemExit(3)
        print('archive ' + os.path.basename(_p) + ': ' + ('%.1f' % mb) + ' MB', file=sys.stderr)


def _norm_headline(s):
    return re.sub(r'[^\w\u0600-\u06FF]+', ' ', s or '').strip().lower()


def _slug_suffix(s):
    return hashlib.sha1(_norm_headline(s).encode('utf-8')).hexdigest()[:4]


def _parse_publication_time(value):
    if isinstance(value, str) and value:
        try:
            value = datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
        except ValueError:
            return None
    if isinstance(value, datetime.datetime) and value.tzinfo is not None:
        return value.astimezone(D.TZ)
    return None


def _row_time(e):
    """وقت الخبر من صفّ الطبعة نفسه (main 26/12 19:11): الساعة اللي تحت العنوان وعد
    للقارئ بقدم الخبر، فلازم تبقى وقت إنشاء الخبر مش وقت البناء. الترتيب: dt الصف →
    published_at → updated_at → generated_at بتاع ملف الطبعة. مفيش حاجة = None."""
    for _k in ('dt', 'published_at', 'updated_at'):
        _t = _parse_publication_time(e.get(_k))
        if _t is not None:
            return _t
    return _parse_publication_time(e.get('_pgen'))


def _publication_time(row):
    # An archived legacy dt or a build-time fallback is not evidence of publication.
    if 'published_at' in row:
        return _parse_publication_time(row['published_at'])
    return _parse_publication_time(row.get('dt')) if row.get('time_real') is True else None


def _publication_iso(row):
    dt = _publication_time(row)
    return iso(dt) if dt is not None else None


def _wire_publication_fields(row):
    dt = _publication_iso(row)
    fields = {'dt': dt, 'published_at': dt, 'time_status': 'verified' if dt else 'unknown'}
    if not dt:
        fields['time_label'] = 'غير معلوم'
    return fields


def refresh_archive_bodies(items):
    """الأرشيف يُكتب قبل تطبيق الطبعة فيحمل نصّ الموجة. بعد التطبيق نُثبّت نصّنا في السجل،
    وإلا عادت الصفحة إلى نصّ الموجة (وباسم مصدره) حين يخرج الخبر من الطبعة."""
    try:
        stories = load_archive()
    except Exception:
        return 0
    by_slug = {}
    for _sid, _rec in stories.items():
        _s = _rec.get('slug')
        if _s and _s not in by_slug:
            by_slug[_s] = (_sid, _rec)
    n = 0
    for it in items:
        _b = list(it.get('ed_body') or [])
        if not _b:
            continue
        _hit = by_slug.get(it.get('slug') or '')
        if not _hit:
            # خانة كتبها المحرر لخبر لم يدخل الموجة ولا الأرشيف: تُثبَّت في الأرشيف
            # وإلا اختفت صفحتها مع أول طبعة تالية تستبدل content/editorial.json
            if not it.get('authored'):
                continue
            _sid = 'a' + hashlib.sha1((it.get('slug') or '').encode('utf-8')).hexdigest()[:8]
            _rec = {'id': _sid, 'slug': it.get('slug'), 'slugs_seen': [it.get('slug')],
                    'section': it.get('section') or 'akhbar',
                    'headline': it.get('headline') or '',
                    'standfirst': it.get('standfirst') or '',
                    'dt': iso(it.get('dt') or NOW), 'published_at': _publication_iso(it),
                    'source_name': '', 'source_url': '',
                    'body': _b[:40], 'body_chars': sum(len(x) for x in _b),
                    'sources': [], 'image': it.get('image') or '',
                    'kind': it.get('kind') or 'text', 'video_id': it.get('video_id'),
                    'src_blocks': [], 'src_all': []}
            stories[_sid] = _rec
            by_slug[it.get('slug')] = (_sid, _rec)
            n += 1
            continue
        _sid, _rec = _hit
        _pub = _publication_iso(it)
        if _pub and not _parse_publication_time(_rec.get('published_at')):
            _rec['published_at'] = _pub
            n += 1
        _old = list(_rec.get('body') or [])
        if _b == _old:
            continue
        if len(_b) >= len(_old):
            _rec['body'] = _b[:40]
            _rec['body_chars'] = sum(len(x) for x in _rec['body'])
            if it.get('headline'):
                _rec['headline'] = it['headline']
            if it.get('standfirst'):
                _rec['standfirst'] = it['standfirst']
            stories[_sid] = _rec
            n += 1
    if n:
        save_archive(stories)
    return n



# ===== (main 31/12 12:14) تثبيت السلَغ: مصدر واحد للبناء والواير =====
# السلَغ يتقفل أول مرة يتولّد فيها. بعد كده البناء بيقراه من content/slugs.json ومستحيل
# يغيّره، مهما اتغيّر العنوان أو أعاد الواير إصدار الخبر بمفتاح تاني. وكل سلَغ قديم
# بيتسجّل في redirects → السلَغ الحالي، فاللينك اللي اتعرض للجمهور مرة مايموتش.
SLUGS_JSON = os.path.join(ROOT, 'content/slugs.json')
SLUG_LOCK = {'reused': 0, 'new': 0, 'changed': 0, 'keysplit': 0, 'nohead': 0, 'healed': 0, 'realigned': 0,
              'new_names': [], 'reused_names': [], 'changed_names': []}
_SLUG_STORE = None


def load_slugs():
    try:
        d = json.load(open(SLUGS_JSON, encoding='utf-8'))
        if isinstance(d, dict):
            d.setdefault('stories', {})
            d.setdefault('redirects', {})
            return d
    except (OSError, ValueError):
        pass
    return {'stories': {}, 'redirects': {}}


def save_slugs(d):
    os.makedirs(os.path.dirname(SLUGS_JSON), exist_ok=True)
    tmp = SLUGS_JSON + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(d, fh, ensure_ascii=False, sort_keys=True, indent=1)
    os.replace(tmp, SLUGS_JSON)


def slug_store():
    global _SLUG_STORE
    if _SLUG_STORE is None:
        _SLUG_STORE = load_slugs()
    return _SLUG_STORE


def _slug_key(it):
    """المفتاح اللي بنقفل عليه: لينك المصدر المطبَّع، وإلا أول عنوان اتشاف للخبر.
    (main 31/12 12:14: المفتاح نفسه مش مضمون، فالضمانة الحقيقية هي الـredirect.)"""
    u = str(it.get('source_url') or it.get('url') or '').strip()
    # (main 1/1 14:55) المفتاح كان بيشيل الـquery كلها، فكل لينكات يوتيوب بقت مفتاح
    # واحد `u:youtube.com/watch`، وكل لينكات tags/index بقت مفتاح واحد: ٢٥ صف تحويل
    # وقعوا على مفتاحين، ٦ منهم على صفحة تذاكر الأتوبيسات و١٩ على kalfn-basy-c889.
    # الإصلاح: بارامترات التتبع بس هي اللي بتتشال، والهوية تفضل. ولو اللي فاضل
    # نوع صفحة مش خبر (watch / tags/index / index / article / story / post / video)
    # ومفيش أي بارامتر — مفيش مفتاح خالص: الخبر بياخد سلَغه لوحده، ومفيش تصادم.
    if u.startswith('http'):
        u = re.sub(r'^https?://(?:www\.)?', '', u).split('#')[0]
        _base, _sep, _q = u.partition('?')
        _keep = [p for p in _q.split('&')
                 if p and not re.match(r'^(utm_[a-z_]+|fbclid|gclid|igshid|mc_cid|mc_eid|ref|ref_src)$',
                                       p.split('=')[0], re.I)]
        _base = _base.rstrip('/')
        if re.search(r'/(watch|tags/index|index|article|articles|story|stories|post|posts|video|v|home|amp)$',
                     _base, re.I) and not _keep:
            return ''
        if _base:
            return 'u:' + (_base + ('?' + '&'.join(_keep) if _keep else '')).lower()
    h = _norm_headline(it.get('headline') or '')
    return 'h:' + h


STORY_SAME_JACCARD = 0.3


def _same_story(a, b):
    """نفس الخبر ولا لأ (main 2/1 06:40): بالكلمات المشتركة في العنوان بحد ٠٫٣.
    الحكم على العنوان وحده، مش على نص الخبر. ولو ما قدرش يحكم بيرجّع False
    وما بيوقفش البناء — الشرط بيكمّل والصف ياخد سلَغه."""
    na = _norm_headline(a)
    nb = _norm_headline(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    ta = {t for t in na.split() if len(t) >= 3}
    tb = {t for t in nb.split() if len(t) >= 3}
    if not ta or not tb:
        return False
    _inter = ta & tb
    if not _inter:
        return False
    return (len(_inter) / float(len(ta | tb))) >= STORY_SAME_JACCARD


def lock_slug(it, slug, store):
    """يرجّع السلَغ المقفول. أول مرة نقفل اللي اتولد؛ بعد كده بنستخدمه ونحوّل القديم."""
    key = _slug_key(it)
    if not key or key in ('h:', 'u:'):
        return slug
    st = store.setdefault('stories', {})
    _this_head = str(it.get('headline') or '')
    ent = st.get(key)
    if isinstance(ent, dict) and ent.get('slug'):
        # (main 2/1 06:40) المفتاح مش هوية: مفتاح مصدر واحد ممكن يتحمله خبرين.
        # لو عنوان الصف وعنوان صاحب المفتاح خبرين مختلفين، الصف ياخد مفتاحه هو،
        # وما يورثش سلَغ حد. الحكم من العنوان، والشرط ما بيوقفش البناء.
        _prev_head = str(ent.get('first_headline') or '')
        if not _same_story(_prev_head, _this_head):
            key = key + '|' + _slug_suffix(_this_head)
            ent = st.get(key)
            SLUG_LOCK['keysplit'] += 1
            # (main 2/1 07:30) المدخل الجديد ياخد سلَغ من عنوانه هو، مش سلَغ الصف الداخل:
            # اللي داخل ده سلَغ الخبر التاني، ولو خدّناه بنعيد نفس التصادم.
            if _this_head:
                _split_slug = D.slug(_this_head, _slug_suffix(_this_head))
                if _split_slug:
                    slug = _split_slug
            print('slug key carries two stories: %s (was %s) -> key split'
                  % (_this_head[:60], _prev_head[:40]), file=sys.stderr)
    if isinstance(ent, dict) and ent.get('slug'):
        cur = str(ent['slug']).strip()
        if not cur:
            return slug
        if cur != slug:
            store.setdefault('redirects', {}).setdefault(slug, cur)
            if len(SLUG_LOCK['changed_names']) < 3:
                SLUG_LOCK['changed_names'].append('%s -> %s' % (slug, cur))
            SLUG_LOCK['changed'] += 1
        else:
            SLUG_LOCK['reused'] += 1
            if len(SLUG_LOCK['reused_names']) < 3:
                SLUG_LOCK['reused_names'].append(cur)
        return cur
    # (main 1/1 15:31) السلَغ ملك خبر واحد. قبل ما نقفل سلَغ جديد، نشوف مين مالكه:
    # لو خبر تاني بيحمل نفس السلَغ وعنوانه مالوش كلمة مشتركة مع العنوان ده، يبقى
    # السلَغ مأخوذ — وبنولّد سلَغ من عنوان الخبر ده نفسه. مفيش إعادة استخدام، ومفيش
    # تحويل: خبرين ما ياخدوش نفس العنوان.
    _owner = {}
    for _v in st.values():
        if isinstance(_v, dict) and _v.get('slug'):
            _owner.setdefault(str(_v['slug']), str(_v.get('first_headline') or ''))
    _this_head = str(it.get('headline') or '')
    _own = _owner.get(str(slug))
    if not _this_head:
        # (main 2/1 06:40) صف بلا عنوان ما ياخدش سلَغ حد: بنكتب سطر ونكمّل.
        print('step note: slug owner unjudged for %s (row without headline)' % slug, file=sys.stderr)
        SLUG_LOCK['nohead'] += 1
    if _own and _this_head:
        if not _same_story(_own, _this_head):
            _fresh = D.slug(_this_head, _slug_suffix(_this_head))
            print('slug taken by a different story: %s (%s) -> %s'
                  % (slug, _this_head[:60], _fresh), file=sys.stderr)
            slug = _fresh
            SLUG_LOCK['changed'] += 1
    st[key] = {'slug': slug,
               'first_headline': str(_this_head)[:200],
               'first_seen': iso(NOW)}
    SLUG_LOCK['new'] += 1
    if len(SLUG_LOCK['new_names']) < 3:
        SLUG_LOCK['new_names'].append(slug)
    return slug


def print_slug_lock():
    try:
        st = slug_store()
        stories = st.get('stories') or {}
        red = st.get('redirects') or {}
        locked_names = sorted({str((v or {}).get('slug') or '') for v in stories.values()} - {''})[:3]
        parts = ['slugs: locked %d · reused %d · new %d · changed %d · redirects %d'
                 % (len(stories), SLUG_LOCK['reused'], SLUG_LOCK['new'],
                    SLUG_LOCK['changed'], len(red))]
        parts.append('alias refused %d' % SLUG_ALIAS_REFUSED[0])
        parts.append('pins kept %d' % SLUG_PIN_KEPT[0])
        parts.append('refused pages retired %d' % len(REDIRECT_REFUSED))
        if SLUG_LOCK['new_names']:
            parts.append('new: ' + ', '.join(SLUG_LOCK['new_names']))
        if SLUG_LOCK['changed_names']:
            parts.append('changed: ' + ', '.join(SLUG_LOCK['changed_names']))
        if locked_names:
            parts.append('locked: ' + ', '.join(locked_names))
        print(' · '.join(parts), file=sys.stderr)
    except Exception as _exc:
        print('slugs: unmeasured (%r)' % (_exc,), file=sys.stderr)



def heal_slug_owners():
    """(main 2/1 06:40) سلَغ واحد لخبر واحد، حتى في المتجر القديم.
    صف في المتجر لبس سلَغ خبر تاني بيتصحّح لسلَغ مولَّد من عنوانه هو، والسلَغ
    العائلي يفضل لمالكه (اللي عنوانه بيولّده). ما بيوقفش البناء: اللي ما يقدرش
    يحكم عليه بيكتب step note ويكمّل."""
    try:
        st = slug_store().get('stories') or {}
    except Exception as _exc:
        print('step note: slug owner heal unmeasured (%r)' % (_exc,), file=sys.stderr)
        return 0
    try:
        _byslug = {}
        for _k, _v in st.items():
            if isinstance(_v, dict) and _v.get('slug'):
                _byslug.setdefault(str(_v['slug']), []).append(_k)
        _healed = 0
        for _s, _keys in sorted(_byslug.items()):
            if len(_keys) < 2:
                continue
            _owner = None
            for _k in _keys:
                _h = str(st[_k].get('first_headline') or '')
                if _h and D.slug(_h, _slug_suffix(_h)) == _s:
                    _owner = _k
                    break
            if _owner is None:
                # (main 2/1 07:30) المولّد مش دليل دايمًا: المالك = أقدم first_seen
                # عندنا، ولو مفيش تواريخ يبقى ما نعرفش ونكتب سطر.
                _cand = [_k for _k in _keys if str(st[_k].get('first_headline') or '')]
                if _cand:
                    _owner = min(_cand, key=lambda _k: str(st[_k].get('first_seen') or '9999'))
                    print('step note: slug owner by first_seen for %s (%d rows)'
                          % (_s, len(_keys)), file=sys.stderr)
                else:
                    print('step note: slug owner unknown for %s (%d rows) - left alone'
                          % (_s, len(_keys)), file=sys.stderr)
                    continue
            _oh = str(st[_owner].get('first_headline') or '')
            for _k in _keys:
                if _k == _owner:
                    continue
                _h = str(st[_k].get('first_headline') or '')
                if not _h:
                    print('step note: slug owner heal skipped %s (row without headline)'
                          % _s, file=sys.stderr)
                    continue
                if _same_story(_oh, _h):
                    continue
                _fresh = D.slug(_h, _slug_suffix(_h))
                if _fresh and _fresh != _s:
                    st[_k]['slug'] = _fresh
                    _healed += 1
                    print('slug owner heal: %s -> %s (%s)'
                          % (_s, _fresh, _h[:50]), file=sys.stderr)
        SLUG_LOCK['healed'] = _healed
        print('slug owner heal: %d row(s) moved to their own slug' % _healed, file=sys.stderr)
        return _healed
    except Exception as _exc:
        print('step note: slug owner heal stopped (%r) - build continues' % (_exc,), file=sys.stderr)
        return 0


def realign_archive_slugs(stories):
    """صفوف الأرشيف بتاخد السلَغ اللي المتجر بيقوله — وإلا الصفحة تفضل على سلَغ غيرها."""
    try:
        st = slug_store().get('stories') or {}
        _n = 0
        for _sid, _rec in stories.items():
            if not isinstance(_rec, dict) or not _rec.get('slug'):
                continue
            _k = _slug_key({'source_url': _rec.get('source_url') or '',
                            'headline': _rec.get('headline') or ''})
            _ent = st.get(_k)
            if isinstance(_ent, dict) and _ent.get('slug') and str(_ent['slug']) != str(_rec['slug']):
                print('slug realign: %s -> %s (%s)'
                      % (str(_rec['slug'])[-18:], str(_ent['slug'])[-18:],
                         str(_rec.get('headline') or '')[:40]), file=sys.stderr)
                _rec['slug'] = str(_ent['slug'])
                _n += 1
        SLUG_LOCK['realigned'] = _n
        print('slug realign: %d archive row(s) follow the store' % _n, file=sys.stderr)
        return _n
    except Exception as _exc:
        print('step note: slug realign skipped (%r) - build continues' % (_exc,), file=sys.stderr)
        return 0


REDIRECT_REFUSED = []
_ARCH_SLUGS = None


def _right_target_for(old):
    """السلَغ الصح لصاحب السلَغ القديم ده، من المتجر. '' يعني مش معروف — مفيش تخمين."""
    try:
        _st = slug_store().get('stories') or {}
        _head = ''
        for _k, _v in _st.items():
            if isinstance(_v, dict) and str(_v.get('slug') or '') == str(old):
                _head = str(_v.get('first_headline') or '')
                break
        if not _head:
            return ''
        _want = D.slug(_head, _slug_suffix(_head))
        if _want and _want != str(old):
            return _want
    except Exception:
        return ''
    return ''


def _retire_refused(old):
    """(main 2/1 07:50) «مرفوض» مش معناها «سيبها زي ما هي»: صفحة خبر على عنوان خبر
    تاني ما تفضلش منشورة. لو الهدف الصح معروف بنودّيها له، وإلا noindex وخروج من
    الـsitemap — من غير أي تخمين لعنوان."""
    # سلَغ ليه صفحة حيّة في البناء ده، أو ليه خبر في الأرشيف، مش صفحة قديمة:
    # التحويلة اللي بتشاور عليه هي الغلط، مش الصفحة. ما نلمسهاش.
    if str(old) in WRITTEN:
        return 0
    global _ARCH_SLUGS
    try:
        if _ARCH_SLUGS is None:
            _ARCH_SLUGS = {str((_v or {}).get('slug') or '') for _v in (load_archive() or {}).values()
                           if isinstance(_v, dict)}
        if str(old) in _ARCH_SLUGS:
            return 0
    except Exception:
        pass
    fp = os.path.join(DIST, 'news', str(old), 'index.html')
    if not os.path.exists(fp):
        return 0
    try:
        head = open(fp, encoding='utf-8', errors='replace').read(1600)
    except Exception:
        head = ''
    if 'http-equiv="refresh"' in head:
        return 0
    _right = _right_target_for(old)
    if _right:
        try:
            write('news/%s/index.html' % old, redirect_page(BASE + '/news/%s/' % _right))
            print('redirect repaired: %s -> %s (owner story)' % (old, _right), file=sys.stderr)
            return 1
        except Exception as _exc:
            print('step note: redirect repair failed for %s (%r)' % (old, _exc), file=sys.stderr)
    REDIRECT_REFUSED.append(str(old))
    print('redirect refused page retired: %s (noindex, out of sitemap)' % (old,), file=sys.stderr)
    return 0


def emit_store_redirects():
    """كل سلَغ قديم في content/slugs.json بيبقى له ملف تحويل حقيقي في docs/،
    وقاعدة 301 في _redirects. الصفحة الحقيقية ما بتتكتبش فوقها أبدًا."""
    try:
        red = (slug_store().get('redirects') or {})
    except Exception as _exc:
        print('slugs: redirects unmeasured (%r)' % (_exc,), file=sys.stderr)
        return 0
    # (main 1/1 15:06) التحويلة اللي بتغيّر الخبر كذبة: التصادم على مفتاح واحد حوّل
    # ٢٥ خبر لصفحتين. القاعدة: هدف التحويلة لازم يكون خلف خبر واحد — لو أكتر من
    # مصدر بيشاور على نفس الهدف، ده تصادم مش إعادة تسمية، والتحويلة بتترفض وبتتطبع.
    _succ = {}
    for _o, _c in red.items():
        _c = str(_c or '').strip()
        if _c:
            _succ.setdefault(_c, []).append(_o)

    def _toks(x):
        return {t for t in re.split(r'[-_]', str(x or '').lower()) if len(t) >= 3 and t.isalnum()}

    n = skip = refused = 0
    for old in sorted(red):
        cur = str(red.get(old) or '').strip()
        if not old or not cur or old == cur:
            continue
        _others = [x for x in (_succ.get(cur) or []) if x != old]
        if _others:
            print('redirect refused: %s -> %s (target already the successor of %d other slug(s))'
                  % (old, cur, len(_others)), file=sys.stderr)
            refused += 1
            _retire_refused(old)
            continue
        _to, _tc = _toks(old), _toks(cur)
        if len(_to) >= 4 and len(_tc) >= 4 and not (_to & _tc):
            print('redirect refused: %s -> %s (no shared words)' % (old, cur), file=sys.stderr)
            refused += 1
            _retire_refused(old)
            continue
        fp = os.path.join(DIST, 'news', old, 'index.html')
        if os.path.exists(fp):
            try:
                head = open(fp, encoding='utf-8', errors='replace').read(1600)
            except Exception:
                head = ''
            if 'http-equiv="refresh"' not in head:
                skip += 1
                continue
        try:
            write('news/%s/index.html' % old, redirect_page(BASE + '/news/%s/' % cur))
            n += 1
        except Exception as _we:
            print('slugs: redirect %s failed (%r)' % (old, _we), file=sys.stderr)
    print('slugs: %d redirect page(s) written · %d real page(s) left alone · %d refused'
          % (n, skip, refused), file=sys.stderr)
    return n


def check_store_redirects(sample=5):
    """فحص بعد البناء: 5 سلَغ قديم عشوائي لازم يفتح صفحة تحويل لصفحته الحالية."""
    try:
        red = {k: str(v) for k, v in ((slug_store().get('redirects') or {}).items()) if k and v and k != v}
    except Exception as _exc:
        print('slugs 301: unmeasured (%r)' % (_exc,), file=sys.stderr)
        return
    keys = sorted(red)
    if not keys:
        print('slugs 301: 0 old slug(s) to check', file=sys.stderr)
        return
    rnd = random.Random(NOW.strftime('%Y%m%d'))
    pick = rnd.sample(keys, min(sample, len(keys)))
    rows = []
    ok = 0
    for old in pick:
        cur = red[old]
        fp = os.path.join(DIST, 'news', old, 'index.html')
        good = False
        try:
            t = open(fp, encoding='utf-8', errors='replace').read()
            m = re.search(r'content="0;url=([^"]+)"', t)
            good = bool(m) and m.group(1).strip().rstrip('/') == '/news/%s' % cur
        except Exception:
            good = False
        ok += 1 if good else 0
        rows.append('%s %s' % (old[:40], 'ok' if good else 'MISSING'))
    print('slugs 301: %d/%d ok · %s' % (ok, len(pick), ' · '.join(rows)), file=sys.stderr)


def merge_archive(items):
    """رابط ثابت لكل خبر، وصفحات الأخبار التي خرجت من الموجة تبقى قائمة."""
    # (main 2/1 06:40) قبل أي دمج: المتجر يتصلّح من جوّه، والأرشيف يتبع المتجر.
    heal_slug_owners()
    stories = load_archive()
    realign_archive_slugs(stories)
    for _sid in [k for k, v in stories.items()
                 if any(x in (v.get('headline') or '') for x in EXCLUDE_HEADLINES)]:
        stories.pop(_sid, None)
    _hl = {}
    for _r in stories.values():
        _s = _r.get('slug')
        _h = _norm_headline(_r.get('headline') or '')
        if _s and _h and _h not in _hl:
            _hl[_h] = _s
    stored_dates = {}
    for rec in stories.values():
        dt = _parse_publication_time(rec.get('published_at'))
        if rec.get('slug') and dt is not None:
            stored_dates.setdefault(rec['slug'], dt)
    live = {}
    for it in items:
        sid = it['id']
        rec = stories.get(sid) or {}
        _sup = it.get('supersedes')
        if isinstance(_sup, list):
            _sup = _sup[0] if _sup else None
        slug = (rec.get('slug')
                or _sup
                or _hl.get(_norm_headline(it['headline']))
                or D.slug(it['headline'], _slug_suffix(it['headline'])))
        it['slug'] = slug
        # (main 31/12 12:14) السلَغ المقفول هو الحكم — مش العنوان ولا id الواير.
        try:
            _lk = lock_slug(it, slug, slug_store())
            if _lk and _lk != slug:
                slug = _lk
                it['slug'] = _lk
        except Exception as _lse:
            print('slug lock failed: %r' % (_lse,), file=sys.stderr)
        # (main 28/12 22:36) الخبر الواحد بيبقى له سلَغ قديم وسلَغ حيّ. العنصر نفسه لازم
        # ياخد السلَغ الحيّ، وإلا كل حاجة بتتكتب باسم السلَغ القديم (لينك الغلاف، الكارت،
        # الصفحة) بتوصل لصفحة ريدايركت: الرئيسية كانت بتوصل كوبا على …19b5.
        _old_slug = slug
        try:
            _live_it = _live_slug(slug)
            if _live_it and _live_it != slug:
                slug = _live_it
                it['slug'] = _live_it
                SLUG_RESCUE['items'] = int(SLUG_RESCUE.get('items') or 0) + 1
        except Exception as _sle:
            print('item slug alias failed: %r' % (_sle,), file=sys.stderr)
        stamped = (stored_dates.get(slug) or stored_dates.get(_old_slug)
                   or _publication_time(it))
        if stamped is None and it.get('edited'):
            # مادة لها صف تحريري بلا وقت نشر: وقتها = أول نشر لنا، وإلا وقت هذا البناء.
            # بدونها كانت تسقط من الرئيسية وهي منشورة (main 18/12 12:11).
            _fsv = first_seen_cached(slug)
            if isinstance(_fsv, str) and _fsv.strip():
                try:
                    stamped = datetime.datetime.fromisoformat(_fsv.strip())
                except ValueError:
                    stamped = None
            if stamped is None:
                stamped = NOW
                print('edited row without a publication time, dated at this build: %s' % slug,
                      file=sys.stderr)
        it['published_at'] = iso(stamped) if stamped is not None else None
        if stamped is not None:
            stored_dates.setdefault(slug, stamped)
            it['dt'] = stamped
            # خبر بيتحدّث بنفس السلَغ: ترتيبه في قسمه بوقت التحديث، وتاريخ نشره الأصلي يفضل زي ما هو.
            if it.get('edited') and rec.get('slug') == slug:
                it['dt'] = NOW
                print('updated story ordered at update time: %s' % slug, file=sys.stderr)
        seen = list(rec.get('slugs_seen') or [])
        if slug not in seen:
            seen.append(slug)
        # خبر عاد إلى الموجة بعد أن نُشر: تُكتب صفحته بنصّنا لا بنصّ الخلاصة
        if not it.get('edited') and rec.get('slug') == slug:
            if rec.get('headline'):
                it['headline'] = rec['headline']
            if rec.get('standfirst'):
                it['standfirst'] = rec['standfirst']
            _rb = list(rec.get('body') or [])
            if len(_rb) > len(it.get('body') or []):
                it['body'] = _rb
                it['body_chars'] = sum(len(x) for x in _rb)
            # المتن المرئي يأتي من ed_body وحدها، فنصّ الصفحة المنشورة يُوضع هناك
            if _rb and not it.get('ed_body'):
                it['ed_body'] = _rb
        # نصّ الصفحة المنشورة يسبق نصّ الموجة: خبر عاد إلى الموجة لا يمحو ما كتبناه
        _old_body = list(rec.get('body') or [])
        _new_body = list(it.get('ed_body') or it.get('body') or [])
        # متن الطبعة يسبق متن الأرشيف دائمًا (main 18/12 03:29): نصّنا المكتوب هو الصفحة،
        # والأرشيف يكمل فقط حين لا يكون لنا نصّ. الطول مش معيار أسبقية.
        if not it.get('ed_body') and len(_old_body) > len(_new_body):
            _new_body = _old_body
        _keep_h = '' if it.get('edited') else (rec.get('headline') or '')
        _keep_s = '' if it.get('edited') else (rec.get('standfirst') or '')
        live[sid] = {
            'id': sid, 'slug': slug, 'slugs_seen': seen,
            'section': it['section'], 'headline': _keep_h or wire_headline(it),
            'standfirst': _keep_s or (it.get('standfirst') or ''),
            'dt': iso(it['dt']), 'published_at': _publication_iso(it),
            'source_name': it['source_name'], 'source_url': it['source_url'],
            'body': _new_body[:40], 'body_chars': sum(len(x) for x in _new_body),
            'sources': it.get('sources') or [], 'image': it.get('image') or '',
            'kind': it['kind'], 'video_id': it.get('video_id'),
            'src_blocks': it.get('src_blocks') or [], 'src_all': it.get('src_all') or [],
        }
    older = []
    for sid, rec in stories.items():
        if sid in live or not rec.get('slug') or (rec.get('slug') or '') in UNPUBLISH:
            continue
        try:
            dt = datetime.datetime.fromisoformat(rec['dt'])
        except Exception:
            continue
        item = dict(rec)
        item.update({'id': sid, 'dt': dt, 'video_id': rec.get('video_id'),
                     'src_blocks': rec.get('src_blocks') or [], 'src_all': rec.get('src_all') or [],
                     'sources': rec.get('sources') or [], 'body': rec.get('body') or [],
                     'ed_body': rec.get('ed_body') or (rec.get('body') or []),
                     'standfirst': rec.get('standfirst') or '', 'body_chars': rec.get('body_chars') or 0,
                     'image': rec.get('image') or '', 'kind': rec.get('kind') or 'text',
                     'section': rec.get('section') or 'akhbar',
                     'headline': wire_headline(rec),
                     'source_name': rec.get('source_name') or '', 'source_url': rec.get('source_url') or ''})
        older.append(item)
    stories.update(live)
    save_archive(stories)
    try:
        save_slugs(slug_store())
    except Exception as _sse:
        print('slugs.json not saved: %r' % (_sse,), file=sys.stderr)
    print_slug_lock()
    return older


# ---------------- طبقة تحرير اختيارية ----------------
# content/editorial.json: عنوان وصفي لكل خانة. غيابه أو تلفه أو قدمه لا يوقف البناء.
EDITORIAL = os.path.join(ROOT, 'content/editorial.json')
# وضع الفحص: ملف تحريري من المحرر، وتقرير سطر لكل خانة، بلا كتابة موقع
CHECK_ONLY = os.environ.get('ASRAR_CHECK') == '1'
if os.environ.get('ASRAR_EDITORIAL'):
    EDITORIAL = os.environ['ASRAR_EDITORIAL']
# الحالة المدموجة: الخانات الحالية كما هي على الموقع. ملف جزئي (خبر عاجل) يعدّل
# خاناته فقط ويترك الباقي كما هو، بدل أن يمسح بقية الطبعة.
EDITORIAL_STATE = os.path.join(ROOT, 'content/editorial-state.json')
EDITORIAL_MAX_AGE = 12 * 3600
EDITORIAL_STALE_AFTER = 20 * 60  # بعدها تُبنى الصفحة من الموجة: لا واجهة على طبعة قديمة
# ملف طبعة بطابعه في المستقبل بأكتر من كده بيتخطى هو لوحده (main 23/12 10:39):
# الفحص كان على أحدث طابع في الدمج كله، فملف واحد غلط كان بيسقّط شغل كل الكتّاب.
ED_FUTURE_SKIP_MIN = 10
# طبعة أقدم من كده ما تتطبقش خالص (main 24/12 10:52): صف قديم كان بيثبّت الخانة للأبد.
ED_STALE_PART_AFTER_H = 24
ED_DUP = {'slugs': 0, 'rows': 0, 'max': 0}
ED_FUT = {'parts': 0, 'lead': 0}
EDIT_STATE = {'state': 'absent', 'applied': [], 'slots': [], 'merged_from': 'incoming', 'generated_at': ''}
# (main 30/12 10:21) صفوف الحالة المستنية للكتابة في آخر البناء، مش في خطوة الدمج.
ED_STATE_PENDING = [None]
# خانات طُبّقت في بناء سابق وصفحاتها لم تُكتب: تُذكر في التقرير ولا توقف البناء
ORPHAN_SLOTS = []
WRITTEN = set()
# صفحات بمتن كامل وبلا صورة، هتتنشر بهيدر تايبوجرافي (main 23/12 17:52)
TYPO_HEAD = set()
WRITTEN_ITEMS = []  # كل مادة كُتبت لها صفحة في هذا البناء: تُحفظ في الأرشيف فتبقى بعد خروجها من الطبعة
# فهرس دائم: كل سلاگ نُشر يومًا ما. ذاكرة البناء الحالية هي فهرس الموقع الحي، والصفحة
# الساقطة تخرج منه فما تعود تُرى (3 صفحات 18/12). ده الفهرس اللي بيفضل.
PUBLISHED_INDEX = os.path.join(ROOT, 'content/published-index.json')


def load_published_index():
    try:
        d = json.load(open(PUBLISHED_INDEX, encoding='utf-8'))
    except (OSError, ValueError):
        return set()
    rows = d.get('slugs') if isinstance(d, dict) else d
    return {str(s or '').strip().strip('/') for s in (rows or []) if str(s or '').strip()}


FIRST_SEEN = os.path.join(ROOT, 'content/page-first-seen.json')
_FIRST_SEEN_CACHE = None
_FIRST_SEEN_LEGACY = set()


_FS_CACHE = {}


def first_seen_cached(slug):
    """خريطة أول نشر محمّلة مرة واحدة (main 18/12 12:11)."""
    if not _FS_CACHE:
        try:
            _FS_CACHE.update(load_first_seen() or {})
        except Exception:
            _FS_CACHE['__miss__'] = None
    return _FS_CACHE.get(slug)


def load_first_seen():
    """أول مرة ظهرت فيها الصفحة على الموقع — سجلّنا الخاص، لا وقت المصدر.
    يُكتب مرة واحدة لكل سلاگ ولا يُعدّل بعدها أبدًا."""
    global _FIRST_SEEN_CACHE
    if _FIRST_SEEN_CACHE is not None:
        return _FIRST_SEEN_CACHE
    try:
        with open(FIRST_SEEN, encoding='utf-8') as fh:
            d = json.load(fh)
        rows = d.get('slugs') if isinstance(d, dict) else d
        _FIRST_SEEN_CACHE = {str(k): str(v) for k, v in (rows or {}).items() if k and v}
        if isinstance(d, dict):
            for _lg in (d.get('legacy') or ()):
                _lg = str(_lg or '').strip()
                if _lg:
                    _FIRST_SEEN_LEGACY.add(_lg)
    except (OSError, ValueError):
        _FIRST_SEEN_CACHE = {}
    return _FIRST_SEEN_CACHE


def save_first_seen(written, now):
    """نضيف السلاگات الجديدة بوقت هذا البناء، ونحتفظ بكل تاريخ قديم كما هو."""
    try:
        cur = dict(load_first_seen())
        stamp = now.isoformat(timespec='seconds')
        added = 0
        for slug in (written or ()):
            slug = str(slug or '').strip()
            if slug and slug not in cur and slug not in _FIRST_SEEN_LEGACY:
                cur[slug] = stamp
                added += 1
        os.makedirs(os.path.dirname(FIRST_SEEN), exist_ok=True)
        with open(FIRST_SEEN + '.tmp', 'w', encoding='utf-8') as fh:
            json.dump({'generated_at': stamp, 'count': len(cur),
                       'legacy': sorted(_FIRST_SEEN_LEGACY), 'slugs': cur},
                      fh, ensure_ascii=False)
        os.replace(FIRST_SEEN + '.tmp', FIRST_SEEN)
        print('first seen: %d slug(s), +%d' % (len(cur), added), file=sys.stderr)
        return cur
    except Exception as exc:
        print('first seen save failed: %r' % (exc,), file=sys.stderr)
        return {}



PUB_TIME = os.path.join(ROOT, 'content/pub-time.json')
_PUB_TIME_CACHE = None
PUB_TIME_NEW = {}
PUB_TIME_LATE = []


def cairo_aware(v):
    """(main 2/1 12:24) أي وقت داخل من غير منطقة زمنية = توقيت القاهرة، ويتوحّد قبل أي
    مقارنة أو حساب. ملف كاش عمره ما يوقف البناء: مدخل واحد من غير `+02:00` كان بيرمي
    TypeError في مقارنة وقت ويوقف النشر كله."""
    if isinstance(v, datetime.datetime):
        d = v
    else:
        d = None
        try:
            d = datetime.datetime.fromisoformat(str(v or '').strip().replace('Z', '+00:00'))
        except (ValueError, TypeError):
            return None
        if d is None:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=D.TZ)
    return d


def load_pub_time():
    """وقت النشر المعروض لكل سلَغ — يُكتب مرة واحدة ولا يتغيّر بعدها (main 31/12 08:48)."""
    global _PUB_TIME_CACHE
    if _PUB_TIME_CACHE is not None:
        return _PUB_TIME_CACHE
    try:
        with open(PUB_TIME, encoding='utf-8') as fh:
            d = json.load(fh)
        rows = d.get('slugs') if isinstance(d, dict) else d
        _PUB_TIME_CACHE = {str(k): v for k, v in (rows or {}).items() if k}
    except (OSError, ValueError):
        _PUB_TIME_CACHE = {}
    return _PUB_TIME_CACHE


def pub_time_frozen(slug):
    v = load_pub_time().get(str(slug or '').strip())
    raw = (v.get('t') if isinstance(v, dict) else v) or ''
    if not raw:
        return None
    _d = cairo_aware(raw)
    return _d.isoformat() if _d else str(raw)


def note_pub_time(slug, shown, source):
    slug = str(slug or '').strip()
    if not slug or not shown or slug in PUB_TIME_NEW:
        return
    _d = cairo_aware(shown)
    PUB_TIME_NEW[slug] = {'t': (_d.isoformat() if _d else str(shown)),
                          'source': str(source or 'build')}



def save_pub_time(written, now):
    """نسجّل وقت العرض لأول مرة لكل صفحة اتكتبت، ونحتفظ بكل قديم كما هو."""
    try:
        cur = dict(load_pub_time())
        stamp = now.isoformat(timespec='seconds')
        added = 0
        for slug in (written or ()):
            slug = str(slug or '').strip()
            if slug and slug not in cur and slug in PUB_TIME_NEW:
                cur[slug] = PUB_TIME_NEW[slug]
                added += 1
        os.makedirs(os.path.dirname(PUB_TIME), exist_ok=True)
        with open(PUB_TIME + '.tmp', 'w', encoding='utf-8') as fh:
            json.dump({'generated_at': stamp, 'count': len(cur), 'slugs': cur},
                      fh, ensure_ascii=False)
        os.replace(PUB_TIME + '.tmp', PUB_TIME)
        print('pub time: %d frozen · %d new · %d late source(s) kept'
              % (len(cur), added, len(PUB_TIME_LATE)), file=sys.stderr)
        for _sl, _fz, _sr in PUB_TIME_LATE:
            print('pub time: late source for %s (kept %s, source said %s)'
                  % (_sl, _fz, _sr), file=sys.stderr)
        return cur
    except Exception as exc:
        print('pub time save failed: %r' % (exc,), file=sys.stderr)
        return {}


def _redirect_slugs():
    out = set()
    try:
        out |= {str(k).strip().strip('/') for k in ((slug_store().get('redirects') or {}).keys())}
    except Exception:
        pass
    try:
        _rm = json.load(open(os.path.join(ROOT, 'content/redirects.json'), encoding='utf-8'))
        out |= {str(k).strip().strip('/') for k in (_rm.get('links') or {})}
    except Exception:
        pass
    try:
        _al = _alias_map()
        out |= {str(k).strip().strip('/') for k in (_al or {}) if k and _al[k] and k != _al[k]}
    except Exception:
        pass
    return out


def save_source_urls():
    """روابط المصادر لكل سلاج من صفوف الطبعة (main 21/12 20:50): tools/fetch_source_images.py
    بيقرا content/source-urls.json، فبنكتبه هنا في كل بناء من غير ما نلمس سكربت الصور نفسه."""
    try:
        rows = []
        seen = set()
        for _e in (ED_MERGED.get('entries') or []):
            _s = str(_e.get('slug') or '').strip()
            _u = str(_e.get('source_url') or '').strip()
            if _s and _u.startswith('http') and _s not in seen:
                seen.add(_s)
                rows.append({'slug': _s, 'source_url': _u})
        if not rows:
            return
        _p = os.path.join(ROOT, 'content/source-urls-auto.json')
        with open(_p + '.tmp', 'w', encoding='utf-8') as fh:
            json.dump({'generated_at': iso(NOW), 'count': len(rows), 'rows': rows},
                      fh, ensure_ascii=False)
        os.replace(_p + '.tmp', _p)
        print('source urls auto: %d row(s) for the photo fetcher' % len(rows), file=sys.stderr)
    except Exception as exc:
        print('source urls save failed: %r' % (exc,), file=sys.stderr)


def save_published_index(written, prev_news=None):
    """نضيف ما كُتب في هذا البناء ونحتفظ بكل ما نُشر قبلًا، ونستثني المسحوب والتحويل."""
    try:
        redir = _redirect_slugs()
        keep = {s for s in (load_published_index() | set(written or ()))
                if s and s not in UNPUBLISH and s not in redir}
        # فهرس بيشاور على العدم أسوأ من مفيش فهرس (main 22/12 18:01): كل slug لازم
        # يكون له ملف صفحة. اللي مالوش صفحة ومافيش له أصل في الأرشيف بيتشال من الفهرس
        # بعد ما البناء جرّب يرجّعه (rescue_published). اللي اتكتب في البناء ده بس
        # ما بيتشالش — ممكن صفحته تتكتب بعده في نفس البناء.
        try:
            _disk = set()
            _nd = os.path.join(DIST, 'news')
            if os.path.isdir(_nd):
                for _d in os.listdir(_nd):
                    if os.path.exists(os.path.join(_nd, _d, 'index.html')):
                        _disk.add(_d)
            _arc = {((_r or {}).get('slug') or '') for _r in (load_archive() or {}).values()}
            _with = len(keep & _disk)
            # صفحة اختفت في البناء ده بس (كانت موجودة في نسخة البناء اللي فات) مش
            # phantom — دي حالة عابرة. الـphantom اللي بيتشال لازم يكون غايب عن
            # الديسك وعن الأرشيف وعن نسخة البناء اللي فات مع بعض.
            def _was_there(_s):
                return bool(prev_news) and os.path.exists(
                    os.path.join(prev_news, 'news', _s, 'index.html'))
            _phant = sorted(s for s in keep if s not in _disk and s not in _arc
                            and s not in set(written or ()) and not _was_there(s))
            # الأرشيف هو الأصل الوحيد اللي ممكن يرجّع صفحة ساقطة. لو أرشيف النهاردة
            # مش موجود، «غايب عن الأرشيف» تبقى كذبة — فما بنشالش حاجة (main 22/12 18:07).
            _arc_dir = globals().get('ARCHIVE_DIR') or os.path.join(ROOT, 'content', 'archive')
            _arc_today = os.path.exists(os.path.join(_arc_dir, NOW.strftime('%Y-%m-%d') + '.json'))
            print('index: %d slugs / %d with page / %d phantom' % (len(keep), _with, len(_phant)),
                  file=sys.stderr)
            if _phant and not _arc_today:
                print('index: SKIPPED dropping %d phantom(s) - no archive file for %s'
                      % (len(_phant), NOW.strftime('%Y-%m-%d')), file=sys.stderr)
            elif _phant:
                keep -= set(_phant)
                print('index: dropped %d phantom slug(s): %s'
                      % (len(_phant), ', '.join(_phant[:8])), file=sys.stderr)
        except Exception as _iexc:
            print('index: SKIPPED - %r' % (_iexc,), file=sys.stderr)
        os.makedirs(os.path.dirname(PUBLISHED_INDEX), exist_ok=True)
        with open(PUBLISHED_INDEX + '.tmp', 'w', encoding='utf-8') as fh:
            json.dump({'generated_at': iso(NOW), 'count': len(keep), 'slugs': sorted(keep)},
                      fh, ensure_ascii=False)
        os.replace(PUBLISHED_INDEX + '.tmp', PUBLISHED_INDEX)
        print('published index: %d slug(s)' % len(keep), file=sys.stderr)
        return keep
    except Exception as exc:
        print('published index save failed: %r' % (exc,), file=sys.stderr)
        return set()


def rescue_published(index_slugs, items, older, archive):
    """صفحة نُشرت قبل كده وسقطت من الموجة والأرشيف ترجع من سجل الأرشيف.
    المسحوب (unpublish) والتحويل (redirects/slug-aliases) مستثنيان صراحةً."""
    seen = {(x.get('slug') or '') for x in list(items) + list(older)}
    by_slug = {}
    for _sid, _rec in (archive or {}).items():
        _s = (_rec.get('slug') or '').strip()
        if _s and _s not in by_slug:
            by_slug[_s] = (_sid, _rec)
    redir = _redirect_slugs()
    rescued = 0
    for s in sorted(index_slugs or ()):
        if not s or s in seen or s in UNPUBLISH or s in redir:
            continue
        hit = by_slug.get(s)
        if not hit:
            continue
        sid, rec = hit
        try:
            dt = datetime.datetime.fromisoformat(rec['dt'])
        except Exception:
            continue
        older.append({'id': sid, 'slug': s, 'dt': dt, 'kind': rec.get('kind') or 'text',
                      'section': rec.get('section') or 'akhbar',
                      'headline': wire_headline(rec),
                      'standfirst': rec.get('standfirst') or '',
                      'source_name': rec.get('source_name') or '', 'source_url': rec.get('source_url') or '',
                      'body': rec.get('body') or [],
                      'ed_body': rec.get('ed_body') or (rec.get('body') or []),
                      'body_chars': rec.get('body_chars') or 0,
                      'sources': rec.get('sources') or [], 'src_all': rec.get('src_all') or [],
                      'src_blocks': rec.get('src_blocks') or [], 'video_id': rec.get('video_id'),
                      'image': rec.get('image') or '', 'rescued': True})
        seen.add(s)
        rescued += 1
    return rescued
EMPTY_BODY = []  # صفحات رُفض نشرها لأن متنها كان سيخرج فارغًا

def _pbody_empty(html):
    """صفحة مادة بلا فقرة واحدة أسوأ من صفحة غائبة: تبدو منشورة."""
    import re as _re
    _m = _re.search(r'<div class="pbody">(.*?)</div>', html or '', _re.S)
    if _m is None:
        return False
    # المقدمة بقت أول فقرة في المتن (main 26/12 13:05): صفحة عندها مقدمة بس ومانها
    # فاضية في نظر القارئ، فالفحص بيتجاهل فقرة المقدمة ويحكم على فقرات المتن.
    _inner = _re.sub(r'<p><span class="pbody-lead">.*?</span></p>', '', _m.group(1) or '', flags=_re.S)
    return not _re.search(r'<p[ >]', _inner)

def _will_write(it, published=None):
    """هل ستُكتب لهذه المادة صفحة في هذا البناء؟ نفس شرط حلقة الصفحات."""
    if it.get('kind') == 'video':
        return False
    if not EDITORIAL_ONLY:
        return True
    if it.get('edited'):
        return True
    _sl = it.get('slug') or ''
    if published is not None:
        return _sl in published
    return bool(_sl) and os.path.exists(os.path.join(DIST, 'news', _sl, 'index.html'))

def guard_probe(items, published=None):
    """يرشّح المواد التي ستُكتب صفحاتها فعلًا ويعيد التي سيخرج متنها فارغًا. لا يكتب شيئًا."""
    out = []
    for it in items:
        if not _will_write(it, published):
            continue
        try:
            html = R.p_story(it, NOW, [], [], ar_tags(it), '')
        except Exception as _exc:
            print('guard probe failed %s: %s' % (it.get('slug'), _exc), file=sys.stderr)
            continue
        if _pbody_empty(html):
            out.append(it)
    return out
SECOND_SLOT = set()
FRONT_SEQ = [0]   # ترقيم تركيب صفوف الواجهة: آخر صف طلب الخانة الأولى يكسب (main 19/12 13:13)
# صلاحية تثبيت خانة الواجهة بالساعات (main 22/12 00:34): التثبيت مايخلّصش أبد.
PIN_TTL_H = 6  # (main 28/12 09:16) تثبيت المحرر يفضل نص يوم مش ٣ ساعات
# محفوظة ٣ ساعات من وقت التثبيت، وبعدها الحداثة تغلب. ١٢ ساعة كانت بتخلي الصدارة
# تعرض نفس الخبر من الصبح لليل، والموقع يبان واقف.
# نافذة الهيرو (main 24/12 01:02): الهيرو من آخر ٢٤ ساعة، وآخر ٤٨ كحد أقصى.
# الأهم مش الأقدم: الخبر اللي عمره ٣ أيام مكانه الأرشيف مش وش الصفحة.
HERO_WINDOW_H = 24
HERO_MAX_H = 48


def _as_dt(v):
    '''وقت من نص أو من datetime، أو None. النصوص بتيجي بأشكال مختلفة من المصادر.'''
    if v is None:
        return None
    if isinstance(v, datetime.datetime):
        return v
    s = str(v).strip()
    if not s:
        return None
    s = s.replace('Z', '+00:00').replace('z', '+00:00')
    for cand in (s, s.replace(' ', 'T', 1)):
        try:
            return datetime.datetime.fromisoformat(cand)
        except Exception:
            pass
    for fmt in ('%Y-%m-%dT%H:%M:%S%z', '%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M'):
        try:
            return datetime.datetime.strptime(s, fmt)
        except Exception:
            pass
    return None


def _item_age_h(it):
    '''عمر الخبر بالساعات من وقت نشره الحقيقي، أو None لو مفيش وقت مقروء.

    العمر بيتقاس من أول ظهور (first_seen) أو وقت النشر (published_at) — مش من
    it['dt']، لأن dt هو وقت الموجة وبيتجدّد مع كل سحب، فخبر عمره ٣ أيام كان
    بيبان «حديث» ويرجع لوش الصفحة (main 24/12 01:02 و01:33).
    الوقت غير المقروء بيرجع None، والترتيب بيعامله كأنه «لسه داخل» — مش كأنه
    أقدم حاجة، وإلا خبر قديم واحد بوقت مقروء كان بيسبق كل الجديد (main 24/12 03:0x).'''
    for _k in ('published_at', 'first_seen', 'dt'):
        _t = _as_dt((it or {}).get(_k))
        if _t is None:
            continue
        if getattr(_t, 'tzinfo', None) is None:
            _t = _t.replace(tzinfo=D.TZ)
        try:
            return (NOW - _t).total_seconds() / 3600.0
        except Exception:
            return None
    return None


def _src_photo_ok(it):
    '''الخبر عنده صورة مصدر حقيقية: صورة الخبر نفسه أو صف في source-photos.'''
    _s = str((it or {}).get('slug') or '').strip()
    if _s and SOURCE_PHOTOS.get(_s):
        return True
    return str((it or {}).get('image') or '').startswith('/assets/news/')


def _front_tier(it):
    '''درجة أهمية الخبر على الواجهة (main 24/12 01:33): الأهمية قبل الحداثة.
    سياسة وعالمي وعربي أولًا، بعدهم مصر، بعدهم اقتصاد وحوادث ومحافظات،
    والرياضة والفن آخر حاجة — خبر رياضي ميبقاش رئيسي والسلك فيه خبر أهم منه.'''
    _s = str((it or {}).get('section') or '')
    # (main 28/12 09:16) الترتيب الجديد: مصر أولًا، وبعدها الإقليمي، وسياسة/عالمي
    # بقوا ٢ مش ٠ — حادث خارجي فردي في «عالمي» مايبقاش أهم من خبر مصري.
    if _s == 'misr':
        return 0
    if _s == 'arabi':
        return 1
    if _s in ('siyasa', 'alami'):
        return 2
    if _s in ('iqtisad', 'hawadeth', 'mohafazat', 'akhbar'):
        return 3
    if _s in ('taelim', 'teknologia', 'sihha', 'sayarat'):
        return 4
    if _s == 'tarikh':
        return 5
    if _s in ('riyada', 'fan'):
        return 6
    return 3


# تثبيت قسم أقدم من كده يسقط (main 24/12 15:01)
SECTION_LEAD_MAX_H = 48.0


def _front_key(it):
    '''ترتيب الواجهة: الأهمية، ثم الأحدث، ثم صاحب صورة المصدر.'''
    _age = _item_age_h(it)
    return (_front_tier(it), _age if _age is not None else 999.0, 0 if _src_photo_ok(it) else 1)


def _fresh_window(seq, hours, fallback_hours=None):
    '''الصفوف اللي عمرها داخل نافذة الساعات؛ ولو فاضية نوسّع للحد الأقصى.'''
    out = [i for i in seq if (_item_age_h(i) is not None and _item_age_h(i) <= hours)]
    if out or fallback_hours is None:
        return out
    return [i for i in seq if (_item_age_h(i) is not None and _item_age_h(i) <= fallback_hours)]


WIRE_FALLBACK = []
# بناء بلا صفوف في نافذة الواير ليس نتيجة: نحتفظ بالملف السابق ونعلّمه قديمًا
WIRE_RECENT_STALE = []
# هل نافذة الواير كتبت الملف الرسمي في البناء ده؟ (main 24/12 10:50)
WIRE_RECENT_WROTE = []


def _saved_editorial():
    """لا ملف وارد صالح: تبقى الطبعة التي على الموقع كما هي."""
    try:
        sd = json.load(open(EDITORIAL_STATE, encoding='utf-8'))
        saved = sd.get('entries') if isinstance(sd, dict) else sd
        return [e for e in (saved or []) if e.get('slot') and e.get('slug')
                and str(e.get('slug') or '').strip() not in UNPUBLISH]
    except Exception:
        return {}


ED_MERGED = {}
# وقت تركيب كل سلَغ: أحدث ملف طبعة فيه (main 20/12 02:35) — لترتيب الأقسام فقط
ED_INST = {}
ED_BODY_LATEST = {}
# (main 31/12 15:15) تبديلات الخانة في البناء ده، للسطر الموحّد في آخر البناء.
SEC_OVR = []
# (main 1/1 12:35) الصفوف اللي القسم فيها قرار تحريري صريح وفضل زي ما هو فوق الواير.
SEC_KEPT = []
SEC_MAP_N = 0
SEC_WIRE = {}
SEC_DROP = []
# (main 31/12 16:02) التجربة: الاوفيرايد بره، ومسح الصف القديم فاضل. لو الصفحة
# فضلت بالنص الجديد، الاوفيرايد كان ديكور وبيفضل بره. سطر واحد يرجع.
SEC_OVERRIDE_ON = True
SEC_MIS = {}
SEC_SCAN = [0, 0]
ED_NO_AUTHORED = [0]


def _ord_fp(row):
    """بصمة نص الصف: آخر كسر تعادل، ومبنية على المحتوى نفسه مش على ترتيب الملفات،
    فنفس الصفوف بتطلع نفس النتيجة في كل بناء مهما تغيّر ترتيب القراءة."""
    import hashlib
    try:
        _s = json.dumps({'h': (row or {}).get('headline') or '',
                         'b': (row or {}).get('body') or []},
                        ensure_ascii=False, sort_keys=True)
    except Exception:
        _s = str(row)
    return hashlib.sha1(_s.encode('utf-8')).hexdigest()[:12]


def _ord_key(row, gen):
    """ترتيب الطبعة = وقت الكتابة (authored_at) لو موجود، وإلا وقت الملف.
    العرض يفضل updated_at. (main 27/12 08:47): الترتيب بترتيب الكتابة، واللي القارئ
    بيشوفه حقل تاني — لو خلطت الاتنين، تصحيح صادق بوقت أقدم بيخسر قدام غلط بوقت أحدث.

    (main 28/12 22:27) صفّين بنفس authored_at كانوا بيرجعوا نفس المفتاح، فالمكسب يبقى
    عشوائي. المفتاح بقى tuple بأربع درجات، بيتقارن عنصر عنصر:
      ١) authored_at — القاعدة القديمة زي ما هي، لسه الأول.
      ٢) updated_at — كسر التعادل: الأحدث وقتًا يكسب.
      ٣) وقت الجزء اللي فيه الصف — الجزء اللي اتكتب بعد التاني هو الأحدث.
      ٤) بصمة نص الصف — ترتيب ثابت مكتوب، مش «اللي يجي الأول».
    ومش بناخد max للوقتين جوه الصف: الحقل يفضل يعني حاجة واحدة (main 28/12 22:27)."""
    _r = row or {}
    _a = str(_r.get('authored_at') or '').strip()
    _u = str(_r.get('updated_at') or '').strip()
    _g = str(gen or '')
    if _a:
        return (_a, _u, _g, _ord_fp(_r))
    # (main 27/12 09:01) ممنوع نخلط وقت كتابة حقيقي مع وقت ملف مصطنع: الاتنين بيتقارنوا
    # كإنهم واحد، فالقديم بيكسب. لو مفيش authored_at نرجع لـupdated_at (وقت مكتوب في
    # الملف)، ووقت الملف آخر حل خالص.
    if _u:
        return (_u, '', _g, _ord_fp(_r))
    ED_NO_AUTHORED[0] = int(ED_NO_AUTHORED[0]) + 1
    return (_g, '', '', _ord_fp(_r))


SECTION_SLOTS = set(SEC_SLUG.values()) | {'akhbar'}


def _slot_key(slot):
    """الخانة المكتوبة باسم القسم المجرّد ('iqtisad') والخانة المكتوبة بالبادئة
    ('section:iqtisad') هما نفس الخانة لنفس الخبر. المفتاح بيوحّدهما في الدمج
    وفي الحالة، وقيمة slot نفسها ما تتغيّرش — فمكان النشر زي ما هو."""
    s = str(slot or '').strip()
    if s and ':' not in s and s in SECTION_SLOTS:
        return 'section:' + s
    return s


def _merge_edition_parts(raw):
    """طبعات مقسّمة: كل إصدار ملف صغير في content/ed/ بيتدمج بالترتيب على الأساس.
    الكوميت بيبقى صغير (بضعة كيلوبايت) بدل ما الملف كله يكبر لحد ما يفشل الرفع."""
    global ED_MERGED, ED_INST
    d = os.path.join(ROOT, 'content/ed')
    if not isinstance(raw, dict) or not os.path.isdir(d):
        return raw
    parts = sorted(n for n in os.listdir(d) if n.endswith('.json'))
    if not parts:
        return raw
    # الأجزاء بتتقرأ بترتيب زمني حقيقي مش بترتيب الاسم: الأسماء مختلطة (2210.json من
    # أمس و20261218-0329.json من النهارده)، والترتيب الأبجدي كان بيخلّي طبعة أمس
    # تكتب فوق طبعة النهارده — صفحة هرمز فضلت بنص قديم بعد البناء (18/12 06:40).
    _loaded = []
    for _n in parts:
        try:
            _pd = json.load(open(os.path.join(d, _n), encoding='utf-8'))
        except Exception as exc:
            print('edition part %s unreadable: %r' % (_n, exc), file=sys.stderr)
            continue
        _loaded.append((str(_pd.get('generated_at') or ''), _n, _pd))
    # طبعات مختومة بمستقبل (main 23/12 08:49): الطابع بيتكتب بوقت الخانة الجاية
    # مش وقت الكتابة، فالبناء بيشوف عمر سالب. عدّها واطبعها كل بناء.
    try:
        for _g, _n2, _pd2 in _loaded:
            try:
                _gdt = datetime.datetime.fromisoformat(str(_g).replace('Z', '+00:00'))
                if _gdt.tzinfo is None:
                    _gdt = _gdt.replace(tzinfo=D.TZ)
                _lead = int((_gdt.astimezone(D.TZ) - NOW).total_seconds() // 60)
            except Exception:
                continue
            if _lead > 0:
                ED_FUT['parts'] = int(ED_FUT.get('parts') or 0) + 1
                if _lead > int(ED_FUT.get('lead') or 0):
                    ED_FUT['lead'] = _lead
    except Exception:
        ED_FUT['parts'] = -1
        ED_FUT['lead'] = -1
    _loaded.sort(key=lambda x: (x[0], x[1]))
    # (main 31/12 15:15) صف تحديث لخبر موجود في الواير لازم ياخد **قسم الواير**:
    # الخبر قاعد في خانة، والجزء بيقول خانة تانية، فالصف بيتعلق في خانة مش بتتكتب
    # والصفحة تفضل بنص الواير القديم (القضارف 31/12: الجزء arabi والواير akhbar).
    # ده تصحيح مش حارس: مفيش exit في أي مسار، ولو خريطة الواير مش مقروءة الصف
    # بيفضل بقسمه زي ما هو (main 31/12 15:15 شرط ٣).
    # البادئة `edition:` مقصودة: هي البادئة الوحيدة اللي _want في refresh.yml
    # بيجمعها، فالسطر بيوصل build-notes من غير ما نلمس الوركفلو.
    global SEC_OVR, SEC_MAP_N, SEC_WIRE, SEC_MIS, SEC_SCAN, SEC_KEPT
    SEC_OVR = []
    SEC_KEPT = []
    SEC_MIS = {}
    SEC_SCAN = [0, 0]
    SEC_MAP_N = 0
    try:
        _wsec = {}
        for _wp in (os.path.join(ROOT, 'docs/wire-state.json'),
                    os.path.join(ROOT, 'content/wire-state.json'),
                    os.path.join(ROOT, 'content/wire-state-full.json')):
            try:
                _wd = json.load(open(_wp, encoding='utf-8'))
            except Exception:
                continue
            for _wr in (_wd.get('wire') or []):
                if not isinstance(_wr, dict):
                    continue
                _ws = str(_wr.get('slug') or '').strip()
                _wc = str(_wr.get('section') or '').strip()
                if _ws and _wc:
                    _wsec[_ws] = _wc
            if _wsec:
                break
        SEC_MAP_N = len(_wsec)
        SEC_WIRE.update(_wsec)
        if not _wsec:
            print('section override: 0 - wire section map not available, '
                  'parts keep their own section', file=sys.stderr)
        for _g3, _n3, _pd3 in _loaded:
            for _e3 in (_pd3.get('entries') or _pd3.get('rows') or []):
                if not isinstance(_e3, dict):
                    continue
                SEC_SCAN[0] += 1
                _s3 = str(_e3.get('slug') or '').strip()
                _c3 = _wsec.get(_s3)
                _o3 = str(_e3.get('section') or '').strip()
                if not _c3 or not _o3 or _c3 == _o3:
                    continue
                SEC_SCAN[1] += 1
                SEC_MIS[_s3] = (_o3, _c3)
                if not SEC_OVERRIDE_ON:
                    continue
                # (main 1/1 12:35) قاعدة «قسم الديسك يغلب قسم الواير»: الصف التحريري
                # اللي بيسمّي القسم صراحةً في خانته (`section:X`) بيكسب، والـoverride
                # ما بيلمسوش. صف في `front` أو أي خانة مش قسم **مالهوش رأي** في القسم،
                # فقسم الواير بيتطبّق عليه زي الأول — وده اللي بيمنع تجميد القسم.
                if str(_e3.get('slot') or '').strip().startswith('section:'):
                    SEC_KEPT.append((_s3, _o3, _c3))
                    print('section override kept: %s stays %s (editorial section slot) over wire %s'
                          % (_s3, _o3, _c3), file=sys.stderr)
                    continue
                _e3['section'] = _c3
                _e3['slot'] = 'section:' + _c3
                SEC_OVR.append((_s3, _o3, _c3))
                print('section override: %s %s \u2192 %s (from wire)'
                      % (_s3, _o3, _c3), file=sys.stderr)
    except Exception as _exc3:
        print('section override: SKIPPED (%r) - parts keep their own section'
              % (_exc3,), file=sys.stderr)
    # أحدث نص لكل سلَغ من كل الملفات، حتى القديمة (main 26/12 19:31): تخطّي الملف
    # القديم قرار «إيه اللي يتنشر جديد»، مش قرار «نص الصفحة المنشورة إيه». من غير
    # الخريطة دي، صفحة قصة جارية بترجع لنص أقدم من اللي عندنا.
    global ED_BODY_LATEST
    ED_BODY_LATEST = {}
    for _gL, _nL, _pdL in _loaded:
        for _eL in (_pdL.get('entries') or _pdL.get('rows') or []):
            if not isinstance(_eL, dict):
                continue
            # (main 28/12 22:30) المفتاح بالسلَغ الحيّ: صف مكتوب على سلَغ قديم لازم
            # يتنافس على نفس الصفحة اللي القارئ بيشوفها، مش على صفحة ريدايركت.
            _sL = _live_slug(str(_eL.get('slug') or '').strip())
            if not _sL or not (_eL.get('body') or []):
                continue
            _ordL = _ord_key(_eL, _gL)
            _curL = ED_BODY_LATEST.get(_sL)
            if _curL is None:
                ED_BODY_LATEST[_sL] = (_ordL, _eL, _gL)
                continue
            if _iso_later(_ordL, _curL[0]):
                ED_BODY_LATEST[_sL] = (_ordL, _eL, _gL)
            elif not _iso_later(_curL[0], _ordL) and _iso_later(
                    str(_eL.get('updated_at') or ''), str(_curL[1].get('updated_at') or '')):
                ED_BODY_LATEST[_sL] = (_ordL, _eL, _gL)
    # ملف بطابع مستقبل بيتخطى هو لوحده، وباقي الملفات تتدمج عادي (main 23/12 10:39).
    _kept = []
    for _g0, _n0, _pd0 in _loaded:
        _lead0 = None
        try:
            _gdt0 = datetime.datetime.fromisoformat(str(_g0).replace('Z', '+00:00'))
            if _gdt0.tzinfo is None:
                _gdt0 = _gdt0.replace(tzinfo=D.TZ)
            _lead0 = int((_gdt0.astimezone(D.TZ) - NOW).total_seconds() // 60)
        except Exception:
            _lead0 = None
        if _lead0 is not None and _lead0 > ED_FUTURE_SKIP_MIN:
            ED_FUT['skipped'] = int(ED_FUT.get('skipped') or 0) + 1
            # (main 30/12 11:05) المحرر بيكتب ختم الخانة ويبعت بعده، فالجزء بيتشال وهو
            # مش عارف — والسطر كان في اللوج بس. الاسم بيتجمّع هنا وبينزل سطر واحد في
            # build-notes في آخر البناء، بالأسماء وعدد الدقايق.
            ED_FUT.setdefault('names', []).append('%s (+%d min)' % (_n0, _lead0))
            print('edition: skipped part %s (stamp %s, +%d min ahead)'
                  % (_n0, _g0, _lead0), file=sys.stderr)
            continue
        # طبعة أقدم من ٢٤ ساعة ما تتطبقش (main 24/12 10:52): الدمج كان بيقرا كل الأجزاء
        # بلا سقف زمني، فصف عمره ٦ أيام كان لسه بيثبّت خانته (٥ خانات كانت كده).
        _age0 = None
        try:
            _gdt1 = datetime.datetime.fromisoformat(str(_g0).replace('Z', '+00:00'))
            if _gdt1.tzinfo is None:
                _gdt1 = _gdt1.replace(tzinfo=D.TZ)
            _age0 = (NOW - _gdt1.astimezone(D.TZ)).total_seconds() / 3600.0
        except Exception:
            _age0 = None
        if _age0 is not None and _age0 > ED_STALE_PART_AFTER_H:
            _ever = [str((_e0 or {}).get('slug') or '') for _e0 in (_pd0.get('entries') or [])
                     if isinstance(_e0, dict) and _e0.get('evergreen')]
            if _ever:
                # ملف قديم لكن جواه صف عَلَمه evergreen: بيدخل **لوحده**، مش الملف كله —
                # باقي صفوفه القديمة تفضل بره (main 24/12 11:56).
                _only = [dict(_e0) for _e0 in (_pd0.get('entries') or [])
                         if isinstance(_e0, dict) and _e0.get('evergreen')]
                for _sg in _ever:
                    if _sg:
                        print('edition: row kept (evergreen): %s' % (_sg,), file=sys.stderr)
                _pd1 = dict(_pd0)
                _pd1['entries'] = _only
                _kept.append((_g0, _n0, _pd1))
                continue
            ED_FUT['stale'] = int(ED_FUT.get('stale') or 0) + 1
            print('edition file skipped (stale): %s age=%.1fh' % (_n0, _age0), file=sys.stderr)
            continue
        _kept.append((_g0, _n0, _pd0))
    _loaded = _kept
    print('edition filter: parts=%d kept=%d skipped_stale=%d threshold=%dh (main 24/12 12:02)'
          % (len(parts), len(_loaded), int(ED_FUT.get('stale') or 0), ED_STALE_PART_AFTER_H),
          file=sys.stderr)
    # سلاج متقفل له صفحة حيّة (slug-aliases.json): الصف يُنقل لسلاج الصفحة الحيّة قبل
    # الدمج، فما يبقاش صفّين لنفس الخبر في الخانة، والطبعة تعرض الصفحة اللي موجودة.
    try:
        _al = _alias_map()
    except Exception:
        _al = {}
    _al = {str(k): str(v) for k, v in (_al or {}).items() if k and v and str(k) != str(v)}
    # (main 28/12 22:30) الخبر الواحد بيبقى له سلَغ قديم وسلَغ حيّ، والريدايركت بيتولّد
    # من أكتر من مسار (slug-aliases.json، الأرشيف، التطابق التلقائي). نقل الصفوف كان
    # بيقرا slug-aliases.json بس، فتحديث بيتكتب على سلَغ قديم ما كانش بيوصل للصفحة
    # الحيّة (كوبا ٢٨/١٢: التحديث على …19b5 والصفحة اللي القارئ بيشوفها …27ab).
    # الخريطة الموحّدة بتقرا من نفس المصادر اللي الريدايركت بيتولّد منها.
    try:
        _alm = all_slug_aliases()
        _al = {str(k): _live_slug(str(v), _alm) for k, v in (_alm or {}).items()
               if k and v and str(k) != str(v)}
        SLUG_RESCUE['rows'] = len(_al)
        print('slug aliases: %d old slug(s) mapped to their live page (json %d + disk %d)'
              % (len(_al), len(_alias_map() or {}), len(redirect_map_from_disk() or {})),
              file=sys.stderr)
    except Exception as _swe:
        print('slug aliases failed: %r' % (_swe,), file=sys.stderr)

    def _remap(rows):
        out = []
        for e in rows:
            if not isinstance(e, dict):
                continue
            _e = dict(e)
            # خانة المصدر في مخطط صف الطبعة (main 20/12 17:02): نقبل الأسماء الثلاثة
            _e['source_url'] = str(e.get('source_url') or e.get('url') or e.get('source') or '').strip()
            _s = str(_e.get('slug') or '').strip()
            if _s in _al:
                _e['slug'] = _al[_s]
            # سلَغ مكسور (main 26/12 17:07): حروف عربية أو رموز مش من [A-Za-z0-9_-]
            # مستحيل تبقى URL. الصفحة دي تتشال لوحدها بسطر واضح، والبناء يكمل.
            if _s and not _slug_ok(_s):
                print('slug invalid: %s - dropped (%d chars outside [A-Za-z0-9_-])'
                      % (_s[:70], sum(1 for _c in _s if not (('a' <= _c <= 'z') or ('A' <= _c <= 'Z')
                                                            or ('0' <= _c <= '9') or _c in '-_'))),
                      file=sys.stderr)
                continue
            out.append(_e)
        if _al:
            # الصف الأصلي ياخد الخانة: صفوف السلاج المتقفل تتكتب الأول
            out.sort(key=lambda x: 0 if str(x.get('slug') or '').strip() in _al else 1)
        return out

    base = {}
    _base_gen = str(raw.get('generated_at') or '')
    for e in _remap(raw.get('entries') or []):
        if e.get('slot') and e.get('slug'):
            # وقت الملف على كل صف (main 26/12 19:11): وقت النشر المطبوع بياخد
            # generated_at بتاع الملف لما الصف نفسه مالوش وقت.
            e.setdefault('_pgen', _base_gen)
            base[(_slot_key(e.get('slot')), e.get('slug'))] = e
            _es = str(e.get('slug') or '')
            if _es and _base_gen > ED_INST.get(_es, ''):
                ED_INST[_es] = _base_gen
    newest = str(raw.get('generated_at') or '')
    for pgen, n, pd in _loaded:
        if pgen > newest:
            newest = pgen
        rows = _remap(pd.get('entries') or pd.get('rows') or [])
        for e in rows:
            if not (e.get('slot') and e.get('slug')):
                continue
            _key = (_slot_key(e.get('slot')), e.get('slug'))
            _es = str(e.get('slug') or '')
            if _es and pgen and pgen > ED_INST.get(_es, ''):
                ED_INST[_es] = pgen
            _cur = base.get(_key)
            # صفّ أحدث بلا متن لا يمحو متنًا مؤلَّفًا موجود: المتن هو الصفحة
            if (_cur is not None and not (e.get('body') or [])
                    and (_cur.get('body') or []) and _cur.get('authored')):
                continue
            e['_pgen'] = pgen
            base[_key] = e
    # (main 31/12 15:15) الصف اللي اتنقل بالـoverride ما يسيبش نسخة في خانته القديمة:
    # خبر واحد بخانتين = كارتين بنفس السلَغ، وواحد بعنوان قديم. الصفحة في خانة الواير،
    # فالنسخة التانية تتشال. الرقم بيتطبع في السطر الموحّد آخر البناء.
    if SEC_MIS:
        _ovr_slugs = set(SEC_MIS)
        _dropped = []
        for _k2 in [k for k in list(base) if k[1] in _ovr_slugs]:
            _ws2 = SEC_WIRE.get(_k2[1])
            if _ws2 and _k2[0] != 'section:' + _ws2:
                # (main 31/12 15:54) السطر لازم يسمّي **عنوان** الصف اللي اتشال، مش
                # الخانة بس: لو يوم من الأيام شلنا الصف الحيّ، العنوان هو اللي يعرّفنا.
                _ttl2 = str((base.get(_k2) or {}).get('headline') or '')[:70]
                del base[_k2]
                _dropped.append('%s [%s] %s' % (_k2[1], _ttl2 or 'no headline', _k2[0]))
        if _dropped:
            print('section override: dropped %d stale row(s) from the old slot: %s'
                  % (len(_dropped), ' \u00b7 '.join(_dropped[:4])), file=sys.stderr)
            SEC_DROP[:] = _dropped
    # الأحدث يكسب لكل سلَغ (main 24/12 15:20): الخبر الواحد بيبقى له صفّان في خانتين
    # (front + section:x)، والاتنين بيتطبّقوا على الصفحة، والأقدم بيغطي على الأحدث حسب
    # ترتيب التطبيق. التحديث كان بيضيع بصمت. الحل: نصّ أحدث صف بيتكتب على كل صفوف
    # السلَغ، والخانة تفضل زي ما هي (التثبيت مايتلمسش).
    try:
        _newest = {}
        for _k, _e in base.items():
            _sl = str(_e.get('slug') or '')
            if not _sl or not (_e.get('body') or []):
                continue
            _g = _ord_key(_e, _e.get('_pgen'))
            if _sl not in _newest or _iso_later(_g, _newest[_sl][0]):
                _newest[_sl] = (_g, _e)
        _conf = 0
        for _k, _e in base.items():
            _sl = str(_e.get('slug') or '')
            _hit = _newest.get(_sl)
            if not _hit or _hit[1] is _e:
                continue
            _src = _hit[1]
            _moved = []
            for _f in ('headline', 'standfirst', 'body', 'authored',
                       'source_published_at', 'source_url'):
                if _src.get(_f) and _src.get(_f) != _e.get(_f):
                    _e[_f] = _src.get(_f)
                    _moved.append(_f)
            if _moved:
                _conf += 1
                print('row conflict: %s | slot %s row (%s) took the newer text (%s): %s'
                      % (_sl, _e.get('slot'), _e.get('_pgen'), _hit[0], ','.join(_moved)),
                      file=sys.stderr)
        ED_DUP['conflicts'] = _conf
        if _conf:
            print('row conflicts resolved: %d' % _conf, file=sys.stderr)
    except Exception as _rce:
        print('row conflict guard failed: %r' % (_rce,), file=sys.stderr)
    # الأخبار اللي ليها صفوف في أكتر من خانة (main 23/12 06:26): مفتاحين لخبر واحد
    # بيفضلوا في الدمج واللي بيتطبق آخر بيكسب. رقم بس، من غير أي تغيير في الدمج.
    try:
        _by = {}
        for (_k, _s) in base:
            _by[_s] = _by.get(_s, 0) + 1
        _dupv = [v for v in _by.values() if v > 1]
        ED_DUP['slugs'] = len(_dupv)
        ED_DUP['rows'] = sum(_dupv)
        ED_DUP['max'] = max(_dupv) if _dupv else 0
        ED_DUP['first'] = sorted([_s for _s, _n in _by.items() if _n > 1])[:5]
    except Exception:
        ED_DUP['slugs'] = -1
        ED_DUP['rows'] = -1
        ED_DUP['max'] = -1
    # صفحة موجودة نصّها = أحدث صف للسلَغ من أي ملف، بأي عمر (main 26/12 19:31).
    # ممنوع يخلق صفحة جديدة من ملف قديم: السلَغ لازم يكون في الدمج أو ليه صفحة على القرص.
    _n_body_fixed = 0
    _n_stub_revived = 0
    # (main 1/1 21:00) التحويلة مش نهاية الطريق. سجل content/modified.json بيقول آخر
    # مرة اتكتب فيها ملف السلَغ ده، فمش محتاجين mtime (الـcheckout بيعيد ضبطه كل تشغيل).
    # صف ed أحدث من الوقت ده وفيه نص حقيقي بيرجّع المقال ويكتب فوق التحويلة.
    # صف أقدم، أو صف من غير نص، بيسيب التحويلة زي ما هي: الحذف محتاج نتيجة موجبة.
    # والحارس ده ما يوقفش البناء: لو ما قدرش يحكم بيكتب step note ويكمّل.
    try:
        _modB = (json.load(open(os.path.join(ROOT, 'content', 'modified.json'), encoding='utf-8')) or {}).get('slugs') or {}
    except Exception as _excM:
        _modB = {}
        print('step note: stub revive cannot read modified.json (%r) - stubs left alone' % (_excM,), file=sys.stderr)
    for _sB, (_gB, _rowB, _genB) in (ED_BODY_LATEST or {}).items():
        _curB = next((_eB for _eB in base.values() if str(_eB.get('slug') or '').strip() == _sB), None)
        _hasB = os.path.exists(os.path.join(DIST, 'news', _sB, 'index.html'))
        _stubB = False
        if _hasB:
            # (main 28/12 22:30) صفحة ريدايركت مش صفحة خبر: ممنوع نرجّعها بالصف ده.
            try:
                with open(os.path.join(DIST, 'news', _sB, 'index.html'), encoding='utf-8') as _fhB:
                    if 'http-equiv="refresh"' in _fhB.read(800):
                        _hasB = False
                        _stubB = True
            except OSError:
                pass
        if _stubB:
            try:
                _txtB = _rowB.get('body') or ''
                if isinstance(_txtB, list):
                    _txtB = ' '.join(str(_x) for _x in _txtB)
                _txtB = str(_txtB).strip()
                _atB = str((_modB.get(_sB) or {}).get('at') or '')
                _newerB = bool(_atB) and len(_txtB) >= 200 and _iso_later(_gB, _atB)
                if _newerB:
                    _hasB = True
                    _n_stub_revived += 1
                print('step note: redirect stub %s: %s (row %s, stub written %s, %d chars)'
                      % (_sB, 'REVIVED by newer ed row' if _newerB else 'left alone',
                         _gB, _atB or 'no record', len(_txtB)), file=sys.stderr)
            except Exception as _excB:
                print('step note: redirect stub %s check failed (%r) - left alone' % (_sB, _excB), file=sys.stderr)
        if _curB is None:
            if not _hasB:
                continue
            _newB = dict(_rowB)
            _newB['_pgen'] = _genB
            base[(_slot_key(_newB.get('slot')), _sB)] = _newB
            _n_body_fixed += 1
            continue
        if not _iso_later(_gB, _ord_key(_curB, _curB.get('_pgen'))):
            continue
        for _k2 in ('body', 'headline', 'standfirst', 'updated_at'):
            if _rowB.get(_k2):
                _curB[_k2] = _rowB.get(_k2)
        _curB['_pgen'] = _genB
        _n_body_fixed += 1
    # الحارس بيطبع سطره في كل بناء ولو الرقم صفر (main 26/12 20:05): حارس بيختفي
    # لما كل حاجة تمام مش ممكن تفرّق بينه وبين حارس اتكسر. صفر معلومة، والغياب مش معلومة.
    print('edition body from newest row (any age): %d slug(s)' % _n_body_fixed, file=sys.stderr)
    print('stub revive: %d redirect stub(s) revived by a newer ed row' % _n_stub_revived, file=sys.stderr)
    print('edition rows without authored_at: %d (ordered by file stamp, old behaviour)'
          % int(ED_NO_AUTHORED[0]), file=sys.stderr)
    raw['entries'] = list(base.values())
    raw['generated_at'] = newest
    raw['parts'] = parts
    print('edition parts merged: %d file(s), %d rows total' % (len(parts), len(raw['entries'])), file=sys.stderr)
    # المرجع الرسمي للإصدار (main 17:45): بنحتفظ بالصفوف هنا ونكتب الملف
    # في آخر البناء — DIST بيتمسح في نص البناء فالكتابة من هنا بتضيع.
    global ED_MERGED
    ED_MERGED = {'generated_at': raw.get('generated_at') or '', 'parts': parts,
                 'count': len(raw['entries']),
                 'entries': [{'slot': e.get('slot') or '', 'slug': e.get('slug') or '',
                              'section': str(e.get('slot') or '').replace('section:', ''),
                              'headline': e.get('headline') or '',
                              'source_url': str(e.get('source_url') or '').strip(),
                              'authored': bool(e.get('authored')),
                              'dt': str(e.get('dt') or '')} for e in raw['entries']]}
    return raw


_PUB_MAP = [None]


def _wire_pub_map():
    # وقت نشر الخبر في المصدر من ملف الواير (main 24/12 08:48). الختم على صفوف
    # الطبعة كلها هنا، لأن load_editorial هي المسار الوحيد اللي بيبني الـ2229 صف.
    # مش من published_at بتاع الصف: ده وقت الطبعة، وبيختم الصف بتاريخ غلط.
    if _PUB_MAP[0] is not None:
        return _PUB_MAP[0]
    out = {}
    for _p in (os.path.join(ROOT, 'docs', 'wire-state.json'),
               os.path.join(ROOT, 'content', 'wire-state.json'),
               os.path.join(ROOT, 'content', 'wire-state-full.json')):
        try:
            _d = json.load(open(_p, encoding='utf-8'))
        except Exception:
            continue
        for _r in (_d.get('wire') or []):
            _s = str(_r.get('slug') or '').strip()
            if _s and _r.get('published_at'):
                out[_s] = _r.get('published_at')
        if out:
            break
    _PUB_MAP[0] = out
    return out


def _apply_overrides(rows):
    try:
        _ov = json.load(open(os.path.join(ROOT, 'content', 'overrides.json'), encoding='utf-8'))
        _ovrows = _ov.get('rows') or []
    except Exception:
        return rows
    if not _ovrows or not isinstance(rows, list):
        return rows
    try:
        _alm = _alias_map() or {}
    except Exception:
        _alm = {}
    _idx = {}
    for _i, _r in enumerate(rows):
        _s = str((_r or {}).get('slug') or '').strip()
        if _s:
            _idx.setdefault(_s, []).append(_i)
    _n = 0
    for _o in _ovrows:
        if not isinstance(_o, dict):
            continue
        _s = str(_o.get('slug') or '').strip()
        if not _s or _s in UNPUBLISH:
            continue
        if _s in _alm:
            print('override dropped (slug is a redirect): %s' % _s, file=sys.stderr)
            continue
        if _s in _idx:
            # (main 27/12 08:40) أوفررايد بلا عمر كان بيغلب طبعة أحدث للأبد، فالصفحة
            # طابعها بيتجدد وجسمها بيقعد قديم. الصف بيتطبّق بس لو authored_at أحدث من
            # updated_at بتاع الطبعة؛ ولو الطبعة أحدث بيتشال بالاسم في اللوج.
            _oa = str(_o.get('authored_at') or '').strip()
            _et = ''
            for _i3 in _idx[_s]:
                _et = max(_et, str((rows[_i3] or {}).get('updated_at') or ''))
            if _oa and _et and not _iso_later(_oa, _et):
                print('override skipped: edition is newer: %s (override %s vs edition %s)'
                      % (_s, _oa, _et), file=sys.stderr)
                continue
            if not _oa:
                print('override without authored_at (applied as before): %s' % _s, file=sys.stderr)
            _touched = 0
            for _i2 in _idx[_s]:
                _row = dict(rows[_i2] or {})
                for _k, _v in _o.items():
                    if _v not in (None, ''):
                        # المتن في الملف نصّ واحد، وفي الصفوف قائمة فقرات. لو دخل
                        # نصًّا، حلقة التحقق بتعدّ حروفه فقرات فترفض الصف كله
                        # («more than twenty-four paragraphs») — وده اللي كان
                        # بيمنع أوفررايد الصالحية من الوصول للصفحة.
                        if _k == 'body' and isinstance(_v, str):
                            _v = [x.strip() for x in _v.split('\n') if x.strip()]
                        _row[_k] = _v
                rows[_i2] = _row
                _touched += 1
            print('override applied to %d row(s): %s' % (_touched, _s), file=sys.stderr)
        else:
            _row = {'slot': 'section:' + str(_o.get('section') or 'misr'),
                    'slug': _s, 'authored': True}
            _row.update({k: ([x.strip() for x in v.split('\n') if x.strip()]
                             if (k == 'body' and isinstance(v, str)) else v)
                         for k, v in _o.items() if v not in (None, '')})
            rows.append(_row)
            _idx[_s] = [len(rows) - 1]
        _n += 1
    if _n:
        print('overrides applied: %d' % _n, file=sys.stderr)
    return rows


DESK_UPD = {'applied': 0, 'skipped': []}


def _upd_norm(s):
    s = re.sub(r'<[^>]+>', ' ', s or '')
    s = re.sub(r'[^\w\s\u0600-\u06FF]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


_UPD_STOP = set('من في على إلى عن أن إن مع هذا هذه التي الذي قال قالت وكان كان قد لا ما هو هي بعد قبل بين حتى أو ثم كل بعض عند لدى منذ خلال حول ضد دون سوى'.split())


def _upd_keys(fact):
    """كلمات مفتاحية مش بصمة حرفية (main 27/12 09:08): new_fact نص مصدر والصفحة نص
    منشور، فالتطابق الحرفي بيدّي سلبيات كاذبة. بناخد أرقام + أطول الكلمات."""
    t = _upd_norm(fact).translate(str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789'))
    out = []
    for n in re.findall(r'\d+', t)[:3]:
        if n not in out:
            out.append(n)
    words = [w for w in t.split(' ') if len(w) >= 5 and w not in _UPD_STOP]
    words.sort(key=len, reverse=True)
    for w in words:
        if w not in out:
            out.append(w)
        if len(out) >= 5:
            break
    return out[:5]


def _upd_seen(fact, text):
    ks = _upd_keys(fact)
    if not ks:
        return False
    return sum(1 for k in ks if k in text) >= 2


def _apply_desk_updates(rows):
    """الغلاف: أي استثناء هنا كان بيتلم في except بتاع apply_editorial ويفضل صامت."""
    try:
        return _apply_desk_updates_inner(rows)
    except Exception as _due0:
        print('desk updates scan failed: %r' % (_due0,), file=sys.stderr)
        return rows


def _apply_desk_updates_inner(rows):
    """تحديثات الديسك (content/ed/desk-*.json → updates[]) كانت بتتكتب وتضيع:
    مفيش أي كود بيحط new_fact في صفحة. (main 27/12 09:05)
    القاعدة: فقرة عادية في آخر الجسم، append-only، واللي بيتعارض أو بيعدّي الطبعة
    بيتسمّى في اللوج ويسيبه للمحرر — البناء مش بيفصل في تعارض تحريري."""
    DESK_UPD['applied'] = 0
    DESK_UPD['skipped'] = []
    if not isinstance(rows, list):
        return rows
    try:
        _d = os.path.join(ROOT, 'content/ed')
        _names = sorted(n for n in os.listdir(_d)
                        if n.startswith('desk-') and n.endswith('.json'))
    except OSError:
        return rows
    _idx = {}
    for _r in rows:
        _s = str((_r or {}).get('slug') or '').strip()
        if _s:
            _idx.setdefault(_s, []).append(_r)
    for _n in _names:
        try:
            _p = json.load(open(os.path.join(_d, _n), encoding='utf-8'))
        except Exception:
            continue
        _gen = str(_p.get('generated_at') or '').strip()
        for _u in (_p.get('updates') or []):
            if not isinstance(_u, dict):
                continue
            _s = str(_u.get('slug') or '').strip()
            _fact = str(_u.get('new_fact') or '').strip()
            if not _s or not _fact:
                continue
            _hits = _idx.get(_s) or []
            if not _hits:
                DESK_UPD['skipped'].append((_s, _n, 'no row for slug'))
                continue
            _body = ' '.join(' '.join(_r.get('body') or []) if isinstance(_r.get('body'), list)
                             else str(_r.get('body') or '') for _r in _hits)
            if _upd_seen(_fact, _upd_norm(_body)):
                DESK_UPD['skipped'].append((_s, _n, 'already in page'))
                continue
            _ord_row = max((_ord_key(_r, _r.get('_pgen')) for _r in _hits), default='')
            if _gen and _ord_row and not _iso_later(_gen, _ord_row):
                DESK_UPD['skipped'].append((_s, _n, 'older than the page edition (%s <= %s)' % (_gen, _ord_row)))
                continue
            for _r in _hits:
                _b = _r.get('body')
                _b = list(_b) if isinstance(_b, list) else ([_b] if _b else [])
                if _fact in _b:
                    continue
                _b.append(_fact)
                _r['body'] = _b
                if _gen:
                    _r['updated_at'] = _gen
                if not str(_r.get('source_url') or '').strip() and _u.get('source_url'):
                    _r['source_url'] = str(_u.get('source_url')).strip()
            DESK_UPD['applied'] += 1
    print('desk updates applied: %d of %d'
          % (DESK_UPD['applied'], DESK_UPD['applied'] + len(DESK_UPD['skipped'])), file=sys.stderr)
    for _s, _n, _why in DESK_UPD['skipped'][:40]:
        print('desk update skipped: %s (%s, %s)' % (_s, _n, _why), file=sys.stderr)
    return rows


def load_editorial():
    return _apply_desk_updates(_apply_overrides(_load_editorial_raw()))


def _load_editorial_raw():
    try:
        raw = json.load(open(EDITORIAL, encoding='utf-8'))
        raw = _merge_edition_parts(raw)
    except FileNotFoundError:
        EDIT_STATE['state'] = 'absent'
        return _saved_editorial()
    except Exception:
        EDIT_STATE['state'] = 'unreadable'
        return _saved_editorial()
    try:
        gen = raw.get('generated_at')
        EDIT_STATE['generated_at'] = str(gen or '')
        if gen:
            g = datetime.datetime.fromisoformat(str(gen).replace('Z', '+00:00'))
            if g.tzinfo is None:
                g = g.replace(tzinfo=D.TZ)
            age = (NOW - g.astimezone(D.TZ)).total_seconds()
            if age > EDITORIAL_STALE_AFTER:
                # (main 27/12 06:00) الحالة المحفوظة ما تغلبش صف طبعة أحدث منها أبدًا.
                # البوابة كانت return بترمي كل content/ed/*.json لما editorial.json يقدم،
                # فصفحة تل أبيب فضلت بمتن 03:20 وصف 05:20 موجود (27/12 06:00).
                # من هنا: «قديم» تحذير في اللوج، والحالة المحفوظة تبقى للحالات اللي
                # مالهاش صف طبعة أصلًا (فرع «no entries» تحت).
                EDIT_STATE['state'] = 'stale'
                print('editorial: stale (age %.0fm) - using edition rows anyway'
                      % (age / 60.0), file=sys.stderr)
            if age < -600:
                EDIT_STATE['state'] = 'future'
                return _saved_editorial()
        entries = raw.get('entries')
        if not isinstance(entries, list):
            EDIT_STATE['state'] = 'no entries'
            return _saved_editorial()
    except Exception:
        EDIT_STATE['state'] = 'unreadable'
        return {}
    # صفحة بُدّلت بصفحة أخرى للخبر نفسه (slug-aliases.json): الصف يُنقل لسلاج الصفحة
    # الحيّة قبل الدمج، فلا يبقى صفّان لنفس الخبر في الخانة ولا خانة بلا صفحة.
    try:
        _al = _alias_map()
    except Exception:
        _al = {}
    _al = {str(k): str(v) for k, v in (_al or {}).items()
           if k and v and str(k) != str(v)}
    _entries = list(entries)
    if _al:
        # الصف الأصلي (سلاج الصفحة الحيّة) ياخد الخانة قبل صف السلاج المتقفل
        _entries.sort(key=lambda e: 1 if str((e or {}).get('slug') or '').strip() in _al else 0)
    rows = []
    seen = set()
    for e in _entries:
        try:
            slot = str(e.get('slot') or '').strip()
            slug = str(e.get('slug') or '').strip()
            if not slot:
                continue
            if not slug and e.get('authored'):
                _h = str(e.get('headline') or '').strip()
                if _h:
                    slug = D.slug(_h, hashlib.sha1(_h.encode('utf-8')).hexdigest()[:4])
            if not slug:
                continue
            if slug in UNPUBLISH:
                # صفحة سحبها المالك: لا صف تحريري لها، ولا إعادة إصدار من الأرشيف
                continue
            slug = _al.get(slug, slug)
            if slug in UNPUBLISH:
                continue
            key = (_slot_key(slot), slug)
            _body = e.get('body')
            if isinstance(_body, str):
                _body = [x for x in _body.split('\n')]
            if not isinstance(_body, list):
                _body = []
            rows.append({'slot': slot, 'slug': slug,
                         'id': str(e.get('id') or '').strip(),
                         'headline': str(e.get('headline') or '').strip(),
                         'standfirst': str(e.get('standfirst') or '').strip(),
                         'label': str(e.get('label') or '').strip(),
                         'position': str(e.get('position') or '').strip(),
                         'body': [str(x).strip() for x in _body if str(x).strip()][:40],
                         'authored': bool(e.get('authored')),
                         'section_lead': bool(e.get('section_lead')),  # صدارة قسم مثبتة صريحة (main 21/12 12:01)
                         'published_at': str(e.get('published_at') or '').strip(),
                         'source_published_at': _wire_pub_map().get(slug) or None,
                         'updated_at': str(e.get('updated_at') or '').strip(),
                         'event_date': str(e.get('event_date') or '').strip(),
                         'section': str(e.get('section') or '').strip(),
                         # صف الطبعة الوارد لازم يحمل رابطه (main 20/12 17:03):
                         # ده المسار اللي الصفوف الجديدة بتدخل منه، وبدونه الرابط بيضيع.
                         'source_url': str(e.get('source_url') or e.get('url') or e.get('source') or '').strip()})
            # صف واحد لكل (خانة، سلَغ): الأحدث updated_at يكسب، لا أول ملف يُقرأ.
            # (main 27/12 05:45: صفحة رجعت لورا لأن صف 03:20 غلب صف 05:20)
            _new = rows[-1]
            _prev = seen.get(key)
            if _prev is None:
                seen[key] = len(rows) - 1
            else:
                if (_new.get('updated_at') or '') > (rows[_prev].get('updated_at') or ''):
                    rows[_prev] = _new
                rows.pop()
        except Exception:
            continue
    # الدمج بالخانة: خانة يذكرها الملف الوارد تُستبدل بصفوفها كلها، وخانة لا يذكرها
    # تبقى كما هي على الموقع. الخانة قد تحمل أكثر من صف (طريقة صفوف الطبعة).
    by_slot = {}
    order = []
    for e in rows:
        if e['slot'] not in by_slot:
            by_slot[e['slot']] = []
            order.append(e['slot'])
        by_slot[e['slot']].append(e)
    saved = []
    try:
        sd = json.load(open(EDITORIAL_STATE, encoding='utf-8'))
        saved = sd.get('entries') if isinstance(sd, dict) else sd
    except Exception:
        saved = []
    _retire = set()
    for _e in entries:
        try:
            _r = _e.get('retire')
            if isinstance(_r, list):
                for _x in _r:
                    _x = str(_x or '').strip()
                    if _x:
                        _retire.add(_x)
            else:
                _x = str(_r or '').strip()
                if _x:
                    _retire.add(_x)
        except Exception:
            continue
    _retire -= set(r['slug'] for r in rows)
    incoming_keys = set((_slot_key(r['slot']), r['slug']) for r in rows)
    # Front is a single-row slot: an edition that names it replaces the saved lead outright.
    _front_named = any(r['slot'] == 'front' for r in rows)
    for e in saved or []:
        try:
            slot = str(e.get('slot') or '').strip()
            _slug = str(e.get('slug') or '').strip()
            _slug = _al.get(_slug, _slug)
            if not slot or not _slug or (_slot_key(slot), _slug) in incoming_keys:
                continue
            if _front_named and slot == 'front':
                continue
            if _slug in _retire:
                continue
            if _slug in UNPUBLISH:
                continue
            incoming_keys.add((_slot_key(slot), _slug))
            if slot not in order:
                order.append(slot)
                by_slot[slot] = []
            _b = e.get('body') if isinstance(e.get('body'), list) else []
            by_slot[slot].append({'slot': slot, 'slug': str(e.get('slug') or '').strip(),
                                  'id': str(e.get('id') or '').strip(),
                                  'headline': str(e.get('headline') or '').strip(),
                                  'standfirst': str(e.get('standfirst') or '').strip(),
                                  'label': str(e.get('label') or '').strip(),
                                  'position': str(e.get('position') or '').strip(),
                                  'body': [str(x).strip() for x in _b if str(x).strip()][:40],
                                  'authored': bool(e.get('authored')),
                                  'published_at': str(e.get('published_at') or '').strip(),
                                  'updated_at': str(e.get('updated_at') or '').strip(),
                                  'event_date': str(e.get('event_date') or '').strip(),
                                  'section': str(e.get('section') or '').strip(),
                                  # الرابط كان بيتشال هنا: الصف بيتعاد تركيبه بحقول محددة،
                                  # وsource_url مكانش في القائمة (main 20/12 17:03).
                                  'source_url': str(e.get('source_url') or e.get('url') or e.get('source') or '').strip()})
        except Exception:
            continue
    out = []
    for slot in order:
        out.extend([r for r in by_slot.get(slot, []) if r.get('slug')])
    # مؤشر الصدق: كم صفاً جاء في الطبعة، وكم صفاً في الحالة بعد الدمج، وكم صفاً
    # من الوارد لم يصل. صفر وارد مع «ok» كان يمرّ كأنه نجاح.
    _in_keys = {(_slot_key(r['slot']), r['slug']) for r in rows}
    _out_keys = {(_slot_key(r['slot']), r['slug']) for r in out}
    EDIT_STATE['incoming_rows'] = len(rows)
    EDIT_STATE['rows'] = len(out)
    EDIT_STATE['incoming_missing'] = len([k for k in _in_keys if k not in _out_keys])
    if EDIT_STATE['incoming_missing']:
        EDIT_STATE['state'] = 'inconsistent'
    EDIT_STATE['merged_from'] = 'incoming+state' if saved else 'incoming'
    # (main 30/12 10:21) الحالة ما تتكتبش هنا: هنا لسه الصفحات ما اتكتبتش. لو البناء مات
    # بعد الكتابة، البناء اللي بعده يقرا الصفوف كأنها مدموجة ومطبقة ويعديها في صمت —
    # وده اللي ضيّع تحديث القضارف. بنحتفظ بالصفوف ونكتبها في آخر main() بعد الصفحات.
    try:
        ED_STATE_PENDING[0] = {'generated_at': iso(NOW), 'entries': out}
        print('editorial state: %d row(s) staged, written after the pages' % len(out), file=sys.stderr)
    except Exception as exc:
        print('editorial state stage failed', exc, file=sys.stderr)
    if EDIT_STATE.get('state') != 'inconsistent':
        EDIT_STATE['state'] = 'ok'
    return out


RULES = os.path.join(ROOT, 'content/editorial-rules.json')
# لا يُنشر على الموقع نص من الخلاصات: كل ما يظهر مكتوب عندنا (قرار المحرر 12 ديسمبر)
EDITORIAL_ONLY = True
TEXT_MISMATCH = []  # نصوصنا التي خرجت في الصفحة مخالفة لما كُتب
RULES_STATE = {'state': 'absent', 'section_order': [], 'min_sources': 1}


def load_rules():
    """قواعد المحرر الدائمة: تُطبَّق الأجزاء القابلة للتنفيذ، والباقي إرشادي."""
    try:
        raw = json.load(open(RULES, encoding='utf-8'))
    except FileNotFoundError:
        RULES_STATE['state'] = 'absent'
        return
    except Exception:
        RULES_STATE['state'] = 'unreadable'
        return
    try:
        order = raw.get('section_order') or []
        if isinstance(order, list):
            RULES_STATE['section_order'] = [str(x).strip() for x in order
                                            if str(x).strip() in SEC_NAME]
        gate = raw.get('gate') or {}
        ms = gate.get('min_sources') if isinstance(gate, dict) else None
        if isinstance(ms, int) and 1 <= ms <= 4:
            RULES_STATE['min_sources'] = ms
        RULES_STATE['state'] = 'ok'
    except Exception:
        RULES_STATE['state'] = 'unreadable'



# ---------------- مكتبة الصور ----------------
# قاعدة المطابقة: القسم أولاً، ثم تقاطع الموضوع مع كلمات الخبر، ولا يتكرر
# الإطار نفسه في الصفحة الواحدة، وإطار القسم هو الاحتياطي.
IMG_LIB = {'frames': [], 'exclude': [], 'section_map': {}}
try:
    _lib = json.load(open(os.path.join(ROOT, 'content/img-library.json'), encoding='utf-8'))
    IMG_LIB['frames'] = _lib.get('frames') or []
    IMG_LIB['exclude'] = set(_lib.get('exclude') or [])
    IMG_LIB['section_map'] = _lib.get('section_map') or {}
except Exception as exc:
    print('image library unreadable', exc, file=sys.stderr)

SUBJECT_WORDS = {
    'طائرة': 'aircraft', 'طائرات': 'aircraft', 'مطار': 'aircraft', 'جوي': 'aircraft',
    'ميناء': 'port', 'موانئ': 'port', 'سفينة': 'ship', 'سفن': 'shipping', 'شحن': 'shipping',
    'بورصة': 'markets', 'دولار': 'markets', 'اقتصاد': 'markets', 'أسهم': 'charts',
    'القاهرة': 'cairo', 'النيل': 'nile', 'العاصمة': 'city',
    'سيناء': 'desert', 'صحراء': 'desert', 'رمال': 'dunes',
    'برلمان': 'parliament', 'حكومة': 'government', 'قمة': 'parliament', 'وزراء': 'government',
}

# موضوعات عامة لا تصلح أساسًا لاختيار صورة: مبنى حكومي لا يصلح لخبر عن مصنع
GENERIC_SUBJECTS = {'government', 'parliament', 'city'}
SPECIFIC_SUBJECTS = {v for v in SUBJECT_WORDS.values() if v not in GENERIC_SUBJECTS}
NEUTRAL_FRAME = {'id': 'neutral', 'file': '/assets/lib/neutral.jpg', 'section': 'any', 'subjects': []}


FB_DIR = os.path.join(ROOT, 'assets/fallback')
_FB = {'m': None}
SEAL_FRAME = {'id': 'seal', 'file': '/assets/lib/neutral.jpg'}
# فريمات اتقاعدت (main 23/12 13:55): أسماء مدن/منشآت محددة بتتقرا غلط على أي خبر
# مش عنها (هافانا على انتقال لاعب، بحر على خبر مدارس، سد على خبر فن). ممنوع ترجع
# من أي مسار: لا الخريطة ولا التوزيع المعتمد ولا المكتبة ولا تمريرة الفريم المصري.
RETIRED_FRAMES = {'havana', 'taiz', 'aden-port-yemen', 'supreme-court-us',
                  'weather-sea', 'dam-reservoir', 'infra-road-2', 'infra-bridge-2'}
# مصدر واحد للحقيقة (main 29/12 21:11): القايمة اللي فوق كانت ٨ أسماء بس، و
# content/frames-retired.json فيه ٧٣. الفريم اللي مش في القايمة دي الباني بيحطه،
# وبعدين تمريرة الفريم بتشيله — يعني لو التمريرة وقعت بيرجع. بنقرا الملف هنا
# كمان عشان الفريم المتقاعد مايتحطش من الأصل، مش يتنضف بعدين.
try:
    with open(os.path.join(ROOT, 'content/frames-retired.json'), encoding='utf-8') as _rfh:
        for _rx in (json.load(_rfh).get('retired') or []):
            _rn = str((_rx or {}).get('frame') or '').strip().lower()
            # (main 2/1 14:08) التطبيع هنا لازم يطابق تطبيع frame_retired حرف بحرف:
            # القايمة كانت بتتحمّل زي ما هي («neutral-cars-showroom») والبحث بينضّف
            # الاسم («cars-showroom»)، فكل متقاعد اسمه بيبدأ بـneutral- ماكانش بيتطابق
            # أبدًا. القياس على الخريطة الحقيقية: ٢٢٧ فريم، المتقاعد فيها ٣٢،
            # والكود كان بيشيل ٢ بس. ده سبب إن المكتبة شافت فريمات متقاعدة لسه بتتوزع.
            if _rn.startswith('neutral-'):
                _rn = _rn[len('neutral-'):]
            for _rx_ext in ('.jpg', '.jpeg', '.png', '.webp'):
                if _rn.endswith(_rx_ext):
                    _rn = _rn[:-len(_rx_ext)]
                    break
            if _rn.endswith('-thumb'):
                _rn = _rn[:-len('-thumb')]
            if _rn:
                RETIRED_FRAMES.add(_rn)
except Exception as _re:
    print('retired frames list unreadable: %r' % (_re,), file=sys.stderr)

# (main 2/1 14:21) frames-blocked.json: فريمات في الخريطة ومش retired، وممنوعة بالاسم
# بقواعد قائمة (أبيض وأسود، كود إنجليزي مقروء، لوجو، اسم فيه 1200x675). نفس التطبيع
# ونفس المصير: ما تتحطش من الأصل، مش تتنضف بعدين.
try:
    with open(os.path.join(ROOT, 'content', 'frames-blocked.json'), encoding='utf-8') as _bfh:
        for _bx in (json.load(_bfh).get('blocked') or []):
            _bn = str((_bx or {}).get('frame') or '').strip().lower()
            if _bn.startswith('neutral-'):
                _bn = _bn[len('neutral-'):]
            for _bx_ext in ('.jpg', '.jpeg', '.png', '.webp'):
                if _bn.endswith(_bx_ext):
                    _bn = _bn[:-len(_bx_ext)]
                    break
            if _bn.endswith('-thumb'):
                _bn = _bn[:-len('-thumb')]
            if _bn:
                RETIRED_FRAMES.add(_bn)
except Exception as _be:
    print('blocked frames list unreadable: %r' % (_be,), file=sys.stderr)


_DBG_IMG_N = [0]


def dbg_img(tag, it, path):
    """تشخيص مؤقت (main 23/12 14:55): مين اللي بيحط صورة الكارت فعلًا."""
    try:
        if _DBG_IMG_N[0] >= 15:
            return
        _DBG_IMG_N[0] += 1
        print('img source: tag=%s slug=%s section=%s file=%s'
              % (tag, str((it or {}).get('slug') or '')[:40],
                 str((it or {}).get('section') or ''),
                 os.path.basename(str(path or ''))), file=sys.stderr)
    except Exception:
        pass


def frame_retired(name):
    _n = os.path.basename(str(name or '')).strip().lower()
    if _n.startswith('neutral-'):
        _n = _n[len('neutral-'):]
    for _ext in ('.jpg', '.jpeg', '.png', '.webp'):
        if _n.endswith(_ext):
            _n = _n[:-len(_ext)]
            break
    if _n.endswith('-thumb'):
        _n = _n[:-len('-thumb')]
    return _n in RETIRED_FRAMES

WIRE_IMG_DIR = os.path.join(ROOT, 'assets', 'wire')
WIRE_IMG_BUDGET = [0]
_MAGIC = ((b'\xff\xd8\xff', '.jpg'), (b'\x89PNG\r\n\x1a', '.png'), (b'RIFF', '.webp'), (b'GIF8', '.gif'))

COUNTRY_AR = {'مصر': 'Egypt', 'صربيا': 'Serbia', 'بلغراد': 'Serbia', 'إسرائيل': 'Israel',
              'فرنسا': 'France', 'بلجيكا': 'Belgium', 'ألمانيا': 'Germany', 'بريطانيا': 'Britain',
              'لندن': 'Britain', 'أمريكا': 'United States', 'الولايات المتحدة': 'United States',
              'روسيا': 'Russia', 'تركيا': 'Turkey', 'السعودية': 'Saudi Arabia', 'الإمارات': 'UAE',
              'قطر': 'Qatar', 'العراق': 'Iraq', 'سوريا': 'Syria', 'لبنان': 'Lebanon',
              'الأردن': 'Jordan', 'فلسطين': 'Palestine', 'غزة': 'Palestine', 'ليبيا': 'Libya',
              'السودان': 'Sudan', 'اليمن': 'Yemen', 'المغرب': 'Morocco', 'تونس': 'Tunisia',
              'الجزائر': 'Algeria', 'إيران': 'Iran', 'الصين': 'China', 'اليابان': 'Japan',
              'الهند': 'India', 'أوكرانيا': 'Ukraine', 'إسبانيا': 'Spain', 'إيطاليا': 'Italy'}
PLACE_AR = {'القاهرة': 'Cairo', 'الجيزة': 'Giza', 'الإسكندرية': 'Alexandria', 'الغردقة': 'Hurghada',
            'بلغراد': 'Belgrade', 'نوفي ساد': 'Novi Sad', 'باريس': 'Paris', 'لندن': 'London',
            'برلين': 'Berlin', 'تل أبيب': 'Tel Aviv', 'القدس': 'Jerusalem', 'غزة': 'Gaza',
            'دمشق': 'Damascus', 'بغداد': 'Baghdad', 'بيروت': 'Beirut', 'عمّان': 'Amman',
            'الرياض': 'Riyadh', 'دبي': 'Dubai', 'الدوحة': 'Doha', 'طرابلس': 'Tripoli',
            'الخرطوم': 'Khartoum', 'صنعاء': 'Sanaa', 'موسكو': 'Moscow', 'أنقرة': 'Ankara',
            'إستانبول': 'Istanbul', 'بورسعيد': 'Port Said', 'السويس': 'Suez', 'أسوان': 'Aswan',
            'الأقصر': 'Luxor', 'طنطا': 'Tanta', 'المنصورة': 'Mansoura', 'أسيوط': 'Asyut'}
SUBJ_AR = {'مدرسة': 'school', 'المدارس': 'school', 'جامعة': 'university',
           'الجامعات': 'university', 'طلاب': 'students', 'الطلاب': 'students',
           'امتحان': 'exam', 'امتحانات': 'exam',
           'رياح': 'wind', 'توربين': 'turbines', 'حاويات': 'container', 'ميناء': 'port',
           'موانئ': 'port', 'قطار': 'train', 'سكة حديد': 'railway', 'محطة': 'station',
           'جسر': 'bridge', 'كوبري': 'bridge', 'طريق': 'road', 'طرق': 'road', 'سيارات': 'cars',
           'ملعب': 'stadium', 'استاد': 'stadium', 'كرة': 'football', 'مباراة': 'football',
           'محكمة': 'court', 'قضاء': 'court', 'برلمان': 'parliament', 'نواب': 'parliament',
           'مجلس النواب': 'parliament', 'مسجد': 'mosque', 'كنيسة': 'church', 'طائرة': 'aircraft',
           'طائرات': 'aircraft', 'مطار': 'aircraft', 'سفينة': 'ship', 'سفن': 'ship',
           'ناقلة': 'tanker', 'باخرة': 'ship', 'سد': 'dam', 'خزان': 'reservoir',
           'كاميرا': 'camera', 'تلفزيون': 'television', 'بث': 'broadcast', 'مزرعة': 'farm',
           'زراعة': 'agriculture', 'قمح': 'wheat', 'أهرامات': 'pyramids', 'الهرم': 'pyramids',
           'قلعة': 'fortress', 'كورنيش': 'corniche', 'شاطئ': 'beach', 'سياحة': 'tourism',
           'بورصة': 'market', 'أسهم': 'market', 'نفط': 'oil', 'بترول': 'oil'}
EVENT_AR = ('قتيل', 'قتلى', 'مقتل', 'انفجار', 'حادث', 'مباراة', 'يفوز', 'فوز', 'محاكمة',
            'انتخابات', 'جنازة', 'هجوم', 'إطلاق نار', 'حريق', 'غرق', 'زلزال',
            'اعتداء', 'اشتباك', 'إعدام')
SEC_TAG = {'siyasa': ['politics'], 'iqtisad': ['politics', 'energy'], 'riyada': ['sport'],
           'teknologia': ['media'], 'fan': ['media'], 'misr': ['city'], 'hawadeth': ['city'],
           'mohafazat': ['city'], 'tarikh': ['heritage'], 'alami': ['politics'],
           'arabi': ['politics'], 'sihha': ['city'], 'akhbar': ['city']}
SEC_EN = {'misr': 'cities', 'hawadeth': 'cities', 'mohafazat': 'cities', 'siyasa': 'politics',
          'iqtisad': 'economy', 'riyada': 'sport', 'arabi': 'politics', 'alami': 'world',
          'teknologia': 'media', 'sihha': 'health', 'fan': 'culture', 'tarikh': 'heritage',
          'akhbar': 'news'}


def fb_matcher():
    if _FB['m'] is None:
        sys.path.insert(0, FB_DIR)
        import match as _M
        _M.THRESHOLD = 3  # مطابقة شيء واحد واضح تكفي؛ الإطار لا يعارض الخبر
        _FB['m'] = _M.Matcher(os.path.join(FB_DIR, 'index.json'))
    return _FB['m']


def story_fields(it):
    """يحوّل عنوانًا عربيًا إلى حقول يقرأها مُطابق مجموعة البدائل."""
    text = (it.get('headline') or '') + ' ' + (it.get('standfirst') or '')
    country = ''
    for k, v in COUNTRY_AR.items():
        if k in text:
            country = v
            break
    place = ''
    for k, v in PLACE_AR.items():
        if k in text:
            place = v
            if not country:
                country = COUNTRY_AR.get(k, '')
            break
    tags = []
    for k, v in SUBJ_AR.items():
        if k in text and v not in tags:
            tags.append(v)
    # لا وسم موضوعي؟ نستعمل موضوع القسم حين يكون الإطار لا يدّعي مكانًا
    if not tags:
        tags = SEC_TAG.get(it.get('section') or '', [])
    kind = 'event' if any(w in text for w in EVENT_AR) else 'object'
    return {'title': it.get('headline') or '', 'country': country, 'place': place,
            'tags': tags, 'section': SEC_EN.get(it.get('section') or '', ''),
            'kind': kind}


def ar_tags(it, limit=4):
    """كلمات مفتاحية من عندنا: موضوع الخبر إن طابق قائمتنا، ويُكمَّل بكلمات من عنوانه."""
    text = (it.get('headline') or '') + ' ' + (it.get('standfirst') or '')
    out = []
    for k in SUBJ_AR:
        if k in text and k not in out:
            out.append(k)
    if len(out) < 2:
        for w in (it.get('headline') or '').replace('|', ' ').split():
            w = w.strip('«»،.:!?؛()[]')
            if len(w) >= 4 and w not in out:
                out.append(w)
            if len(out) >= 3:
                break
    return out[:limit]


def frame_caption(f):
    """سطر صادق أسفل الصورة: ما تُظهره فعلًا، ولا اسم جهة ولا مصدر."""
    if not f:
        return ''
    cap = (f.get('caption_ar') or '').strip()
    if cap:
        if f.get('general_view') and 'صورة عامة' not in cap:
            cap = cap + '، صورة عامة'
        return cap
    d = (f.get('depicts') or '').strip()
    ar = any('\u0600' <= c <= '\u06ff' for c in d)
    kind = f.get('kind') or ''
    if kind == 'place':
        base = d if ar else (f.get('place_ar') or '')
        if not base:
            base = next((a for a in (f.get('aliases') or [])
                         if any('\u0600' <= c <= '\u06ff' for c in a)), '')
        return (base + '، صورة عامة') if base else ''
    # ليست صورة الحدث نفسه: تقول ما هي، دائمًا، لا تُترك بلا تعليق
    if ar:
        return d if 'صورة عامة' in d else (d + '، صورة عامة')
    if kind in ('object', 'phenomenon', 'org'):
        ars = [a for a in (f.get('aliases') or [])
               if any('\u0600' <= c <= '\u06ff' for c in a)]
        base = max(ars, key=len) if ars else ''
        return (base + '، صورة عامة') if base else ''
    par = f.get('people_ar') or []
    return (par[0] + '، صورة رسمية') if par else ''


INCIDENT_WORDS = ('هجوم', 'هجمات', 'قصف', 'غارة', 'غارات', 'انفجار', 'استهداف', 'مقتل', 'قتلى',
                 'اشتباك', 'اشتباكات', 'إطلاق نار', 'تفجير', 'ضربة جوية', 'حرق')


def _place_caption(fid):
    """تعليق عام لصورة مكان لم يُسجَّل لها تعليق: اسم المكان من الفهرس نفسه، لا غيره."""
    try:
        _idx = json.load(open(os.path.join(PHOTO_LIB, 'index.json'), encoding='utf-8'))
        _fr = _idx['frames'] if isinstance(_idx, dict) else _idx
        _f = next((x for x in _fr if x.get('id') == fid), {})
    except Exception:
        return ''
    _place = (_f.get('place_ar') or '').strip()
    return ('%s، صورة عامة' % _place) if _place else ''


AR_COUNTRY = {'Egypt': 'مصر', 'Russia': 'روسيا', 'Israel': 'إسرائيل', 'Iran': 'إيران',
              'Qatar': 'قطر', 'Belgium': 'بلجيكا', 'Serbia': 'صربيا', 'Saudi Arabia': 'السعودية',
              'Turkey': 'تركيا', 'Ukraine': 'أوكرانيا', 'Syria': 'سوريا', 'Iraq': 'العراق',
              'Lebanon': 'لبنان', 'Jordan': 'الأردن', 'United States': 'امريكا', 'France': 'فرنسا',
              'United Kingdom': 'بريطانيا', 'Germany': 'المانيا', 'China': 'الصين',
              'Cuba': 'كوبا', 'Pakistan': 'باكستان', 'Palestine': 'فلسطين'}
FRAMES_BY_ID = {}


def _frame(fid):
    if not FRAMES_BY_ID:
        try:
            _idx = json.load(open(os.path.join(PHOTO_LIB, 'index.json'), encoding='utf-8'))
            _fr = _idx['frames'] if isinstance(_idx, dict) else _idx
            FRAMES_BY_ID.update({x.get('id'): x for x in _fr})
        except Exception:
            pass
    return FRAMES_BY_ID.get(fid) or {}


def _place_label(f):
    """اسم المكان كما يُكتب للقارئ: من تعليق الإطار، وإلا من place_ar."""
    cap = (f.get('caption_ar') or '').strip()
    if cap:
        return cap.split('،')[0].strip()
    return (f.get('place_ar') or '').strip()


def _ar_find(text, word):
    if not text or not word:
        return False
    _t = PHOTO_PICK.norm(text)
    _w = PHOTO_PICK.norm(word)
    return PHOTO_PICK._find(_t, _w) >= 0


SERVICE_WORDS = ('حملة', 'حملات', 'منافذ', 'تخفيض', 'تسهيلات', 'بطاقات', 'تعليمات', 'محاضر', 'مواعيد')


def _place_allowed(fid, it):
    """صورة مكان تُنشر إن كان المكان أو بلده في العنوان، أو ذُكر المكان في المقدمة
    في خبر ليس خبرًا خدميًا على مستوى البلد. الخبر الخدمي (حملة، مواعيد، تخفيض)
    يأخذ بطاقة مصممة: صورة العاصمة فيه زينة لا خبر."""
    f = _frame(fid)
    label = _place_label(f)
    country = AR_COUNTRY.get(f.get('country') or '', '')
    head = it.get('headline') or ''
    stand = it.get('standfirst') or ''
    if _ar_find(head, label) or _ar_find(head, country):
        return True
    if any(_ar_find(head, w) for w in SERVICE_WORDS):
        return False
    return _ar_find(stand, label) or _ar_find(stand, country)


# أسماء المدن والمحافظات المصرية (main 22/12 20:47): العنوان «الأقصر: …» أو «السويس: …»
# كان بيتقرا خبر مش مصري، فالفريم المصري بيتشال منه بالغلط — ١٠ حَيّات كاذبة كل بناء.
EG_CITY_AR = ('الأقصر', 'الاقصر', 'أسوان', 'اسوان', 'أسيوط', 'اسيوط', 'المنيا', 'السويس',
              'بورسعيد', 'دمياط', 'طنطا', 'المنصورة', 'الزقازيق', 'بنها', 'شبين الكوم',
              'كفر الشيخ', 'دمنهور', 'الإسماعيلية', 'الاسماعيلية', 'بني سويف', 'الفيوم',
              'سوهاج', 'مرسى مطروح', 'شرم الشيخ', 'الغردقة', 'العريش', 'المحلة',
              'الخصوص', 'بلبيس', 'منشأة ناصر', 'طيبة', 'إدفو', 'كوم أمبو', 'أخميم',
              'ملوي', 'سمالوط', 'قويسنا', 'أشمون', 'منوف', 'كفر الدوار', 'دسوق',
              'فارسكور', 'بلطيم', 'سيدي سالم', 'كفر الزيات', 'بسيون', 'قطور', 'الطور',
              'رأس غارب', 'سفاجا', 'أبو سمبل', 'سيوة', 'قنا')


_AR_LETTERS = 'ءآأإؤئبتثجحخدذرزسشصضطظعغفقكلمنهويىة'


def _eg_city_in(text):
    """اسم مدينة مصرية في النص. «قنا» بتتحسب بس لو واقفة لوحدها: «قناة» و«قنابل»
    و«قناص» مش مدينة (main 22/12 20:47 — والحماية من الأسماء القصيرة)."""
    _t = str(text or '')
    for _w in EG_CITY_AR:
        _i = _t.find(_w)
        while _i >= 0:
            if _w == 'قنا':
                _nxt = _t[_i + 3:_i + 4]
                if _nxt and _nxt in _AR_LETTERS:
                    _i = _t.find(_w, _i + 1)
                    continue
                return True
            return True
    return False


def story_country(it):
    """بلد الخبر (main 19/12 13:16): القسم ثم ذكر البلد في العنوان، ومش القسم لوحده.
    خبر «الحد الأدنى للأجور» في قسم اقتصاد بلدُه مصر لأن العنوان مصري بالكامل.
    صورة من بلد تانية على خبر بلده معروف ممنوعة، مش «أقل أولوية»."""
    _sec = str((it or {}).get('section') or '')
    if _sec == 'misr':
        return 'Egypt'
    _head = (it or {}).get('headline') or ''
    try:
        for _ar, _en in COUNTRY_AR.items():
            if _ar and _ar in _head:
                return _en
    except Exception:
        pass
    for _w in ('جنيه', 'مدبولي', 'مجلس الأجور', 'البنك المركزي المصري'):
        if _w in _head:
            return 'Egypt'
    # العنوان فيه مدينة مصرية؟ يبقى الخبر مصري (main 22/12 20:47).
    if _eg_city_in(_head):
        return 'Egypt'
    return None


EG_FRAME_HINTS = ('neutral-eg-', 'egypt', 'giza', 'alexandria', 'cairo', 'nile',
                  'suez', 'banha', 'aswan', 'luxor', 'parliament-of-egypt', 'city-traffic')


def frame_is_eg(f):
    """فريم مصري، بالاسم أو بالبلد. مصر بس (main 20/12 06:46): صور الإسكندرية
    والقاهرة كانت بتتحط على خبر هرمز وفيلم Dune في الصين."""
    _n = os.path.basename(str((f or {}).get('file') or '')).lower()
    if any(_h in _n for _h in EG_FRAME_HINTS):
        return True
    return str((f or {}).get('country') or '').strip().lower() in ('egypt', 'eg', 'مصر')


def story_is_eg(it):
    return str(story_country(it) or '').strip().lower() in ('egypt', 'eg', 'مصر')


def _frame_country_ok(fid, it):
    """الإطار لازم يكون من بلد الخبر، أو بلا بلد. بلد تالت = مرفوض."""
    _c = story_country(it)
    if not _c:
        return True
    try:
        _f = next((f for f in fb_matcher().frames if f.get('id') == fid), None)
    except Exception:
        return True
    if not _f:
        return True
    _fc = str(_f.get('country') or '').strip()
    return (not _fc) or _fc == _c


def photo_pick_for(it, used=None):
    """صورة حقيقية من المكتبة المحلية للخبر نفسه، أو لا صورة."""
    # main 24/12 07:39: مفيش تخمين صورة من كلمات العنوان. الصورة من source-photos.json أو مفيش.
    # الدالة اتسابت كمدخل واحد لصورة المكتبة؛ بترجع None دايمًا لحد ما يتقرر غير كده.
    return None
    if PHOTO_PICK is None:
        return None
    _body = it.get('ed_body') or it.get('body') or []
    if isinstance(_body, str):
        _body = [_body]
    entry = {'headline': it.get('headline') or '',
             'standfirst': it.get('standfirst') or '',
             'body': list(_body)[:3]}
    try:
        _used = used if isinstance(used, dict) else set(used or ())
        res = PHOTO_PICK.pick(entry, used=_used)
        # صورة الشخص/الجهة المسمّاة تُستخدم مرتين على الأكثر في البناء كله: العدّاد
        # كان على مستوى البناء لا الصفحة، فخبر ثانٍ عن ترامب كان ياخد بطاقة بدل
        # صورته. والسقف صورتان لأن التكرار الأكثر يكسر إحساس إن الصفحة محرَّرة
        # (١١ صورة زمالك على صفحة واحدة) — main 18/12 07:20.
        if res.get('action') != 'photo' and 'already used' in str(res.get('why') or ''):
            _retry = PHOTO_PICK.pick(entry, used=set())
            _rid = str(_retry.get('id') or '')
            if (_retry.get('action') == 'photo' and (_retry.get('kind') or '') in ('person', 'org')
                    and _rid and _PERSON_USES.get(_rid, 0) < 2):
                _PERSON_USES[_rid] = _PERSON_USES.get(_rid, 0) + 1
                res = _retry
    except Exception as exc:
        print('photo pick failed: %r' % (exc,), file=sys.stderr)
        return None
    if res.get('action') != 'photo':
        return None
    # صورة المكان لا تُنشر إلا إذا كان المكان نفسه مذكورًا في العنوان أو المقدمة،
    # أو كان الخبر عن البلد كله. مكان آخر يبقى بطاقة مصممة.
    if res.get('kind') == 'place' and not _place_allowed(res.get('id'), it):
        return None
    # بلد الخبر معروف؟ يبقى صورة بلد تانية ممنوعة (main 19/12 13:16).
    if not _frame_country_ok(res.get('id'), it):
        print('photo rejected (wrong country): %s' % (res.get('id'),), file=sys.stderr)
        return None
    # فريم مصري على خبر مش مصري ممنوع (main 20/12 06:46). الحارس هنا كمان لأن
    # set_lead_image بيختار صور الهيرو بعد تمريرة fix_eg_frames، فالفريم المصري
    # كان بيرجع لكروت الرئيسية من الباب ده.
    if frame_is_eg(_frame(res.get('id')) or {'file': res.get('file')}) and not story_is_eg(it):
        print('photo rejected (egyptian frame): %s' % (res.get('id'),), file=sys.stderr)
        return None
    # إطار بيدّعي موضوعًا أو مؤسسة أو شخصًا: لازم مصطلحه في العنوان نفسه
    # (main 19/12 13:13). كوبري على خبر بيانات وإعلانات = نفس غلطة التنس،
    # والمصدر هنا منتقي الديسك لا البديل العام، فالحارس على كل مسار بيختار صورة.
    if (res.get('kind') or '') in ('object', 'org', 'portrait', 'person'):
        try:
            _fr = next((f for f in fb_matcher().frames if f.get('id') == res.get('id')), None)
        except Exception:
            _fr = None
        _terms = [str(t).strip() for t in ((_fr or {}).get('match_terms') or []) if str(t).strip()]
        _head = it.get('headline') or ''
        if not any(t in _head for t in _terms):
            print('photo rejected (no term in headline): %s' % (res.get('id'),), file=sys.stderr)
            return None
    _cap = (res.get('caption_ar') or '').strip()
    if not _cap and res.get('kind') == 'place':
        _cap = _place_caption(res.get('id'))
    _out = {'file': res['file'], 'cap': _cap,
            'rep': bool(res.get('representative')),
            'kind': res.get('kind') or '',
            'credit': (res.get('credit_ar') or '').strip(),
            'licence': res.get('licence') or '', 'licence_url': res.get('licence_url') or '',
            'author': res.get('author') or '', 'id': res.get('id') or ''}
    if not _credit_ok(_out):
        print('photo rejected (credit): %s' % (_out.get('id'),), file=sys.stderr)
        return None
    # منتقي المكتبة بيرجّع فريمات محايدة (world-*, arab-*) على إنها صور، وده بيحصل
    # قبل خريطة القسم فياخد الكارت من غير ما يشوف السقف ولا الختم. القسم اللي ليه
    # جدول فريمات: الفريم المحايد مرفوض من هنا، والكارت ينزل للخريطة وبعدها الختم
    # (main 23/12 14:36).
    if str(_out.get('file') or '').startswith('/assets/fallback/') and fb_section_mapped(it):
        dbg_img('library-blocked', it, _out.get('file'))
        return None
    dbg_img('library', it, _out.get('file'))
    return _out


_BUILD_USED = {}   # عدّاد واحد للبناء كله: فريم -> عدد مرات التركيب (قرار المالك 16/12)
_MAX_ORG_USES = 5  # فريم المؤسسة يتكرر بحد أقصى؛ غيره مرة واحدة


_USED_FILES = set()  # نفس ملف الصورة ما يتكررش في البناء الواحد (main 19/12 15:14)


_ORG_COUNT = {}    # عدّاد فريمات المؤسسات وحدها، عشان الحد الأقصى يشتغل


def _mark_frame(used, frame):
    """يسجّل كل فريم اتركب فعلًا، بما فيه فريم البديل.
    المطابق بيتخطى أي فريم موجود في العدّاد، فغير المؤسسات يتقيّد من أول استخدام،
    وفريم المؤسسة يفضل متاح لحد ما يوصل الحد الأقصى وبعدها يتقيّد."""
    if not frame:
        return
    if isinstance(frame, dict):
        fid = frame.get('id')
        is_org = (frame.get('kind') or '') == 'org'
    else:
        fid, is_org = frame, False
    if not fid:
        return
    if is_org:
        _ORG_COUNT[fid] = _ORG_COUNT.get(fid, 0) + 1
        if _ORG_COUNT[fid] < _MAX_ORG_USES:
            return
        if isinstance(used, dict):
            used[fid] = _ORG_COUNT[fid]
        else:
            used.add(fid)
        return
    if isinstance(used, dict):
        used[fid] = used.get(fid, 0) + 1
    else:
        used.add(fid)


FB_ASSIGN_PATH = os.path.join(ROOT, 'content', 'fallback-assign.json')
_FB_ASSIGN = {'m': None}


def _fb_assign_map():
    if _FB_ASSIGN['m'] is None:
        try:
            with open(FB_ASSIGN_PATH, encoding='utf-8') as _fh:
                _FB_ASSIGN['m'] = (json.load(_fh) or {}).get('items') or {}
        except Exception:
            _FB_ASSIGN['m'] = {}
    return _FB_ASSIGN['m']


def assign_pick(it):
    """توزيع main المعتمد (21/12 07:00): صورة البديل لكل سلَغ من خريطة السكشن."""
    _slug = str((it or {}).get('slug') or '')
    if not _slug:
        return None
    _m = _fb_assign_map()
    _name = _m.get(_slug)
    if not _name:
        return None
    _name = str(_name)
    if _name.startswith('/'):
        _name = _name.rsplit('neutral-', 1)[-1].rsplit('.', 1)[0]
    if frame_retired(_name):
        return None
    # توزيع الديسك القديم (fallback-assign.json) لسه فيه ٦١ إسناد لفريمات برّه جدول
    # القسم: world-bridge-city على خبر عربي، world-mountains على دفاع جوي. القسم ليه
    # جدول؟ الفريم لازم يكون منه، وإلا نسيب الكارت للخريطة أو الختم (main 23/12 15:49).
    _ar = next((_a for _a, _s in SEC_SLUG.items()
                if _s == str((it or {}).get('section') or '')), '')
    _sec_frames = fb_map().get(_ar) or []
    if _sec_frames and _name not in _sec_frames:
        return None
    # توزيع الديسك القديم لحوادث: الفريم لازم يطابق نوع الحادث (main 26/12 13:35)
    if _ar == 'حوادث':
        _hw = hw_frames(it)
        if not _hw or _name not in _hw:
            return None
    if _name.startswith('eg-') and not story_is_eg(it or {}):
        return None
    if not os.path.exists(os.path.join(ROOT, 'assets', 'fallback', 'neutral-%s.jpg' % _name)):
        return None
    if not fb_charge(_name, _slug, fb_cap_for(it)):
        return None
    return {'id': 'assign:%s:%s' % (_name, _slug), 'file': '/assets/fallback/neutral-%s.jpg' % _name,
            'cap': 'صورة تعبيرية', 'kind': 'neutral'}


_NEU_CR = None


def _neutral_credits():
    """كريدت الرخصة لكل فريم محايد من content/neutral-images.json (main 26/12 13:42).
    CC BY بلا نسبة = استخدام غير قانوني، مش نقص تجميلي."""
    global _NEU_CR
    if _NEU_CR is None:
        _NEU_CR = {}
        try:
            with open(os.path.join(ROOT, 'content', 'neutral-images.json'), encoding='utf-8') as _fh:
                _d = json.load(_fh)
            for _i in (_d.get('images') or []):
                _n = str((_i or {}).get('name') or '').strip()
                _c = str((_i or {}).get('credit') or '').strip()
                if not _n or not _c:
                    continue
                _NEU_CR[_n] = {'credit': _c,
                               'url': str(_i.get('credit_url') or _i.get('source_page') or ''),
                               'licence': str(_i.get('licence') or ''),
                               'author': str(_i.get('photographer') or '')}
        except Exception as _exc:
            print('neutral credits missing: %r' % (_exc,), file=sys.stderr)
    return _NEU_CR


def _enrich_frame(res):
    """يحط كريدت الرخصة على الفريم المحايد قبل ما يتركّب في أي مكان."""
    if not isinstance(res, dict):
        return res
    _b = os.path.basename(str(res.get('file') or ''))
    if not (_b.startswith('neutral-') and _b.endswith('.jpg')):
        return res
    _c = _neutral_credits().get(_b[len('neutral-'):-4])
    if not _c:
        return res
    res = dict(res)
    res['credit_ar'] = _c['credit']
    res['author'] = _c['author']
    res['licence'] = _c['licence']
    res['licence_url'] = _c['url']
    return res


def pick_fallback(it, used):
    """إطار بديل: توزيع main المعتمد، ثم مطابقة مكان صريحة، ثم شيء لا يدّعي مكانًا."""
    _ap = assign_pick(it)
    if _ap:
        return _enrich_frame(_ap)
    # خريطة القسم الأول (main 23/12 14:06): الكارت ياخد فريم قسمه قبل أي مطابقة
    # أو مكتبة عامة. المطابقة والمكتبة بعدها لما القسم يخلص سقفه.
    _mp = fb_map_pick(it, used)
    if _mp:
        return _enrich_frame(_mp)
    # القسم عنده جدول وسقفه خلص؟ الكارت ياخد الختم. المكتبة العامة هي اللي
    # كانت بتحط سلم مول على حريق محول مياه (main 23/12 14:15).
    if fb_section_mapped(it):
        return None
    try:
        res = fb_matcher().pick(story_fields(it), used=used)
    except Exception as exc:
        print('match failed', repr(exc)[:80], file=sys.stderr)
        return SEAL_FRAME
    if res.get('action') in ('frame', 'photo') and frame_retired(res.get('id')):
        return None
    if res.get('action') in ('frame', 'photo'):
        # الفريم البديل يخضع لنفس عدّاد البناء: ممنوع يتكرر إلا لو مؤسسة
        try:
            if res.get('id') in used:
                return None
        except TypeError:
            pass
        _f = next((f for f in fb_matcher().frames if f['id'] == res['id']), None)
        # فريم مصري على خبر مش مصري ممنوع (main 20/12 06:46). البلد المجهول كان
        # بيمرّ من _frame_country_ok، فالفريم المصري كان يقع على خبر هرمز.
        if _f and frame_is_eg(_f) and not story_is_eg(it):
            return None
        _sf = story_fields(it)
        # الصورة لا بد أن تُظهر ما يسمّيه الخبر: مكان مطابق بالاسم.
        # لا إطار عام ولا موضوعي ولا من بلد آخر. بلا مطابقة: لا صورة.
        _ok = bool(_f and _sf.get('place') and (_f.get('place') or '').strip().lower()
                   == (_sf.get('place') or '').strip().lower())
        # إطارات الأشياء موقوفة: صورة الدواء ليست الدراسة، وشاشة التداول ليست تحذيرًا دوائيًا.
        # إطار المكان لا يصلح لخبر حادث: صورة سماء عريضة لا تُقرأ على أنها موقع الهجوم
        _incident = any(w in (it.get('headline') or '') for w in INCIDENT_WORDS)
        if _f and _f.get('kind') == 'place' and _incident:
            return None
        # إطار «شيء» مسموح بشرط واحد فقط: مصطلح من match_terms بيظهر حرفيًا في
        # العنوان نفسه (main 19/12 12:20). مش في الوصف ولا القسم. ولو الإدخال
        # subject_specific، ممنوع يتحط على خبر مالوش المصطلح في عنوانه.
        _head = (it.get('headline') or '')
        _terms = [str(t).strip() for t in (_f.get('match_terms') or []) if str(t).strip()] if _f else []
        _hit = next((t for t in _terms if t in _head), None)
        if _f and _f.get('subject_specific') and not _hit:
            return None
        _obj_ok = bool(_f and _f.get('kind') == 'object' and _hit)
        if _obj_ok:
            try:
                _lg = os.path.join(ROOT, 'docs', 'photo-object.log')
                os.makedirs(os.path.dirname(_lg), exist_ok=True)
                with open(_lg, 'a', encoding='utf-8') as _fh:
                    _fh.write('%s\t%s\t%s\t%s\n' % (it.get('slug') or '', _hit,
                                                       _f.get('file') or '', _head))
            except Exception:
                pass
        if not _frame_country_ok(res.get('id'), it):
            return None
        if _ok or _obj_ok or (_f and _f.get('kind') == 'portrait'):
            return {'id': res['id'], 'file': '/assets/fallback/' + os.path.basename(res['file']),
                    'cap': frame_caption(_f), 'kind': (_f.get('kind') or '')}
    return None


SEC_FRAME_SEC = {'riyada': ['sport'], 'siyasa': ['politics'], 'arabi': ['politics'],
                 'alami': ['politics'], 'iqtisad': ['energy', 'infrastructure', 'ports'],
                 'misr': ['infrastructure', 'cities', 'transport'], 'hawadeth': ['infrastructure', 'cities'],
                 'mohafazat': ['infrastructure', 'cities'], 'teknologia': ['media'], 'fan': ['media'],
                 'tarikh': ['heritage', 'religion'], 'sihha': ['cities'], 'akhbar': ['cities']}


# خريطة كادر الفالباك من الديسك (main 20/12 20:52): كادرات مرتبة لكل قسم،
# حد ٣ مرات في اليوم لنفس الكادر، وممنوع eg-* على خبر مش مصري.
FB_MAP_PATH = os.path.join(ROOT, 'content', 'fallback-map.json')
FB_USAGE_PATH = os.path.join(ROOT, 'content', 'fallback-usage.json')
_FB_MAP = None
_FB_USAGE = None


def fb_map():
    """{اسم القسم بالعربي: [كادرات بالترتيب]} من content/fallback-map.json."""
    global _FB_MAP
    if _FB_MAP is None:
        try:
            with open(FB_MAP_PATH, encoding='utf-8') as _fh:
                _d = json.load(_fh)
            _raw_map = {str(_k): [str(_x) for _x in ((_v or {}).get('frames') or [])]
                        for _k, _v in ((_d.get('sections') or {}).items())}
            # (main 2/1 14:08) الفريم المتاح = في الخريطة ∧ مش في frames-retired.json.
            # الفلترة عند التحميل مش عند كل استخدام: كل مسار بياخد من الخريطة
            # (fb_map_pick، فريم المكان، فريم الخبر الأول) كان بياخد الجدول الخام،
            # وواحد منهم بس كان بيتحقق. الفريم المتقاعد مايتحطش من الأصل.
            _FB_MAP = {}
            _n_all = _n_keep = 0
            for _k, _v in _raw_map.items():
                _keep = [x for x in _v if not frame_retired(x)]
                _n_all += len(_v)
                _n_keep += len(_keep)
                _FB_MAP[_k] = _keep
            print('fallback map: %d frame(s) available of %d (%d retired dropped), %d section(s)'
                  % (_n_keep, _n_all, _n_all - _n_keep, len(_FB_MAP)), file=sys.stderr)
        except Exception as _exc:
            print('fallback map missing: %r' % (_exc,), file=sys.stderr)
            _FB_MAP = {}
    return _FB_MAP


_FRAME_CLAIM = {
    'world-un-geneva': 'Switzerland',
    'world-city-skyline-eu': 'Europe',
    'arab-amman': 'Jordan',
    'arab-beirut-street': 'Lebanon', 'arab-beirut-minarets': 'Lebanon',
    'arab-casablanca-street': 'Morocco',
    'arab-doha-skyline': 'Qatar',
    'arab-riyadh-skyline': 'Saudi Arabia', 'arab-riyadh-plaza': 'Saudi Arabia',
    'arab-kuwait-towers': 'Kuwait',
    'arab-dubai-towers': 'UAE',
    'arab-tunis-rooftops': 'Tunisia', 'arab-tunis-clocktower': 'Tunisia',
}


def _frame_claim(name):
    """البلد اللي الكادر بيدّعيه من اسمه. فاضي = كادر عام مش بيدّعي مكانًا."""
    _n = str(name or '').strip()
    if _n.startswith('eg-'):
        return 'Egypt'
    return _FRAME_CLAIM.get(_n, '')


_FB_INDEX = None


def _fb_index():
    """ميتاداتا كادرات المكتبة بالاسم (بلد/مكان/نوع) من assets/fallback/index.json."""
    global _FB_INDEX
    if _FB_INDEX is None:
        _FB_INDEX = {}
        try:
            with open(os.path.join(ROOT, 'assets', 'fallback', 'index.json'), encoding='utf-8') as _fh:
                _d = json.load(_fh)
            _rows = _d.get('frames') if isinstance(_d, dict) else _d
            for _r in (_rows or []):
                _n = os.path.basename(str((_r or {}).get('file') or '')).replace('.jpg', '')
                if _n.startswith('neutral-'):
                    _n = _n[len('neutral-'):]
                _FB_INDEX[str((_r or {}).get('id') or _n)] = _r or {}
                if _n:
                    _FB_INDEX.setdefault(_n, _r or {})
        except Exception as _exc:
            print('fallback index missing: %r' % (_exc,), file=sys.stderr)
    return _FB_INDEX


def _fb_usage():
    """عدّاد اليوم: كادر -> السلَغات اللي خدته النهاردة.

    main 23/12 14:01: السقف يتعدّ للصفحات اللي طلعت فعلًا في البناء، مش لكل صف
    في الواير، ويتصفّر كل يوم، ولو سلَغ اتغير فريمه القديم ينزل والجديد يطلع.
    الشكل: {date, slugs: {slug: frame}, counts: {frame: n}}.
    """
    global _FB_USAGE
    if _FB_USAGE is None:
        _today = datetime.date.today().isoformat()
        try:
            with open(FB_USAGE_PATH, encoding='utf-8') as _fh:
                _u = json.load(_fh)
        except Exception:
            _u = {}
        if str(_u.get('date') or '') != _today or not isinstance(_u.get('slugs'), dict):
            _u = {'date': _today, 'slugs': {}}
        _u.setdefault('slugs', {})
        _FB_USAGE = _u
    return _FB_USAGE


def fb_charge(name, slug, cap=3):
    """حجز كادر لسلَغ في عدّاد النهاردة. False لو سقف القسم اتملى.

    السقف رقم حرفي في التوقيع مش ثابت معرّف تحت (main 23/12 14:21): القيمة
    الافتراضية بتتحسب وقت تعريف الدالة، والثابت اللي تحت مش موجود ساعتها.
    """
    _u = _fb_usage()
    _slugs = _u.setdefault('slugs', {})
    _name = str(name or '')
    _slug = str(slug or '')
    if not _name or not _slug:
        return False
    if _slugs.get(_slug) == _name:
        return True
    if sum(1 for _f in _slugs.values() if _f == _name) >= int(cap):
        return False
    _slugs[_slug] = _name
    return True


def fb_frame_count(name):
    _u = _fb_usage()
    return sum(1 for _f in (_u.get('slugs') or {}).values() if _f == str(name or ''))


# سقف الفريم لكل قسم (main 23/12 14:15): حوادث ومصر بياخدوا أكبر عدد كروت،
# فسقفهم ٥ والباقي ٣ — عشان الختم ما يبقاش هو الغالب.
FB_SECTION_CAP = {'حوادث': 5, 'مصر': 5}
FB_CAP_DEFAULT = 3


def fb_cap_for(it):
    _ar = next((_a for _a, _s in SEC_SLUG.items()
                if _s == str((it or {}).get('section') or '')), '')
    try:
        return int(FB_SECTION_CAP.get(_ar, FB_CAP_DEFAULT))
    except Exception:
        return FB_CAP_DEFAULT


def fb_section_mapped(it):
    """القسم ليه جدول فريمات؟ ساعتها بعد السقف الكارت ياخد الختم مش المكتبة."""
    _ar = next((_a for _a, _s in SEC_SLUG.items()
                if _s == str((it or {}).get('section') or '')), '')
    return bool(_ar and (fb_map().get(_ar) or []))


def fb_usage_flush():
    """بيكتب العدّاد بعد ما الصفحات اتكتبت: السلَغات اللي ملهاش صفحة على القرص
    ما بتحسبش، فالسقف بيتحكم على اللي القارئ شايفه فعلًا (main 23/12 14:01)."""
    global _FB_USAGE
    if _FB_USAGE is None:
        return
    try:
        _keep = {}
        for _s, _f in (_FB_USAGE.get('slugs') or {}).items():
            if os.path.exists(os.path.join(DIST, 'news', str(_s), 'index.html')):
                _keep[str(_s)] = str(_f)
        _counts = {}
        for _f in _keep.values():
            _counts[_f] = int(_counts.get(_f, 0) or 0) + 1
        _FB_USAGE = {'date': _FB_USAGE.get('date'), 'slugs': _keep, 'counts': _counts}
        os.makedirs(os.path.dirname(FB_USAGE_PATH), exist_ok=True)
        with open(FB_USAGE_PATH, 'w', encoding='utf-8') as _fh:
            json.dump(_FB_USAGE, _fh, ensure_ascii=False, indent=1, sort_keys=True)
            _fh.write('\n')
        print('fallback usage: %d slug(s) with a page today, %d frame(s) charged'
              % (len(_keep), len(_counts)), file=sys.stderr)
    except Exception as _exc:
        print('fallback usage not saved: %r' % (_exc,), file=sys.stderr)


_FB_BY_SLUG = {}


# فريم الحادث بيتختار بنوع الحادث مش بالقسم (main 26/12 13:35): عربية إسعاف على
# سرقة كوبري عيب ظاهر. النوع اللي مالهوش فريم مطابق (الحرائق) ماياخدش فريم خالص —
# صفر صورة أحسن من صورة مضلِّلة (قرار أشرف).
_HW_KINDS = (
    ('fire', r'حريق|النيران|الحماية المدنية|اشتعال'),
    ('court', r'محكمة|جنايات|النيابة|حبس|جلسة|قضية|حكم|استئناف|الإحالة|المحاكمة|المؤبد|السجن|المفتي'),
    ('roads', r'تصادم|دهس|انقلاب|حادث طريق|سيارة ملاكي|ميكروباص|أتوبيس|دراجة|موتوسيكل|الطريق الدائري|اصطدام|طريق'),
    ('work', r'مصنع|ورشة|انهيار|سقوط جدار|سقالة|مكبس|عقار|بناية'),
    ('injury', r'مصرع|وفاة|جثة|إصابة|مصاب|طعن|طلق ناري|غرق|مسموم|اعتداء|تحرش|مشاجرة|ضرب|تعدى|بلطجة'),
    ('police', r'سرقة|سرق|تشكيل عصابي|استيلاء|نصب|اختلاس|مسروقات|مخدرات|حشيش|هيروين|أسلحة|سلاح|ذخيرة|ترويج|ضبط|مخالفات|حملة|حملات|متهم'),
)
_HW_FRAMES = {
    # فريم الحريق وصل من ديسك الصور 26/12 13:39: عمارة مولّعة بالليل (Pexels، بلا كريدت)
    'fire': ('news-fire-building-night', 'news-fire-window-smoke'),
    # دار القضاء العالي — CC BY 3.0، الكريدت بيتطبع من neutral-images.json
    'court': ('eg-court-high-court', 'eg-government-building', 'egypt-institutional-facade'),
    'roads': ('egypt-elevated-highway', 'city-traffic', 'infra-road-2', 'eg-nile-bridge', 'egypt-rail-metro-city'),
    'work': ('factory-egypt', 'factory-machine', 'econ-factory-plant', 'egypt-dense-blocks-street'),
    'injury': ('ambulance-egypt', 'health-ambulance', 'hospital-emergency', 'hospital-corridor',
               'hospital-egypt', 'hospital-egypt-2'),
    'police': ('police-car-egypt', 'police-car-egypt-2', 'eg-cairo-street', 'eg-alexandria-street'),
}
HW_STATS = {}


def _hw_patterns():
    """أنماط النوع من content/fallback-map.json — مصدر واحد مع الحارس (main 26/12 13:56)."""
    try:
        _d = json.load(open(os.path.join(ROOT, 'content', 'fallback-map.json'), encoding='utf-8'))
        _p = ((_d.get('sections') or {}).get('حوادث') or {}).get('type_patterns') or {}
        if _p:
            return tuple((k, str(v)) for k, v in _p.items())
    except Exception as _exc:
        print('hawadeth type patterns unreadable: %r' % (_exc,), file=sys.stderr)
    return _HW_KINDS


def hw_kind(it):
    """نوع الحادث من العنوان والملخص. فاضي = النوع مش معروف."""
    _t = str((it or {}).get('headline') or '') + ' ' + str((it or {}).get('standfirst') or '')
    for _k, _p in _hw_patterns():
        if re.search(_p, _t):
            return _k
    return ''


def hw_frames(it):
    """فرامات نوع الحادث من نفس الملف. () = النوع مالوش فريم مطابق، فالكارت بلا صورة."""
    _k = hw_kind(it)
    try:
        _d = json.load(open(os.path.join(ROOT, 'content', 'fallback-map.json'), encoding='utf-8'))
        _g = ((_d.get('sections') or {}).get('حوادث') or {}).get('type_frames') or {}
        if _g:
            return tuple(str(x) for x in (_g.get(_k) or ()))
    except Exception:
        pass
    return _HW_FRAMES.get(_k, ())


def fb_map_pick(it, used):
    """كادر القسم من خريطة الديسك: بالترتيب، بلا تكرار في البناء، وبحد ٣ في اليوم.

    العدّاد بيتحسب لكل خبر مرة واحدة (main 21/12 07:06): نفس الخبر بيتعرض في
    الرئيسية والقسم وصفحته، فكان بيتحسب ٣ مرات ويستهلك الكادر لوحده — وبعد شوية
    كل الكادرات توصل ٣ والباقي كله يقع على صورة واحدة.
    """
    _m = fb_map()
    if not _m:
        return None
    _slug0 = str((it or {}).get('slug') or '')
    if _slug0 and _slug0 in _FB_BY_SLUG:
        _hit0 = _FB_BY_SLUG[_slug0]
        return dict(_hit0) if _hit0 else None
    # توزيع main المعتمد أولًا (21/12 07:00): نفس السقف ونفس قاعدة الهوية.
    _ap0 = assign_pick(it)
    if _ap0:
        if _slug0:
            _FB_BY_SLUG[_slug0] = _ap0
        return _ap0
    _sec = str((it or {}).get('section') or '')
    _ar = next((_a for _a, _s in SEC_SLUG.items() if _s == _sec), '')
    _list = _m.get(_ar) or []
    if not _list:
        return None
    # حوادث: النوع بيحكم، مش جدول القسم (main 26/12 13:35)
    if _ar == 'حوادث':
        _k = hw_kind(it) or 'unknown'
        HW_STATS[_k] = HW_STATS.get(_k, 0) + 1
        _list = list(hw_frames(it))
        if not _list:
            return None
    _eg_ok = story_is_eg(it or {})
    _sc = story_country(it or {})
    _cap = fb_cap_for(it)
    # main 26/12 20:37: «أول فريم يعدّي الحارس» معناه فريم واحد فعّال لكل قسم،
    # والمكتبة كلها ميتة. الترتيب بقى بالأقل استخدامًا النهاردة، والتعادل بترتيب
    # الخريطة (مستقر). الحارس بيتطبق جوه اللوب بعد الترتيب — مش قبله.
    try:
        _list = [n for _, n in sorted(enumerate(_list),
                                      key=lambda p: (fb_frame_count(p[1]), p[0]))]
    except Exception as _sexc:
        print('frame order failed: %r' % (_sexc,), file=sys.stderr)
    for _name in _list:
        _fid = 'map:' + _name
        if frame_retired(_name):
            continue
        if _fid in used:
            continue
        if fb_frame_count(_name) >= _cap:
            continue
        if _name.startswith('eg-') and not _eg_ok:
            continue
        if not os.path.exists(os.path.join(ROOT, 'assets', 'fallback', 'neutral-%s.jpg' % _name)):
            continue
        # بلد الخبر معروف؟ كادر بيدّعي بلد تاني مش بديل (main 20/12 20:59): سماء
        # أوروبية على خبر أميركي كذب بصري، حتى لو القسم صح. الخريطة مش معاها بلد
        # لكل كادر، فالادّعاء بيتقرا من الاسم — والأسماء العامة (world-globe،
        # world-airport-terminal، econ-*، health-*، sport-*) مش بتدّعي مكان.
        _fco = _frame_claim(_name)
        if _sc and _fco and _fco != _sc:
            continue
        if not fb_charge(_name, _slug0, _cap):
            continue
        _res = {'id': _fid, 'file': '/assets/fallback/neutral-%s.jpg' % _name,
                'cap': 'صورة تعبيرية', 'kind': 'neutral'}
        if _slug0:
            _FB_BY_SLUG[_slug0] = _res
        return _res
    # كل كادرات القسم وصلت السقف: مفيش فريم، والكارت ياخد الختم (main 23/12 14:06).
    return None


def fix_eg_frames(seq):
    """آخر تمريرة على كل صف: أي فريم مصري على خبر مش مصري يتبدل بفريم غير مصري
    (main 20/12 06:46). الحراسة في الاختيار مش كفاية — فيه أكتر من مسار بيحط صورة،
    والتمريرة دي بتقفل الطريق على كلهم."""
    _dir = os.path.join(ROOT, 'assets', 'fallback')
    try:
        _files = sorted(_f for _f in os.listdir(_dir)
                        if _f.lower().endswith(('.jpg', '.jpeg', '.png', '.webp'))
                        and not any(_h in _f.lower() for _h in EG_FRAME_HINTS)
                        and not frame_retired(_f))
    except OSError:
        _files = []
    if not _files:
        print('egyptian frame sweep: no non-egyptian frame on disk', file=sys.stderr)
        return
    n = 0
    _moved = []
    for it in seq:
        try:
            if story_is_eg(it):
                continue
            _changed = False
            for _key in ('image', 'front_image'):
                _im = str(it.get(_key) or '')
                if not _im.startswith('/assets/fallback/') or not frame_is_eg({'file': _im}):
                    continue
                # التشخيص (main 23/12 14:55) أثبت إن التمريرة دي هي اللي بتحط
                # فريم عشوائي: abu-simbel-temple وaden-port-yemen على أخبار فن وسياسة.
                # البديل بقى من جدول القسم، ولو القسم خلص سقفه -> الختم (main 23/12 14:36).
                _rep = fb_map_pick(it, set())
                if _rep:
                    dbg_img('egfix-map', it, _rep['file'])
                    it[_key] = _rep['file']
                else:
                    dbg_img('egfix-seal', it, SEAL_FRAME['file'])
                    it[_key] = SEAL_FRAME['file']
                _changed = True
            if _changed:
                it['img_caption'] = 'صورة تعبيرية'
                _moved.append(str(it.get('slug') or ''))
                n += 1
        except Exception:
            continue
    print('egyptian frames moved off non-egyptian stories: %d' % n, file=sys.stderr)
    # تشخيص مؤقت مقروء على الهوست: كام فريم في القائمة وكام واحد اتحرك
    try:
        os.makedirs(DIST, exist_ok=True)
        with open(os.path.join(DIST, 'eg-frames.log'), 'w', encoding='utf-8') as _fh:
            _fh.write('pool=%d moved=%d\n' % (len(_files), n))
            for _s in _moved[:12]:
                _fh.write('%s\n' % _s)
    except Exception:
        pass


def demote_drawing_cards(seq):
    """الرسمة التوضيحية تفضل صورة الصفحة، مش صورة الكارت (قرار المالك 18/12 20:28).

    الكارت اللي كان بياخد «رسم توضيحي» ياخد صورة فوتوغرافية عامة من المكتبة،
    والكابشن «صورة تعبيرية» يقول إنها مش صورة الحدث.
    """
    used = set()
    n = 0
    for it in seq:
        _im0 = str(it.get('image') or '')
        # مش بنعتمد على العلم لوحده: الرسمة بتتعرف من مسارها كمان (18/12 20:53)
        if not (it.get('img_illustrative') or _im0.startswith('/assets/explain/')):
            continue
        _f = neutral_photo(used, it)
        if not _f:
            # آخر حل: أي صورة فوتوغرافية من المكتبة، وممنوع نرجع رسمة لكارت (main 18/12 20:53)
            try:
                _f = next((f for f in fb_matcher().frames
                           if str(f.get('file') or '').lower().endswith(('.jpg', '.jpeg', '.png', '.webp'))
                           and not frame_retired(f.get('id') or f.get('file'))), None)
            except Exception:
                _f = None
        if not _f:
            continue
        used.add(_f['id'])
        it['image'] = '/assets/fallback/' + os.path.basename(_f['file'])
        it['img_local'] = True
        it['img_illustrative'] = False
        it['img_caption'] = 'صورة تعبيرية'
        it['img_credit'] = ''
        it['img_credit_url'] = ''
        it['img_credit_short'] = ''
        n += 1
    print('drawing cards replaced with a generic photo: %d' % n, file=sys.stderr)


def generic_photo(used, it=None):
    """أقرب صورة فوتوغرافية عامة غير مستخدمة من المكتبة، لما مفيش مطابقة مكان.

    صاحب الموقع (18/12 20:28): صورة عامة فوتوغرافية عادي، مش إطار ولا رسم.
    الأقرب للموضوع الأول: صورة من موضوع القسم، وبعدها أي صورة عامة.
    """
    try:
        frames = fb_matcher().frames
    except Exception:
        return None
    _mp = fb_map_pick(it, used)
    if _mp:
        return _mp
    want = SEC_FRAME_SEC.get((it or {}).get('section') or '', [])

    def _ok(f):
        if f.get('id') in used:
            return False
        if frame_retired(f.get('id') or f.get('file')):
            return False
        if not str(f.get('file') or '').lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
            return False
        if str(f.get('kind') or '') in ('frame', 'drawing', 'icon'):
            return False
        # الصورة العامة ما تدّعيش موضوعًا بعينه (main 19/12 12:28): مبنى بعينه أو
        # شخص أو شيء محدد يخص خبره هو، ومش بديل عام لأي خبر. المحكمة العليا الأميركية
        # كانت بتتحط على خبر احتجاجات فرنسا لأن قسمها politics.
        if str(f.get('kind') or '') in ('org', 'object', 'portrait'):
            return False
        if f.get('subject_specific') or (f.get('match_terms') or []):
            return False
        # بلد الخبر معروف؟ الفريم لازم يكون منه أو بلا بلد (main 19/12 13:16)
        _sc = story_country(it or {})
        if _sc and str(f.get('country') or '').strip() and str(f.get('country')).strip() != _sc:
            return False
        # فريم مصري على خبر مش مصري ممنوع، حتى لو الفهرس مالوش بلد (main 20/12 06:46)
        if frame_is_eg(f) and not story_is_eg(it or {}):
            return False
        return True

    if want:
        # فريم القسم لازم يكون بلا بلد ولا مكان، زي section_frame بالظبط
        for f in frames:
            if _ok(f) and f.get('section') in want and not f.get('country') and not f.get('place'):
                return f
    for f in frames:
        if _ok(f):
            return f
    return None


def neutral_photo(used, it=None):
    """المحايد (main 19/12 13:03): خبر بلا مطابقة موضوع ولا مكان ياخد صورة من
    pkg/neutral، مش مدينة من بلد تانية. الترتيب: صورة الخبر ← فريم بيدّعي موضوعًا
    أو مؤسسة أو شخصًا بمطابقة في العنوان ← فريم بمطابقة مكان ← محايد ← مفيش."""
    try:
        _d = os.path.join(ROOT, 'pkg', 'neutral')
        _files = sorted(_f for _f in os.listdir(_d)
                        if _f.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')))
    except OSError:
        return None
    if not _files:
        return None
    if not story_is_eg(it or {}):
        _files = [f for f in _files if not any(h in f.lower() for h in EG_FRAME_HINTS)]
        if not _files:
            return None
    _slug = str((it or {}).get('slug') or '')
    _h = int(hashlib.md5(_slug.encode('utf-8')).hexdigest(), 16) if _slug else 0
    for _i in range(len(_files)):
        _name = _files[(_h + _i) % len(_files)]
        _p = '/pkg/neutral/' + _name
        if _p not in used:
            return {'id': 'neutral:' + _name, 'file': _p, 'cap': 'صورة تعبيرية', 'kind': 'neutral'}
    _name = _files[_h % len(_files)]
    return {'id': 'neutral:' + _name, 'file': '/pkg/neutral/' + _name,
            'cap': 'صورة تعبيرية', 'kind': 'neutral'}


def section_frame(it, used):
    """إطار قسم لا يدّعي مكانًا: لا بلد ولا مكان في الفهرس، ولا تكرار في الصفحة."""
    try:
        frames = fb_matcher().frames
    except Exception:
        return None
    want = SEC_FRAME_SEC.get(it.get('section') or '', [])
    _eg_ok = story_is_eg(it)
    for f in frames:
        if f['id'] in used or f.get('country') or f.get('place'):
            continue
        if not _eg_ok and frame_is_eg(f):
            continue
        if want and f.get('section') not in want:
            continue
        return f
    return None


# صور المصادر: لا نُخزّن نسخة محلية إلا بحق إعادة استخدام موثّق (ملكية عامة أو CC0 أو ترخيص مفتوح).
# سطر إسناد لا يمنح حقًا. بلا حق موثّق: لا صورة من المصدر.
PHOTO_RIGHTS = {}  # slug -> {'licence': ..., 'source': ...} يُملأ فقط بعد التحقق
# صور المصادر الحقيقية (قرار المالك 18 Dec 10:21): تُربط بالسلاج من خريطة الديسك،
# لا يُخمَّن مسار من اسم السلاج. السجل الداخلي في content/photo-provenance.json.
_SP_AT_USE = [0]
SOURCE_PHOTOS = {}
# عدّاد الربط التلقائي (main 24/12 21:27): بيتطبع في آخر البناء عشان يفضل في build-notes.
_PH_AUTO = [0, 0]
SOURCE_CREDITS = {}
SOURCE_CREDIT_URLS = {}
# كريدت الصورة بييجي من الكارت، والكابشن بتاعه كمان (main 1/1 11:14):
# الكارت بيكتب «صورة تعبيرية — الصورة: بيكسلز» وده أصدق من كابشن الفريم
# العام، لأنه بيحمل الكريدت اللي قاعدة الفريم ما تعرفهوش. الخريطة دي هي
# المكان الوحيد اللي بيتقرأ منه الكابشن، زي SOURCE_CREDITS بالظبط.
SOURCE_CAPTIONS = {}
# (main 1/1 11:36) تشخيص دائم: كارت موجود والخرطة ما لقيتهوش. بيسجّل سلَغات
# الكروت من نفس الملف اللي البناء بيقرأه، ومسار الملف وحجمه، عشان نعرف لو
# البناء بيقرأ ملف تاني غير اللي في الـsha.
_CARD_SLUGS = set()
_CARDS_PATH = ''
_CARDS_SIZE = 0
try:
    _cpath = os.path.join(ROOT, 'content/source-photos.json')
    _CARDS_PATH = os.path.abspath(_cpath)
    _CARDS_SIZE = os.path.getsize(_cpath)
    _cd0 = json.load(open(_cpath, encoding='utf-8'))
    _CARD_SLUGS = set(str(_k).strip() for _k in ((_cd0.get('cards') or {}) if isinstance(_cd0, dict) else {}))
except (OSError, ValueError):
    _CARD_SLUGS = set()
_CARD_DIAG = [0, 0]
PURGED_LOGOS = []


def _photo_is_logo(_path):
    """True لو الصورة لوجو/جرافيك مسطح. None لو مفيش Pillow (يتسجل في اللوج)."""
    try:
        from PIL import Image as _PImage
        from collections import Counter as _PCounter
    except Exception:
        return None
    try:
        _im = _PImage.open(_path)
        _g = _im.convert('RGB').resize((160, 90))
        _px = list(_g.getdata())
    except Exception:
        return False
    _total = len(_px) or 1
    _q = [(_r >> 4, _gg >> 4, _b >> 4) for _r, _gg, _b in _px]
    _c = _PCounter(_q)
    _top3 = sum(_n for _, _n in _c.most_common(3)) / _total
    _distinct = len(_c)
    _bw = sum(1 for _r, _gg, _b in _px
              if (_r > 240 and _gg > 240 and _b > 240) or (_r < 15 and _gg < 15 and _b < 15)) / _total
    if _distinct <= 40:
        return True
    if _top3 >= 0.85 and _distinct <= 80:
        return True
    if _bw >= 0.80 and _top3 >= 0.70:
        return True
    # خلفية فاتحة جدًا + ألوان قليلة (flat_logo)
    try:
        _g2 = _im.convert('RGB').resize((80, 45))
        _px2 = list(_g2.getdata())
        _n2 = len(_px2) or 1
        _light = 0
        for _r, _gg, _b in _px2:
            _mx, _mn = max(_r, _gg, _b), min(_r, _gg, _b)
            if _mx / 255.0 > 0.75 and (0 if _mx == 0 else (_mx - _mn) / float(_mx)) < 0.12:
                _light += 1
        if (100.0 * _light / _n2) >= 85 and len(set(_px2)) < 1500:
            return True
    except Exception:
        pass
    return False
# قايمة استبعاد الديسك (main 22/12 07:01): content/photo-exclusions.json كانت بتتكتب
# ومكنش حد بيقراها، فصورة مرفوضة كانت تفضل تظهر. البناء بقى بيسقط أي سلَغ فيها،
# والكارت بياخد البديل المعتمد من fallback-assign بدل الصورة المرفوضة.
EXCLUDED_PHOTOS = set()
NO_IMAGE_SLUGS = set()
try:
    _pe0 = json.load(open(os.path.join(ROOT, 'content/photo-exclusions.json'), encoding='utf-8'))
    for _r0 in (_pe0.get('no_image') or []):
        _s0 = str(_r0 or '').strip()
        if _s0:
            NO_IMAGE_SLUGS.add(_s0)
except (OSError, ValueError):
    NO_IMAGE_SLUGS = set()
BANNED_CREDITS = ('سكاي نيوز', 'sky news', 'skynews', 'sky-news')
BANNED_CREDIT_DROPS = []
try:
    _pe = json.load(open(os.path.join(ROOT, 'content/photo-exclusions.json'), encoding='utf-8'))
    for _r in (_pe.get('reject') or []):
        _ex = str((_r or {}).get('slug') or '').strip()
        if _ex:
            EXCLUDED_PHOTOS.add(_ex)
except (OSError, ValueError):
    EXCLUDED_PHOTOS = set()
try:
    _sp = json.load(open(os.path.join(ROOT, 'content/source-photos.json'), encoding='utf-8'))
    for _slug, _v in (_sp.get('cards') or {}).items():
        _img = (_v or {}).get('image') or ''
        if _slug and _img:
            if str(_slug).strip() in EXCLUDED_PHOTOS:
                print('source photo excluded by the desk: %s' % (_slug,), file=sys.stderr)
                continue
            # كريدت من مصدر ممنوع (main 30/12 06:42): «سكاي نيوز» وأخواتها. الصورة
            # والكريدت الاتنين بيسقطوا من الخريطة، والكارت بياخد فريم القسم بدل ما
            # التمريرة تصلّحها كل بناء من جديد والرقم يفضل 19.
            _crb = str((_v or {}).get('credit') or '').strip()
            if _crb and any(_b in _crb.lower() for _b in BANNED_CREDITS):
                print('banned-credit photo dropped: %s (%s)' % (_slug, _crb), file=sys.stderr)
                BANNED_CREDIT_DROPS.append(str(_slug).strip())
                continue
            # HEAD قبل الكارت (main 20/12 06:46): أي /assets/news/ مش موجود أو فاضي
            # على القرص بيطلع صورة مكسورة على الهوست. الفحص محلي قبل النشر،
            # والمدخل يسقط فالكارت ياخد صورة محايدة بدل المكسورة.
            if str(_img).startswith('/assets/news/'):
                # صورة المصدر بتتفحص في الريبو (main 22/12 07:27): docs لوحدها بتتأخر بناء
                # واحد عن assets/news، فالصورة اللي اتجلبت بعد آخر بناء كانت الكارت بياخد
                # فريم مؤقت لبناء كامل. اللي موجود في assets/news بيتنسخ في نفس البناء،
                # فوجوده هناك كفاية. مفيش أي فحص HTTP هنا: المسار بيقلب أثناء الديبلوي.
                _rel = str(_img).lstrip('/')
                _sz = 0
                for _base in (os.path.join(ROOT, 'docs'), ROOT):
                    try:
                        _sz = os.path.getsize(os.path.join(_base, _rel))
                    except OSError:
                        _sz = 0
                    if _sz >= 2000:
                        break
                if _sz < 2000:
                    print('source photo missing on disk, card falls back: %s' % (_slug,), file=sys.stderr)
                    continue
                _logo = _photo_is_logo(os.path.join(ROOT, _rel))
                if _logo is None:
                    if '__no_pillow__' not in PURGED_LOGOS:
                        PURGED_LOGOS.append('__no_pillow__')
                elif _logo:
                    print('photo purge: %s (logo or flat graphic)' % (_slug,), file=sys.stderr)
                    PURGED_LOGOS.append(_slug)
                    continue
            SOURCE_PHOTOS[str(_slug).strip()] = _img
            # كريدت صورة المصدر (قرار أشرف ١٢ ديسمبر): «الصورة: <المصدر>» ظاهر تحت الصورة.
            _cr = str((_v or {}).get('credit') or '').strip()
            if _cr:
                SOURCE_CREDITS[str(_slug).strip()] = _cr
            _cu = str((_v or {}).get('credit_url') or '').strip()
            if _cu:
                SOURCE_CREDIT_URLS[str(_slug).strip()] = _cu
            # (main 1/1 11:14) كابشن الكارت بيتقرأ هنا مع الصورة والكريدت،
            # عشان الصورة وكابشنها يتحركوا مع بعض من نفس المكان.
            _cp = str((_v or {}).get('caption') or '').strip()
            if _cp:
                SOURCE_CAPTIONS[str(_slug).strip()] = _cp
    print('source photos: %d mapped' % len(SOURCE_PHOTOS), file=sys.stderr)
    # (main 30/12 06:42) الرقم دايمًا بيتطبع، والغياب مش معلومة (main 26/12 20:05).
    print('banned-credit dropped: %d%s' % (
        len(BANNED_CREDIT_DROPS),
        (' - ' + ' - '.join(BANNED_CREDIT_DROPS)) if BANNED_CREDIT_DROPS else ''), file=sys.stderr)
    # (main 28/12 22:36) صورة الخبر مسجّلة باسم السلَغ القديم: تتسجّل كمان باسم السلَغ
    # الحيّ، وإلا الصفحة اللي القارئ بيشوفها بتقع على فريم محايد والصورة موجودة على
    # السلَغ الميت (كوبا ٢٨/١٢: …27ab «صورة تعبيرية» و…19b5 عليها صورة هافانا).
    try:
        _n_ph = 0
        for _pk in list(SOURCE_PHOTOS.keys()):
            _lk = _live_slug(_pk)
            if not _lk or _lk == _pk:
                continue
            if _lk not in SOURCE_PHOTOS:
                SOURCE_PHOTOS[_lk] = SOURCE_PHOTOS[_pk]
                _n_ph += 1
            if SOURCE_CREDITS.get(_pk) and not SOURCE_CREDITS.get(_lk):
                SOURCE_CREDITS[_lk] = SOURCE_CREDITS[_pk]
            if SOURCE_CREDIT_URLS.get(_pk) and not SOURCE_CREDIT_URLS.get(_lk):
                SOURCE_CREDIT_URLS[_lk] = SOURCE_CREDIT_URLS[_pk]
            if SOURCE_CAPTIONS.get(_pk) and not SOURCE_CAPTIONS.get(_lk):
                SOURCE_CAPTIONS[_lk] = SOURCE_CAPTIONS[_pk]
        SLUG_RESCUE['photos'] = _n_ph
    except Exception as _phe:
        print('source photo slug alias failed: %r' % (_phe,), file=sys.stderr)
    # ربط تلقائي (main 24/12 20:59): الحلقة الناقصة كانت إن الباكدج بتوصل ومحدش بيربطها
    # بالكارت. أي صورة في assets/news اسمها <slug>.<ext> بتربط بالـslug لو له كريدت في
    # content/photo-credits.json. الكريدت إلزامي: صورة بلا كريدت مش تتنشر، وبتتعدّ في
    # السطر بدل ما تختفي. السطر بيطبع كل بناء: N اتربطت لوحدها، M مالها كريدت/سلَغ.
    _AUTO = [0, 0]
    try:
        _pc = json.load(open(os.path.join(ROOT, 'content/photo-credits.json'), encoding='utf-8'))
    except (OSError, ValueError):
        _pc = {}
    try:
        for _fn in sorted(os.listdir(os.path.join(ROOT, 'assets/news'))):
            _stem, _ext = os.path.splitext(_fn)
            if _ext.lower() not in ('.jpg', '.jpeg', '.png'):
                continue
            if _stem in SOURCE_PHOTOS or _stem in EXCLUDED_PHOTOS:
                continue
            _cred = _pc.get(_stem) or {}
            _c = str((_cred or {}).get('credit') or '').strip()
            if not _c:
                _AUTO[1] += 1
                continue
            try:
                if os.path.getsize(os.path.join(ROOT, 'assets/news', _fn)) < 2000:
                    continue
            except OSError:
                continue
            SOURCE_PHOTOS[_stem] = '/assets/news/' + _fn
            SOURCE_CREDITS[_stem] = _c
            if (_cred or {}).get('credit_url'):
                SOURCE_CREDIT_URLS[_stem] = str(_cred['credit_url'])
            _AUTO[0] += 1
    except OSError:
        pass
    # السطر بيتطبع في آخر البناء كمان (main 24/12 21:27): build-notes بيحتفظ بآخر
    # الأسطر، والسطر ده بيطلع بدري فكان بيتقص قبل ما يتكتب. العدّاد محفوظ هنا.
    _PH_AUTO[0], _PH_AUTO[1] = _AUTO[0], _AUTO[1]
    # حارس (main 24/12 13:11): اسم ملف الصورة لازم ASCII. GitHub Pages بيرجع 400
    # لأي URL فيه حرف غير ASCII، فالصورة بتظهر مكسورة. الاسم الغلط بيتشال من الخريطة
    # بدل ما يتعرض مكسور، وبيتطبع سطر لكل واحد.
    _na_names = [(k, v) for k, v in SOURCE_PHOTOS.items()
                 if any(ord(ch) > 127 for ch in str(v))]
    for _k, _v in _na_names[:10]:
        print('image name not ASCII, card falls back: %s -> %s' % (_k, _v), file=sys.stderr)
    for _k, _v in _na_names:
        SOURCE_PHOTOS.pop(_k, None)
    if _na_names:
        print('image gate: %d non-ASCII image name(s) dropped' % len(_na_names), file=sys.stderr)
    print('image gate: no_image=%d slugs, excluded=%d (main 24/12 12:02)'
          % (len(NO_IMAGE_SLUGS), len(EXCLUDED_PHOTOS)), file=sys.stderr)
except (OSError, ValueError):
    SOURCE_PHOTOS = {}
# سطر إثبات لكل بناء (main 22/12 07:52): صفر معناه الفحص اشتغل وملقاش حاجة،
# SKIPPED معناه الفحص ماشتغلش. الاتنين مش حاجة واحدة، واللوج لازم يفرّق.
if '__no_pillow__' in PURGED_LOGOS:
    print('photo purge: SKIPPED - Pillow is not installed in the build job', file=sys.stderr)
else:
    _purged = [x for x in PURGED_LOGOS if x != '__no_pillow__']
    print('photo purge: %d card(s) dropped as logo/flat graphic%s'
          % (len(_purged), (': ' + ', '.join(_purged)) if _purged else ''), file=sys.stderr)


# مواعيد الأسبوع (main 22/12 09:36): content/fixtures.json بيكتبه ديسك الرياضة، ومفيش حاجة
# في المنظومة بتولّده. سكت ٣ أيام والموقع كان بيعرض مواعيد ١٩ ديسمبر على إنها الحالية.
# السطر ده إثبات كل بناء: fresh أو STALE — تحذير ظاهر، مش فشل، والبناء بيكمل.
try:
    _fxdoc = json.load(open(os.path.join(ROOT, 'content/fixtures.json'), encoding='utf-8'))
    _fxd = str(_fxdoc.get('generated_at') or (_fxdoc.get('coverage') or {}).get('from') or '')[:10]
    try:
        _fxdate = datetime.datetime.strptime(_fxd, '%Y-%m-%d').date() if _fxd else None
    except ValueError:
        _fxdate = None
    _fxtoday = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=2))).date()
    if _fxdate is None:
        print('fixtures: SKIPPED - no generated_at in content/fixtures.json', file=sys.stderr)
    elif (_fxtoday - _fxdate).days > 2:
        print('fixtures: STALE - last updated %s (%d days old)' % (_fxd, (_fxtoday - _fxdate).days), file=sys.stderr)
    else:
        print('fixtures: fresh - last updated %s (%d day(s) old)' % (_fxd, (_fxtoday - _fxdate).days), file=sys.stderr)
except (OSError, ValueError) as _fxexc:
    print('fixtures: SKIPPED - cannot read content/fixtures.json (%r)' % (_fxexc,), file=sys.stderr)


# ملف النتايج (main 22/12 09:37): content/live.json بيتكتب بإيد أو من الديسك — مفيش جلب
# تلقائي ليه في المنظومة. آخر كتابة كانت ٢١ ديسمبر ١٢:٤١ ص، وقسم النتايج فضل ساعات
# بيقول إنه قديم من غير ما حد ياخد باله. السطر ده إثبات كل بناء؛ والبانر على /live/
# بيفضل ظاهر زي ما هو — الاتنين مع بعض، مش واحد بدل التاني.
try:
    _lvdoc = json.load(open(os.path.join(ROOT, 'content/live.json'), encoding='utf-8'))
    _lvs = str(_lvdoc.get('updated') or _lvdoc.get('generated_at_cairo') or '')
    _lvdt = None
    for _lvf in ('%Y-%m-%dT%H:%M:%S%z', '%Y-%m-%dT%H:%M%z'):
        try:
            _lvdt = datetime.datetime.strptime(_lvs, _lvf)
            break
        except ValueError:
            continue
    if _lvdt is None:
        print('live: SKIPPED - no readable updated in content/live.json', file=sys.stderr)
    else:
        _lvh = (datetime.datetime.now(_lvdt.tzinfo) - _lvdt).total_seconds() / 3600.0
        print('live: results last updated %s (%.1fh old)%s'
              % (_lvdt.strftime('%Y-%m-%d %H:%M'), _lvh,
                 ' STALE - over 6h' if _lvh > 6 else ''), file=sys.stderr)
except (OSError, ValueError) as _lvexc:
    print('live: SKIPPED - cannot read content/live.json (%r)' % (_lvexc,), file=sys.stderr)


_PHOTO_CAPTIONS = {}
try:
    _pc = json.load(open(os.path.join(ROOT, 'content/photo-captions.json'), encoding='utf-8'))
    _PHOTO_CAPTIONS = {str(k).strip(): str(v).strip() for k, v in (_pc.get('captions') or {}).items()}
except (OSError, ValueError):
    _PHOTO_CAPTIONS = {}


# صور محمد منير الثلاث (main 21/12 12:15): كل واحدة بكريدتها بالحرف. القاعدة بتدوّر
# عليهم بالتبادل عشان مفيش كارتين متجاورين بنفس الصورة، وأي صورة أصلية على assets/news
# بتغلب القاعدة.
_MOUNIR_IDX = [0]
_MOUNIR_PREV = [None]
_MOUNIR_IMGS = [
    ("/assets/news/rhyl-mhmd-mnyr-wzara-althqafa-tna-alkynj-bad-msyra-ghyrt-alaghnya-almsrya.jpg",
     'الصورة: <a href="https://commons.wikimedia.org/wiki/File:Mohamed_Mounir_in_Hammamet_2017.jpg" rel="noopener">'
     'Issam Barhoumi</a> / ويكيميديا كومنز — <a href="https://creativecommons.org/licenses/by-sa/3.0/" rel="noopener">'
     'CC BY-SA 3.0</a>'),
]


# كريدت الصورة: دومين خام مش اسم ناشر (main 24/12 13:43). الأسماء من جدول الخلاصات
# نفسه (نفس تسمية الموقع للناشر) + الاسمين اللي الديسك أكدهم. أي دومين مش في الخريطة
# بيفضل زي ما هو — مفيش اختراع أسماء.
CREDIT_DOMAINS = {
    'biz.heraldcorp.com': 'هيرالد بيزنس',
    'sfegypt.com': 'سمارت فاينانس',
    'almodon.com': 'المدن',
    'almasryalyoum.com': 'المصري اليوم',
    'alhurra.com': 'الحرة',
    'dw.com': 'DW عربية',
    'youm7.com': 'اليوم السابع',
    'shorouknews.com': 'الشروق',
    'al-sharq.com': 'الشرق',
    'aleqt.com': 'الاقتصادية',
    'alarabiya.net': 'العربية',
    'alaraby.co.uk': 'العربي الجديد',
    'masrawy.com': 'مصراوي',
    'aawsat.com': 'الشرق الأوسط',
    'aljazeera.net': 'الجزيرة نت',
    'independentarabia.com': 'اندبندنت عربية',
    'cairo24.com': 'القاهرة ٢٤',
    'elbalad.news': 'صدى البلد',
    'aa.com.tr': 'الأناضول عربي',
    'noonpost.com': 'نون بوست',
}


def _credit_name(s):
    """سطر حقوق الصورة: دومين خام يتحوّل لاسم الناشر (main 24/12 13:43)."""
    t = str(s or '').strip()
    m = re.match(r'^الصورة:\s*([a-z0-9.\-]+\.[a-z]{2,})\s*$', t)
    if m:
        _ar = CREDIT_DOMAINS.get(m.group(1).lower())
        if _ar:
            return 'الصورة: ' + _ar
    return t


def apply_source_photos(seq):
    """خريطة صور المصدر تُطبَّق عند نقطة الاستخدام: صفوف الطبعة تُنشأ بعد خطوة
    الصور، فكانت تخرج بلا صورة وتسقط على فريم القسم (18/12 18:43)."""
    _n = 0
    # العدّاد مايتصفّرش مع كل نداء (main 21/12 12:15): apply_source_photos بتتنادى على
    # قوائم مختلفة في البناء، ولو صفّرنا كل مرة أول خبر منير في كل قائمة ياخد نفس الصورة.
    for _it in seq:
        # البوابة في خطوة الصور كانت بتتغلب هنا (main 24/12 12:11): apply_source_photos
        # بتتنادى عند نقطة الاستخدام وبتحطّ صورة المصدر من جديد، فالصفحة كانت تفضل
        # بصورة بعد ما البوابة شالتها. الحاجز بقى هنا كمان.
        if ((_it.get('slug') or '').strip() in NO_IMAGE_SLUGS
                or (_it.get('slug') or '').strip() in EXCLUDED_PHOTOS):
            # main 29/12 07:10: القايمة `reject` في photo-exclusions.json كانت بتسقط
            # الصورة من الخريطة بس، والصف بيجي من الطبعة وفيه image جاهز، فالصورة
            # المرفوضة تفضل على الصفحة. البوابة بقت تشملها هنا كمان.
            _it['image'] = None
            _it['thumb'] = ''
            _it['img_none'] = True
            _it['img_credit'] = ''
            _it['img_caption'] = ''
            continue
        _p = SOURCE_PHOTOS.get((_it.get('slug') or '').strip())
        # قاعدة منير (main 21/12 12:11): أي خبر فيه «منير» في العنوان أو الوصف بياخد
        # صورة محمد منير نفسها بنفس الكريدت، بدل ما نصلّح خبر خبر. صورة الخبر الأصلية
        # (assets/news) بتغلب القاعدة، فمافيش استبدال لصورة حقيقية موجودة.
        if not _p:
            _txt = (_it.get('headline') or '') + ' ' + (_it.get('standfirst') or '')
            if 'محمد منير' in _txt and not str(_it.get('image') or '').startswith('/assets/news/'):
                _pick = _MOUNIR_IMGS[_MOUNIR_IDX[0] % len(_MOUNIR_IMGS)]
                for _k in range(len(_MOUNIR_IMGS)):
                    _c = _MOUNIR_IMGS[(_MOUNIR_IDX[0] + _k) % len(_MOUNIR_IMGS)]
                    if _c[0] != _MOUNIR_PREV[0]:
                        _pick = _c
                        break
                _MOUNIR_IDX[0] += 1
                _MOUNIR_PREV[0] = _pick[0]
                _it['image'] = _pick[0]
                _it['thumb'] = _pick[0]
                _it['img_local'] = True
                _it['img_source_photo'] = True
                _it['img_none'] = False
                _it['img_credit'] = _pick[1]
                _it['img_credit_url'] = ''
                _it['img_alt'] = _it.get('headline') or ''
                continue
        if not _p:
            continue
        if _it.get('image') != _p:
            _n += 1
        _it['image'] = _p
        _it['thumb'] = _p
        _it['img_local'] = True
        _it['img_source_photo'] = True
        _it['img_library'] = True
        _it['img_none'] = False
        _cr = SOURCE_CREDITS.get((_it.get('slug') or '').strip())
        if _cr:
            _it['img_credit'] = _cr
            _it['img_credit_url'] = SOURCE_CREDIT_URLS.get((_it.get('slug') or '').strip()) or ''
        _cap = _PHOTO_CAPTIONS.get((_it.get('slug') or '').strip())
        _it['img_caption'] = _cap or ''
        _it['img_alt'] = (_cap or _it.get('headline') or '')
    # كارت برخصة CC مرجع نهائي (main 24/12 13:51): صورة مرخّصة مايتستبدلش بصورة بلا
    # ترخيص من خط الجلب التلقائي. الكارت هو المرجع، وبيتطبّق في كل بناء.
    try:
        _ccn = 0
        for _it in seq:
            _sl = (_it.get('slug') or '').strip()
            _cu = str(SOURCE_CREDIT_URLS.get(_sl) or '')
            if 'creativecommons.org' not in _cu:
                continue
            _cp = SOURCE_PHOTOS.get(_sl)
            if not _cp:
                continue
            if _it.get('image') != _cp:
                _it['image'] = _cp
                _it['thumb'] = _cp
                _it['img_local'] = True
                _it['img_source_photo'] = True
                _it['img_none'] = False
                _ccn += 1
            _ccr = SOURCE_CREDITS.get(_sl)
            if _ccr:
                _it['img_credit'] = _ccr
            _it['img_credit_url'] = _cu
        if _ccn:
            print('cc card guard: %d image(s) restored from a licensed card' % _ccn, file=sys.stderr)
    except Exception as _cce:
        print('cc card guard failed: %r' % (_cce,), file=sys.stderr)

    # صورة المصدر المرجع النهائي (main 25/12 07:51): الـog:image كان بياخد صورة المصدر
    # وصفحة الخبر بتفضل على الختم، والكريدت بيتطبع تحت الختم — كريدت ناشر على صورة
    # مش موجودة. القاعدة: أي سلَغ له صورة في SOURCE_PHOTOS بتتحط على الكارت وصفحة الخبر
    # في آخر تمريرة، والكريدت بتاعها هو اللي بيتطبع.
    try:
        _spn = 0
        for _it in seq:
            _sl = (_it.get('slug') or '').strip()
            _sp = SOURCE_PHOTOS.get(_sl)
            if not _sp:
                continue
            if (_it.get('image') != _sp) or (_it.get('page_image') != _sp):
                _it['image'] = _sp
                _it['thumb'] = _sp
                _it['page_image'] = _sp
                _it['img_local'] = True
                _it['img_source_photo'] = True
                _it['img_library'] = True
                _it['img_none'] = False
                _spn += 1
            _scr = SOURCE_CREDITS.get(_sl)
            if _scr:
                _it['img_credit'] = _scr
            _scu = str(SOURCE_CREDIT_URLS.get(_sl) or '')
            if _scu:
                _it['img_credit_url'] = _scu
            _it['img_caption'] = ''
            _it['img_alt'] = (_it.get('img_alt') or _it.get('headline') or '')
        if _spn:
            print('source photo guard: %d page(s) put the package photo on the card and the story page' % _spn, file=sys.stderr)
    except Exception as _spe:
        print('source photo guard failed: %r' % (_spe,), file=sys.stderr)

    # الدومين الخام مايتطبعش كريدت (main 24/12 13:43): التصحيح في المصدر هنا مرة واحدة.
    try:
        for _it in seq:
            if _it.get('img_credit'):
                _it['img_credit'] = _credit_name(_it['img_credit'])
    except Exception as _cre:
        print('credit name map failed: %r' % (_cre,), file=sys.stderr)
    try:
        _dbg = [{'slug': (_d.get('slug') or ''), 'credit': (_d.get('img_credit') or ''),
                 'image': (_d.get('image') or '')}
                for _d in seq if 'محمد منير' in ((_d.get('headline') or '') + (_d.get('standfirst') or ''))]
        if _dbg:
            with open(os.path.join(DIST, 'credit-debug.json'), 'w', encoding='utf-8') as _fh:
                _fh.write(json.dumps(_dbg[:40], ensure_ascii=False))
    except Exception:
        pass
    if _n:
        print('source photos applied at point of use: %d rows' % _n, file=sys.stderr)


_PERSON_USES = {}


def own_image(it):
    """صورة الخبر من مصدره: لا تُنزّل ولا تُخزّن إلا بحق موثّق مسجّل هنا."""
    if (it.get('slug') or '') not in PHOTO_RIGHTS:
        return None
    url = (it.get('image') or '').strip()
    if not url.startswith('http'):
        return None
    slug = (it.get('slug') or '').strip()
    if not slug:
        return None
    for _m, _ext in _MAGIC:
        _p = os.path.join(WIRE_IMG_DIR, slug + _ext)
        if os.path.exists(_p) and os.path.getsize(_p) > 2000:
            return '/assets/wire/%s%s' % (slug, _ext)
    if WIRE_IMG_BUDGET[0] >= 60:
        return None
    WIRE_IMG_BUDGET[0] += 1
    try:
        data = D.fetch(url, timeout=12)
    except Exception as exc:
        print('image failed', slug, repr(exc)[:60], file=sys.stderr)
        return None
    if not data or len(data) < 2000:
        return None
    ext = next((e for m, e in _MAGIC if data.startswith(m)), None)
    if ext is None:
        return None
    try:
        os.makedirs(WIRE_IMG_DIR, exist_ok=True)
        with open(os.path.join(WIRE_IMG_DIR, slug + ext), 'wb') as fh:
            fh.write(data)
    except Exception as exc:
        print('image save failed', slug, repr(exc)[:60], file=sys.stderr)
        return None
    return '/assets/wire/%s%s' % (slug, ext)



def _frame_caption_for(path):
    """تعليق من فهرس الصور لملف صورة: ما تُظهره فعلًا. يُستخدم حين لا يعطي المنتقي تعليقًا."""
    try:
        _idx = json.load(open(os.path.join(PHOTO_LIB, 'index.json'), encoding='utf-8'))
        _fr = _idx['frames'] if isinstance(_idx, dict) else _idx
        _name = os.path.basename(str(path or '')).rsplit('.', 1)[0]
        _f = next((x for x in _fr if x.get('id') == _name or x.get('file') == os.path.basename(str(path or ''))), None)
        return frame_caption(_f) if _f else ''
    except Exception:
        return ''


EXPLAIN_DIR = os.path.join(ROOT, 'assets/explain')

SOURCE_LINES = {}
try:
    with open(os.path.join(ROOT, 'content/source-lines.json'), encoding='utf-8') as _f:
        _sl_raw = json.load(_f)
    for _k, _v in (_sl_raw.get('lines') or {}).items():
        _u = str(_v.get('url') or '').strip()
        _t = str(_v.get('title') or '').strip()
        if _u.startswith('https://') and _t:
            SOURCE_LINES[str(_k).strip()] = {'url': _u, 'title': _t,
                                             'label': str(_v.get('label') or 'الورقة الأصلية:')}
except Exception:
    SOURCE_LINES = {}



# فريم صفحة الخبر (main 28/12 06:00): قاعدة 23/12 19:48 (مفيش فريم في صفحة الخبر)
# اتغيّرت بقرار من main. السبب: الحذف كان بيحمي من فريم بيدّعي إنه صورة الحدث، لكنه
# ساب ٢٦٪ من الصفحات بمكان صورة فاضي. المسموح: فريم **قسم الخبر نفسه** ومكتوب تحته
# «صورة تعبيرية»، والختم آخر ملاذ لو الجدول فاضي. الممنوع: فريم من قسم تاني، وفريم
# على خبر فيه قتلى أو وفيات أو حريق أو غرق — والشك يروح ناحية مفيش فريم.
FRAME_DEATH_ROOTS = ('قتل', 'مقتل', 'قتيل', 'قتلى', 'جثة', 'جثث', 'جثمان', 'جثامين', 'وفاة', 'وفيات', 'توفيت', 'مصرع', 'حريق', 'حرائق', 'غرق', 'انتحار', 'ضحايا', 'دموي', 'صعق', 'مفقود', 'مفقودين', 'فقدنا', 'انتشال')
FRAME_STATS = {'frame': 0, 'seal': 0, 'excluded': 0}


def _story_is_death(it):
    """خبر فيه موت أو حريق أو غرق: ممنوع عليه فريم قسم.

    (main 28/12 06:05) الفحص على العنوان + أول ٢٠٠ حرف من المتن — مش على المتن كله.
    قراءة المتن كانت بتستثني أخبار مالهاش علاقة (اكتشاف كوكبين اتستثنى عشان «غرق»
    في المتن)، وده فحص بيقرا حاجة غير اللي بيحكم عليها. قسم الحوادث مستثنى بالكامل،
    وأي جذر في العنوان بيكفي للاستثناء."""
    _head = str(it.get('headline') or '') + ' ' + str(it.get('standfirst') or '')
    _b = it.get('ed_body') or it.get('body') or []
    if isinstance(_b, str):
        _b = [_b]
    _body = ' '.join(str(x) for x in _b)[:200]
    _txt = _head
    for _r in FRAME_DEATH_ROOTS:
        if _r in _txt:
            print('death rule: %s %s' % (_r, it.get('slug')), file=sys.stderr)
            return True
    _m = re.search(r'(?<![ء-ي])ال?(?:موت|توفي)(?![ء-ي])', _txt)
    if _m:
        print('death rule: %s %s' % (_m.group(0), it.get('slug')), file=sys.stderr)
        return True
    return False


def _death_selftest():
    """تلات حالات بتتحكم على القاعدة كل بناء (main 1/1 13:46): سرقة في الحوادث =
    مفيش استثناء؛ موت في مواجهات = استثناء؛ انفجار فيه مصابين = مفيش استثناء."""
    _cases = (
        ({'slug': 'hbs-saeq-4-ayam-bthma-srqa-bdaea-mn-mndwb-twsyl-fy-altjma-51d5',
          'headline': 'حبس سائق ٤ أيام بتهمة سرقة بدلعة من مندوب توصيل في التجمع',
          'standfirst': '', 'section': 'hawadeth'}, False),
        ({'slug': 'qtyl-w-jrha-fy-mwajhat-ansar-hzb-allh-waljysh-bbyrwt-142e',
          'headline': 'قتيل وثلاثون جريحًا في مواجهات أنصار حزب الله والجيش ببيروت',
          'standfirst': '', 'section': 'arabi'}, True),
        ({'slug': 'selftest-explosion',
          'headline': 'انفجار قرب باريس وإصابة نحو ٢٠ شخصًا',
          'standfirst': '', 'section': 'arabi'}, False),
    )
    _bad = []
    for _it, _want in _cases:
        if bool(_story_is_death(_it)) != _want:
            _bad.append('%s want=%s' % (_it.get('slug'), _want))
    print('death rule selftest: %d/%d' % (len(_cases) - len(_bad), len(_cases)), file=sys.stderr)
    for _b in _bad:
        print('death rule selftest FAIL: %s' % _b, file=sys.stderr)


_death_selftest()


_PLACE_FRAMES = None
_PLACE_USED = [0]


def _place_frames():
    """فريمات مربوطة بمكان (scope=place) من مكتبة الفريمات نفسها: المكان ← أسماء الملفات."""
    global _PLACE_FRAMES
    if _PLACE_FRAMES is not None:
        return _PLACE_FRAMES
    _PLACE_FRAMES = {}
    try:
        _d = json.load(open(os.path.join(ROOT, 'content/frames-index.json'), encoding='utf-8'))
        for _sec, _fr in (_d.get('sections') or {}).items():
            for _f in (_fr or []):
                if str((_f or {}).get('scope') or '') != 'place':
                    continue
                _pl = str((_f or {}).get('place') or '').strip()
                _fn = os.path.basename(str((_f or {}).get('file') or ''))
                if not _pl or not _fn or len(_pl) < 3 or '—' in _pl:
                    continue
                _PLACE_FRAMES.setdefault(_pl, []).append(_fn)
    except (OSError, ValueError):
        _PLACE_FRAMES = {}
    return _PLACE_FRAMES


def _place_frame_for(it):
    """(main 1/1 12:11) فريم المكان اللي في عنوان الخبر، أي قسم كان. العنوان بس.
    أطول اسم مكان بيكسب، وحارس الفريم المصري على خبر أجنبي بيفضل شغال."""
    try:
        _head = str(it.get('headline') or '') + ' ' + str(it.get('standfirst') or '')
        _pm = _place_frames()
        _best = ''
        for _pl in _pm:
            if _pl in _head and len(_pl) > len(_best):
                _best = _pl
        if not _best:
            return None
        _names = [n for n in _pm.get(_best, [])
                  if os.path.exists(os.path.join(ROOT, 'assets', 'fallback', n))]
        if not _names:
            return None
        _slug = str(it.get('slug') or '')
        _h = 0
        for _ch in _slug:
            _h = (_h * 131 + ord(_ch)) % 1000003
        _PLACE_USED[0] += 1
        return _names[_h % len(_names)]
    except Exception as _pex:
        print('place frame failed %s: %r' % (it.get('slug'), _pex), file=sys.stderr)
        return None


def section_frame_for(it):

    """فريم من جدول قسم الخبر، أو الختم لو الجدول فاضي. None = مفيش فريم (حوادث/وفيات)."""
    try:
        if _story_is_death(it):
            FRAME_STATS['excluded'] += 1
            print('frame: none (death rule) %s' % (it.get('slug'),), file=sys.stderr)
            return None
        # (main 1/1 12:11) فريم المكان قبل فريم القسم: خبر عن مكان ليه فريماته ياخدها.
        _pf = _place_frame_for(it)
        if _pf:
            FRAME_STATS['place'] = FRAME_STATS.get('place', 0) + 1
            return '/assets/fallback/' + _pf
        from gen import front as _F
        _sec = str(it.get('section') or '')
        _names = list(_F.SECTION_PHOTO.get(_sec) or ())
        # (main 28/12 06:55) الترتيب: صورة الخبر ← فريم قسم غير مصري (لو الخبر أجنبي)
        # ← فريم قسم مصري (لو الخبر مصري) ← الختم. حارس «فريم مصري على خبر أجنبي» مش
        # بيتلغى: الفريم المصري بيتبدل بفريم غير مصري من نفس القسم، مش بيتشال ويسيب فراغ.
        try:
            _eg_story = bool(story_is_eg(it))
        except Exception:
            _eg_story = True
        if not _eg_story and _names:
            _non_eg = [n for n in _names if not frame_is_eg({'file': '/assets/fallback/' + n})]
            if _non_eg:
                _names = _non_eg
            else:
                FRAME_STATS['seal'] += 1
                return '/assets/lib/neutral.jpg'
        if not _names:
            FRAME_STATS['seal'] += 1
            return '/assets/lib/neutral.jpg'
        _slug = str(it.get('slug') or '')
        _h = 0
        for _ch in _slug:
            _h = (_h * 131 + ord(_ch)) % 1000003
        FRAME_STATS['frame'] += 1
        return '/assets/fallback/' + _names[_h % len(_names)]
    except Exception as _ex:
        print('section frame failed %s: %r' % (it.get('slug'), _ex), file=sys.stderr)
        return None


def explain_for(it):
    """رسم توضيحي لهذا الخبر إن وُجدت. لا تُسأل إلا بعد أن يقول المطابق: بطاقة.
    غياب الملف يعني بطاقة اليوم، لا خطأ في البناء."""
    try:
        slug = (it.get('slug') or '').strip()
        if not slug:
            return None
        if not os.path.exists(os.path.join(EXPLAIN_DIR, slug + '.png')):
            return None
        return '/assets/explain/' + slug + '.png'
    except Exception:
        return None


def explain_thumb_for(it):
    """مصغّرة البطاقة: تُستخدم إن وُجدت، وإلا فالبطاقة المصمّمة - لا الصورة الكاملة."""
    _full = explain_for(it)
    if not _full:
        return None
    _t = _full[:-4] + '-thumb.png'
    return _t if os.path.exists(os.path.join(ROOT, _t.lstrip('/'))) else None


def set_lead_image(it):
    """الخبر الأول: صورته هو أولًا، ثم إطار بديل بالمطابقة نفسها. لا إطار يعارض الخبر."""
    if it is None:
        return
    if (it.get('image') or '').startswith('/assets/wire/'):
        return
    _pk = photo_pick_for(it, _BUILD_USED)
    if _pk:
        _mark_frame(_BUILD_USED, _pk)
        it['image'] = _pk['file']
        it['img_local'] = True
        it['img_caption'] = _pk['cap'] or _frame_caption_for(_pk['file'])
        it['img_credit'] = _plain_credit(_pk['credit'])
        return
    if PHOTO_PICK is not None:
        _exp = explain_for(it)
        if _exp:
            it['page_image'] = _exp
            it['image'] = explain_thumb_for(it)
            it['img_local'] = True
            it['img_illustrative'] = True
            it['img_caption'] = 'رسم توضيحي'
            it['img_credit'] = ''
        else:
            _mp = fb_map_pick(it, _BUILD_USED)
            if _mp:
                dbg_img('map', it, _mp['file'])
                it['image'] = _mp['file']
                it['img_local'] = True
                it['img_caption'] = 'صورة تعبيرية'
                it['img_credit'] = ''
            else:
                it['image'] = None
                it['img_caption'] = ''
                it['img_credit'] = ''
        return
    frame = pick_fallback(it, _BUILD_USED)
    if not frame and not fb_section_mapped(it):
        # الترتيب النهائي (main 19/12 13:03): صورة الخبر ← فريم بيدّعي موضوعًا أو مؤسسة
        # أو شخصًا بمطابقة في العنوان ← فريم بمطابقة مكان ← محايد من pkg/neutral ← مفيش.
        # مدينة من بلد تانية مش بديل: المحايد أصدق.
        _sf = neutral_photo(_BUILD_USED, it)
        if _sf:
            frame = _sf
            _mark_frame(_BUILD_USED, frame)
    if frame:
        _bn = os.path.basename(str(frame.get('file') or ''))
        if _bn and _bn in _USED_FILES:
            frame = None
    if frame:
        _mark_frame(_BUILD_USED, frame)
        _USED_FILES.add(os.path.basename(str(frame.get('file') or '')))
        dbg_img('fallback', it, frame['file'])
        it['image'] = frame['file']
        it['img_local'] = True
        it['img_caption'] = frame.get('cap') or ''
        _cr = str(frame.get('credit_ar') or '').strip()
        if _cr:
            it['img_credit'] = _cr
            it['img_credit_url'] = str(frame.get('licence_url') or '')
            it['img_credit_short'] = _cr.replace('الصورة: ', '').strip()
    else:
        it['image'] = None
        it['img_caption'] = ''


def apply_images(seq):
    # عدّاد واحد للبناء كله: الفريم يتركب مرة واحدة إلا لو مؤسسة
    used = _BUILD_USED
    own_n = 0
    lib_n = 0
    # الصفوف اللي كتبناها بأيدينا تاخد الفريم النادر الأول، قبل صفوف الموجة (قرار المالك 16/12)
    _ordered = sorted(seq, key=lambda x: 0 if x.get('authored') else 1)
    for it in _ordered:
        it['img_caption'] = ''
        it['img_credit'] = ''
        if (it.get('slug') or '').strip() in NO_IMAGE_SLUGS:
            # تصحيح صورة بتقول معلومة غلط (main 24/12 11:33): الكارت يرجع نصّي نضيف،
            # مش فريم بديل ومش رسمة. الصورة نفسها مش بتتشال من المخزن، بس مش بتتعرض.
            it['image'] = None
            it['thumb'] = ''
            it['img_none'] = True
            it['img_credit'] = ''
            it['img_caption'] = ''
            TYPO_HEAD.add((it.get('slug') or '').strip())
            continue
        if it.get('img_none'):
            it['image'] = None
            continue
        # الترتيب (main 18 Dec 10:24): صورة المصدر الحقيقية أولًا، ثم المكتبة، ثم الرسمة، ثم فريم القسم.
        _srcp = SOURCE_PHOTOS.get((it.get('slug') or '').strip())
        if _srcp:
            it['image'] = _srcp
            it['thumb'] = _srcp   # لا مصغّر لصور المصادر بعد: الكارت يستخدم الكاملة
            it['img_local'] = True
            it['img_source_photo'] = True
            it['img_library'] = True   # كي تأخذ front_images الصورة نفسها لا الرسمة
            it['img_caption'] = ''
            it['img_credit'] = ''
            continue
        own = own_image(it)
        if own:
            own_n += 1
            it['image'] = own
            it['img_local'] = True
            continue
        # الترتيب (main 17/12 09:28): صورة حقيقية مطابقة أولًا، والرسمة بديل لا أصل.
        # الرسمة كانت هنا قبل المنتقي، فالكارت كان يعرض رسمة مع أن المكتبة عندها صورة.
        # مكتبة الصور أولًا: صورة حقيقية للخبر نفسه، وتعليقها وسطر حقوقها معها
        # الإطار المستخدم في هذه الصفحة لا يعود عليها: used يُمرَّر ويُسجّل كل اختيار
        _pk = photo_pick_for(it, used)
        if _pk:
            lib_n += 1
            _uid = _pk.get('id')
            # التكرار للمؤسسات فقط (برلمان، وزارة، محكمة) لأنها تتكرر طبيعي في الأخبار.
            # كل حاجة تانية - أشخاص وأشياء وأماكن ومشاهد - مرة واحدة؛ ولو مفيش فريم غير
            # مستخدم يبقى كارت أوضح من صورة مكررة للمرة العاشرة. قرار المالك 16/12.
            _mark_frame(used, _pk)
            it['image'] = _pk['file']
            it['img_local'] = True
            it['img_library'] = True
            # الكابشن مصدره المنتقي: نطبعه زي ما رجع (main 23:29) — «صورة عامة» لإطار
            # المدينة/المحافظة، «صورة تعبيرية» لإطار الشيء. القالب مابيكتبش كابشن من عنده.
            it['img_caption'] = (_pk.get('cap') or '').strip()
            _pa = (_pk.get('author') or '').strip()
            _pn = (_pk.get('licence') or '').strip()
            _pu = str(_pk.get('licence_url') or '').strip()
            it['img_credit'] = _pk.get('credit_ar') or ', '.join(x for x in (_pa, _pn) if x)
            it['img_credit_url'] = _pu if _pu.startswith('https://') else ''
            it['img_credit_short'] = ', '.join(x for x in (_pa, _pn) if x)
            it['img_licence'] = _pk.get('licence') or ''
            it['img_licence_url'] = _pk.get('licence_url') or ''
            it['img_author'] = _pk.get('author') or ''
            continue
        if PHOTO_PICK is not None:
            # المكتبة موجودة وقالت «بطاقة»: الصورة التوضيحية إن وُجدت، وإلا البطاقة.
            _exp = explain_for(it)
            if _exp:
                it['page_image'] = _exp
                it['image'] = explain_thumb_for(it) or _exp
                it['img_local'] = True
                it['img_illustrative'] = True
                it['img_caption'] = 'رسم توضيحي'
                it['img_credit'] = ''
            else:
                it['image'] = None
            continue
        # لا منتقي صور: الرسمة التوضيحية للخبر قبل الإطار العام
        _exp1 = explain_for(it)
        if _exp1:
            it['page_image'] = _exp1
            it['image'] = explain_thumb_for(it) or _exp1
            it['img_local'] = True
            it['img_illustrative'] = True
            it['img_caption'] = 'رسم توضيحي'
            it['img_credit'] = ''
            continue
        frame = pick_fallback(it, used)
        if not frame and not fb_section_mapped(it):
            # الترتيب النهائي (main 19/12 13:03): صورة الخبر ← فريم بيدّعي موضوعًا أو
            # مؤسسة أو شخصًا بمطابقة في العنوان ← فريم بمطابقة مكان ← محايد ← مفيش.
            _sf2 = neutral_photo(used, it)
            if _sf2:
                frame = _sf2
                _mark_frame(used, frame)
        if frame:
            _bn2 = os.path.basename(str(frame.get('file') or ''))
            if _bn2 and _bn2 in _USED_FILES:
                frame = None
        if frame:
            _mark_frame(used, frame)
            _USED_FILES.add(os.path.basename(str(frame.get('file') or '')))
            it['image'] = frame['file']
            it['img_local'] = True
            # فريم البديل مش صورة الحدث نفسه أبدًا: ياخد «صورة تعبيرية» زي أي فريم مختار.
            it['img_caption'] = 'صورة تعبيرية'
            _ca = (frame.get('author') or '').strip()
            _cn = (frame.get('licence') or '').strip()
            _cu = str(frame.get('licence_url') or '').strip()
            it['img_credit'] = frame.get('credit_ar') or ', '.join(x for x in (_ca, _cn) if x)
            it['img_credit_url'] = _cu if _cu.startswith('https://') else ''
            it['img_credit_short'] = ', '.join(x for x in (_ca, _cn) if x)
        else:
            it['image'] = None
    print('own images: %d, library photos: %d of %d' % (own_n, lib_n, len(seq)), file=sys.stderr)



def front_images(seq, used=None):
    """نسخة الصفحة الأولى: نفس عدّاد البناء، فلا تتكرر الصورة مرتين في الموقع."""
    if used is None:
        used = _BUILD_USED
    for it in seq:
        it['front_image'] = None
        it['front_caption'] = ''
        it['front_credit'] = ''
        # الصورة الحقيقية اللي البناء اختارها للخبر هي نفسها صورة الكارت على الرئيسية.
        # قبل كده كانت بتُختار تاني بعد ما الفريم اتسجل «مستخدم»، فترجع فاضي والرئيسية
        # تقع على فريم القسم — صفر صورة مكتبة على الرئيسية (main 16/12 22:55).
        if not it.get('img_none') and it.get('img_source_photo') and it.get('image'):
            it['front_image'] = it['image']
            it['front_caption'] = ''
            it['front_credit'] = ''
            continue
        if not it.get('img_none') and it.get('img_library') and it.get('image'):
            it['front_image'] = it['image']
            it['front_caption'] = it.get('img_caption') or ''
            it['front_credit'] = it.get('img_credit') or ''
            it['front_credit_url'] = it.get('img_credit_url') or ''
            it['front_credit_short'] = it.get('img_credit_short') or ''
            continue
        _own = explain_for(it)
        if _own:
            # الرسمة تفضل على صفحة الخبر بس. كارت الرئيسية ياخد صورة فوتوغرافية
            # عامة من المكتبة (main 18/12 20:53)، وممنوع يرجع رسمة.
            _fp = generic_photo(used, it)
            if not _fp:
                try:
                    _fp = next((f for f in fb_matcher().frames
                                if str(f.get('file') or '').lower().endswith(('.jpg', '.jpeg', '.png', '.webp'))), None)
                except Exception:
                    _fp = None
            if _fp:
                try:
                    _mark_frame(used, _fp)
                except Exception:
                    pass
                it['front_image'] = '/assets/fallback/' + os.path.basename(_fp['file'])
                it['front_caption'] = 'صورة تعبيرية'
            continue


def front_swap(seq, on):
    """يبدّل حقول الصورة للصفحة الأولى ثم يعيدها كما كانت."""
    for it in seq:
        if 'front_image' not in it:
            continue
        if on:
            it['_saved_img'] = (it.get('image'), it.get('img_caption'), it.get('img_credit'),
                               it.get('img_credit_url'), it.get('img_credit_short'))
            it['image'] = it.get('front_image')
            # صورة الصفحة الأولى تُعلَّق أيضًا: ما تُظهره فعلًا، لا تُترك بلا سطر
            it['img_caption'] = it.get('front_caption') or _frame_caption_for(it.get('front_image'))
            it['img_credit'] = it.get('front_credit') or ''
            it['img_credit_url'] = it.get('front_credit_url') or ''
            it['img_credit_short'] = it.get('front_credit_short') or ''
        else:
            _sv = it.pop('_saved_img', None)
            if _sv:
                it['image'], it['img_caption'], it['img_credit'] = _sv[0], _sv[1], _sv[2]
                it['img_credit_url'] = _sv[3] if len(_sv) > 3 else ''
                it['img_credit_short'] = _sv[4] if len(_sv) > 4 else ''


WIRE_RECENT = os.path.join(ROOT, 'content/wire-recent.json')
RECENT_MIN = 60


def load_recent():
    try:
        d = json.load(open(WIRE_RECENT, encoding='utf-8'))
        rows = d.get('items') if isinstance(d, dict) else d
        return rows or []
    except Exception:
        return []


_SEC_RANK = {'siyasa': 0, 'alami': 0, 'misr': 0, 'arabi': 0, 'iqtisad': 1, 'riyada': 1,
             'teknologia': 1, 'sihha': 1, 'tarikh': 1, 'hawadeth': 1, 'mohafazat': 1,
             'fan': 2, 'akhbar': 3}
_STOP = set('في من على إلى عن مع بعد قبل أن إن ما لا هل ثم قد كان كانت هذا هذه ذلك تلك التي الذي الذين'.split())


def _ev_words(title):
    t = re.sub(r'[^\w\s]', ' ', title or '')
    return [w for w in t.split() if len(w) > 2 and w not in _STOP]


def _ev_dup(a, b):
    """نفس الحدث؟ تطابق كلمات العنوان بدرجة عالية، أو نفس رابط المصدر."""
    if not a or not b:
        return False
    wa, wb = set(a), set(b)
    if len(wa) < 3 or len(wb) < 3:
        return False
    inter = len(wa & wb)
    return inter >= 3 and inter / float(min(len(wa), len(wb))) >= 0.6


_BUILD_T0 = time.time()
_WALL_T0 = _BUILD_T0
_PH = {'wait': 0.0, 'feeds': 0.0}

# ---- تكرار بالمضمون: نفس الواقعة = صف واحد (main 20/12 12:38) ----
# العنوان بيتغير بين المصادر («٩ قتلى في غارات» / «مقتل ٤ فلسطينيين بقصف»)، فتطابق الكلمات
# لوحده مبيلمسهمش. البصمة: (المكان + نوع الحادث) + كلمتين مشتركتين على الأقل، في نافذة ٦ ساعات.
EV_PLACE = re.compile(
    '(?<![\w])(?:ال|وال|بال|لل)?(?:أميرك|اميرك|إسرائيل|اسرائيل|روسي|أوكران|اوكران|صيني|تركي|سوداني|ليبي|'
    'يمني|سوري|عراقي|فلسطيني|لبناني|إيراني|فرنسي|بريطاني|ألماني|هندي|باكستاني|ياباني|كوري|كاريبي|'
    'أوروبي|الناتو|بيلجورود|كييف|موسكو|غزة|تل أبيب|بيروت|دمشق|بغداد|طهران|أنقرة|إسطنبول|'
    'صنعاء|الخرطوم|بنغازي|كابول|إسلام آباد|دلهي|بكين|تايبيه|سيول|طوكيو|'
    'برلين|باريس|لندن|مدريد|روما|بروكسل|وارسو|فيينا|بوخارست|بلغراد|أثينا|'
    'واشنطن|نيويورك|لوس أنجلوس|شيكاغو|ميامي|أوتاوا|مكسيكو|بوغوتا|كراكاس|هافانا|'
    'السودان|ليبيا|اليمن|سوريا|العراق|فلسطين|لبنان|الهند|الصين|روسيا|تركيا|أوكرانيا|إيران)'
    '(?:ة|ية|يون|ين|ان|ات|ي)?(?![\w])')
EV_NOUNS = ('انفجار', 'تفجير', 'هجوم', 'هجمات', 'قتل', 'مقتل', 'قتلى', 'حريق', 'زلزال', 'غرق',
            'تحطم', 'اشتباك', 'اشتباكات', 'إطلاق', 'اطلاق', 'قصف', 'غارة', 'غارات', 'ضربة', 'ضربات',
            'انهيار', 'احتجاجات', 'مظاهرات', 'اعتقال', 'استقالة', 'اتفاق', 'توقيع', 'انتخابات',
            'انقلاب', 'اصطدام', 'سقوط', 'إجلاء', 'انقاذ', 'إنقاذ', 'ضحايا')


def _ev_norm_set(title):
    out = set()
    for w in re.sub(r'[^\w\s]', ' ', title or '').split():
        if len(w) < 3:
            continue
        for pre in ('وال', 'بال', 'لل', 'ال', 'و', 'ب', 'ل'):
            if w.startswith(pre) and len(w) > len(pre) + 2:
                w = w[len(pre):]
                break
        if w.endswith('ة') or w.endswith('ه'):
            w = w[:-1]
        out.add(w)
    return out


def _ev_sig(title):
    t = title or ''
    m = EV_PLACE.search(t)
    if not m:
        return None
    place = _ev_norm_set(m.group(0))
    if not place:
        return None
    for e in EV_NOUNS:
        if e in t:
            return (sorted(place)[0], e)
    return None


def _ev_dt(it):
    for k in ('dt', 'published_at'):
        v = str((it or {}).get(k) or '')
        if len(v) >= 16:
            try:
                return datetime.datetime.fromisoformat(v[:16])
            except ValueError:
                continue
    return None


def _ev_same_event(a, b):
    """نفس الواقعة؟ بصمة (مكان + نوع حادث) متطابقة، وكلمتين مشتركتين، في حدود ٦ ساعات.
    البصمة والكلمات محسوبة مرة واحدة للصف (في dedupe_items) عشان المقارنة تبقى رخيصة."""
    try:
        sa = a.get('_evsig')
        if not sa or sa != b.get('_evsig'):
            return False
        da, db = a.get('_evdt'), b.get('_evdt')
        if not da or not db:
            return False
        if abs((da - db).total_seconds()) > 6 * 3600:
            return False
        wa = a.get('_evw2') or set()
        wb = b.get('_evw2') or set()
        return len(wa & wb) >= 2
    except Exception:
        return False


def _dedupe_by_slug(items):
    """صف واحد لكل سلَغ — الأحدث يفوز (main 21/12 00:44).

    التكرار بالسلَغ بيعمل حاجتين وحشين: نفس الخبر يطلع مرتين على الرئيسية،
    ومستحيل ننقل خبر من قسم لقسم لأن الصف الجديد بمفتاح slot+slug بيفضل جانبه.
    """
    def _k(it):
        _v = it.get('dt') or it.get('updated_at') or it.get('updated') or NOW
        return _v.isoformat() if hasattr(_v, 'isoformat') else str(_v or '')

    best = {}
    order = []
    for it in items:
        _sl = str(it.get('slug') or '').strip()
        if not _sl:
            order.append(it)
            continue
        cur = best.get(_sl)
        if cur is None:
            best[_sl] = it
            order.append(_sl)
            continue
        if _k(it) > _k(cur):
            best[_sl] = it
        elif _k(it) == _k(cur) and it.get('section') and not cur.get('section'):
            best[_sl] = it
    return [best[x] if isinstance(x, str) else x for x in order]


def dedupe_items(items):
    """خبر واحد = صف واحد: نفس العنوان أو نفس الحدث في نافذة قصيرة يبقى مرة واحدة،
    وفي القسم الأصح (السياسة/العالم/مصر قبل فن، وفن قبل أخبار عامة)."""
    out = []
    for it in sorted(items, key=lambda x: x.get('dt') or NOW, reverse=True):
        w = _ev_words(it.get('headline') or it.get('title') or '')
        _t = it.get('headline') or it.get('title') or ''
        it['_evsig'] = _ev_sig(_t)
        it['_evw2'] = _ev_norm_set(_t)
        it['_evdt'] = _ev_dt(it)
        url = (it.get('source_url') or '').strip()
        hit = None
        for k in out:
            if url and url == (k.get('source_url') or '').strip():
                hit = k
                break
            if _ev_dup(w, k.get('_evw') or []):
                hit = k
                break
            if _ev_same_event(it, k):
                hit = k
                break
        if hit is None:
            it['_evw'] = w
            out.append(it)
            continue
        # الصف الأصح: القسم الأدق، وعند التساوي الأحدث
        # رابط المصدر التاني محفوظ للصور: لو الأول رجع بديل عام، الصور تجرّب اللي بعده
        _u2 = (it.get('source_url') or '').strip()
        if _u2 and _u2 != (hit.get('source_url') or '').strip():
            _alts = hit.setdefault('alt_urls', [])
            if _u2 not in _alts and len(_alts) < 3:
                _alts.append(_u2)
        if _SEC_RANK.get(it.get('section'), 9) < _SEC_RANK.get(hit.get('section'), 9):
            it['_evw'] = w
            _keep_alts = hit.get('alt_urls') or []
            if _keep_alts:
                _mine = it.setdefault('alt_urls', [])
                for _a in _keep_alts:
                    if _a not in _mine and len(_mine) < 3:
                        _mine.append(_a)
            out[out.index(hit)] = it
    for it in out:
        it.pop('_evw', None)
        it.pop('_evsig', None)
        it.pop('_evw2', None)
        it.pop('_evdt', None)
    if len(out) != len(items):
        print('wire dedupe: %d duplicate row(s) dropped' % (len(items) - len(out)), file=sys.stderr)
    return out


def merge_recent(items):
    """نافذة السحب ساعة كاملة: صف رآه المحرر لا يسقط لأنه خرج من جلب هذه الدقيقة."""
    have = {i.get('slug') for i in items}
    added = 0
    _evw_have = [_ev_words(i.get('headline') or i.get('title') or '') for i in items]
    _url_have = {(i.get('source_url') or '').strip() for i in items if i.get('source_url')}
    for r in load_recent():
        sl = (r.get('slug') or '').strip()
        if not sl or sl in have:
            continue
        # نافذة الواير للمواد المسحوبة من مصدر باسمه؛ صف الطبعة ماله مصدر ولا توقيت نشر حقيقي
        if not (r.get('source_name') or '').strip():
            continue
        _rw = _ev_words(r.get('headline') or r.get('title') or '')
        if (r.get('source_url') or '').strip() in _url_have:
            continue
        if any(_ev_dup(_rw, w) for w in _evw_have):
            continue
        dt = D.pub_dt(r.get('dt'))
        if dt is None or (NOW - dt).total_seconds() > RECENT_MIN * 60:
            continue
        _sec = r.get('section') or 'akhbar'
        _hl = r.get('headline') or ''
        # صف قديم اتخزن بقسم غلط (مطابقة «فن» جوه «السفن») يتصحح عند إعادة تحميله
        if _sec == 'fan' and not (SEC_TERM.get('fan') and SEC_TERM['fan'].search(_hl)):
            _sec = 'alami' if D.FOREIGN.search(_hl) else 'akhbar'
        items.append({'id': 'r' + hashlib.sha1(sl.encode()).hexdigest()[:8], 'slug': sl,
                      'gn_unresolved': False, 'kind': 'text', 'section': _sec,
                      'headline': r.get('headline') or '', 'standfirst': r.get('standfirst') or '',
                      'source_name': r.get('source_name') or '', 'source_url': r.get('source_url') or '',
                      'dt': dt, 'time_real': True, 'body': r.get('body') or [], 'body_chars': r.get('body_chars') or 0,
                      'sources': [], 'src_all': [], 'src_blocks': [], 'video_id': None,
                      'image': r.get('image') or ''})
        have.add(sl)
        added += 1
    items.sort(key=lambda x: x['dt'], reverse=True)
    if added:
        print('recent window: kept %d row(s) that left the live fetch' % added, file=sys.stderr)
    return items


def save_recent(items):
    keep = {}
    # نفس الخبر لو دخل النافذة بسلاج لحظة الجلب واتغيّر سلاجه بعد الطبقة التحريرية،
    # الصف الجديد هو اللي يفضل (main 22:24: الديسكات بتوصل من السلاج لصفحة الخبر).
    _titles = {(it.get('headline') or '').strip() for it in items if it.get('slug')}
    for r in load_recent():
        dt = D.pub_dt(r.get('dt'))
        if dt and (NOW - dt).total_seconds() <= RECENT_MIN * 60 and r.get('slug'):
            if (r.get('headline') or '').strip() in _titles:
                continue
            keep[r['slug']] = r
    # وقت النشر الأصلي لا يتقدّم مع إعادة البناء: صف موجود قبل كده يفضل بتوقيته (main 17 Dec 04:24)
    _prev_dt = {}
    for _r in load_recent():
        _pdt = D.pub_dt(_r.get('dt'))
        if _pdt is None:
            continue
        for _k in ((_r.get('slug') or ''), (_r.get('source_url') or ''),
                   re.sub(r'\W+', '', (_r.get('headline') or _r.get('title') or ''))[:60]):
            if _k and _k not in _prev_dt:
                _prev_dt[_k] = _pdt
    for it in items:
        sl = it.get('slug')
        if not sl or (NOW - it['dt']).total_seconds() > RECENT_MIN * 60:
            continue
        # صف الطبعة/الأرشيف مش خبرًا جديدًا: توقيته وقت البناء، فلا يدخل نافذة الواير (main 17 Dec 04:24)
        if it.get('time_real') is False:
            continue
        _dtw = it['dt']
        for _k in (sl, (it.get('source_url') or ''),
                   re.sub(r'\W+', '', (it.get('headline') or ''))[:60]):
            _old = _prev_dt.get(_k) if _k else None
            if _old is not None:
                if _old < _dtw:
                    _dtw = _old
                break
        keep[sl] = {'slug': sl, 'section': it.get('section'), 'headline': it.get('headline'),
                    'standfirst': it.get('standfirst') or '', 'dt': iso(_dtw),
                    'source_name': it.get('source_name') or '', 'source_url': it.get('source_url') or '',
                    'body': (it.get('body') or [])[:8], 'body_chars': it.get('body_chars') or 0,
                    'image': it.get('image') if str(it.get('image') or '').startswith('http') else ''}
    # نفس العنوان لا يتكرر في الملف المنشور: الأحدث يفوز (main 17 Dec 01:46)
    _by_t = {}
    for _r in keep.values():
        _k = re.sub(r'[^\w\s]', '', (_r.get('headline') or _r.get('title') or ''))
        _k = re.sub(r'\s+', ' ', _k).strip()
        _old = _by_t.get(_k)
        if _old is None or str(_r.get('dt') or '') > str(_old.get('dt') or ''):
            _by_t[_k] = _r
    keep = {r['slug']: r for r in _by_t.values() if r.get('slug')}
    rows = sorted(keep.values(), key=lambda r: r.get('dt') or '', reverse=True)[:1500]
    if not rows:
        # صفر صفوف مش نتيجة صحيحة، دي فشل قراءة: نُبقي الملف السابق ونعلّمه قديمًا
        _n_all = len(items)
        _n_noslug = sum(1 for _i in items if not _i.get('slug'))
        _n_old = sum(1 for _i in items if _i.get('slug') and _i.get('dt') is not None
                     and (NOW - _i['dt']).total_seconds() > RECENT_MIN * 60)
        _n_notreal = sum(1 for _i in items if _i.get('slug') and _i.get('time_real') is False)
        print('WIRE RECENT GUARD: no rows in this build - keeping the previous content/wire-recent.json'
              ' (items=%d, no-slug=%d, older-than-%dmin=%d, time_real-false=%d)'
              % (_n_all, _n_noslug, RECENT_MIN, _n_old, _n_notreal),
              file=sys.stderr)
        # السطر لازم يطلع في build-notes حتى لو مفيش صفوف (main 24/12 10:42):
        # «مفيش سطر» مكانش معناه إن الحاجة شغالة، كان معناه إن البناء خرج قبل ما يطبع.
        print('wire recent: rows=0 guard=no-rows items=%d older-than-%dmin=%d'
              % (_n_all, RECENT_MIN, _n_old),
              file=sys.stderr)
        WIRE_RECENT_STALE.append(True)
        return
    try:
        os.makedirs(os.path.dirname(WIRE_RECENT), exist_ok=True)
        # المسار الرسمي الوحيد اللي الديسكات بتقرا منه (main 16:29):
        # https://raw.githubusercontent.com/alasrar-alkubra/alasrar-alkubra.github.io/main/content/wire-recent.json
        # بيتكتب في كل بناء، نافذة 60 دقيقة. الحقول لكل صف: slug, dt, section, title, url
        # (+ headline/source_url/standfirst/body للتوافق القديم). wire-state.json للحالة الداخلية بس.
        for _r in rows:
            _r.setdefault('title', _r.get('headline') or '')
            _r.setdefault('url', _r.get('source_url') or '')
            if not _r.get('title'):
                _r['title'] = _r.get('headline') or ''
            if not _r.get('url'):
                _r['url'] = _r.get('source_url') or ''
        # شبكة أمان (main 21/12 10:40): أي عطل في فك روابط جوجل ما يمنعش كتابة الملف —
        # الملف اتجمّد عند ١٠:٠٨ لأن الاستثناء كان بيوقف الحفظ كله.
        try:
            # فك إعادة توجيه جوجل نيوز على الملف اللي الديسك بيقرا منه (main 21/12 09:20):
            # الصفوف القديمة والجديدة كلها بتعدّي من هنا، فالرابط النهائي بيتخزن في الواير
            # نفسه، واللي مش قابل للاستخراج بيتعلّم gn_unresolved بدل ما يفضل redirect.
            _gnu = [str(_r.get('source_url') or '') for _r in rows]
            _gnu = [u for u in _gnu if 'news.google.com/rss/articles' in u]
            if _gnu:
                _gnm = gn_resolve(_gnu)
                _gnfix = 0
                for _r in rows:
                    _u = str(_r.get('source_url') or '')
                    _f = _gnm.get(_u) or ''
                    if _f:
                        _r['source_url'] = _f
                        _r['url'] = _f
                        _r['url_resolved'] = True
                        _r['gn_unresolved'] = False
                        _gnfix += 1
                    elif 'news.google.com/rss/articles' in _u:
                        _r['gn_unresolved'] = True
                print('wire-recent google links: %d resolved, %d still redirect' % (
                    _gnfix, sum(1 for _r in rows
                                if 'news.google.com/rss/articles' in str(_r.get('source_url') or ''))),
                    file=sys.stderr)
        except Exception as _gnx:
            print('wire-recent google resolve skipped: %r' % (_gnx,), file=sys.stderr)
        # مصدر واحد للحقيقة (main 24/12 10:34): الملف الرسمي هو /wire-recent.json
        # المنشور من docs/. النسخة القديمة في content/ كانت بتتجمّد لما كوميت الأرشيف
        # يفشل، والديسك قرا منها نسخة عمرها ٣ أيام. مفيش كتابة فيها تاني.
        _newest = None
        for _r in rows:
            _d0 = D.pub_dt(_r.get('dt'))
            if _d0 is not None and (_newest is None or _d0 > _newest):
                _newest = _d0
        _payload = {'generated_at': iso(NOW),
                    'newest_source_item_at': iso(_newest) if _newest else '',
                    'official_path': BASE + '/wire-recent.json',
                    'minutes': RECENT_MIN, 'items': rows}
        _age_h = ((NOW - _newest).total_seconds() / 3600.0) if _newest else None
        print('wire recent: newest_source_item_at=%s age=%s rows=%d official=%s/wire-recent.json'
              % (iso(_newest) if _newest else 'unknown',
                 ('%.1fh' % _age_h) if _age_h is not None else 'unknown', len(rows), BASE),
              file=sys.stderr)
        if _age_h is None or _age_h > 6:
            print('WIRE STALE: newest=%s age=%sh - the wire is not bringing anything new'
                  % (iso(_newest) if _newest else 'unknown',
                     ('%.1f' % _age_h) if _age_h is not None else 'unknown'), file=sys.stderr)
        # أي مصدر أقدم من ١٢ ساعة يتسمّى بالاسم، مش «الواير stale» بشكل عام
        try:
            _wsd = json.load(open(os.path.join(ROOT, 'docs', 'wire-state.json'), encoding='utf-8'))
            for _fn, _fv in (_wsd.get('feeds') or {}).items():
                _fnd = D.pub_dt((_fv or {}).get('newest'))
                if _fnd is not None:
                    _fnh = (NOW - _fnd).total_seconds() / 3600.0
                    if _fnh > 12:
                        print('wire feed stale: %s newest=%s age=%.1fh'
                              % (_fn, (_fv or {}).get('newest'), _fnh), file=sys.stderr)
        except Exception as _fse:
            print('wire feed ages skipped: %r' % (_fse,), file=sys.stderr)
        # نسخة على مسار النشر كمان (main 21/12 10:45): ملف الواير كان بيتجمّد لما كوميت
        # الأرشيف يفشل. الكتابة في docs معناها إن الملف بيتنشر مع الموقع من غير ما
        # يعتمد على أي كوميت — ومتاح على /wire-recent.json من نفس النطاق.
        try:
            _dw = os.path.join(ROOT, 'docs', 'wire-recent.json')
            os.makedirs(os.path.dirname(_dw), exist_ok=True)
            json.dump(_payload, open(_dw, 'w', encoding='utf-8'), ensure_ascii=False)
        except Exception as _dwx:
            print('wire-recent docs copy failed: %r' % (_dwx,), file=sys.stderr)
        WIRE_RECENT_WROTE.append(True)
        print('wire-recent wrote %d rows at %s' % (len(rows), iso(NOW)), file=sys.stderr)
    except Exception as exc:
        print('recent window save failed', exc, file=sys.stderr)
    return len(rows)



AR_SEP = '\u066c'


def fmt_num_sep(s):
    """فاصل الآلاف العربي في الأرقام ذات الأربع خانات فأكثر، وقت العرض فقط.
    السنوات 1900-2100 تبقى كما هي، والكسر العشري لا يُلمس (الفاصل على الجزء الصحيح فقط)."""
    if not isinstance(s, str) or len(s) < 4:
        return s

    AR_DEC = '\u066b'

    def _rep2(m):
        tok = m.group(1)
        whole, _, frac = tok.partition(AR_DEC)
        if len(whole) < 4:
            return tok
        val = int(''.join(chr(ord(c) - 0x0660 + 48) if '\u0660' <= c <= '\u0669' else c for c in whole))
        if not frac and len(whole) == 4 and 1900 <= val <= 2100:
            return tok
        out = []
        for i, ch in enumerate(whole):
            out.append(ch)
            rem = len(whole) - i - 1
            if rem and rem % 3 == 0:
                out.append(AR_SEP)
        return ''.join(out) + (AR_DEC + frac if frac else '')

    return s  # (main 1/1 13:36) no number formatting: the number ships as written


print('number formatting: off', file=sys.stderr)
def _fmt_slot_text(e):
    for k in ('headline', 'standfirst'):
        if isinstance(e.get(k), str):
            e[k] = fmt_num_sep(e[k])
    if isinstance(e.get('body'), list):
        e['body'] = [fmt_num_sep(x) if isinstance(x, str) else x for x in e['body']]
    return e


def _site_sections():
    """أقسام الموقع الحقيقية: اللي لها صفحة في pages.json، زائد akhbar."""
    try:
        return set((pages.get('sections') if isinstance(pages, dict) else pages) or []) | {'akhbar'}
    except Exception:
        return set(SEC_SLUG.values()) | {'akhbar'}


def apply_editorial(items, older):
    """يطبّق الخانات التي يقابلها خبر في هذا البناء فقط، ويترك الباقي كما هو."""
    try:
        slots = load_editorial()
        if not slots:
            print('editorial apply: 0 row(s) - no edition rows', file=sys.stderr)
            return
        slots = [_fmt_slot_text(e) for e in slots]
        # صفحة بُدّلت بأخرى (slug-aliases.json) لا تُعاد بناؤها من الخانات المحفوظة
        try:
            _al = _alias_map()
            _gone = {k for k, v in _al.items() if k and v and k != v}
        except Exception:
            _gone = set()
        if _gone:
            slots = [e for e in slots if str(e.get('slug') or '').strip() not in _gone]
        by_slug = {}
        for it in items:
            sl = it.get('slug')
            if sl and sl not in by_slug:
                by_slug[sl] = it
        # خانة خانة: خانة لا يقابلها خبر في الموجة تبقى على اختيار الموقع الآلي
        known = {}
        for it in list(items) + list(older):
            sl = it.get('slug')
            if sl and sl not in known:
                known[sl] = it
        # مسار الخبر المؤلَّف: خانة كتبها المحرر من مصدر رسمي ولا صف لها في الموجة.
        # المصدر يُحفظ في البيانات للتحقق والمراجعة، ولا يُعرض للقارئ.
        for e in slots:
            if not e.get('authored'):
                continue
            _want = str(e.get('slug') or '').strip()
            if not _want or _want in known:
                continue
            _hl = str(e.get('headline') or '').strip()
            if not _hl:
                continue
            _sec = str(e.get('section') or '').strip()
            if not _sec and e['slot'].startswith('section:'):
                _sec = e['slot'].split(':', 1)[1]
            if not _sec:
                continue
            _rt_a = _row_time(e)
            _au = {'id': 'e' + hashlib.sha1(_want.encode('utf-8')).hexdigest()[:8],
                   'slug': _want, 'section': _sec, 'headline': _hl,
                   'standfirst': str(e.get('standfirst') or '').strip(),
                   'kind': 'text', 'source_name': '', 'source_url': '',
                   'dt': _rt_a or NOW, 'time_real': _rt_a is not None, 'body': [], 'body_chars': 0,
                   'sources': [], 'src_all': [], 'src_blocks': [], 'video_id': None, 'image': '',
                   'authored': True}
            known[_want] = _au
            items.append(_au)
        # صف تشير إليه خانة تحريرية يبقى في الموجة حتى يُتحقق منه في هذا البناء،
        # ولو خرج من نافذة الموجة المتدحرجة.
        for e in slots:
            _want = str(e.get('slug') or '').strip()
            if not _want:
                continue
            if _want in known:
                if not any(x is known[_want] for x in items):
                    items.append(known[_want])
                continue
            # أرشيف القصص مفهرس بمعرّف الخبر لا برابطه: البحث بالرابط هو ما كان يفشل،
            # فتسقط صفحة الخبر حين يغيب عن موجة السحب ولو كانت الطبعة تحمله
            try:
                _arc = load_archive()
            except Exception:
                _arc = {}
            _rec = _arc.get(_want) if isinstance(_arc, dict) else None
            if not _rec and isinstance(_arc, dict):
                for _r in _arc.values():
                    if (_r.get('slug') or '') == _want:
                        _rec = _r
                        break
            if _rec:
                _keep = {'id': 'a' + hashlib.sha1(_want.encode()).hexdigest()[:8],
                         'slug': _want, 'section': _rec.get('section') or 'akhbar',
                         'headline': _rec.get('headline') or '', 'standfirst': _rec.get('standfirst') or '',
                         'kind': 'text', 'source_name': _rec.get('source_name') or '',
                         'source_url': _rec.get('source_url') or '',
                         'dt': D.pub_dt(_rec.get('dt')) or NOW,
                         'published_at': _rec.get('published_at'),
                         'time_real': bool(_parse_publication_time(_rec.get('published_at'))),
                         'body': [], 'body_chars': 0,
                         'sources': [], 'src_all': [], 'src_blocks': [], 'video_id': None, 'image': ''}
                known[_want] = _keep
                items.append(_keep)
        report = []
        _seen_rows = {}
        _rows_by_slug = {}
        for _e0 in slots:
            _s0 = str(_e0.get('slug') or '').strip()
            # front و akhbar و services خانات تجميع مضافة، مش أقسام (main 24/12 08:59):
            # الخبر يظهر فيها وكمان في قسمه، ومفيش dup slot بيتولد منها.
            _sl0 = str(_e0.get('slot') or '')
            _slsec = _sl0.split(':', 1)[1] if _sl0.startswith('section:') else _sl0
            if _s0 and _slsec not in ('front', 'akhbar', 'services'):
                _rows_by_slug.setdefault(_s0, []).append(_e0)
        _drop_pairs = set()
        for _s0, _lst0 in _rows_by_slug.items():
            if len(_lst0) < 2:
                continue
            _it0 = by_slug.get(_s0) or known.get(_s0) or {}
            _home = str(_it0.get('section') or '').strip()
            _win = None
            for _e0 in _lst0:
                _esec = str(_e0.get('section') or '').strip()
                if not _esec and str(_e0.get('slot') or '').startswith('section:'):
                    _esec = str(_e0['slot']).split(':', 1)[1]
                if _home and _esec == _home:
                    _win = _e0
                    break
            if _win is None:
                _win = _lst0[0]
            for _e0 in _lst0:
                if _e0 is not _win:
                    _drop_pairs.add((_e0['slot'], _s0))
                    print('edition: dup slot dropped: %s kept=%s dropped=%s'
                          % (_s0, _win.get('slot'), _e0.get('slot')), file=sys.stderr)
        for e in slots:
            slot = e['slot']
            slug = e['slug']
            if (slot, slug) in _drop_pairs:
                continue
            _spa = e.get('source_published_at')
            if e.get('evergreen'):
                # عَلَم على الصف مش على الفئة (main 24/12 11:56): صفحة سيرة لمحمد منير
                # مصدرها ٢١ ديسمبر وهي مادة جديدة. العَلَم بيمنع الفلتر من شيلها،
                # والتاريخ بيفضل حقيقي زي ما هو.
                print('edition: row kept (evergreen): %s' % (slug,), file=sys.stderr)
                _spdt = None
                _spa = None
            else:
                _spdt = _parse_publication_time(_spa) if _spa else None
            if _spdt is not None:
                if getattr(_spdt, 'tzinfo', None) is None:
                    _spdt = _spdt.replace(tzinfo=D.TZ)
                try:
                    _spage = (NOW - _spdt).total_seconds() / 3600.0
                except Exception:
                    _spage = None
                if _spage is not None and _spage > 48:
                    # main 24/12 08:42: العمر ما بيقررش وجود صفحة ولا بيمنع صفا من التطبيق.
                    globals().setdefault('_OLD_ROWS', []).append((slug, _spa, round(_spage, 1)))
            else:
                globals().setdefault('_NO_SRC_TIME', []).append(slug)
            _seen_rows[(slot, slug)] = len(report)
            it = by_slug.get(slug) or known.get(slug)
            # خانة تشير إلى صف في الموجة برابطه: الخبر الجديد يُنشئ صفحته، لا يُرفض
            # لأنّ صفحته لم تُبنَ بعد. المطابقة على فهرس الموجة نفسه.
            if it is None:
                _eu = str(e.get('url') or '').strip()
                if _eu:
                    for _cand in list(items) + list(older):
                        if (_cand.get('source_url') or '').strip() == _eu:
                            it = _cand
                            break
            # الخبر غائب عن الموجة وعن الأرشيف: صفحتنا تُكتب من صفّ الطبعة نفسه،
            # فلا يملك السحب أن يحذف صفحة نشرناها ما دامت الطبعة تحملها
            _created_row = False
            if it is None:
                _hl0 = str(e.get('headline') or '').strip()
                _bp0 = [str(x).strip() for x in (e.get('body') or []) if str(x).strip()]
                _sec0 = str(e.get('section') or '').strip()
                if not _sec0 and slot.startswith('section:'):
                    _sec0 = slot.split(':', 1)[1]
                if not _sec0 and slot in SEC_NAME:
                    # خانة باسم القسم وحده (siyasa / iqtisad / alami …): القسم هو اسم الخانة
                    _sec0 = slot
                if not _sec0:
                    # خانة غير قسمية (front مثلاً) لخبر خرج من نافذة الموجة: القسم من الأرشيف
                    # بنفس السلاگ، وإلا يسقط الصف بصمت ويبقى العنوان القديم على الصفحة
                    # (main 17/12 10:50 — تحديث تشيناكوري).
                    try:
                        _arc0 = load_archive()
                        _r0 = _arc0.get(slug) if isinstance(_arc0, dict) else None
                        if not _r0 and isinstance(_arc0, dict):
                            for _c in _arc0.values():
                                if (_c.get('slug') or '') == slug:
                                    _r0 = _c
                                    break
                        if _r0:
                            _sec0 = str(_r0.get('section') or '').strip()
                    except Exception:
                        pass
                if not _sec0:
                    _sec0 = 'akhbar'
                    print('row without a section, filed under akhbar: %s' % slug, file=sys.stderr)
                if _hl0 and _bp0 and _sec0:
                    _rt_b = _row_time(e)
                    _it0 = {'id': 'e' + hashlib.sha1(slug.encode('utf-8')).hexdigest()[:8],
                            'slug': slug, 'section': _sec0, 'headline': _hl0,
                            'standfirst': str(e.get('standfirst') or '').strip(),
                            'kind': 'text', 'source_name': '', 'source_url': '',
                            'dt': _rt_b or NOW, 'time_real': _rt_b is not None, 'body': [], 'body_chars': 0,
                            'sources': [], 'src_all': [], 'src_blocks': [], 'video_id': None,
                            'image': ''}
                    known[slug] = _it0
                    items.append(_it0)
                    it = _it0
                    _created_row = True
                    print('editorial row had no matching item, item created from the row: %s' % slug,
                          file=sys.stderr)
            _row_body = [str(x).strip() for x in (e.get('body') or []) if str(x).strip()]
            _authored_row = bool(e.get('authored')) and bool(_row_body)
            # صفحة منشورة فعلًا: صف التحديث يُقبل ولو خرج الخبر من نافذة الموجة (main 18/12 05:03).
            # الشرط أن الصفحة موجودة على القرص، لا سلاج مخترع، ولا سلاگ مسحوب.
            _page_live = (bool(slug) and slug not in UNPUBLISH
                          and os.path.exists(os.path.join(DIST, 'news', slug, 'index.html')))
            if it is not None and not any(x is it for x in items) and (NOW - it['dt']).total_seconds() > EDITORIAL_MAX_AGE:
                if _authored_row or _page_live:
                    # صدور من الأرشيف: صفّ مؤلَّف بمتن يبقى صفحته قائمة بعد خروج خبره من نافذة الموجة
                    it = dict(it)
                    if not _page_live:
                        _rt_c = _row_time(e)
                        it['dt'] = _rt_c or NOW
                        it['time_real'] = _rt_c is not None
                    known[slug] = it
                    report.append({'slot': slot, 'slug': slug, 'status': 'archive_emitted',
                                   'reason': ('page exists, row accepted past the window'
                                              if _page_live else 'authored row kept past the freshness window')})
                else:
                    report.append({'slot': slot, 'slug': slug, 'status': 'fell_back',
                                   'reason': 'story older than the freshness window'})
                    continue
            if it is not None and not any(x is it for x in items):
                items.append(it)
            # صف بمتن كامل يكتب صفحته من نفسه، مش شرط تكون له صفحة سابقة (main 23/12 17:36).
            _row_full = len(''.join(_row_body)) >= 200
            if it is None and (_page_live or _row_full):
                # الصفحة موجودة أو الصف مؤلَّف بمتن: نُنشئ صفًا من الصف التحريري نفسه
                _sec1 = slot.split(':', 1)[1] if slot.startswith('section:') else (str(e.get('section') or '').strip() or 'akhbar')
                # 'section' في الصف التحريري لازم يكون قسمًا حقيقيًا لا اسم خانة (main 18/12):
                # صف 'front' كان بيكتب section='front' فيسقط الخبر من الواجهة بصمت.
                if _sec1 not in _site_sections() and not slot.startswith('section:'):
                    print('row section %r is not a section, keeping the wire section (%s)'
                          % (_sec1, slug), file=sys.stderr)
                    _sec1 = str((known.get(slug) or {}).get('section') or 'akhbar')
                _rt_d = _row_time(e)
                _it1 = {'id': slug, 'slug': slug, 'section': _sec1,
                        'headline': str(e.get('headline') or '').strip(),
                        'standfirst': str(e.get('standfirst') or '').strip(),
                        'kind': 'text', 'source_name': '', 'source_url': '',
                        'dt': _rt_d or NOW, 'time_real': _rt_d is not None,
                        'body': _row_body, 'body_chars': sum(len(x) for x in _row_body),
                        'sources': [], 'src_all': [], 'src_blocks': [], 'video_id': None,
                        'image': str(e.get('image') or '').strip()}
                if _row_body:
                    # المتن اللي هيُكتب في الصفحة: متننا نحن، لا متن الوكالة
                    _it1['ed_body'] = _row_body
                known[slug] = _it1
                items.append(_it1)
                it = _it1
                report.append({'slot': slot, 'slug': slug, 'status': 'applied_from_page',
                               'reason': ('page exists; row accepted outside the wire window'
                                          if _page_live else
                                          'row carries a full body; item created from the row'),
                               'has_image': bool(_it1.get('image'))})
            if it is None:
                reason = 'story archived, not in the current wire' if slug in known else 'slug not in this build'
                report.append({'slot': slot, 'slug': slug, 'status': 'fell_back', 'reason': reason})
                continue
            # خانة باسم القسم المجرّد ('alami') تحمل نفس المعنى الذي تحمله
            # 'section:alami' (main 18/12 12:32 و15:50): المحرر يسمّي القسم، فيُنشر فيه.
            if slot.startswith('section:') or slot in SECTION_SLOTS:
                want = slot.split(':', 1)[1] if slot.startswith('section:') else slot
                _have_sec = it.get('section') or ''
                if _have_sec != want and want not in _site_sections():
                    # قسم مالوش صفحة على الموقع: الصف يفضل في قسمه ويتسجل للمراجعة،
                    # بدل ما يسقط البناء أو يطلع صفحة/رابط قسم غير موجود.
                    report.append({'slot': slot, 'slug': slug, 'status': 'rejected',
                                   'reason': 'unknown section %s' % want})
                    continue
                if _have_sec != want:
                    # المحرر يكسب دائمًا (main 18/12 12:32): الواير يصنّف آليًا، والمحرر يقرأ الخبر.
                    # ما دام القسم موجودًا على الموقع، الخبر يُنشر في قسم الصف ويُغيَّر قسم الواير.
                    it['section'] = want
                    report.append({'slot': slot, 'slug': slug, 'status': 're_sectioned',
                                   'reason': 'row section %s wins over wire %s' % (want, _have_sec)})
                # آخر صف تحريري يسمّي القسم هو صاحب الصدارة فيه (main 18/12 13:31):
                # المحرر يقرر مقدمة القسم، لا ترتيب الواير الزمني.
                SECTION_LEAD[want] = it
                if e.get('section_lead'):
                    SECTION_LEAD_X[want] = it
            # الجسم: إن جاء مع الخانة فهو نصّنا الوحيد على الصفحة، وإن سقط التحقق
            # تسقط الخانة كلها ولا يُعرض نص جهة أخرى بأي حال
            _bp = []
            if e.get('body'):
                _bp = [str(x).strip() for x in e['body'] if str(x).strip()]
                _bad = None
                if not _bp:
                    _bad = 'empty body'
                elif len(_bp) > 40:
                    # سقف مرتفع عن قصد (main 18/12 13:12): صفحة قائمة تكبر بالزيادة
                    # لا تُقصّ. ٢٤ فقرة تكفي تحديثًا طويلًا وتمنع لصق مقال كامل.
                    _bad = 'more than forty paragraphs'
                else:
                    for _x in _bp:
                        if len(_x) > 1200:
                            _bad = 'paragraph longer than 1200 characters'
                        elif 'http://' in _x or 'https://' in _x or 'www.' in _x:
                            _bad = 'body carries a link'
                if _bad:
                    report.append({'slot': slot, 'slug': slug, 'status': 'rejected',
                                   'reason': 'body invalid: ' + _bad})
                    # (main 27/12 06:21) صف مرفوض لسلَغ عنده صفحة لايف = البناء يفشل.
                    # الرفض الصامت كان بيخلي الصفحة القديمة تخدم والصف الجديد يترمي،
                    # و«update not shown» يفضل يعدّي (تل أبيب 27/12 06:20).
                    print('REJECTED ROW: %s - body invalid: %s' % (slug, _bad),
                          file=sys.stderr)
                    try:
                        if os.path.exists(os.path.join(DIST, 'news', slug, 'index.html')):
                            ED_REJECTED_STALE.add(slug)
                            print('REJECTED ROW LEFT A LIVE PAGE STALE: %s (%s)'
                                  % (slug, _bad), file=sys.stderr)
                    except Exception:
                        pass
                    continue
            # صورة الخانة: إما none، وإما ملف بترخيص مسجّل (ملكية عامة أو CC0 فقط)
            if str(e.get('image') or '').strip().lower() in ('none', 'no', 'بلا'):
                it['image'] = None
                it['img_none'] = True
            _lic = e.get('image_license') or {}
            if isinstance(_lic, dict) and _lic.get('file') and _lic.get('page'):
                _type = str(_lic.get('type') or '').strip().lower()
                if _type in ('public domain', 'cc0', 'pd'):
                    PHOTO_RIGHTS[it.get('slug') or ''] = {
                        'file': _lic['file'], 'page': _lic['page'], 'type': _type,
                        'date': _lic.get('date') or iso(NOW)}
                    it['img_none'] = False
                    it['image'] = _lic['file']
                else:
                    report.append({'slot': slot, 'slug': slug, 'status': 'note',
                                   'reason': 'image licence not accepted: %s' % (_type or 'missing')})
            # (main 30/12 01:23) صف تحديث مش ليه عنوان كان بيرمي KeyError('headline')
            # فيقتل **كل** صفوف الطبعة في البناء كله، والحالة تتكتب error وتتقري من حد.
            if e.get('headline'):
                it['headline'] = e['headline']
            if e.get('standfirst'):
                it['standfirst'] = e['standfirst']
            _editor_pub = _parse_publication_time(e.get('published_at'))
            if _editor_pub is not None and _publication_time(it) is None:
                it['published_at'] = iso(_editor_pub)
            # وقت الصف على الصفحة (main 26/12 19:11 و19:38): الخبر اللي جه من الواير
            # ومالوش وقت نشر حقيقي كان بياخد وقت البناء (first_seen). لو صفّ الطبعة
            # شايل وقت، هو الأدق وبيغلب وقت البناء.
            if it.get('time_real') is False and _publication_time(it) is None:
                _rt_e = _row_time(e)
                if _rt_e is not None:
                    it['dt'] = _rt_e
                    it['time_real'] = True
            # وقت تحديث موثّق من المحرر: يُنقل كما هو، ولا يُستنتج ولا يُصحّح هنا.
            _upd = str(e.get('updated_at') or '').strip()
            if _upd:
                # الأحدث قيمة مش آخر صف اتطبّق (main 26/12 17:21): نفس السلَغ بيجي في
                # أكتر من ملف طبعة وترتيب التطبيق مش مضمون، فصفّ أقدم كان بيغطي على
                # الأحدث و«آخر تحديث» يختفي من الصفحة. الأحدث هو اللي يكسب دايمًا.
                _cur = str(it.get('updated_at') or '').strip()
                if not _cur or _iso_later(_upd, _cur):
                    it['updated_at'] = _upd
            if str(e.get('position') or '').strip() == 'second':
                SECOND_SLOT.add(slug)
            _lab = str(e.get('label') or '').strip()
            if _lab:
                it['ed_label'] = _lab[:24]
            _ev = str(e.get('event_date') or '').strip()
            if _ev:
                # تاريخ الحدث مستقل عن وقت النشر ولا يحلّ محله أبدًا (main 18/12 12:51).
                # نخزّنه بالسلاج أيضًا: الصفحة قد تُرسم من نسخة أخرى من المادة.
                it['event_date'] = _ev
                EVENT_DATES[str(slug)] = _ev
            if _bp:
                it['ed_body'] = _bp
            it['ed_slots'] = sorted(set(it.get('ed_slots') or []) | {slot})
            # علامة front من الطبعة تتصدّر الشريط الأول (main 19/12 13:13): الخانة
            # واحدة، والأحدث يفوز. الترتيب بترقيم تركيب الطبعة مش بـdt الخبر: صف
            # قديم (هرمز 11:10) كان بيغلب صف أحدث (الأجور 13:12) لأن dt بتاعه اتجدد.
            if slot == 'front' or e.get('front'):
                FRONT_SEQ[0] += 1
                it['front_seq'] = FRONT_SEQ[0]
                it['ed_slots'] = sorted(set(it['ed_slots']) | {'front'})
            if e.get('front'):
                it['front_explicit'] = True
            report.append({'slot': slot, 'slug': slug,
                           'status': 'created' if _created_row else 'applied',
                           'reason': ('no matching item: item created from the row' if _created_row else '')})
        # كل صف تحريري لازم يظهر في التقرير: الرفض الصامت هو ما ضيّع ساعتين على صف الواجهة (main 11:50)
        for _e in slots:
            _k = (_e.get('slot'), _e.get('slug'))
            if len(report) == _seen_rows.get(_k, len(report)):
                report.append({'slot': _e.get('slot'), 'slug': _e.get('slug'),
                               'status': 'no_effect', 'reason': 'row processed but changed nothing'})
                print('editorial row had no effect: %s %s' % (_e.get('slot'), _e.get('slug')),
                      file=sys.stderr)
        EDIT_STATE['slots'] = report
        EDIT_STATE['applied'] = [r['slot'] for r in report if r['status'] == 'applied']
        if CHECK_ONLY:
            ok = sum(1 for r in report if r['status'] == 'applied')
            for r in report:
                print('%-22s %-10s %s' % (r['slot'], r['status'], r.get('reason', '') or r['slug'][:60]))
            print('---- %d of %d applied' % (ok, len(report)))
            sys.exit(0)
    except Exception as exc:
        # (main 30/12 01:23) الخطأ ده كان بيبلع كل صفوف الطبعة ويسيب أثر واحد:
        # `editorial.state = error` في wire-state، ومحدش بيقراه. دلوقتي بيتطبع بسطر
        # ثابت الاسم في build-notes، ومعه مكان الخطأ بالاسم.
        import traceback as _tb
        _where = ''
        for _fr in reversed(_tb.extract_tb(exc.__traceback__)):
            _where = '%s:%d in %s' % (os.path.basename(_fr.filename), _fr.lineno, _fr.name)
            break
        print('editorial apply: FAILED %r at %s' % (exc, _where), file=sys.stderr)
        print(_tb.format_exc(), file=sys.stderr)
        EDIT_STATE['state'] = 'error'
        EDIT_STATE['applied'] = []


def og_card(it):
    """بطاقة المشاركة: صورة الخبر نفسها — مصدر أو فريم — وبطاقة القسم fallback أخير بس
    (main 22/12 10:22: الفريم الحقيقي أحسن من بطاقة قسم رمادية)."""
    _img = (it.get('image') or '').strip()
    if _img.startswith('/assets/news/') or _img.startswith('http'):
        return _img
    return '/assets/og/default.png?v=2'


_ED_SLUG_TIME = None


def _edition_published(slug):
    """أول طبعة حملت الخبر — للنشر القديم اللي ملهوش سجل أول ظهور (main 22/12 10:22).
    وقت حقيقي (وقت توليد الطبعة) مش وقت بناء ولا تخمين. مفيش سجل = None."""
    global _ED_SLUG_TIME
    if _ED_SLUG_TIME is None:
        _ED_SLUG_TIME = {}
        _srcs = [os.path.join(ROOT, 'content/editorial.json')]
        _d = os.path.join(ROOT, 'content/ed')
        try:
            _srcs += [os.path.join(_d, _n) for _n in sorted(os.listdir(_d)) if _n.endswith('.json')]
        except OSError:
            pass
        for _p in _srcs:
            try:
                _pd = json.load(open(_p, encoding='utf-8'))
            except Exception:
                continue
            # (main 27/12 06:56) ملف طبعة بلا وقت نشر كان بيوقع البناء كله:
            # iso(None) → AttributeError في نص الدالة. الوقت مايتخترعش، والصف يتشال
            # بالاسم في اللوج بدل ما البناء يموت من غيره.
            _gt = _parse_publication_time(_pd.get('generated_at'))
            if _gt is None:
                print('edition: skipped %s - no publish time'
                      % os.path.basename(_p), file=sys.stderr)
                continue
            _t = iso(_gt)
            if not _t:
                continue
            for _e in (_pd.get('entries') or []):
                _s = str((_e or {}).get('slug') or '').strip()
                if _s and (_s not in _ED_SLUG_TIME or _t < _ED_SLUG_TIME[_s]):
                    _ED_SLUG_TIME[_s] = _t
    return _ED_SLUG_TIME.get(slug)


_MOD_CACHE = None


def _load_modified():
    """سجل وقت آخر تغيير حقيقي في نص كل مقال (main 22/12 10:37)."""
    global _MOD_CACHE
    if _MOD_CACHE is None:
        try:
            _d = json.load(open(os.path.join(ROOT, 'content/modified.json'), encoding='utf-8'))
            _MOD_CACHE = dict((_d.get('slugs') or {}))
        except Exception:
            _MOD_CACHE = {}
    return _MOD_CACHE


def _modified_at(slug):
    return str((_load_modified().get(slug) or {}).get('at') or '') or None


def _iso_later(a, b):
    """True لو a أحدث من b. مقارنة تاريخ حقيقية مش نصية (المناطق الزمنية بتختلف)،
    ولو الاتنين مش قابلين للقراءة نرجع للمقارنة النصية بدل ما نرمي استثناء.
    (main 28/12 22:27) مفاتيح الطبعة بقت tuple (authored_at, updated_at, وقت الجزء,
    بصمة): بنقارنها عنصر عنصر، وأول عنصر يفرّق هو اللي يحكم."""
    if isinstance(a, tuple) or isinstance(b, tuple):
        _at = a if isinstance(a, tuple) else (a,)
        _bt = b if isinstance(b, tuple) else (b,)
        for _x, _y in zip(_at, _bt):
            if _iso_later(_x, _y):
                return True
            if _iso_later(_y, _x):
                return False
        return len(_at) > len(_bt)
    try:
        _a = datetime.datetime.fromisoformat(str(a).replace('Z', '+00:00'))
        _b = datetime.datetime.fromisoformat(str(b).replace('Z', '+00:00'))
        return _a > _b
    except Exception:
        return str(a) > str(b)


def _pub_mod(it):
    """(وقت النشر، وقت التعديل الحقيقي أو None). الترتيب: pubDate → أول ظهور → وقت الطبعة → غياب.
    pubDate بس، ومش بنستخدم وقت مصطنع: time_real False = مفيش وقت نشر.
    مفيش تعديل حقيقي = None مش وقت البناء (main 22/12 10:37 و10:47)."""
    # (main 28/12 11:07) مصدر واحد لوقت النشر: `dt` — نفس الحقل اللي render.py بيقراه
    # في البيبلاين والهيرو. `dt_src` (وقت المصدر) للترتيب والتدقيق، مش للعرض: كان
    # بيخلي datePublished ٩:٢٢ والبيبلاين ٩:٣٩ لنفس الخبر.
    _src = it.get('dt') or it.get('dt_src')
    if it.get('time_real') is False:
        _src = None
    if isinstance(_src, datetime.datetime):
        _src = iso(_src)
    _src = str(_src) if _src else None
    # وقت البناء (first_seen) آخر حل (main 26/12 19:11): قبل ما نطبع وقت البناء،
    # ناخد وقت ملف الطبعة اللي فيه أحدث صف للسلَغ — ده وقت إنشاء الخبر الحقيقي.
    _row_g = ''
    try:
        _lat = (ED_BODY_LATEST or {}).get(it['slug'])
        if _lat:
            # (main 28/12 22:27) مفتاح الصف بقى tuple (authored_at, updated_at, وقت
            # الجزء, بصمة) — وقت النشر بياخد أول عنصر، وهو نفس اللي كان بيرجع قبل كده.
            _k0 = _lat[0]
            if isinstance(_k0, tuple):
                _k0 = _k0[0] if _k0 else ''
            _row_g = str(_k0 or '')
    except Exception:
        _row_g = ''
    # وقت النشر المعروض بيتجمّد أول مرة (main 31/12 08:48): القيمة اللي العرض اشتغل
    # بيها أول مرة هي اللي تفضل — لو وقت المصدر اختفى بعدين، العرض مايتأخرش للبناء.
    _frz = pub_time_frozen(it['slug'])
    if _frz:
        if _src and str(_src)[:16] != str(_frz)[:16]:
            PUB_TIME_LATE.append((it['slug'], _frz, str(_src)))
        _pub = _frz
    else:
        _pub = _src or _row_g or first_seen_cached(it['slug']) or _edition_published(it['slug'])
        if it.get('dt_from_first_seen'):
            _psrc = 'first-seen'
        elif _src:
            _psrc = 'source'
        elif _row_g:
            _psrc = 'edition'
        else:
            _psrc = 'build'
        note_pub_time(it['slug'], _pub, _psrc)
    # updated_at من صف المحرر هو وقت التعديل الموثّق (main 26/12 14:55): يسبق
    # modified.json، وما بيتخترعش وقت لو الحقل غايب.
    # (main 30/12 11:29) ختم الجزء (`updated_at`) ما بقاش مصدر للتاريخ المنشور: بيقول
    # امتى الملف اتكتب، مش امتى الصفحة اتغيّرت. المصدر الوحيد سجل التعديل بالبصمة.
    _mod = _modified_at(it['slug'])
    if _mod and not _pub:
        return _pub, _mod
    if _mod:
        # (main 2/1 12:24) الاتنين يتوحّدوا على توقيت القاهرة قبل المقارنة — naive > aware
        # كانت بترمي TypeError وتوقف البناء كله عشان صف واحد.
        _md = cairo_aware(_mod)
        _pd = cairo_aware(_pub)
        if not _md or not _pd:
            return _pub, None
        if _md > _pd:
            return _pub, _mod
    return _pub, None


def note_modified(rows):
    """hash لنص كل مقال: لو اتغيّر عن آخر بناء، نسجّل الوقت. أول مرة السلَغ يتشاف
    فيها ياخد وقت نشره هو (مش وقت البناء)، وإلا كل الأرشيف هيبقى «اتعدّل النهاردة»."""
    import hashlib
    global _TPL_WAS
    _m = _load_modified()
    _TPL_WAS = dict((_k, (_v or {}).get('tpl')) for _k, _v in _m.items())
    _now = iso(NOW)
    _changed = 0
    _seen = 0
    for it in rows:
        _s = str(it.get('slug') or '').strip()
        if not _s:
            continue
        _seen += 1
        # الصورة مش جزء من نص المقال: خطوة توزيع الصور بتغيّر صورة آلاف الكروت في بناء
        # واحد، فكانت بتسجّل «اتعدّل النهاردة» على خبر نصه ما اتغيّرش (main 22/12 11:02).
        # (main 30/12 11:29) البصمة على النص اللي بينتشر فعلاً: متن الطبعة (ed_body)
        # الأول. كان بياخد متن الواير، فتحديث المحرر لمتن صفحة ما كانش بيتسجّل كتغيير.
        _txt = '\x1f'.join([str(it.get('headline') or ''), str(it.get('standfirst') or ''),
                            ' '.join(str(x) for x in (it.get('ed_body') or it.get('body') or []))])
        _h = hashlib.sha1(_txt.encode('utf-8')).hexdigest()
        _cur = _m.get(_s) or {}
        if _cur.get('h') == _h:
            continue
        if not _cur:
            _pub, _ = _pub_mod(it)
            _m[_s] = {'h': _h, 'at': _pub or ''}
        else:
            _m[_s] = {'h': _h, 'at': _now}
            _changed += 1
    _MOD_CACHE = _m
    try:
        with open(os.path.join(ROOT, 'content/modified.json'), 'w', encoding='utf-8') as _fh:
            json.dump({'generated_at': _now, 'slugs': _m}, _fh, ensure_ascii=False)
    except OSError as _exc:
        print('modified: SKIPPED - cannot write content/modified.json (%r)' % (_exc,), file=sys.stderr)
        return
    try:
        _wf = open(os.path.join(ROOT, '.github/workflows/refresh.yml'), encoding='utf-8').read()
        _in_paths = 'content/modified.json' in _wf
    except OSError:
        _in_paths = False
    if not _in_paths:
        print('modified: SKIPPED - not in commit paths', file=sys.stderr)
    print('modified: %d entries, %d changed this build' % (len(_m), _changed), file=sys.stderr)


def article_jsonld(it):
    url = BASE + '/news/' + it['slug'] + '/'
    img = (BASE + '/assets/news/yt-%s.jpg' % it['video_id']) if it['kind'] == 'video' else BASE + og_card(it)
    d = {'@context': 'https://schema.org', '@type': 'NewsArticle', 'headline': it['headline'][:110],
         'description': it['standfirst'][:200],
         'inLanguage': 'ar', 'url': url, 'mainEntityOfPage': {'@type': 'WebPage', '@id': url},
         'isAccessibleForFree': True, 'articleSection': SEC_NAME[it['section']],
         'author': {'@type': 'Organization', 'name': R.SITE['agency'], 'url': BASE + '/about/'},
         'publisher': {'@type': 'NewsMediaOrganization', 'name': R.SITE['agency'], 'url': BASE,
                       'logo': {'@type': 'ImageObject', 'url': BASE + '/assets/pwa-512.png', 'width': 512, 'height': 512}},
         'image': [img]}
    # وقت النشر من سجلنا، ووقت التعديل من سجل التعديل الحقيقي (content/modified.json).
    # مفيش تعديل حقيقي = dateModified = datePublished. مفيش وقت نشر = الحقل يفضل غايب.
    _pub, _mod = _pub_mod(it)
    if _pub:
        d['datePublished'] = _pub
        d['dateModified'] = _mod or _pub
    # لا إسناد لجهة في البيانات المنظمة: لا اسم مصدر ولا رابطه على نطاقنا
    bc = {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': 1, 'name': 'الرئيسية', 'item': BASE + '/'},
        {'@type': 'ListItem', 'position': 2, 'name': SEC_NAME[it['section']], 'item': BASE + '/section/' + it['section'] + '/'},
        {'@type': 'ListItem', 'position': 3, 'name': it['headline'][:70], 'item': url}]}
    return '<script type="application/ld+json">%s</script>\n<script type="application/ld+json">%s</script>' % (
        json.dumps(d, ensure_ascii=False), json.dumps(bc, ensure_ascii=False))


def org_jsonld():
    d = {'@context': 'https://schema.org', '@type': 'NewsMediaOrganization', 'name': R.SITE['agency'],
         'alternateName': R.SITE['name'], 'url': BASE, 'description': R.SITE['desc'], 'inLanguage': 'ar',
         'logo': {'@type': 'ImageObject', 'url': BASE + '/assets/pwa-512.png', 'width': 512, 'height': 512},
         'sameAs': [D.YT_URL], 'publishingPrinciples': BASE + '/standards/',
         'correctionsPolicy': BASE + '/corrections/', 'masthead': BASE + '/about/',
         'contactPoint': {'@type': 'ContactPoint', 'contactType': 'التصحيحات والتنبيهات',
                          'url': BASE + '/contact/', 'availableLanguage': ['ar']},
         'foundingDate': '2026-11-22', 'founder': {'@type': 'Person', 'name': 'أشرف سليمان'}}
    site = {'@context': 'https://schema.org', '@type': 'WebSite', 'name': R.SITE['agency'], 'url': BASE,
            'inLanguage': 'ar', 'publisher': {'@type': 'Organization', 'name': R.SITE['agency']}}
    return '<script type="application/ld+json">%s</script>\n<script type="application/ld+json">%s</script>' % (
        json.dumps(d, ensure_ascii=False), json.dumps(site, ensure_ascii=False))


def check_links(sitemap_sample=50):
    """(main 31/12 12:28) كل لينكات كروت الرئيسية + أول ٥٠ لينك في السايت ماب لازم
    يكون لها صفحة مكتوبة في الشجرة نفسها. الرقم بيتقاس من الشجرة اللي بتتخدم،
    مش بطلب HTTP: البناء بيجري قبل النشر، فاللايف بيقيس النشرة اللي فاتت."""
    links = []
    home_ok = False
    try:
        h = open(os.path.join(DIST, 'index.html'), encoding='utf-8', errors='replace').read()
        home_ok = True
        for _c in re.findall(r'<article class="[^"]*"[\s\S]*?</article>', h):
            links.extend(re.findall(r'href="([^"]+)"', _c))
    except Exception as _he:
        print('links: home unreadable (%r)' % (_he,), file=sys.stderr)
    sm_ok = False
    try:
        smx = open(os.path.join(DIST, 'sitemap.xml'), encoding='utf-8', errors='replace').read()
        sm_ok = True
        links.extend(re.findall(r'<loc>([^<]+)</loc>', smx)[:sitemap_sample])
    except Exception as _se:
        print('links: sitemap unreadable (%r)' % (_se,), file=sys.stderr)
    seen = []
    for _u in links:
        _p = str(_u or '').strip()
        if _p.startswith(BASE):
            _p = _p[len(BASE):]
        if not _p.startswith('/') or _p.startswith('//'):
            continue
        _p = _p.split('#')[0].split('?')[0]
        if _p and _p not in seen:
            seen.append(_p)
    bad = []
    for _p in seen:
        _rel = _p.strip('/')
        _fp = os.path.join(DIST, _rel, 'index.html') if _rel else os.path.join(DIST, 'index.html')
        _good = os.path.exists(_fp)
        if _good:
            try:
                if 'http-equiv="refresh"' in open(_fp, encoding='utf-8', errors='replace').read(1600):
                    _good = False
            except Exception:
                _good = False
        if not _good:
            bad.append(_p)
    names = [x.strip('/').split('/')[-1] or x for x in bad[:3]]
    print('links: checked %d \u00b7 404 %d%s' % (len(seen), len(bad),
          (' \u00b7 first: ' + ', '.join(names)) if names else ''), file=sys.stderr)
    if not (home_ok and sm_ok) or not seen:
        print('LINKS UNMEASURED: \u0627\u0644\u0631\u0626\u064a\u0633\u064a\u0629 \u0623\u0648 \u0627\u0644\u0633\u0627\u064a\u062a \u0645\u0627\u0628 \u0645\u0634 \u0645\u0642\u0631\u0648\u0621\u064a\u0646 - \u0645\u0634 \u0647\u0639\u062f\u064a\u0647 \u0643\u0646\u062c\u0627\u062d', file=sys.stderr)
        sys.exit(1)
    if bad:
        print('LINKS BROKEN: %d link(s) on the home/sitemap have no page: %s'
              % (len(bad), ', '.join(x.strip('/').split('/')[-1] for x in bad[:8])), file=sys.stderr)
        sys.exit(1)


def redirect_page(target):
    # (main 31/12 09:06) التحويل نفسه مسار من الجذر، مش رابط كامل: الرابط الكامل
    # بيثبّت الدومين، فالزائر اللي جاي من المرآة بيقفز لـgithub.io، وحارس الريدايركت
    # بيعتبر الهدف «بايظ» لأنه مش بيبدأ بـ/. الكانونيكال واللي بيتعرض للقارئ يفضلوا كاملين.
    _rel = str(target or '')
    if _rel.startswith(BASE):
        _rel = _rel[len(BASE):] or '/'
    _disp = _rel if _rel.startswith('http') else (BASE + _rel)
    return ('<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>انتقلت المادة — الأسرار</title><link rel="canonical" href="%s">'
            '<meta name="robots" content="noindex,follow">'
            '<meta http-equiv="refresh" content="0;url=%s">'
            '<style>body{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;background:#faf8f3;'
            'color:#1d2433;max-width:32rem;margin:16vh auto;padding:0 1.2rem;line-height:1.9}'
            'h1{font-size:1.3rem;margin:0 0 .6rem}p{color:#5b6272;margin:0 0 1rem}'
            'a{color:#0b6b3a;font-weight:600}</style></head>'
            '<body><h1>انتقلت هذه المادة</h1>'
            '<p>الرابط الذي فتحته لم يبق على حاله. تجد ما نشرناه في هذا الشأن هنا.</p>'
            '<p><a href="%s">%s</a></p></body></html>'
            % (_disp, _rel, _rel, _disp))


# كل صفحة تحويل نكتبها في هذا البناء: سلاگ قديم -> الصفحة الحالية.
# تُصدَّر في docs/_redirects حتى يردّ السيرفر 301 بدل صفحة تحويل HTML (main 17/12 09:31).
REDIRECT_MAP = {}

# (main 1/1 16:07) التحويلات متوقفة بقرار: صفحة تحويل بتودّي القارئ لخبر تاني بتقول له حاجة غلط، والـ 404 بتقول له الحقيقة.
# البوابة هنا عند نقطة الكتابة الواحدة، فبتغطي كل كاتب تحويل في الملف.
# ترجع لما يتصلح الكاتب اللي بيحط سلَغ واحد على دفعة أخبار.
REDIRECTS_OFF = True
REDIRECTS_SKIPPED = []
try:
    import atexit as _atexit
    _atexit.register(lambda: print('redirects: OFF - %d stub(s) not written (main 1/1 16:07)'
                                  % len(REDIRECTS_SKIPPED), file=sys.stderr))
except Exception:
    pass


def write(path, text):
    if REDIRECTS_OFF and 'http-equiv="refresh"' in text \
            and str(path or '').lstrip('/').startswith('news/'):
        REDIRECTS_SKIPPED.append(str(path or '').strip('/'))
        return
    full = os.path.join(DIST, path.lstrip('/'))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, 'w', encoding='utf-8').write(text)
    try:
        _p = str(path or '').strip('/')
        if _p.startswith('news/') and _p.endswith('/index.html') and 'http-equiv="refresh"' in text:
            _slug = _p[len('news/'):-len('/index.html')]
            _m = re.search(r'content="0;url=([^"]+)"', text)
            _tgt = (_m.group(1) or '').strip() if _m else ''
            if _slug and _tgt and ('/news/%s/' % _slug) not in _tgt:
                REDIRECT_MAP.setdefault(_slug, _tgt)
    except Exception:
        pass


def write_redirects_file():
    """جدول التحويلات الثابت لـCloudflare Pages: سلاگ قديم -> الصفحة الحالية، 301."""
    try:
        lines = ['# 17-build.py — old slugs 301 to the current page']
        n = 0
        for _slug in sorted(REDIRECT_MAP):
            _tgt = REDIRECT_MAP[_slug]
            if not _tgt:
                continue
            if _tgt.startswith(BASE):
                _tgt = _tgt[len(BASE):] or '/'
            if not _tgt.startswith('/'):
                continue
            lines.append('/news/%s/ %s 301' % (_slug, _tgt))
            n += 1
        lines.append('')
        write('_redirects', '\n'.join(lines))
        print('_redirects: %d rule(s)' % n, file=sys.stderr)
        if n > 1900:
            print('_redirects: WARNING over the 2000 static-rule limit', file=sys.stderr)
    except Exception as _ex:
        print('_redirects skipped: %s' % _ex, file=sys.stderr)



def _guard_state_files():
    """تعارض صامت في ملف حالة أخطر من بناء فاشل: نوقف البناء قبل ما ننشر تالف."""
    bad = []
    root = os.path.dirname(os.path.abspath(__file__))
    for d in (os.path.join(root, 'content'), os.path.join(root, 'docs')):
        if not os.path.isdir(d):
            continue
        for name in sorted(os.listdir(d)):
            if not name.endswith('.json'):
                continue
            if os.path.basename(d) == 'docs' and name == 'wire-state.json':
                continue
            fp = os.path.join(d, name)
            if not os.path.isfile(fp):
                continue
            try:
                raw = open(fp, encoding='utf-8').read()
            except Exception:
                continue
            if '<<<<<<<' in raw or '>>>>>>>' in raw:
                bad.append((fp, 'git conflict markers'))
                continue
            if not raw.strip() and name.startswith(('editorial', 'wire-state', 'live')):
                bad.append((fp, 'empty state file'))
                continue
            if os.path.basename(d) == 'docs' and name == 'wire-state.json' and raw.strip():
                try:
                    _d = json.loads(raw)
                except Exception:
                    bad.append((fp, 'unreadable json'))
                    continue
                _rw = _d.get('wire') if isinstance(_d, dict) else None
                if not _rw:
                    bad.append((fp, 'published wire has no rows'))
                    continue
                _need = ('slug', 'dt', 'section', 'title')
                _broken = [str((x or {}).get('slug') or '?') for x in _rw
                           if not all(str((x or {}).get(k) or '').strip() for k in _need)]
                if _broken:
                    bad.append((fp, 'row missing fields: %s' % _broken[0]))
            try:
                json.loads(raw)
            except Exception as exc:
                bad.append((fp, 'invalid json: %s' % repr(exc)[:60]))
    if bad:
        print('STATE FILE GUARD FAILED - refusing to build:', file=sys.stderr)
        for fp, why in bad:
            print('  %s: %s' % (fp, why), file=sys.stderr)
        sys.exit(2)


def _pick_slug_copy(cur, new):
    """نسخة واحدة لكل سلاج على الصفحة. نسخة الطبقة التحريرية (اللي عليها ed_slots) تغلب
    نسخة الأرشيف، وإلا كان متن الأرشيف الأطول يمحو ما كتبناه (صفحة هرمز 18/12 03:35).
    ولو مفيش طبقة تحريرية لأي منهما، الأغنى متنًا هو اللي يفضل."""
    _keys = ('ed_slots', 'ed_label', 'edited', 'ed_body', 'ed_headline', 'ed_standfirst', 'front_seq', 'front_explicit')
    # (main 30/12 10:49) الترتيب القديم كان بيختار بالأغنى متنًا (`body_chars`)، ونسخة
    # الأرشيف هي الأغنى دايمًا — فمتن الطبعة الجديد (٦ فقرات) كان بيتشال لصالح متن
    # الأرشيف (٤ فقرات)، والصفحة تفضل قديمة والطابع يتحدّث. المتن المكتوب عندنا الأول.
    _new_b = list(new.get('ed_body') or [])
    _cur_b = list(cur.get('ed_body') or [])
    if bool(_new_b) != bool(_cur_b):
        _rich, _poor = (new, cur) if _new_b else (cur, new)
    elif _new_b and _cur_b and len(_new_b) != len(_cur_b):
        _rich, _poor = (new, cur) if len(_new_b) > len(_cur_b) else (cur, new)
    elif bool(new.get('ed_slots')) != bool(cur.get('ed_slots')):
        _rich, _poor = (new, cur) if new.get('ed_slots') else (cur, new)
    else:
        _rich, _poor = (new, cur) if (new.get('body_chars') or 0) > (cur.get('body_chars') or 0) else (cur, new)
    for _k in _keys:
        if _rich.get(_k) in (None, '', []) and _poor.get(_k):
            _rich[_k] = _poor[_k]
    return _rich


AR_DIGITS = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')
# (main 30/12 11:47) التوكن اللاتيني (FZ1073، Boeing737، v2.1) مايتحوّلش عربي: رقم
# الرحلة كان بيطلع FZ١٬٠٧٣ — مُعرِّف بيخرّب معناه. نفس القاعدة في tools/arabic_digits.py.
_LAT_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')
_LAT_TOKEN = re.compile(r'[A-Za-z][A-Za-z0-9\u066c\u066b,.:_/+#-]*[A-Za-z0-9]|[A-Za-z]')


def _loc_digits(text):
    """أرقام عربية في النص، وتوكن لاتيني يفضل لاتيني والفاصل الألفي بيتشال منه."""
    if not text:
        return text
    out, pos = [], 0
    for m in _LAT_TOKEN.finditer(text):
        seg = text[pos:m.start()]
        if seg:
            out.append(seg.translate(AR_DIGITS))
        tok = re.sub(r'(?<=[0-9\u0660-\u0669])[\u066c,](?=[0-9\u0660-\u0669])', '', m.group(0))
        out.append(tok.translate(_LAT_DIGITS))
        pos = m.end()
    tail = text[pos:]
    if tail:
        out.append(tail.translate(AR_DIGITS))
    return ''.join(out)


def _apply_arabic_digits(seq):
    """نظام أرقام واحد للموقع (main 19/12 15:14): الأرقام الهندية في النص الظاهر فقط."""
    _n = 0
    for _it in seq or []:
        for _k in ('title', 'headline', 'standfirst', 'ed_headline', 'ed_standfirst', 'img_caption', 'front_caption'):
            _v = _it.get(_k)
            if isinstance(_v, str) and _v:
                _nv = _loc_digits(_v)
                if _nv != _v:
                    _it[_k] = _nv
                    _n += 1
        _b = _it.get('body')
        if isinstance(_b, list):
            _it['body'] = [_loc_digits(p) if isinstance(p, str) else p for p in _b]
        # كلام الديسك (ed_headline/ed_standfirst/ed_body) بيتطبّق بعد التحويل، فكان بيرجّع
        # الأرقام الغربية تاني (main 19/12 16:31). نحوّله هو كمان.
        _eb = _it.get('ed_body')
        if isinstance(_eb, list):
            _it['ed_body'] = [p.translate(AR_DIGITS) if isinstance(p, str) else p for p in _eb]
    if _n:
        print('arabic digits applied: %d fields' % _n, file=sys.stderr)


def _apply_section_overrides(seq):
    """أقسام مثبتة بالسلَغ (main 19/12 15:32): نقل قسم خبر من غير ما نلمس كلام الديسك."""
    try:
        _so = json.load(open(os.path.join(ROOT, 'content', 'section-overrides.json'), encoding='utf-8'))
    except Exception:
        return
    if not isinstance(_so, dict):
        return
    _n = 0
    _n2 = 0
    for _it in seq or []:
        _s = str(_so.get((_it.get('slug') or '').strip()) or '').strip()
        if _s:
            _it['section'] = _s
            _n += 1
            continue
        if _it.get('edited'):
            continue
        _s1 = sec_unify(_it.get('section') or '', _it.get('headline') or '')
        if _s1 != (_it.get('section') or ''):
            _it['section'] = _s1
            _n2 += 1
    if _n:
        print('section overrides applied: %d' % _n, file=sys.stderr)
    if _n2:
        print('section unify: %d row(s) re-routed by keyword' % _n2, file=sys.stderr)


def _report_dead_overrides(items, older):
    """مفتاح تثبيت مالوش سلَغ = تثبيت ميت (main 20/12 16:01). مبيوقفش البناء، بيطلع في اللوج
    وفي docs/dead-overrides.log عشان يبان على الموقع نفسه."""
    try:
        _so = json.load(open(os.path.join(ROOT, 'content', 'section-overrides.json'), encoding='utf-8'))
    except Exception:
        return
    if not isinstance(_so, dict):
        return
    _have = set()
    for _it in list(items or []) + list(older or []):
        _s = str((_it or {}).get('slug') or '').strip()
        if _s:
            _have.add(_s)
    _nd = os.path.join(DIST, 'news')
    try:
        for _d in os.listdir(_nd):
            if os.path.exists(os.path.join(_nd, _d, 'index.html')):
                _have.add(_d)
    except OSError:
        pass
    _dead = [str(k) for k in _so if str(k).strip() and str(k).strip() != 'note' and str(k).strip() not in _have]
    _out = os.path.join(DIST, 'dead-overrides.log')
    try:
        with open(_out, 'w', encoding='utf-8') as _fh:
            _fh.write('# تثبيتات أقسام مفاتيحها مش لاقية سلَغ — آخر بناء %s\n' % NOW.isoformat(timespec='minutes'))
            for _k in _dead:
                _fh.write('%s | %s\n' % (_k, _so.get(_k)))
    except OSError:
        pass
    if _dead:
        print('dead section overrides: %d key(s) match no slug' % len(_dead), file=sys.stderr)
        for _k in _dead[:20]:
            print('  dead override: %s' % _k, file=sys.stderr)


def _apply_pins_final(items, older):
    """تثبيت المحرر يتطبّق آخر حاجة قبل الكتابة (main 20/12 16:24): مفيش قاعدة آلية
    ولا مسار إحياء من الأرشيف بيغلب تثبيت المحرر. وبنطبع كل صف مثبّت وقسمه النهائي."""
    try:
        _so = json.load(open(os.path.join(ROOT, 'content', 'section-overrides.json'), encoding='utf-8'))
    except Exception:
        return
    if not isinstance(_so, dict):
        return
    _n = 0
    for _it in list(items or []) + list(older or []):
        _sl = str((_it or {}).get('slug') or '').strip()
        _s = str(_so.get(_sl) or '').strip()
        if not _s:
            continue
        if _it.get('section') != _s:
            _it['section'] = _s
            _n += 1
        print('pin wins: %s -> %s' % (_sl, _s), file=sys.stderr)
    if _n:
        print('final pins applied: %d row(s) re-sectioned after all rules' % _n, file=sys.stderr)


# صفحات اتحذفت بقصد (main 20/12 16:30): أي مسح مقصود بيتسجل هنا عشان سطر الاسترجاع في
# خطوة النشر مايرجّعوش. البناء دلوقتي مش بيمسح صفحات بقصد، فالملف بيطلع فاضي — وده الصح.
_DELETED_PAGES = []


def record_deleted(path, reason=''):
    """أي كود بيمسح صفحة من docs لازم ينادي الدالة دي في نفس التشغيل."""
    _p = str(path or '').strip().lstrip('/')
    if _p:
        _DELETED_PAGES.append('%s | %s' % (_p, reason or 'deleted'))


def write_deleted_list():
    """يكتب docs/_deleted.txt: صفحات اتحذفت بقصد، سطر لكل واحدة."""
    _out = os.path.join(DIST, '_deleted.txt')
    try:
        with open(_out, 'w', encoding='utf-8') as _fh:
            _fh.write('# صفحات اتحذفت بقصد — المسار | السبب (آخر بناء %s)\n' % NOW.isoformat(timespec='minutes'))
            for _row in sorted(set(_DELETED_PAGES)):
                _fh.write(_row + '\n')
    except OSError as _exc:
        print('deleted list write failed: %r' % (_exc,), file=sys.stderr)


def write_ed_source_log():
    """صفوف الطبعة: مين معاه رابط مصدر ومين لأ (main 20/12 17:02). مبيوقفش البناء."""
    _rows = (ED_MERGED or {}).get('entries') or []
    if not _rows:
        return
    _with = [r for r in _rows if str(r.get('source_url') or '').strip()]
    _without = [r for r in _rows if not str(r.get('source_url') or '').strip()]
    _auth = [r for r in _without if r.get('authored')]
    _out = os.path.join(DIST, 'ed-no-source.log')
    try:
        with open(_out, 'w', encoding='utf-8') as _fh:
            _fh.write('# صفوف الطبعة ومصدرها — آخر بناء %s\n' % NOW.isoformat(timespec='minutes'))
            _fh.write('# بإجمالي %d صف · برابط مصدر %d · بلا مصدر %d (منهم مكتوب عندنا %d)\n'
                      % (len(_rows), len(_with), len(_without), len(_auth)))
            for _r in _without:
                _fh.write('%s | %s | %s | %s\n' % (_r.get('slug'), _r.get('slot'),
                                                    'authored' if _r.get('authored') else 'wire',
                                                    str(_r.get('headline'))[:80]))
    except OSError as _exc:
        print('ed source log failed: %r' % (_exc,), file=sys.stderr)
    print('edition rows: %d with source_url, %d without (%d authored)'
          % (len(_with), len(_without), len(_auth)), file=sys.stderr)


GOAT_CACHE = os.path.join(ROOT, 'content/goat-hits.json')
GOAT_URL = 'https://alasrar.goatcounter.com/counter/%s.json?start=week'


def goat_hits(slugs):
    """عدّاد GoatCounter لكل مسار خبر (main 26/12 16:42).

    404 = صفر مش خطأ. `?start=day` بيرجع ٤٠٠ فبنستخدم week دايمًا. كاش ٤ ساعات.
    أي فشل = None، والصندوق يرجع لاختيارات المحرر — الصندوق مايوقفش النشر أبدًا.
    """
    import urllib.request as _ur
    import urllib.error as _ue
    _now = time.time()
    try:
        _cache = json.load(open(GOAT_CACHE, encoding='utf-8'))
    except Exception:
        _cache = {}
    hits = dict(_cache.get('hits') or {})
    _age = _now - float(_cache.get('at') or 0)
    _missing = [x for x in slugs if x not in hits]
    if _age <= 4 * 3600 and not _missing:
        return hits or None

    def _one(_s):
        _u = GOAT_URL % ('/news/%s/' % _s)
        try:
            _req = _ur.Request(_u, headers={'User-Agent': 'alasrar-build/1.0'})
            with _ur.urlopen(_req, timeout=8) as _r:
                _d = json.loads(_r.read().decode('utf-8', 'replace'))
            return _s, int(_d.get('count') or 0)
        except _ue.HTTPError as _e:
            return _s, (0 if _e.code == 404 else None)
        except Exception:
            return _s, None
    fresh = {}
    try:
        with ThreadPoolExecutor(max_workers=6) as _ex:
            for _s, _v in _ex.map(_one, list(slugs)[:30]):
                if _v is not None:
                    fresh[_s] = _v
    except Exception as _exc:
        print('goatcounter: read failed (%r) - editor picks stay' % (_exc,), file=sys.stderr)
        return None
    if not fresh:
        print('goatcounter: no numbers (offline or blocked) - editor picks stay', file=sys.stderr)
        return None
    hits.update(fresh)
    try:
        json.dump({'at': _now, 'hits': hits}, open(GOAT_CACHE, 'w', encoding='utf-8'),
                  ensure_ascii=False)
    except Exception:
        pass
    print('goatcounter: %d path(s) read, top %s' % (len(fresh), sorted(fresh.items(), key=lambda kv: -kv[1])[:3]),
          file=sys.stderr)
    return hits


def main():
    _guard_state_files()
    check = '--check' in sys.argv
    # حالة التحرير كما كانت على الموقع قبل هذا البناء: بها نقارن ما لا صفحة له
    _prev_slots = _saved_editorial()
    _prev_slots = list(_prev_slots) if isinstance(_prev_slots, list) else []
    # فشل جلب المصادر الحية مايوقفش النشر (main 26/12 15:05): المحتوى اللي عندنا ملكنا،
    # والصفحات اللي المحرر والديسك كتبوها موجودة. الواير المحفوظ يكفي لبناء ونشر،
    # والحالة تتسجل wire_fallback: true. الفشل الحقيقي = مفيش واير محفوظ أصلًا.
    try:
        items = build_items()
    except BaseException as _wex:
        print('WIRE BUILD FAILED: %r - rebuilding from the saved wire (wire_fallback: true)'
              % (_wex,), file=sys.stderr)
        WIRE_FALLBACK.append(True)
        items = merge_recent([])
        if not items:
            print('WIRE FALLBACK EMPTY: no saved wire to rebuild from - refusing to publish',
                  file=sys.stderr)
            sys.exit(3)
        print('wire fallback: %d row(s) from content/wire-recent.json' % len(items), file=sys.stderr)
    fix_headlines(items)
    items = [i for i in items if not any(x in i['headline'] for x in EXCLUDE_HEADLINES)]
    # صور: نتحقق ونجلب og:image مرة واحدة لكل رابط، والنتيجة تُحفظ في content/images.json
    _cache = load_cache()
    enrich_images(items, _cache)
    try:
        json.dump(_cache, open(IMG_CACHE, 'w', encoding='utf-8'), ensure_ascii=False, sort_keys=True)
    except Exception as exc:
        print('image cache save failed', exc, file=sys.stderr)
    items = dedupe_items(merge_recent(items))
    items = _dedupe_by_slug(items)  # صف واحد لكل سلَغ (main 21/12 00:44)
    _apply_section_overrides(items)
    _apply_arabic_digits(items)
    # Thin-sweep guard: a sweep that did not read all its feeds must not replace a fuller wire.
    # It must not stop the build either: refusing to build freezes the public page, and a page
    # ten minutes behind is survivable while a page that stops rebuilding is not. On a thin
    # sweep the wire file is left untouched (so the fuller list survives for the next run) and
    # the page is rebuilt from what merge_recent kept of it.
    try:
        _prev_state = json.loads(D.fetch(BASE + '/wire-state.json', timeout=12).decode('utf-8'))
        _prev_items = int(_prev_state.get('items') or 0)
    except Exception:
        _prev_items = 0
    if _prev_items and SKIPPED_FEEDS and len(items) < _prev_items:
        print('WIRE GUARD: sweep returned %d items against %d live (%s) - keeping the saved wire and rebuilding from it'
              % (len(items), _prev_items, ', '.join(SKIPPED_FEEDS) or 'no skip list'), file=sys.stderr)
        WIRE_FALLBACK.append(True)
    else:
        save_recent(items)
    older = merge_archive(items)
    _apply_section_overrides(older)
    _report_dead_overrides(items, older)
    _apply_arabic_digits(older)
    # صفحات نُشرت قبل كده وسقطت من الموجة والأرشيف: الفهرس الدائم بيقول إنها كانت
    # منشورة، فنرجّعها من سجل الأرشيف بدل ما تفضل 404. المسحوب والتحويل مستثنيان.
    try:
        _rescued = rescue_published(load_published_index(), items, older, load_archive())
        if _rescued:
            print('published index rescued %d page(s) that had dropped out' % _rescued, file=sys.stderr)
    except Exception as _exc:
        print('published index rescue skipped: %r' % (_exc,), file=sys.stderr)
    # صفحة بُدّلت بصفحة أخرى للخبر نفسه (slug-aliases.json): لا تُبنى ولا تُعرض
    try:
        _gone = _alias_map()
        _gone = {k for k, v in _gone.items() if k and v and k != v}
    except Exception:
        _gone = set()
    if _gone:
        items = [i for i in items if (i.get('slug') or '') not in _gone]
        older = [i for i in older if (i.get('slug') or '') not in _gone]
    load_rules()
    apply_editorial(items, older)
    _apply_pins_final(items, older)
    # صف واحد لكل سلَغ بعد التحرير والتثبيت: الطبعة بتحط نفس السلَغ في خانة الواجهة
    # وخانة القسم، فيطلع الخبر مرتين على الرئيسية (main 21/12 00:44)
    items = _dedupe_by_slug(items)
    older = _dedupe_by_slug(older)
    for it in items + older:
        _pubtime = _publication_time(it)
        it['published_at'] = iso(_pubtime) if _pubtime is not None else None
        it['time_real'] = _pubtime is not None
        if _pubtime is not None:
            it['dt'] = _pubtime
    # خبر تحدّث بنفس السلَغ (main 19/12): ترتيبه في قسمه بوقت التحديث، وتاريخ نشره
    # الأصلي يفضل زي ما هو على الكارت وفي صفحته. المفتاح منفصل (sort_dt) عشان الكارت
    # ما يعرضش وقت التحديث كأنه وقت النشر.
    # خبر بيتحدّث بيقعد على تاريخ مصدره القديم فبينزل لصفحة القسم التالتة (تشيناكوري ١٤/١٢).
    try:
        _so = 0
        for it in items + older:
            _sl = str(it.get('slug') or '')
            if not _sl or not it.get('ed_slots'):
                continue
            _inst = _parse_publication_time(ED_INST.get(_sl))
            if _inst is None:
                continue
            _pub = _parse_publication_time(it.get('published_at'))
            if _pub is not None and _inst <= _pub:
                continue
            it['sort_dt'] = _inst
            _so += 1
        if _so:
            print('section order: %d story(ies) ordered at their edition time' % _so, file=sys.stderr)
    except Exception as _soexc:
        print('section order skipped: %r' % (_soexc,), file=sys.stderr)
    # سحب المالك: الصفحة لا تُبنى ولا تُعرض ولا يُكتب لها تحويل. بعد الطبقة التحريرية،
    # فلا تعود الصفحة من صف تحريري محفوظ ولا من إصدار من الأرشيف.
    if UNPUBLISH:
        _u_items = len([i for i in items if (i.get('slug') or '') in UNPUBLISH])
        _u_older = len([i for i in older if (i.get('slug') or '') in UNPUBLISH])
        items = [i for i in items if (i.get('slug') or '') not in UNPUBLISH]
        older = [i for i in older if (i.get('slug') or '') not in UNPUBLISH]
        print('unpublish: withheld %d from the wire, %d from the archive' % (_u_items, _u_older),
              file=sys.stderr)
    # النافذة تتحفظ تاني بالسلاج النهائي: بعد الطبقة التحريرية وسحب المالك (main 22:24).
    # قبل كده كانت بتتحفظ بسلاج لحظة الجلب، فالديسك يقرا سلاگ مالوش صفحة (404).
    save_recent(items)
    if EDITORIAL_ONLY:
        # السحب والبناء كما هما: كل خبر في الموجة له صفحته. العرض وحده يقتصر على ما كتبناه
        for it in items + older:
            it['edited'] = bool(it.get('ed_slots'))
    # خبر واحد مرة واحدة في الموجة: هوية الخبر رابطه (slug) لا معرّفه الداخلي.
    # نسخة الأرشيف ونسخة الخانة التحريرية تحملان الوصلة نفسها بمعرّفين مختلفين،
    # فكان الخبر يظهر مرتين وأكثر على الصفحة الأولى.
    _by_slug = {}
    for _it in items:
        _sl = _it.get('slug') or _it['id']
        _cur = _by_slug.get(_sl)
        if _cur is None:
            _by_slug[_sl] = _it
            continue
        _by_slug[_sl] = _pick_slug_copy(_cur, _it)
    items = [i for i in items if _by_slug.get(i.get('slug') or i['id']) is i]
    # نسخة الأرشيف لا تكتب فوق صفحة الخانة التحريرية: الصفحة تُكتب لخبر الموجة أولًا،
    # ثم تأتي نسخة الأرشيف بلا ed_body فتمحو المتن. نُسقط نسخة الأرشيف إذا للخبر نسخة
    # في الموجة، بعد نقل أي حقل تحريري ناقص إليها.
    _item_by_slug = {(i.get('slug') or i['id']): i for i in items}
    _older_keep = []
    for _o in older:
        _sl = _o.get('slug') or _o['id']
        _keep = _item_by_slug.get(_sl)
        if _keep is None:
            _older_keep.append(_o)
            continue
        for _k in ('ed_slots', 'ed_label', 'edited', 'ed_body', 'ed_headline', 'ed_standfirst', 'front_seq', 'front_explicit'):
            if _keep.get(_k) in (None, '', []) and _o.get(_k):
                _keep[_k] = _o[_k]
    older = _older_keep
    _arc_fixed = refresh_archive_bodies(items)
    if _arc_fixed:
        print('archive bodies refreshed: %d' % _arc_fixed, file=sys.stderr)
    # مكتبة الصور: تعمل فقط إذا كانت الإطارات مرفوعة مع الموقع (لا نُشير إلى ملف غير موجود)
    if os.path.isdir(os.path.join(ROOT, 'assets/lib')) and os.path.exists(os.path.join(ROOT, 'assets/lib/P01.jpg')):
        apply_images([it for it in items + older if it.get('edited')])
    # حارس المتن الفارغ: على المواد التي ستُكتب صفحاتها فقط، وقبل بناء الواجهة
    _drop = guard_probe(items)
    if _drop:
        for _it in _drop:
            EMPTY_BODY.append(_it.get('slug') or '')
            print('EMPTY BODY REFUSED %s' % (_it.get('slug') or ''), file=sys.stderr)
        items = [x for x in items if x not in _drop]
    # لا رابط على الواجهة لصفحة لن تُكتب (main 18/12 03:15): الرئيسية والأقسام والشريط
    # تعرض ما له صفحة فعلًا. الصف الذي له خانة تحريرية بلا متن كان يُعرض ثم يفتح 404،
    # لأن حلقة الصفحات ترفض صفحة بلا فقرة واحدة.
    # السلاگ اللي بقى تحويلًا (redirects أو alias) ماله صفحة: يخرج من القوائم ومن الخريطة
    # تلقائيًا، لا ننتظر أن يضيفه الديسك لقائمة التنظيف كل مرة (main 18/12 04:49).
    _redir_slugs = set()
    try:
        _rm0 = json.load(open(os.path.join(ROOT, 'content/redirects.json'), encoding='utf-8'))
        _redir_slugs |= {str(k).strip().strip('/') for k in (_rm0.get('links') or {})}
    except Exception:
        pass
    try:
        _al0 = _alias_map()
        if isinstance(_al0, dict):
            _redir_slugs |= {str(k).strip().strip('/') for k in _al0}
    except Exception:
        pass

    def _has_page(it):
        if (it.get('slug') or '') in _redir_slugs:
            return False
        # الصفحة تُكتب من متننا نحن (ed_body) أو للفيديو؛ وخبر بلا متن مكتوب
        # تُرفض صفحته، فلا يُعرض له رابط. body_chars هو متن الوكالة، وليس صفحة.
        if it.get('kind') == 'video':
            return True
        if it.get('ed_body'):
            return True
        return False
    # قاعدة المالك (18/12 18:23): مفيش خبر على الموقع من غير صورة حقيقية.
    # الحقيقي = صورة مصدر (/assets/news/) أو صورة مكتبة مرخّصة (/assets/fallback/ وبس،
    # مش فريم .svg). الرسمات (/assets/explain/)، الفريمات (/assets/frames/) واللوجو
    # ممنوعين كبديل — والخبر اللي ماله صورة حقيقية يُشال من الموقع كله (رئيسية وقسم وصفحة).
    def _real_photo(it):
        _im = str(it.get('image') or '')
        if not _im:
            # خبر بمتن كامل وبلا صورة: ينشر بهيدر تايبوجرافي (main 23/12 17:52)
            if len(''.join(it.get('ed_body') or [])) >= 200:
                TYPO_HEAD.add(str(it.get('slug') or ''))
                return True
            return False
        if _im.startswith('/assets/news/'):
            return True
        if _im.startswith('/assets/fallback/') and _im.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
            return True
        return False
    # الأرشيف يفضل زي ما هو (main 18/12 18:23): الصفحات القديمة لا تُفرَّغ. الفلتر يخصّ
    # قوائم الواجهة بس — الرئيسية والأقسام. أي كارت برسمة أو فريم يخرج من القائمة،
    # ومكانه ياخده خبر عنده صورة حقيقية.
    _nophoto = [it.get('slug') or '' for it in items if not _real_photo(it)]
    for _s in _nophoto:
        print('hidden (no real photo): %s' % _s, file=sys.stderr)
    print('hidden (no real photo): %d of %d rows' % (len(_nophoto), len(items)), file=sys.stderr)
    apply_source_photos(items + older)
    demote_drawing_cards(items + older)
    fix_eg_frames(items + older)
    _linked = [it for it in items if it.get('edited') and _has_page(it) and _real_photo(it)]
    shown = _linked or [it for it in items if it.get('edited') and _real_photo(it)] \
        or [it for it in items if _real_photo(it)] or list(items)
    # صفوف تحريرية حديثة (main 20/12 03:02): الخبر اللي المحرر بيكتبه من الصفر مش في الموجة،
    # فكان بيطلع له صفحة وبلا كارت على الرئيسية ولا في قسمه (زلزال وان، إعدامات الأردن،
    # ترامب/آيزنكت). الصفوف الحديثة (٢٤ ساعة) تدخل القوائم بحد أقصى ٢٤ صفًا، مرتبة بوقت
    # الطبعة (sort_dt)، والصورة تجيها من حارس البديل بعد البناء.
    try:
        _recent_ed = []
        for _it in items:
            if not _it.get('ed_slots'):
                continue
            _d = _it.get('sort_dt') or _it.get('dt')
            if _d is None:
                continue
            _mins = (NOW - _d).total_seconds() / 60.0
            if 0 <= _mins <= 24 * 60:
                _recent_ed.append(_it)
        _recent_ed.sort(key=lambda x: (x.get('sort_dt') or x.get('dt')), reverse=True)
        _recent_ed = _recent_ed[:24]
        if _recent_ed:
            _have = {(x.get('slug') or '') for x in shown}
            _add = [x for x in _recent_ed if (x.get('slug') or '') not in _have]
            if _add:
                shown = shown + _add
                shown.sort(key=lambda x: (x.get('sort_dt') or x.get('dt') or NOW), reverse=True)
                print('recent editorial rows added to the front lists: %d' % len(_add),
                      file=sys.stderr)
    except Exception as _reexc:
        print('recent editorial rows skipped: %r' % (_reexc,), file=sys.stderr)
    # بطاقات سحبها الديسك من الواجهة (main 18/12 19:35): الصفحة تبقى، الكارت يخرج.
    FRONT_HIDE = set()
    try:
        _fh = json.load(open(os.path.join(ROOT, 'content/front-hide.json'), encoding='utf-8'))
        FRONT_HIDE = {str(x).strip() for x in (_fh.get('slugs') or []) if str(x).strip()}
    except (OSError, ValueError):
        FRONT_HIDE = set()
    if FRONT_HIDE:
        _before_hide = len(shown)
        shown = [it for it in shown if (it.get('slug') or '') not in FRONT_HIDE]
        print('front-hide: %d cards out of the front lists' % (_before_hide - len(shown)), file=sys.stderr)
    # خبر بلا وقت مصدر (dt فارغ) لا يختفي: نأخذ وقت أول نشر لنا من الخريطة (main 18/12 11:59).
    # الترتيب والنافذة كلاهما يقرأ dt، فخبر بلا dt كان يسقط من الرئيسية وهو منشور.
    _FS_ALL = load_first_seen()
    for it in items + older:
        if it.get('dt'):
            continue
        _v = _FS_ALL.get(it.get('slug') or '')
        if isinstance(_v, str) and _v.strip():
            try:
                it['dt'] = datetime.datetime.fromisoformat(_v.strip())
                it['time_real'] = True
                it['dt_from_first_seen'] = True
                print('no source time, ordered by first_seen: %s' % it.get('slug'), file=sys.stderr)
            except ValueError:
                pass
        elif it.get('ed_slots'):
            # صفحة قديمة سبقت خريطة أول نشر: وقتها الحقيقي هو وقت وصول صفّها التحريري
            it['dt'] = NOW
            it['time_real'] = False
            print('no source time and no first_seen, dated at this build: %s' % it.get('slug'), file=sys.stderr)
    # حارس تكرار الواير (main 24/12 17:14): الواير نفسه بيجيب نفس الخبر مرتين بسلَغين
    # مختلفين (نفس العنوان، نفس اليوم). الصف الأحدث يكسب، والأقدم يخرج من العرض فقط —
    # صفحته لو منشورة بتفضل (الموقع append-only)، فالتغيير قابل للرجوع.
    try:
        def _dup_key(_t):
            _x = re.sub(r'[\u064B-\u0652]', '', _t or '')
            _x = re.sub(r'[^\w\u0600-\u06FF]+', ' ', _x)
            return ' '.join(_x.split()).strip()
        _seen_dup = {}
        _collapsed = []
        _kept = []
        for _it in shown:
            _k = _dup_key(_it.get('headline') or _it.get('title') or '')
            _d = _it.get('dt')
            _day = _d.date().isoformat() if hasattr(_d, 'date') else ''
            if _k and _day:
                _sig = (_k, _day)
                if _sig in _seen_dup:
                    _collapsed.append((_it.get('slug'), _seen_dup[_sig].get('slug')))
                    continue
                _seen_dup[_sig] = _it
            _kept.append(_it)
        if _collapsed:
            shown = _kept
            print('wire dup collapsed: %d (%s)' % (
                len(_collapsed), ', '.join('%s ~ %s' % (_a, _b) for _a, _b in _collapsed[:5])),
                file=sys.stderr)
        else:
            print('wire dup collapsed: 0', file=sys.stderr)
    except Exception as _dup_exc:
        print('wire dup collapsed: guard failed (%s)' % str(_dup_exc)[:80], file=sys.stderr)

    sections = {}
    for it in shown:
        sections.setdefault(it['section'], []).append(it)
    counts = {s: len(v) for s, v in sections.items()}
    # أقسام جديدة (تعليم/سيارات): لا تظهر في الناڤبار ولا تُبنى صفحتها حتى يصلها أول خبر
    for _ns, _nn in (('taelim', 'تعليم'), ('sayarat', 'سيارات')):
        if _ns in sections and (_ns, _nn) not in R.NAV:
            R.NAV = list(R.NAV) + [(_ns, _nn)]
    # كل قسم له مواد له صفحة، وقسم بلا صور حقيقية يُعوَّض من أرشيف نفسه (main 18/12 18:34).
    # قسم يفضل فاضي بعد التعويض يخرج من الناڤبار بدل ما يبقى لينك مكسور.
    _SEC_MIN, _SEC_MAX = 10, 15
    _arch_by_sec = {}
    for _x in older:
        if not _real_photo(_x) or not _x.get('edited') or not _has_page(_x):
            continue
        _arch_by_sec.setdefault(_x.get('section') or '', []).append(_x)
    for _s in sorted(set(sections) | set(_arch_by_sec)):
        if not _s:
            continue
        _lst = sections.get(_s, [])
        if len(_lst) >= _SEC_MIN:
            continue
        _have = {x['id'] for x in _lst}
        _add = [x for x in _arch_by_sec.get(_s, []) if x['id'] not in _have]
        _add.sort(key=lambda x: x['dt'], reverse=True)
        _take = _add[:max(0, _SEC_MAX - len(_lst))]
        if _take:
            sections[_s] = _lst + _take
            print('section topped up from the archive: %s +%d' % (_s, len(_take)), file=sys.stderr)
    _nav_slugs = {s for s, _n in R.NAV}
    for _s in sorted(sections):
        if sections[_s] and _s not in _nav_slugs:
            # اسم خانة داخلي مايتطبعش للقارئ أبدًا (main 24/12 16:32): الخانة 'front'
            # كانت بتطلع في الشريط بلابلها الإنجليزي لأن الاسم كان بيرجع للسلَغ نفسه.
            _nm = R.SECNAME.get(_s)
            if not _nm or not re.search(r'[\u0600-\u06FF]', _nm):
                print('section kept out of the nav (no arabic label): %s' % _s, file=sys.stderr)
                continue
            R.NAV = list(R.NAV) + [(_s, _nm)]
            _nav_slugs.add(_s)
            print('section added to the nav: %s' % _s, file=sys.stderr)
    # قسم الفيديو (main 22/12 1:38): القائمة تُبنى من خلاصة القناة كل بناء، مش ملف ثابت.
    # content/videos.json بقى تحكم يدوي فوق الفيد، مش مصدر. لو حد كتب عنوان أو تاريخ
    # مخصص لنفس الـid، كلامه يكسب. ولو الخلاصة وقعت، الملف هو اللي بيشيل القسم.
    _vov = {}
    try:
        _vd = json.load(open(os.path.join(ROOT, 'content/videos.json'), encoding='utf-8'))
        _vov = {str(v.get('id')): v for v in (_vd.get('videos') or []) if isinstance(v, dict) and v.get('id')}
    except Exception as _ve:
        print('videos: videos.json unreadable (%r) - overrides ignored' % (_ve,), file=sys.stderr)
    _vfeed = sorted([i for i in items if i.get('kind') == 'video' and i.get('video_id')],
                    key=lambda x: x['dt'], reverse=True)
    _VLIM = 12
    VIDEOS = []
    for _it in _vfeed[:_VLIM]:
        _o = _vov.get(_it['video_id']) or {}
        VIDEOS.append({'id': _it['video_id'],
                       'title': _o.get('title') or _it.get('headline') or '',
                       'published': _o.get('published') or _it['dt'].astimezone(D.TZ).date().isoformat()})
    if not _vfeed:
        VIDEOS = [{'id': _k, 'title': str(_v.get('title') or ''),
                   'published': str(_v.get('published') or '')} for _k, _v in _vov.items()]
        print('videos: SKIPPED - feed returned no entries, %d from videos.json' % len(VIDEOS), file=sys.stderr)
    else:
        print('videos: %d in feed, %d shown, %d skipped by older than the last %d'
              % (len(_vfeed), len(VIDEOS), len(_vfeed) - len(VIDEOS), _VLIM), file=sys.stderr)
    if VIDEOS:
        sections['video'] = VIDEOS


    _nav_drop = [s for s, _n in R.NAV if not sections.get(s)]
    if _nav_drop:
        R.NAV = [(s, n) for (s, n) in R.NAV if sections.get(s)]
        print('sections out of the nav (no real-photo rows): %s' % ', '.join(_nav_drop), file=sys.stderr)
    counts = {s: len(v) for s, v in sections.items()}
    fresh_cut = NOW - datetime.timedelta(hours=8)
    # الأحدث أولًا دائمًا: الشريط وصفحة «عاجل» تقرآن هذه القائمة كما هي
    fresh = sorted([i for i in shown if i.get('time_real') and i['dt'] >= fresh_cut],
                   key=lambda x: x['dt'], reverse=True)
    # بصمة المحتوى: لا ننشر إلا إذا تغيّر الخبر فعلاً
    srcs = ['build.py', '17-build.py', 'gen/data.py', 'gen/render.py', 'assets/style.css', 'assets/asrar-cards.css', 'assets/parity.css', 'assets/app.js', 'content/img-library.json',
            'content/pages.json', 'content/curated.json', 'content/redirects.json', 'content/slug-aliases.json',
            'content/unpublish.json']
    files_sig = ''.join(hashlib.sha1(open(os.path.join(ROOT, f), 'rb').read()).hexdigest() for f in srcs if os.path.exists(os.path.join(ROOT, f)))
    wire_sig = '|'.join(f"{i['id']}:{_publication_iso(i) or 'unknown'}" for i in items) + '|n%d' % len(older)
    # بصمة الطبعة: تغيير صف تحريري على خبر قائم لا يحرّك بصمة الموجة،
    # فكان النشر يُتخطّى وتُكتب صفحة لا تصل إلى القارئ. الطبعة جزء من بصمة الموقع.
    ed_sig = '|'.join('%s:%s:%s' % (r.get('slot'), r.get('slug'), r.get('status'))
                       for r in EDIT_STATE['slots']) + '|' + str(EDIT_STATE.get('generated_at') or '')
    digest = hashlib.sha1((files_sig + wire_sig + ed_sig).encode()).hexdigest()[:16]
    # نسخة الورقة في رابطها: المتصفح لا يبقى على نسخة قديمة بعد كل تغيير
    # بصمة الأصول: الأنماط والتطبيق معًا، فلا يبقى المتصفح على نسخة قديمة من app.js
    try:
        _av = b''
        for _af in ('assets/style.css', 'assets/asrar-cards.css', 'assets/parity.css', 'assets/app.js'):
            _ap = os.path.join(ROOT, _af)
            if os.path.exists(_ap):
                _av += open(_ap, 'rb').read()
        R.CSS_V = hashlib.sha1(_av).hexdigest()[:8]
    except Exception:
        R.CSS_V = digest[:8]
    prev = {}
    try:
        prev = json.loads(D.fetch(BASE + '/wire-state.json', timeout=12).decode('utf-8'))
    except Exception:
        prev = {}
    if prev.get('hash') == digest and prev.get('last_change'):
        try:
            _lc = datetime.datetime.fromisoformat(prev['last_change'])
        except Exception:
            _lc = None
        # وقت بلا منطقة زمنية يُقرأ بتوقيت القاهرة، لا بتوقيت الجهاز (UTC على الخادم)
        if _lc is not None and _lc.tzinfo is None:
            _lc = _lc.replace(tzinfo=D.TZ)
        last_change = _lc.astimezone(D.TZ) if _lc else NOW
        # لا يظهر وقت تحديث لاحق للحظة البناء
        if last_change > NOW:
            last_change = NOW
    else:
        last_change = NOW
    R.SITE['last_change'] = last_change
    R.SITE['checked'] = NOW
    _newest_publication = max((i['dt'] for i in items if i.get('time_real')), default=None)
    _newest_iso = iso(_newest_publication) if _newest_publication is not None else ''
    R.SITE['newest'] = _newest_publication
    feed_health = {}
    for name in {n for _, n in FEEDS}:
        mine = [i for i in items if i['source_name'] == name]
        _feed_newest = max((i['dt'] for i in mine if i.get('time_real')), default=None)
        feed_health[name] = {'items': len(mine), 'newest': iso(_feed_newest) if _feed_newest is not None else ''}
    quiet = [n for n, v in feed_health.items()
             if n not in SKIPPED_FEEDS
             and (not v['newest'] or (NOW - datetime.datetime.fromisoformat(v['newest'])).total_seconds() > 24 * 3600)]
    state = {'state': 'ok', 'hash': digest, 'last_change': iso(last_change), 'checked': iso(NOW), 'built_at': iso(NOW),
             'items': len(items),
             'orphan_slots': list(ORPHAN_SLOTS),
             'unpublished': sorted(UNPUBLISH),
             'orphan_prev_rows': len(_prev_slots),
             'written_count': len(WRITTEN),
             'newest': _newest_iso,
             'feeds': feed_health, 'quiet_feeds': sorted(quiet),
             'skipped_feeds': list(SKIPPED_FEEDS),
             # سبب التخطي بيتحفظ هنا (main 24/12 14:37): السطر في آخر البناء بيقع بره
             # آخر ٤٠ سطر، فالأسماء كانت بتوصل من غير سبب. الهيدر بيقرا من هنا.
             'skipped_reasons': dict(FEED_FAILURES),
             'wire_fallback': bool(WIRE_FALLBACK),
             'wire_recent_stale': bool(WIRE_RECENT_STALE),
             # صف الخبر: رابط الخبر الأصلي للتحرير، وبلا عنوان أو اسم جهة من غيرنا
             'wire': [{'slug': i.get('slug'), 'section': i.get('section'),
                       **_wire_publication_fields(i),
                       'title': i.get('headline') or '',
                       'url': i.get('source_url') or '',
                       **({'alt_urls': i['alt_urls']} if i.get('alt_urls') else {})} for i in items],
             'editorial_not_applied': [{'slot': r.get('slot'), 'slug': r.get('slug'),
                                       'status': r.get('status'), 'reason': r.get('reason') or ''}
                                      for r in EDIT_STATE['slots']
                                      if r.get('status') not in ('applied', 're_sectioned', 'applied_from_page')],
             'editorial': {'state': EDIT_STATE['state'], 'generated_at': EDIT_STATE.get('generated_at') or '',
                           'rows': EDIT_STATE.get('rows'), 'incoming_rows': EDIT_STATE.get('incoming_rows'),
                           'incoming_missing': EDIT_STATE.get('incoming_missing'),
                           'applied': list(EDIT_STATE['applied']),
                           'slots': list(EDIT_STATE['slots']),
                           'text_verbatim': not TEXT_MISMATCH,
                           'text_mismatch': list(TEXT_MISMATCH)},
             'editorial_rules': {'state': RULES_STATE['state'], 'section_order': list(RULES_STATE['section_order']),
                                 'min_sources': RULES_STATE['min_sources']}}

    if check:
        print('unpublish: %d slugs withheld from the site: %s' % (len(UNPUBLISH), ', '.join(sorted(UNPUBLISH))))
        _probe_drop = guard_probe(items + older)
        print('guard: would refuse %d of the pages it would write' % len(_probe_drop))
        for _it in _probe_drop:
            print('  REFUSE', _it.get('section'), _it.get('slug'), '|', (_it.get('headline') or '')[:60])
        print('source:', wire_file()[0], 'items:', len(items))
        for it in items:
            print(it['dt'].strftime('%m-%d %H:%M'), it['section'], '|', it['headline'][:60], '|', it['source_name'])
        print('counts', counts, 'fresh', len(fresh))
        return
    # صفحات منشورة موجودة قبل البناء: تُحفظ جانبًا وتُعاد بعد البناء إن لم تُكتب في هذا البناء.
    # أي مشغّل يبني من المصدر (ومنهم Cloudflare Pages) كان يمسح docs ثم يبني، فصفحة خرجت من
    # نافذة الموجة تختفي وتصير 404 لحد ما تشغيل GitHub يرجّعها — ومن هنا تقلب الصفحتين
    # بين 200 و404 (main 17/12 09:37).
    _prev_news = None
    try:
        _pnews = os.path.join(DIST, 'news')
        if os.path.isdir(_pnews):
            _prev_news = tempfile.mkdtemp(prefix='alasrar-prevnews-')
            shutil.copytree(_pnews, os.path.join(_prev_news, 'news'))
    except Exception as _ex:
        _prev_news = None
        print('prev-news snapshot skipped: %s' % _ex, file=sys.stderr)
    if os.path.isdir(DIST):
        shutil.rmtree(DIST)
    for d in ('assets', 'assets/fonts'):
        os.makedirs(os.path.join(DIST, d), exist_ok=True)
    # أصول بالاسم القديم: تبقى في المستودع ولا تُنسخ إلى الموقع
    RETIRED = {'11-wordmark.svg', '12-wordmark-reversed.svg', '8-wordmark.png', 'asrar-share.jpg',
               'asrar-wordmark.png', 'logo.png', 'og.png', '10-og-card.png'}
    for f in glob.glob(os.path.join(ROOT, 'assets/*.*')):
        if os.path.basename(f) in RETIRED:
            continue
        shutil.copy(f, os.path.join(DIST, 'assets', os.path.basename(f)))
    # إطارات مكتبة الصور: مجلد فرعي يُنسخ كما هو
    _libsrc = os.path.join(ROOT, 'assets/lib')
    if os.path.isdir(_libsrc):
        os.makedirs(os.path.join(DIST, 'assets/lib'), exist_ok=True)
        for f in glob.glob(os.path.join(_libsrc, '*.*')):
            shutil.copy(f, os.path.join(DIST, 'assets/lib', os.path.basename(f)))
    # بطاقات المشاركة: واحدة لكل قسم، بلا صور
    _ogsrc = os.path.join(ROOT, 'assets/og')
    if os.path.isdir(_ogsrc):
        os.makedirs(os.path.join(DIST, 'assets/og'), exist_ok=True)
        for f in glob.glob(os.path.join(_ogsrc, '*.png')):
            shutil.copy(f, os.path.join(DIST, 'assets/og', os.path.basename(f)))
    # مجموعة البدائل: إطارات وفهرسها
    _fbsrc = os.path.join(ROOT, 'assets/fallback')
    if os.path.isdir(_fbsrc):
        os.makedirs(os.path.join(DIST, 'assets/fallback'), exist_ok=True)
        for f in glob.glob(os.path.join(_fbsrc, '*.*')):
            shutil.copy(f, os.path.join(DIST, 'assets/fallback', os.path.basename(f)))
    # صور المصادر الحقيقية: تُنسخ كما هي إلى الموقع
    _newssrc = os.path.join(ROOT, 'assets/news')
    if os.path.isdir(_newssrc):
        os.makedirs(os.path.join(DIST, 'assets/news'), exist_ok=True)
        # (main 2/1 15:43) كان `*.jpg` بس: ملف `.jpeg` و١٦ `.webp` في assets/news
        # عمرهم ما اتنسخوا، والصفحة اللي بتشاور عليهم بتطلع صورة مكسورة على اللايف
        # (عيّنة: nbyla-abyd…jpeg على الرئيسية). النسخ بياخد أي امتداد صورة.
        for _fn in sorted(os.listdir(_newssrc)):
            if not _fn.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
                continue
            shutil.copy(os.path.join(_newssrc, _fn), os.path.join(DIST, 'assets/news', _fn))
    # فريمات الأقسام (svg): تُنسخ كما هي. كانت لا تُنسخ أبدًا، فكل كارت بلا صورة
    # كان يشير إلى /assets/frames/sec-*.svg غير الموجود = 404 وكارت فارغ (18 Dec 10:21).
    _frmsrc = os.path.join(ROOT, 'assets/frames')
    if os.path.isdir(_frmsrc):
        os.makedirs(os.path.join(DIST, 'assets/frames'), exist_ok=True)
        for f in glob.glob(os.path.join(_frmsrc, '*.*')):
            shutil.copy(f, os.path.join(DIST, 'assets/frames', os.path.basename(f)))
    # الصور التوضيحية: تُنسخ كما هي، والبناء يلتقطها باختبار وجود الملف
    _expsrc = os.path.join(ROOT, 'assets/explain')
    if os.path.isdir(_expsrc):
        os.makedirs(os.path.join(DIST, 'assets/explain'), exist_ok=True)
        for f in glob.glob(os.path.join(_expsrc, '*.png')):
            shutil.copy(f, os.path.join(DIST, 'assets/explain', os.path.basename(f)))
    # لا تُنسخ صور المصادر إلى الموقع: لا نسخة محلية بلا حق موثّق
    for f in glob.glob(os.path.join(ROOT, 'assets/fonts/*.woff2')):
        shutil.copy(f, os.path.join(DIST, 'assets/fonts', os.path.basename(f)))    # تطبيق الويب: عامل الخدمة والصفحة البديلة في جذر الموقع، لأن نطاق العامل هو مجلده
    for _src, _dst in (('assets/pwa/sw.js', 'sw.js'), ('assets/pwa/offline.html', 'offline.html')):
        if os.path.exists(os.path.join(ROOT, _src)):
            shutil.copy(os.path.join(ROOT, _src), os.path.join(DIST, _dst))
    # التحقق من ملكية النطاق لتطبيق جوجل بلاي: لا يُنشر الملف إلا بعد وضع البصمة الحقيقية
    _al = os.path.join(ROOT, 'assets/well-known/assetlinks.json')
    if os.path.exists(_al) and 'REPLACE_WITH_SHA256' not in open(_al, encoding='utf-8').read():
        os.makedirs(os.path.join(DIST, '.well-known'), exist_ok=True)
        shutil.copy(_al, os.path.join(DIST, '.well-known/assetlinks.json'))

    # أسماء مستقرة للأصول: المستودع يخزّن الملفات بأرقام، والموقع يطلب أسماء نظيفة
    aliases = {'21-manifest.webmanifest': 'manifest.webmanifest', '20-og-final.png': 'og-final.png',
               '18-pwa-512.png': 'pwa-512.png', '19-icon-mark.svg': 'icon-mark.svg',
               '13-favicon.ico': 'favicon.ico',
               '17-apple-touch-icon.png': 'apple-touch-icon.png',
               '1-avatar-B-800-135ce867.png': 'avatar-mark.png'}
    for src_name, dst_name in aliases.items():
        src_path = os.path.join(ROOT, 'assets', src_name)
        dst_path = os.path.join(DIST, 'assets', dst_name)
        if os.path.exists(src_path) and not os.path.exists(dst_path):
            shutil.copy(src_path, dst_path)

    # الرئيسية: خبر أول، أربعة ثانوية، ثم ثلاثة أقسام فقط بست مواد لكل قسم
    today = NOW.date()
    # الرئيسية: كروت بصور حقيقية فقط (main 18/12 18:23). لو قلّت عن ٣٠ كارت،
    # نكمّل من الأرشيف أخبارًا عندها صور حتى ٤٠ — بدل ما تبقى الواجهة فاضية.
    pool = [i for i in items if i.get('edited') and _has_page(i) and _real_photo(i)
            and (i.get('slug') or '') not in FRONT_HIDE] \
        or [i for i in items if i['dt'].date() == today and _real_photo(i)
            and (i.get('slug') or '') not in FRONT_HIDE]
    if len(pool) < 30:
        _seen_ids = {id(x) for x in pool}
        for _x in older:
            if len(pool) >= 40:
                break
            if id(_x) in _seen_ids or not _real_photo(_x):
                continue
            pool.append(_x)
            _seen_ids.add(id(_x))
        print('home pool topped up from the archive: %d cards' % len(pool), file=sys.stderr)
    if len(pool) < 12:
        pool = pool or [i for i in items if (NOW - i['dt']).total_seconds() <= 24 * 3600] or items
    pool = sorted(pool, key=lambda x: x['dt'], reverse=True)
    # نافذة الهيرو (main 24/12 01:02): الرئيسي والثانوي وأحدث الأخبار من آخر ٢٤ ساعة،
    # ولو مفيش، آخر ٤٨ كحد أقصى — مش أي صف من الأرشيف عشان الصورة.
    _fresh_pool = _fresh_window(pool, HERO_WINDOW_H, HERO_MAX_H) or pool
    print('hero window: %d of %d rows inside %dh (max %dh)'
          % (len(_fresh_pool), len(pool), HERO_WINDOW_H, HERO_MAX_H), file=sys.stderr)
    # ترتيب الواجهة بالأهمية مش بالحداثة وحدها (main 24/12 01:33)
    _front_pool = sorted(_fresh_pool, key=_front_key)
    # الشريط الأول لا يقبل مادة بلا قسم: الخبر الأول في البوابة يحمل دائمًا وسم قسمه
    # الخبر الأول لا يكون مادة بلا رابط مصدر حقيقي، ولا فيديو من إنتاجنا
    # الخبر الأول: الأحدث الذي له مصدر حقيقي. تعدد المصادر ميزة لا شرط،
    # فلا يُقدَّم خبر قديم على أحدث منه لأنه وحده يحمل مصدرين.
    lead_ok = [i for i in _front_pool if not i.get('gn_unresolved') and not i.get('own')
               and (i.get('source_url') or '').strip()] or _front_pool
    _newest = lead_ok[0]
    _labeled = [i for i in lead_ok if i['section'] != 'akhbar']
    # وسم القسم مفضّل في الخبر الأول، لكنه لا يقدّم خبرًا أقدم بأكثر من ربع ساعة:
    # الحداثة أولًا، والوسم لا يشتري أكثر من ذلك
    # الهيرو لازم يكون: وقته مقروء، وجوه آخر ٢٤ ساعة، وأعلى أهمية (main 24/12 03:10).
    # الوقت غير المقروء = الخبر مش مؤهل للهيرو: مش «قديم» ومش «حديث» — مش مرشّح.
    _readable = [i for i in lead_ok if _item_age_h(i) is not None]
    _in_window = [i for i in _readable if _item_age_h(i) <= HERO_WINDOW_H]
    _lead_pool = _in_window or _readable
    _unreadable_lead = len(lead_ok) - len(_readable)
    print('lead eligibility: %d readable, %d inside %dh, %d with no readable time'
          % (len(_readable), len(_in_window), HERO_WINDOW_H, _unreadable_lead), file=sys.stderr)
    # الصدارة بالحداثة (main 24/12 17:32): مجمّع الصدارة = كل ما كتبه الديسك في آخر ٢٤
    # ساعة، بصورة أو بلا صورة. الصورة شرط ترجيح لا شرط دخول، ونافذة الـ٤٨ ساعة اتشالت —
    # رئيسية بصدارة عمرها ٤٠ ساعة أسوأ من رئيسية بصدارة نصّية عمرها ساعة.
    _hero_all = [i for i in items
                 if i.get('edited') and _has_page(i)
                 and (i.get('slug') or '') not in FRONT_HIDE
                 and _item_age_h(i) is not None and _item_age_h(i) <= HERO_WINDOW_H]
    if _hero_all:
        # (main 28/12 10:36) صورة الخبر الرئيسي بتيجي من مكتب الصور وهو اللي بيحطها،
        # فما بنغيّرش الرئيسي عشان نلاقي صورة: الترتيب زي ما هو.
        # (main 29/12 15:50) الهيرو بيتختار من الأخبار اللي ليها صورة حقيقية الأول:
        # مش «اختار الأهم وبعدين شوف صورته». لو مفيش ولا خبر بصورة حقيقية، يرجع للكل
        # والهيرو يبقى نصّي — والفريم المحايد ممنوع على الهيرو في كل الأحوال.
        # (main 30/12 20:00) «صورة مصدر» هنا = /assets/news/ وبس. الفريم الاحتياطي
        # (/assets/fallback/) مش صورة مصدر: الرئيسي بيه كان بيطلع نصّي على اللايف
        # والعدّاد بيقول ١٧٢ من ١٧٢ عندهم صورة — العدّاد كان بيعدّ الفريم صورة.
        # الرئيسي بيتختار من اللي صورته مصدر، ولو مفيش ولا واحد يبقى نصّي (قرار ٢٨/١٢).
        def _src_photo(it):
            return str(it.get('image') or '').startswith('/assets/news/')
        _hero_photo = [i for i in _hero_all if _src_photo(i)]
        _hero_pick = _hero_photo or _hero_all
        _lead = sorted(_hero_pick, key=lambda i: (_item_age_h(i), 0 if _src_photo(i) else 1))[0]
        print('hero photo pool: %d of %d hero candidate(s) have a source photo '
              '(%d more have only a frame or nothing)'
              % (len(_hero_photo), len(_hero_all), len(_hero_all) - len(_hero_photo)),
              file=sys.stderr)
        print('hero pool: %d desk-written inside %dh, lead age %.1fh, photo=%s'
              % (len(_hero_all), HERO_WINDOW_H, _item_age_h(_lead), bool(_real_photo(_lead))),
              file=sys.stderr)
    else:
        _lead = sorted(_lead_pool, key=_front_key)[0] if _lead_pool else _newest
        print('hero pool: none inside %dh, fell back to %d readable row(s)'
              % (HERO_WINDOW_H, len(_lead_pool)), file=sys.stderr)
    # الرئيسي بياخد الترتيب بالأهمية، ولو بلا صورة مصدر يبقى هيرو نصّي.
    # الخبر الأول حكم تحريري لا ترتيب زمني: خانة «front» التي اختارتها الطبعة
    # تتصدّر الشريط دائمًا، والأحدث يملأ بقية الشرائح وشريط «عاجل»، فلا تبدو
    # الطبعة قديمة. الطبعة تُعاد كل عشرين دقيقة، فالخانة تتجدّد معها؛ وإن سقطت
    # الخانة (خبر أقدم من نافذة التحرير) عاد الخبر الأول إلى الأحدث كما كان.
    # أي صف «front» جديد يحلّ محل القديم (main 18/12 03:15): الأحدث وقتًا يتصدّر،
    # لا أول صف نصادفه في القائمة. بدونه ظل الصف المخزّن في الطبعة يمنع صف الطبعة
    # الجديدة من الوصول إلى الهيرو.
    # صلاحية التثبيت (main 22/12 00:34): خانة «front» مايفضلش فيها خبر للأبد. الصلاحية
    # ١٢ ساعة من آخر طبعة لمست الصف (ED_INST)؛ بعدها الصف يقع والخبر يرجع للترتيب
    # الزمني العادي، فالأحدث ياخد الشريط الأول زي أي يوم. صف بلا وقت معروف = منتهي.
    def _pin_age_h(_slug):
        _t = str(ED_INST.get(str(_slug or '').strip()) or '')
        if not _t:
            return None
        try:
            _d = _parse_publication_time(_t)
        except Exception:
            _d = None
        if _d is None:
            return None
        try:
            return (NOW - _d).total_seconds() / 3600.0
        except Exception:
            return None

    # التثبيت أقوى من البركة (main 24/12 13:19): صف «front» موجود في الطبعة وخبره
    # مش في البركة (موجة رفيعة) — الخبر بيتسحب من صف الطبعة ويدخل الرئيسي. التثبيت
    # قرار تحريري، مش مرهون بغزارة الواير. لو الخبر نفسه مش موجود، بنقول كده صريح.
    try:
        _have_slugs = {str(i.get('slug') or '') for i in list(items) + list(older)}
        for _pe in (ED_MERGED.get('entries') or []):
            if not isinstance(_pe, dict):
                continue
            _psl = str(_pe.get('slug') or '').strip()
            _pfront = (_pe.get('slot') == 'front' or bool(_pe.get('front'))
                       or 'front' in (_pe.get('slots') or []))
            if not (_psl and _pfront):
                continue
            if _psl in _have_slugs:
                continue
            _ppub = str(_pe.get('source_published_at') or _pe.get('published_at') or '')
            try:
                _pdt = _parse_publication_time(_ppub) if _ppub else None
            except Exception:
                _pdt = None
            if _pdt is None:
                print('hero pin: %s pinned but not found anywhere (no readable time)' % _psl,
                      file=sys.stderr)
                continue
            items.insert(0, {
                'slug': _psl,
                'headline': str(_pe.get('headline') or ''),
                'standfirst': str(_pe.get('standfirst') or ''),
                'body': list(_pe.get('body') or []),
                'section': str(_pe.get('section') or 'misr'),
                'published_at': _ppub,
                'dt': _pdt,
                'source_url': str(_pe.get('source_url') or _pe.get('url') or ''),
                'ed_slots': ['front'],
                'front_seq': int(_pe.get('front_seq') or 0),
                'front_explicit': bool(_pe.get('front')),
                'edited': True,
                'own': False,
                'image': None,
                'thumb': '',
            })
            _have_slugs.add(_psl)
            try:
                apply_source_photos([items[0]])
            except Exception as _pse:
                print('hero pin photo failed: %r' % (_pse,), file=sys.stderr)
            print('hero pin: %s pinned but not in pool - pulled from editions' % _psl,
                  file=sys.stderr)
    except Exception as _pex:
        print('hero pin pull failed: %r' % (_pex,), file=sys.stderr)

    _fronts = []
    for _i in list(items) + list(older):
        if 'front' not in (_i.get('ed_slots') or []) or _i.get('own'):
            continue
        _age = _pin_age_h(_i.get('slug'))
        _story_age = _item_age_h(_i)
        if _story_age is None or _story_age > HERO_WINDOW_H:
            print('front pin too old for the front: %s (%s)'
                  % (_i.get('slug'), 'no story time' if _story_age is None else '%.1fh' % _story_age),
                  file=sys.stderr)
            continue
        if _age is None or _age > PIN_TTL_H:
            print('front pin expired: %s (%s)' % (_i.get('slug'),
                                                  'no pin time' if _age is None else '%.1fh' % _age),
                  file=sys.stderr)
            continue
        _fronts.append(_i)
    _explicit_fronts = [i for i in _fronts if i.get('front_explicit')]
    _front = max(_explicit_fronts or _fronts, key=lambda x: ((x.get('front_seq') or 0), x['dt'])) if _fronts else None
    if _front is not None:
        _lead = _front
    _lead_pinned = bool(_front is not None and _lead.get('slug') == _front.get('slug'))
    # قاعدة الثبات (main 28/12 09:16): الرئيسي الحالي يفضل لحد ما ييجي مرشح بدرجة أفضل
    # منه بصراحة، أو يعدّي عليه ٣ ساعات. جوّه نفس الدرجة الحالي بيكسب مهما كان الأحدث —
    # ده اللي يمنع الرئيسية إنها تتنطط بين خبرين كل بناء. التثبيت التحريري فوق القاعدة دي.
    try:
        _curp = os.path.join(ROOT, 'content', 'front-current.json')
        try:
            _cur = json.load(open(_curp, encoding='utf-8')) or {}
        except Exception:
            _cur = {}
        _cslug = str(_cur.get('slug') or '').strip()
        _csince = str(_cur.get('since') or '')
        _ch = None
        if _csince:
            try:
                _cd = _parse_publication_time(_csince)
                _ch = (NOW - _cd).total_seconds() / 3600.0 if _cd else None
            except Exception:
                _ch = None
        if _cslug and _ch is not None and _ch < 3.0 and not _lead_pinned:
            _ci = next((_x for _x in list(items) + list(older)
                        if (_x.get('slug') or '') == _cslug), None)
            _ca = _item_age_h(_ci) if _ci is not None else None
            if _ci is not None and _ca is not None and _ca <= HERO_WINDOW_H:
                if _front_tier(_ci) <= _front_tier(_lead):
                    _lead = _ci
                    print('front stable: kept %s (tier %d, held %.1fh)'
                          % (_cslug, _front_tier(_ci), _ch), file=sys.stderr)
        _nsince = (_csince if (_cslug and _cslug == str(_lead.get('slug') or '') and _csince)
                   else NOW.isoformat(timespec='seconds'))
        try:
            with open(_curp, 'w', encoding='utf-8') as _cf:
                json.dump({'slug': _lead.get('slug'), 'since': _nsince}, _cf, ensure_ascii=False)
        except OSError:
            pass
        print('front current: %s since %s' % (_lead.get('slug'), _nsince), file=sys.stderr)
    except Exception as _fse:
        print('front stability skipped: %r' % (_fse,), file=sys.stderr)
    # سطر التشخيص (main 24/12 07:20): الرئيسي جاي من الترتيب ولا من تثبيت الطبعة؟
    try:
        _diag_pool = sorted(_lead_pool, key=_front_key)[:5]
        _la = _item_age_h(_lead)
        _pa = _pin_age_h(_front.get('slug')) if _front is not None else None
        print('hero diag: lead=%s | sec=%s | tier=%d | age=%s | pin=%s | pin_age=%s | pool=%d | in24=%d'
              % (_lead.get('slug'), _lead.get('section'), _front_tier(_lead),
                 ('%.1fh' % _la) if _la is not None else 'no time',
                 (_front.get('slug') if _front is not None else 'none'),
                 ('%.1fh' % _pa) if _pa is not None else 'none',
                 len(_lead_pool), len(_in_window)), file=sys.stderr)
        if _lead_pinned and _pa is not None and _pa > PIN_TTL_H:
            print('hero: pin expired, recency wins', file=sys.stderr)
        print('hero diag lead times: pub=%s first=%s dt=%s'
              % (_lead.get('published_at'), _lead.get('first_seen'), _lead.get('dt')), file=sys.stderr)
        for _d in _diag_pool:
            _da = _item_age_h(_d)
            print('hero cand: %s | %s | tier=%d | age=%s | pub=%s | first=%s | dt=%s'
                  % (_d.get('slug'), _d.get('section'), _front_tier(_d),
                     ('%.1fh' % _da) if _da is not None else 'no time',
                     _d.get('published_at'), _d.get('first_seen'), _d.get('dt')), file=sys.stderr)
    except Exception as _dexc:
        print('hero diag failed: %r' % (_dexc,), file=sys.stderr)
    # الخبر الأول يبقى الأول (main 18/12 11:37): الصحافة أهم من الشكل.
    if _front is None:
        set_lead_image(_lead)
        if not _lead.get('image'):
            # الصحافة أهم من الشكل (main 18/12 11:37): الخبر الأول يبقى الأول مهما كان،
            # ويأخذ خريطة/مكتبة/رسمة/فريم قسم. لا نُنزل خبرًا كبيرًا من الواجهة لأنه بلا صورة.
            _fbname = ('explain' if explain_for(_lead) else
                       ('library' if photo_pick_for(_lead) else 'section frame'))
            print('lead has no picture, using %s (%s)' % (_fbname, _lead['slug']), file=sys.stderr)
    # (main 30/12 20:46) الهيرو ٣ شرائح بدل ٥: الخبرين الزيادة كانوا بياكلوا أحدث أخبار
    # مصر، فعمود «مختارات» كان بيقعد على أوقات الصبح. الشريط و«أحدث الأخبار» زي ما هما.
    hero_items = [_lead] + [i for i in lead_ok if i['slug'] != _lead['slug']][:2]
    # سلايد الهيرو ممنوع يكون اللوجو أو neutral (main 18/12 13:06): اللوجو على أول شاشة
    # يقول للقارئ إن الموقع فاضي. الصورة تأتي من: صورة مصدر ← خريطة ← مكتبة ← رسمة،
    # ومن لا صورة له يُشال من الشريط فيبقى ٣ سلايدات بدل ٤.
    _hero_ok = []
    for _h in hero_items:
        _im = _h.get('image') or ''
        if _im and 'neutral' not in _im and 'logo' not in _im.lower():
            _hero_ok.append(_h)
        elif _lead_pinned and _h.get('slug') == _lead.get('slug'):
            _hero_ok.append(_h)
            print('hero pin kept without a picture: %s' % _h.get('slug'), file=sys.stderr)
        else:
            print('hero slide dropped (no picture): %s' % _h.get('slug'), file=sys.stderr)
    hero_items = _hero_ok or hero_items[:1]
    # الخبر الأحدث بعد الخبر الأول يأخذ الخانة الثانية الظاهرة على الصفحة،
    # لا شريحة ثانية في الشريط الدوّار: الأحدث يظل مرئيًا بلا تدوير.
    _lead_slug = hero_items[0]['slug'] if hero_items else None
    _asked = [i for i in _front_pool if (i.get('slug') or '') in SECOND_SLOT and i['slug'] != _lead_slug]
    _second = _asked[0] if _asked else next((i for i in _front_pool if i['slug'] != _lead_slug and not i.get('own')), None)
    if _second is not None and any(x['slug'] == _second['slug'] for x in hero_items[1:]):
        hero_items = [x for x in hero_items if x['slug'] != _second['slug']]
        for _cand in _front_pool:
            if len(hero_items) >= 3:
                break
            if _cand['slug'] != _second['slug'] and all(x['slug'] != _cand['slug'] for x in hero_items):
                hero_items.append(_cand)
    # صورة الخبر الأول تُختار بموضوعه: بلد أو حدث أو شيء، وإلا إطار محايد
    # وكل سلايدات الهيرو تأخذ صورتها بالترتيب نفسه: صورة حقيقية ثم رسمة إيضاح ثم فريم القسم.
    # غلاف اللوجو يبقى آخر حل فقط (main 18 Dec 09:12)، لا بديلًا أول.
    if hero_items:
        for _h in hero_items:
            set_lead_image(_h)
    rest = [i for i in _front_pool if i['slug'] not in {x['slug'] for x in hero_items}]
    if _second is not None and any(x['slug'] == _second['slug'] for x in rest):
        rest = [_second] + [x for x in rest if x['slug'] != _second['slug']]
    # الشريط يأخذ الأحدث قبل الكتل، فيحمل ما يستحق «عاجل» لا ما تبقّى بعدها
    # مادة بلا وقت نشر حقيقي (خانة كتبها المحرر) لا تدخل شريط «عاجل»: لا نصنع وقتًا
    _fresh_desc = sorted([i for i in fresh if not i.get('authored')], key=lambda x: x['dt'], reverse=True)
    _tick_skip = {i['slug'] for i in hero_items} | ({_second['slug']} if _second is not None else set())
    # الشريط لا يخرج عن الصفوف التي لها صفحة: البديل كان يقرأ كل الموجة فيعرض روابط ميتة
    _dated_items = sorted([i for i in shown if i.get('time_real')], key=lambda x: x['dt'], reverse=True)
    ticker = [i for i in _fresh_desc if i['slug'] not in _tick_skip][:5] \
        or [i for i in _dated_items if i['slug'] not in _tick_skip][:3] \
        or _dated_items[:3]
    rest = [i for i in rest if i['slug'] not in {x['slug'] for x in ticker}]
    secondary = rest[0:4]
    # هوية الخبر على الصفحة رابطه: مرة واحدة، أيًا كان موضعه فيها
    used = {i['slug'] for i in hero_items} | {i['slug'] for i in secondary} | {i['slug'] for i in ticker}

    # بطاقات «أحدث الأخبار» لا تعود في كتل الأقسام: الخبر مرة واحدة على الصفحة
    used |= {i['slug'] for i in rest[4:8]}
    # الكارت ياخد اللي عنده صورة مصدر الأول (main 23/12 20:56): الصفحة كانت بتتبني
    # بالمقلوب — الأحدث بلا صورة ياخد الكارت وصاحب الصورة يروح قائمة عناوين.
    # الترتيب الزمني بيفضل هو الحكم جوه كل مجموعة.
    def _has_src_photo(_i):
        _s = str((_i or {}).get('slug') or '').strip()
        if _s and SOURCE_PHOTOS.get(_s):
            return True
        return str((_i or {}).get('image') or '').startswith('/assets/news/')

    home_blocks = []
    for slug in (RULES_STATE['section_order'] or ['misr', 'arabi', 'mohafazat', 'hawadeth', 'fan', 'alami']):
        _lst0 = egypt_items(shown) if slug == 'misr' else sections.get(slug, [])
        # ترتيب القسم بعمر النشر الحقيقي، مش بوقت وصول الخبر للواير (main 24/12 15:01):
        # خبر من ١٣ ديسمبر رجع في خلاصة النهاردة كان بياخد مكان أول كارت في حوادث.
        # الأحدث يكسب، وبلا وقت نشر مقروء = آخر الترتيب.
        def _sec_age(_i):
            _a = _item_age_h(_i)
            return _a if _a is not None else 9999.0
        lst = sorted(_lst0, key=lambda _i: (_sec_age(_i), 0 if _src_photo_ok(_i) else 1))
        apply_source_photos(lst)
        _cand = [i for i in sorted(lst, key=lambda x: x['dt'], reverse=True) if i['slug'] not in used]
        # أول عنصر هو كارت القسم: يبقى الأحدث اللي عنده صورة مصدر
        _card = next((i for i in _cand if _has_src_photo(i)), None)
        if _card is not None:
            _cand = [_card] + [i for i in _cand if i is not _card]
        picks = _cand[:7]
        if not picks:
            continue
        used |= {i['slug'] for i in picks}
        home_blocks.append((slug, picks))
    # الأكثر قراءة: عدد المصادر التي حملت الخبر، وهو رقم من عندنا لا من عند غيرنا،
    # ومن غير أن يعود خبر ظاهر على الصفحة مرة ثانية
    # «مختارات المحرر» (main 26/12 16:32): مش إحصائية ومش «الأكثر قراءة». القايمة
    # بتتبني وقت البناء من آخر ٢٤ ساعة بترتيب تحريري (رياضة ← فن ← خدمي بأرقام ←
    # أخبار ← باقي الأقسام)، وتكمّل من ٤٨ ساعة لو مفيش ٥، وممنوع أي موضوع أقدم من
    # ٣ أيام. العدد مش مهم — الصدق مهم: ٣ مختارات أحسن من ٥ مليانة قديم.
    def _pick_window(_pool, _hours):
        _cut = NOW - datetime.timedelta(hours=_hours)
        return [i for i in _pool
                if isinstance(i.get('dt'), datetime.datetime) and i['dt'] >= _cut]
    _pool = [i for i in shown if i['slug'] not in used and (i.get('slug') or '') not in FRONT_HIDE]
    _sel = _pick_window(_pool, 24)
    if len(_sel) < 5:
        _sel = _pick_window(_pool, 48)
    if len(_sel) < 3:
        _sel = _pick_window(_pool, 72)

    def _svc(it):
        return 2 if re.search(r'[0-9\u0660-\u0669]', str(it.get('headline') or '')) else None

    def _rank(it):
        _sec = str(it.get('section') or '')
        _p = {'riyada': 0, 'fan': 1}.get(_sec)
        if _p is None:
            _p = _svc(it)
        if _p is None:
            _p = 3 if _sec in ('akhbar', 'misr') else 4
        _t = it['dt'].timestamp() if isinstance(it.get('dt'), datetime.datetime) else 0
        return (_p, -_t)

    def _bucket(it):
        """نوع المختار مش قسمه (main 26/12 17:50): الصندوق لازم يعكس تركيبة الموقع،
        والترتيب الأولوي كان بيملا الخمسة رياضة لأن رياضة عندها مادة كتير."""
        _sec = str(it.get('section') or '')
        if _sec == 'riyada':
            return 'sport'
        if _sec == 'fan':
            return 'fan'
        if _svc(it):
            return 'svc'
        if _sec in ('akhbar', 'misr', 'alami', 'arabi', 'siyasa', 'iqtisad'):
            return 'news'
        return 'other'

    # توزيع مش أولوية (main 26/12 17:50): جولة أولى واحد من كل نوع، وجولة تانية
    # تكمّل بسقف ٢ لكل نوع. النتيجة: ٢ رياضة بالكتير، ومعاها فن وخدمي وخبر لو موجودين.
    _cand_ed = sorted(_sel, key=_rank)
    most = []
    _bcnt = {}
    for _pass in (1, 2):
        for _it in _cand_ed:
            if len(most) >= 5:
                break
            if _it in most:
                continue
            _b = _bucket(_it)
            if _bcnt.get(_b, 0) >= 2:
                continue
            if _pass == 1 and _bcnt.get(_b, 0) >= 1:
                continue
            most.append(_it)
            _bcnt[_b] = _bcnt.get(_b, 0) + 1
        if len(most) >= 5:
            break
    # عدّاد حقيقي = الاسم الحقيقي (main 26/12 16:42). الأرقام ما بتتعرضش على الواجهة:
    # الترتيب لوحده كفاية، ورقم صغير جنب عنوان بيضعّف الصفحة.
    try:
        _cand = [i['slug'] for i in sorted(shown, key=lambda x: x['dt'], reverse=True)[:30]]
        _hits = goat_hits(_cand)
    except Exception as _exc:
        _hits = None
        print('goatcounter skipped: %r' % (_exc,), file=sys.stderr)
    if _hits:
        _by = {i['slug']: i for i in shown}
        # أعلى ٥ بزيارة واحدة على الأقل (main 26/12 17:15): الموقع بياخد ~٢١ زيارة
        # في اليوم على ٣٠٠٩ صفحة، فشرط «٣ زيارات للصفحة» كان أصعب من الواقع ومكانش
        # هيقلب الاسم أبدًا. الاحتياطي بس لو أقل من ٣ صفحات عدّت زيارتها صفر.
        _top = sorted([s for s in _cand if (_hits.get(s) or 0) > 0],
                      key=lambda s: -(_hits.get(s) or 0))[:5]
        _goat_most = [_by[s] for s in _top if s in _by and s not in used]
        if len(_goat_most) >= 3:
            most = _goat_most
            R.MOST_TITLE = 'الأكثر قراءة'
    used |= {i['slug'] for i in most}
    # الصفحة الأولى: صورتها الخاصة، بلا إطار مرتين على الشاشة نفسها
    front_seq = hero_items + secondary + rest[4:8] + [p for _s, _pk in home_blocks for p in _pk]
    _vid_item = next((i for i in shown if i['kind'] == 'video' and i.get('image') and i['slug'] not in used), None)
    if _vid_item is not None:
        front_seq = front_seq + [_vid_item]
        used.add(_vid_item['slug'])
    # «الأكثر قراءة» تظهر على الصفحة نفسها: تدخل في العدّ ليُمنع تكرار الإطار
    front_seq = front_seq + [m for m in most if m not in front_seq]
    # صورة المصدر توصل للواجهة (main 23/12 20:39): تسلسل الواجهة بيتجهّز بعد خطوة
    # الصور، فكان الكارت بياخد صورة الواير وصورة المكتب الجديدة تفضل على صفحة الخبر بس.
    # الترتيب: صورة المصدر بالسلَغ، وإلا اللي البناء اختاره أصلًا.
    apply_source_photos(front_seq)
    # الهيرو النصّي (main 24/12 01:33): أهم خبر بلا صورة مصدر يبقى عنوان كبير على
    # أبيض، مش إطار قسم — عنوان كبير لخبر كبير أحسن من صورة صغيرة على خبر صغير.
    if hero_items and not _src_photo_ok(hero_items[0]):
        hero_items[0].pop('image', None)
    _front_used = set()
    front_images(front_seq, _front_used)
    front_swap(front_seq, True)
    # ===== الصفحة الأولى بترتيب القاهرة 24: أشرطة أقسام وكروت بيضاء وأنماط بلوك =====
    excl = [i for i in shown if i.get('own') and i['slug'] not in used][:5]
    excl_title = 'خاص بالأسرار'
    if len(excl) < 3:
        # ملف الأسرار من مواد لم تظهر على الصفحة، لا من صدرها: لا عنوان مرتين
        excl = [i for i in shown if i['slug'] not in used][:5]
        excl_title = 'ملف الأسرار'
    used |= {i['slug'] for i in excl}
    _excl_seq = [i for i in excl if i not in front_seq]
    front_images(_excl_seq, _front_used)
    front_swap(_excl_seq, True)
    front_seq = front_seq + _excl_seq
    # تمريرة أخيرة على كروت الرئيسية بعد set_lead_image وfront_images (main 20/12 06:46):
    # الاتنين بيحطوا الصورة بعد تمريرة fix_eg_frames الأولى، فالفريم المصري كان
    # بيرجع لكروت الهيرو والأقسام على الواجهة.
    fix_eg_frames(front_seq)
    # خانة الترويسة البيتية: أحدث مادة خاصة، وإلا تعريف بالوكالة
    R.HOUSE['lead'] = excl[0] if excl else None
    R.HOUSE['kicker'] = excl_title
    _vids = [i for i in items if i['kind'] == 'video' and i.get('video_id')
             and (i.get('slug') or '') not in FRONT_HIDE][:6]
    # الوقت المعروض = أول ظهور فعلي للصفحة (main 19/12 08:22 و20/12 10:06): القارئ يشوف
    # امتى إحنا نشرنا، مش وقت المصدر ولا وقت البناء. وقت المصدر يفضل في dt_src ويتطبع
    # في جسم الصفحة كسياق. الخريطة بتتكتب مرة لكل سلَغ وما بتتحركش لقدام أبدًا.
    _FS_DISP = load_first_seen()
    _disp_changed = 0
    _desk_time = 0
    for _it in items + older:
        _it['dt_src'] = _it.get('dt')
        # (main 28/12 11:23) رقم واحد لكل خبر في كل مكان: `dt` = أول ظهور عندنا،
        # بلا استثناء. الاستثناء اللي كان للديسك خلّى البيبلاين (٩:٣٩ من first_seen)
        # يخالف الهيرو والـjsonld (٩:٢٢ من وقت المصدر) لنفس الخبر.
        _fs_raw = _FS_DISP.get(_it.get('slug') or '')
        if not (isinstance(_fs_raw, str) and _fs_raw.strip()):
            continue
        try:
            _fs_disp = datetime.datetime.fromisoformat(_fs_raw.strip())
        except ValueError:
            continue
        _it['dt'] = _fs_disp
        _disp_changed += 1
    print('display time = first seen: %d row(s) · desk time kept: %d row(s)'
          % (_disp_changed, _desk_time), file=sys.stderr)
    # (main 28/12 11:23) وقت التعديل حقل واحد كمان: `updated_at` بس، وهو اللي بيغذي
    # «آخر تحديث» في الهيدر وdateModified. `at` في edits.json للترتيب والتدقيق.  
    body = R.urgent_strip(ticker, NOW)
    # مساحة إعلانية أولى: أسفل شريط العاجل، ومفيش HTML لو مفيش حملة
    body += R.ad_slot('home-billboard', 'ad-slot--billboard')
    # حارس أخير قبل الرسم: سلايد بلا صورة حقيقية لا يدخل الشريط (main 18/12 13:06).
    # الشرائح كانت تُعاد إضافتها بعد الفلتر الأول، فنتحقق هنا مرة أخرى.
    # (main 28/12 10:26) الرئيسي عمره ما يبقى بفريم قسم: صورة المصدر بس. بقية الشرائح
    # زي ما هي (فريم القسم مسموح من الخانة الرابعة، والقاعدة 28/12 00:25).
    _lead_slug_h = str(_lead.get('slug') or '')
    _hero_final = []
    for _h in hero_items:
        _is_lead_h = (str(_h.get('slug') or '') == _lead_slug_h)
        _ok_h = _src_photo_ok(_h) if _is_lead_h else _real_photo(_h)
        if _ok_h:
            _hero_final.append(_h)
        else:
            print('hero slide dropped (no real photo): %s' % _h.get('slug'), file=sys.stderr)
    if not any(str(_h.get('slug') or '') == _lead_slug_h for _h in _hero_final) and hero_items:
        # الرئيسي يفضل على الواجهة من غير صورة (main 18/12 11:37)، مش برسمة ولا جلوب
        _src_np = next((_h for _h in hero_items if str(_h.get('slug') or '') == _lead_slug_h),
                       hero_items[0])
        _lead_np = dict(_src_np)
        _lead_np['image'] = None
        _lead_np['thumb'] = None
        _hero_final = [_lead_np] + _hero_final
        print('hero lead kept without a picture: %s' % _lead_np.get('slug'), file=sys.stderr)
    hero_items = _hero_final
    body += R.p_hero(hero_items, secondary, vid=_vid_item, most=most)
    # قسم الرياضة: /live/ ومواعيد ونتايج + صفحة لكل ماتش كبير + شريط على الرئيسية
    try:
        _gdir = os.path.join(ROOT, 'gen')
        if _gdir not in sys.path:
            sys.path.insert(0, _gdir)
        import live as _LIVE
        _lv_files, _lv_band = _LIVE.render_all(ROOT, DIST, BASE, NOW)
        print('live: %d files' % len(_lv_files), file=sys.stderr)
    except Exception as _exc:
        _lv_band = ''
        print('live section failed: %r' % (_exc,), file=sys.stderr)
    body += _lv_band
    _kinds = ['a', 'b', 'c', 'd']
    _band = 0
    _pending_c = None
    _file_shown = False
    for _n, (slug, picks) in enumerate(home_blocks):
        kind = _kinds[_n % 4]
        title = SEC_NAME[slug]
        if kind == 'c':
            if _pending_c is None:
                _pending_c = R.p_block(slug, title, 'c', picks)
                continue
            body += R.p_band('c', '<div class="prow2">' + _pending_c + R.p_block(slug, title, 'c', picks) + '</div>', gray=(_band % 2 == 0))
            _pending_c = None
        elif kind == 'b':
            side = ''
            # صندوق الملف مرة واحدة على الصفحة: تكراره في كل شريط كان يعيد العناوين نفسها
            if excl and not _file_shown:
                _file_shown = True
                side = ('<div class="pfile"><h2>' + e(excl_title) + '</h2>'
                        + ''.join('<a href="/news/%s/">%s</a>' % (i['slug'], e(i['headline'])) for i in excl[1:])
                        + '</div>')
            body += R.p_band('b', '<div class="prow">' + R.p_block(slug, title, 'b', picks) + side + '</div>', gray=(_band % 2 == 0))
        else:
            body += R.p_band(kind, R.p_block(slug, title, kind, picks), gray=(kind == 'a'))
        _band += 1
        if _band == 2:
            body += R.ad_slot('home-leaderboard', 'ad-slot--leaderboard')
        # شريط الفيديو بعد أول شريط قسم: قناة الأسرار حاضرة في الصفحة الأولى
        if _band == 1 and _vids:
            body += R.p_video_band(_vids)
    if _pending_c is not None:
        body += R.p_band('c', _pending_c, gray=(_band % 2 == 0))
    _vid = next((i for i in shown if i['kind'] == 'video' and i.get('image')), None)
    write('index.html', R.page(R.SITE['agency'] + ' — أخبار بوقتها', R.SITE['desc'], '/', body, NOW, sections, '', org_jsonld()))
    try:
        _hp = open(os.path.join(DIST, 'index.html'), encoding='utf-8').read()
        _h1 = _hp.find('<h1')
        if _h1 < 0:
            print('hero rendered: غير مقيس (no h1 in index.html)', file=sys.stderr)
        else:
            _a = _hp.rfind('<article', 0, _h1)
            _end = _hp.find('</article>', _h1)
            _seg = _hp[(_a if _a >= 0 else 0):(_end if _end > 0 else _h1 + 2000)]
            _m = re.search(r'href="/news/([a-z0-9-]+)/"', _seg)
            if not _m:
                print('hero rendered: غير مقيس (no /news/ link in the lead article)', file=sys.stderr)
            else:
                print('hero rendered: slug=%s | img=%s | src=index.html'
                      % (_m.group(1), 'yes' if '<img' in _seg else 'no'), file=sys.stderr)
    except Exception as _exc:
        print('hero rendered: غير مقيس (%r)' % (_exc,), file=sys.stderr)
    front_swap(front_seq, False)

    # عاجل
    fbody = '<div class="section-head"><div class="kicker">آخر التحديثات</div><h1>عاجل</h1><p>كل مادة نُشرت خلال الساعات الثماني الماضية، الأحدث أولًا، بوقتها الأصلي.</p></div><ul class="wire">'
    fbody += ''.join(R.item_li(i, NOW, True) for i in fresh) + '</ul>'
    if not fresh:
        fbody = fbody.replace('</ul>', '</ul><p class="note">لا توجد مواد عاجلة الآن. آخر المواد المنشورة في الصفحة الرئيسية.</p>')
    write('urgent/index.html', R.page('عاجل — ' + R.SITE['agency'], 'أحدث ما نشرته الأسرار خلال الساعات الماضية.', '/urgent/', fbody, NOW, sections, 'urgent'))

    # صفحة الأسعار (main 22:48): العملات والذهب والفضة لحظيًا في المتصفح،
    # والحديد والأسمنت بآخر نشرة معلنة. لو فشلت الصفحة ما توقفش البناء.
    try:
        import prices_page as _PP
        _PP.write_prices(write, R, NOW, ROOT, sections)
    except Exception as _exc:
        print('prices page failed: %r' % (_exc,), file=sys.stderr)

    # صفحة المباريات (main 30/12 09:29): الباني يولّدها من content/fixtures.json.
    # لو الملف مش موجود الصفحة ماتتكتبش، والبناء مايقفش عشانها.
    try:
        import match_page as _MP
        _MP.write_match(write, R, NOW, ROOT, sections)
    except Exception as _exc:
        print('match page failed: %r' % (_exc,), file=sys.stderr)

    # الأقسام
    PER = 40
    for slug, name in R.NAV:
        if slug == 'video':
            _vh = ('<div class="section-head"><h1>فيديو</h1>'
                   '<p class="sec-desc">فيديوهات الأسرار: تغطيات وشورتس من قناتنا على يوتيوب.</p></div>'
                   '<div class="vgrid" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:18px">')
            for _v in VIDEOS:
                _vt = R.e(_v.get('title') or '')
                _vu = 'https://www.youtube.com/watch?v=%s' % _v.get('id')
                _vdate = str(_v.get('published') or '')
                try:
                    _vdd = datetime.date.fromisoformat(_vdate)
                    _vdate = '%d %s' % (_vdd.day, D.MONTHS[_vdd.month - 1])
                except Exception:
                    pass
                _vh += ('<article class="vcard" style="background:#fff;border:1px solid #e6e6e6;border-radius:10px;overflow:hidden">'
                        '<a href="%s" target="_blank" rel="noopener"><img src="/assets/news/yt-%s.jpg" alt="%s" width="480" height="360" loading="lazy" style="width:100%%;height:auto;display:block"></a>'
                        '<div style="padding:10px 12px"><h3 style="margin:0 0 6px;font-size:15px;line-height:1.6"><a href="%s" target="_blank" rel="noopener">%s</a></h3>'
                        '<time style="color:#777;font-size:12px">%s</time></div></article>'
                        % (_vu, _v.get('id'), _vt, _vu, _vt, _vdate))
            _vh += '</div>'
            write('section/video/index.html',
                  R.page('فيديو — ' + R.SITE['agency'], 'فيديوهات الأسرار على يوتيوب.',
                         '/section/video/', _vh, NOW, sections, 'video'))
            continue
        _lst0 = egypt_items(shown) if slug == 'misr' else sections.get(slug, [])
        # ترتيب القسم بعمر النشر الحقيقي، مش بوقت وصول الخبر للواير (main 24/12 15:01):
        # خبر من ١٣ ديسمبر رجع في خلاصة النهاردة كان بياخد مكان أول كارت في حوادث.
        # الأحدث يكسب، وبلا وقت نشر مقروء = آخر الترتيب.
        def _sec_age(_i):
            _a = _item_age_h(_i)
            return _a if _a is not None else 9999.0
        if os.environ.get('ASRAR_ONLY') and slug != os.environ.get('ASRAR_ONLY'):
            continue
        lst = sorted(_lst0, key=lambda _i: (_sec_age(_i), 0 if _src_photo_ok(_i) else 1))
        _ed = SECTION_LEAD_X.get(slug) or SECTION_LEAD.get(slug)
        if _ed is None:
            _ed = next((i for i in items if ('section:' + slug) in (i.get('ed_slots') or [])), None)
        if _ed is not None and _sec_age(_ed) > SECTION_LEAD_MAX_H:
            # تثبيت القسم بيموت (main 24/12 15:01): صف قديم مثبّت كان بيخلي أول كارت في
            # القسم عمره ١١ يوم في كل الأقسام. التثبيت قرار تحريري، بس مش للأبد.
            print('section lead expired: %s (%s) age=%.1fh'
                  % (slug, (_ed.get('slug') or ''), _sec_age(_ed)), file=sys.stderr)
            _ed = None
        if _ed is not None:
            lst = [_ed] + [x for x in lst if x['id'] != _ed['id']]
        # قسم مش معروف في pages.json مايوقعش البناء (18/12 21:07): صف بخانة غلط
        # زي 'section:economy' كان بيعمل قسم جديد ويقع بـKeyError.
        desc = (pages.get('sections', {}).get(slug) or {}).get('desc') or ''
        n_pages = max(1, (len(lst) + PER - 1) // PER)
        for pnum in range(1, n_pages + 1):
            chunk = lst[(pnum - 1) * PER:pnum * PER]
            path = '/section/%s/' % slug if pnum == 1 else '/section/%s/page/%d/' % (slug, pnum)
            sbody = (f'<div class="section-head"><h1>{e(name)}</h1>'
                     f'<p class="sec-desc">{e(desc)}</p></div>')
            # مساحة أعلى القسم: بعد العنوان وقبل أول عنصر، ومفيش HTML لو مفيش حملة
            sbody += R.ad_slot('section-top', 'ad-slot--leaderboard')
            _bi = 0
            _bn = 0
            _ch = list(chunk)
            while _bi < len(_ch):
                _seg = _ch[_bi:_bi + 5]
                if _bn == 0:
                    # أول مادة في القسم بعرض الصفحة كامل (main 26/12 13:21): كانت بتقاسم
                    # الصف مع مادة تانية، فمفيش خبر بيقود القسم. زي القاهرة ٢٤: واحدة كبيرة
                    # فوق، وبعدها الباقي بنفس الإيقاع.
                    _inner = '<div class="pgrid pgrid--1">' + R.p_card(_seg[0], True) + '</div>'
                    if len(_seg) > 1:
                        _inner += ('<div class="pgrid pgrid--3 pgrid--mt">'
                                   + ''.join(R.p_item(x, True) for x in _seg[1:4]) + '</div>')
                elif len(_seg) >= 5:
                    _inner = ('<div class="pgrid pgrid--2">' + R.p_card(_seg[0], True) + R.p_card(_seg[1], True) + '</div>'
                              + '<div class="pgrid pgrid--3 pgrid--mt">'
                              + ''.join(R.p_item(x, True) for x in _seg[2:]) + '</div>')
                else:
                    _inner = ('<div class="pgrid pgrid--3">'
                              + ''.join(R.p_item(x, True) for x in _seg) + '</div>')
                # أول باند في القسم بياخد كلاس (main 23/12 13:19): على الموبايل أول مادة
                # تبقى صف بصورة ١٢٠×٦٨ جنب العنوان بدل الكارت الكبير.
                _pcls = 'pblock pblock--lead' if _bn == 0 else 'pblock'
                sbody += R.p_band('a', '<div class="%s"><div class="pcard">' % _pcls + _inner + '</div></div>', gray=(_bn % 2 == 1))
                # الباند الأول بقى ٤ مواد (واحدة كبيرة + ٣ صغار) بدل ٥
                _bi += (4 if _bn == 0 else 5)
                _bn += 1
                if _bn == 1:
                    # مساحة داخل القسم بعد أول خمس مواد، ومفيش HTML لو مفيش حملة
                    sbody += R.ad_slot('section-infeed', 'ad-slot--leaderboard')
            if not lst:
                sbody += ('<p class="note">لا توجد مواد منشورة في هذا القسم الآن. القسم يبقى مفتوحًا، '
                          'ويُملأ أول ما يصل خبر يستحق النشر فيه.</p>')
            if n_pages > 1:
                sbody += '<nav class="pager" aria-label="تصفح القسم">'
                if pnum < n_pages:
                    sbody += ('<a class="pg pg-next" href="/section/%s/page/%d/">'
                              '<span>الأقدم</span> الصفحة التالية</a>' % (slug, pnum + 1))
                if pnum > 1:
                    prev = '/section/%s/' % slug if pnum == 2 else '/section/%s/page/%d/' % (slug, pnum - 1)
                    sbody += '<a class="pg pg-prev" href="%s">الصفحة السابقة <span>الأحدث</span></a>' % prev
                sbody += '<span class="pg-now">صفحة %s من %s</span></nav>' % (ar(pnum), ar(n_pages))
            # وقت البناء مش معلومة للقارئ (main 26/12 15:00): العدد بس، بلا «آخر تحديث».
            sbody += f'<p class="note">عدد المواد في القسم: {ar(len(lst))}.</p>'
            title = f'{name} — أخبار {name}' + ('' if pnum == 1 else ' — صفحة %s' % ar(pnum))
            print('DBG R: sbody_news=%d (%s p%d)' % (sbody.count('/assets/news/'), slug, pnum), file=sys.stderr)
            write('section/%s/index.html' % slug if pnum == 1 else 'section/%s/page/%d/index.html' % (slug, pnum),
                  R.page(title + ' | ' + R.SITE['agency'], desc, path, sbody, NOW, sections, slug))

    # ما نُشر فعلًا: فهرس البحث الحيّ. فشله أو قصّه لا يعني أن لا شيء نُشر.
    PUBLISHED_SLUGS = set()
    try:
        _praw = D.fetch(BASE + '/assets/search-index.json', timeout=20).decode('utf-8')
        for _r in (json.loads(_praw) or []):
            _u = str((_r or {}).get('u') or '')
            if _u.startswith('/news/'):
                _s = _u[6:].strip('/')
                if _s:
                    PUBLISHED_SLUGS.add(_s)
        if len(PUBLISHED_SLUGS) < 50:
            print('published index short: %d rows, ignored' % len(PUBLISHED_SLUGS), file=sys.stderr)
            PUBLISHED_SLUGS = set()
            state['published_set'] = {'source': 'short', 'count': 0}
        else:
            state['published_set'] = {'source': 'live-index', 'count': len(PUBLISHED_SLUGS)}
    except Exception as _exc:
        PUBLISHED_SLUGS = set()
        state['published_set'] = {'source': 'unavailable', 'count': 0, 'error': str(_exc)[:120]}
        print('published set unavailable: %s' % _exc, file=sys.stderr)
    # صفحة سحبتها المالك ليست "منشورة": لا تعود إلى الفهرس من تلقاء نفسها
    if PUBLISHED_SLUGS and UNPUBLISH:
        PUBLISHED_SLUGS -= UNPUBLISH
    # البحث: فهرس ثابت وصفحة بحث
    # فهرس البحث يقتصر على ما كتبناه: لا عناوين من غيرنا حتى في ملف البحث
    idx = [{'t': it['headline'], 'u': '/news/%s/' % it['slug'], 'd': clock(it['dt']),
            'n': SEC_NAME.get(it['section'], '')} for it in shown]
    os.makedirs(os.path.join(DIST, 'assets'), exist_ok=True)
    json.dump(idx, open(os.path.join(DIST, 'assets/search-index.json'), 'w', encoding='utf-8'),
              ensure_ascii=False)
    # مادة نُشرت وخرجت من الطبعة: تبقى في الفهرس، وإلا اختفت في البناء التالي
    if PUBLISHED_SLUGS:
        _idx_u = {r.get('u') for r in idx}
        _arc_bs = {}
        for _r in load_archive().values():
            _s0 = _r.get('slug') or ''
            if _s0 and _s0 not in _arc_bs:
                _arc_bs[_s0] = _r
        _idx_add = 0
        for _s in sorted(PUBLISHED_SLUGS):
            _u = '/news/%s/' % _s
            if _u in _idx_u:
                continue
            _rec = _arc_bs.get(_s)
            if not _rec:
                continue
            try:
                _dt = datetime.datetime.fromisoformat(_rec.get('dt'))
            except Exception:
                _dt = NOW
            idx.append({'t': _rec.get('headline') or '', 'u': _u, 'd': clock(_dt),
                        'n': SEC_NAME.get(_rec.get('section') or '', '')})
            _idx_u.add(_u)
            _idx_add += 1
        if _idx_add:
            json.dump(idx, open(os.path.join(DIST, 'assets/search-index.json'), 'w', encoding='utf-8'),
                      ensure_ascii=False)
        state['index_backfilled'] = _idx_add
    sbody = ('<div class="section-head"><div class="kicker">بحث</div><h1>ابحث في الأسرار</h1>'
             '<p>ابحث في كل مادة منشورة بالعنوان. النتائج تحمل وقت النشر وقسم المادة.</p></div>'
             '<div class="search-in"><input id="q" type="search" placeholder="اكتب كلمة من العنوان" '
             'aria-label="ابحث في العناوين" autocomplete="off"></div>'
             '<div id="resbox" hidden><p class="note">النتائج</p><ul class="search-results" id="res"></ul></div>')
    write('search/index.html', R.page('بحث — ' + R.SITE['agency'], 'ابحث في كل مواد الأسرار بالعنوان.', '/search/', sbody, NOW, sections, ''))

    # ===== حارس التكرار النهائي =====
    # عدّاد واحد لكل ما سيُنشر: الفريم غير المؤسسي مرة واحدة، وفريم المؤسسة بحد أقصى.
    # أي صفحة تزيد عن الحد تتحول لكارت. يُطبَّق بعد كل مسارات الصور (المختارة والبديلة).
    try:
        _idx = json.load(open(os.path.join(ROOT, 'assets/fallback/index.json'), encoding='utf-8'))
        _kind = {f['id']: (f.get('kind') or '') for f in _idx.get('frames', [])}
    except Exception:
        _kind = {}
    _INST = ('parliament', 'ministry', 'court', 'cabinet', 'presidency', 'police-hq')
    _seen = {}
    _cleared = 0
    _cleared_with = 0
    _cleared_without = 0
    _KEPT_DUP = [0]
    _CLEARED = set()
    # مجموعات الأقسام (نفس ملف الحارس content/fallback-sets.json): الفريم الاحتياطي
    # لصفحة اتشال فريمها لازم يكون من مجموعة قسمها وباسم موجود فعلًا.
    _SETS = {}
    try:
        with open(os.path.join(ROOT, 'content', 'fallback-sets.json'), encoding='utf-8') as _sfh:
            _SETS = (json.load(_sfh) or {}).get('sections') or {}
    except Exception as _sexc:
        print('frame guard: sets unreadable %r' % (_sexc,), file=sys.stderr)
    # (main 28/12 15:47) الصف ممكن يحمل اسم القسم بالعربي («تكنولوجيا») والمجموعات
    # مفاتيحها سلَغات إنجليزية (teknologia). من غير التطبيع البحث بيرجع فاضي
    # والصورة بتتشال — مفتاحين لنفس الحاجة بيتقارنوا كأنهم واحد.
    _SEC2SLUG = {}
    try:
        for _sl9, _nm9 in list(getattr(R, 'SECNAME', {}).items()):
            _SEC2SLUG[str(_sl9).strip()] = _sl9
            _SEC2SLUG[str(_nm9).strip()] = _sl9
    except Exception as _aexc:
        print('frame guard: section alias failed %r' % (_aexc,), file=sys.stderr)

    def _sec_key(_v):
        _t9 = str(_v or '').strip()
        return _SEC2SLUG.get(_t9, _t9)
    _FSMAP = load_first_seen()
    try:
        note_modified(items + older)
    except Exception as _mexc:
        print('modified: SKIPPED - %r' % (_mexc,), file=sys.stderr)
    # (main 30/12 11:29) وقت التعديل اللي بيتعلن = آخر تغيير حقيقي في المتن من سجل
    # التعديل (بصمة الهاش)، مش ختم الجزء. الاتنين (السطر الظاهر والبيانات المنظمة)
    # بيقروا `mod_iso`/`pub_iso` من هنا، فما يختلفوش أبدًا.
    _pm_n = 0
    for _pm in items + older:
        try:
            _pm_pub, _pm_mod = _pub_mod(_pm)
        except Exception:
            _pm_pub, _pm_mod = '', ''
        _pm['pub_iso'] = str(_pm_pub or '')
        _pm['mod_iso'] = str(_pm_mod or '')
        if _pm_mod:
            _pm_n += 1
    print('modified: %d item(s) carry a real change time' % _pm_n, file=sys.stderr)
    for it in items + older:
        _img = it.get('image') or ''
        if not _img.startswith('/assets/fallback/'):
            continue
        _fid = os.path.basename(_img)[:-4]
        _lim = _MAX_ORG_USES if (any(_t in _fid for _t in _INST) or _kind.get(_fid) == 'org') else 1
        _seen[_fid] = _seen.get(_fid, 0) + 1
        if _seen[_fid] > _lim:
            # main 22/12 18:24: صفحة بلا صورة أسوأ من صورة تعبيرية موسومة. الفريم
            # الزايد بيتشال، والصفحة تاخد فريم من مجموعة قسمها مع لافتة «صورة تعبيرية».
            # مفيش صورة تعبيرية من غير تسمية.
            _alt = None
            try:
                _eg0 = story_is_eg(it or {})
                _pool0 = list(_SETS.get(_sec_key(it.get('section'))) or [])
                try:
                    _pool0 = [n for _, n in sorted(enumerate(_pool0),
                                                   key=lambda p: (fb_frame_count(p[1]), p[0]))]
                except Exception:
                    pass
                for _nm0 in _pool0:
                    _egf = (str(_nm0).startswith('neutral-eg-')
                            or any(_h in str(_nm0).lower() for _h in
                                   ('egypt', 'giza', 'cairo', 'alexandria', 'nile', 'suez',
                                    'ismailia', 'tanta', 'mansoura', 'city-traffic')))
                    if _egf and not _eg0:
                        continue
                    if not os.path.exists(os.path.join(ROOT, 'assets', 'fallback', _nm0)):
                        continue
                    _alt = {'file': '/assets/fallback/' + str(_nm0), 'cap': 'صورة تعبيرية'}
                    break
            except Exception as _fexc:
                _alt = None
                print('frame guard: fallback pick failed %r' % (_fexc,), file=sys.stderr)
            if _alt and _alt.get('file'):
                it['image'] = _alt['file']
                it['img_local'] = True
                it['img_caption'] = _alt.get('cap') or 'صورة تعبيرية'
                it['img_credit'] = ''
                it['img_credit_url'] = ''
                it['img_credit_short'] = ''
            elif _sec_key(it.get('section')) != 'hawadeth':
                # (main 28/12 15:47) صورة مكررة أحسن من مفيش صورة. الحوادث والوفيات
                # بس هي اللي بتفضل بلا فريم (وحارس الوفاة بيتصرف لوحده).
                _KEPT_DUP[0] += 1
                _CLEARED.discard(it.get('slug') or '')
                continue
            else:
                it['image'] = None
                it['img_local'] = False
                it['img_caption'] = ''
                it['img_credit'] = ''
                it['img_credit_url'] = ''
                it['img_credit_short'] = ''
            _sl0 = it.get('slug') or ''
            if _sl0:
                _CLEARED.add(_sl0)
            _cleared += 1

    # مفيش مسح أعمى للصفحات (main 18:12): لينك اتشارك عمره ما يقع 404.
    # بنسجّل اللي موجود قبل الكتابة، وبعد الكتابة بنبلّغ عن أي صفحة مااتكتبتش
    # في البناء ده — بتفضل مخدومة لحد ما جدول التحويلات الدائم يغطيها.
    _news_dir = os.path.join(DIST, 'news')
    _before_pages = set()
    if os.path.isdir(_news_dir):
        for _d in os.listdir(_news_dir):
            if os.path.exists(os.path.join(_news_dir, _d, 'index.html')):
                _before_pages.add(_d)

    # صفحات المواد
    # عدّاد الإسقاط (main 24/12 16:05): الصفوف اللي الواير جابها والديسك ماكتبهاش
    # كانت بتتشال في صمت، والرقم كان بيختفي — فالتغطية كانت بتبان ١٠٠٪ وهي ٧٣٪.
    _NO_PAGE_ROWS = []
    # الأرشيف (older) مش داخل العدّاد: هو صفوف قديمة ليها صفحاتها بالفعل أو اتسقطت
    # زمان. الرقم اللي يهم هو صفوف الواير الحالية اللي خرجت من غير صفحة.
    _POOL_IDS = set(id(_x) for _x in items)
    for it in items + older:
        apply_source_photos([it])
        _tpl_old = _TPL_WAS.get(str(it.get('slug') or ''), None)
        # _before_pages بتتحسب بعد مسح docs/، فبتطلع فاضية دايمًا. المرجع الصح هو نسخة
        # الصفحات القديمة اللي بتتاخد قبل المسح (_prev_news).
        _tpl_had_page = bool(_prev_news) and os.path.exists(
            os.path.join(_prev_news, 'news', str(it.get('slug') or ''), 'index.html'))
        _tpl_stale = (str(_tpl_old) != str(TPL_VER) and _tpl_had_page
                      and len(_TPL_DONE) < _TPL_BUDGET)
        if (EDITORIAL_ONLY and not it.get('edited') and it.get('kind') != 'video'
                and (it.get('slug') or '') not in PUBLISHED_SLUGS and not _tpl_stale):
            # خبر لم نكتبه: لا صفحة له على الموقع إطلاقًا، فلا رابط يفتحه قارئ.
            if id(it) in _POOL_IDS:
                _NO_PAGE_ROWS.append({'slug': it.get('slug'), 'section': it.get('section')})
            # الفيديو استثناء: مادة من إنتاج الوكالة، وصفحتها مشغّل ومصدرها قناتنا.
            continue
        # مواد متعلقة بالأقرب زمنيًا (main 24/12 10:22): الأول كان بياخد أول ٣ في
        # القسم، فكل صفحة في القسم كانت بتودّي لنفس التلاتة، وباقي الأرشيف كان
        # من غير أي لينك داخل. دلوقتي كل صفحة بتاخد جيرانها في الزمن.
        _rel_pool = [x for x in sections.get(it['section'], []) if x['id'] != it['id']]
        _me_dt = it.get('dt')

        def _rel_gap(x):
            try:
                _xd = x.get('dt')
                if isinstance(_me_dt, datetime.datetime) and isinstance(_xd, datetime.datetime):
                    return abs((_xd - _me_dt).total_seconds())
                return 10 ** 12
            except Exception:
                return 10 ** 12
        _rel_pool.sort(key=_rel_gap)
        rel_items = _rel_pool[:3]
        if len(rel_items) < 3:
            # قسم صغير: نكمّل من الأقسام التانية بدل ما البلوك يطلع ناقص أو فاضي
            _rel_need = 3 - len(rel_items)
            _rel_have = {x['id'] for x in rel_items} | {it['id']}
            for _rel_s in (list(sections) or []):
                if _rel_s == it['section']:
                    continue
                for _rel_x in sections.get(_rel_s, []):
                    if _rel_x['id'] in _rel_have:
                        continue
                    rel_items.append(_rel_x)
                    _rel_have.add(_rel_x['id'])
                    _rel_need -= 1
                    if _rel_need <= 0:
                        break
                if _rel_need <= 0:
                    break
        # الأكثر مشاهدة: أكثر المواد تداولًا، ويُكمَّل بأحدث مواد القسم حتى ثماني مواد
        # رجعنا لقايمة «الأكثر قراءة» العامة (main 24/12 11:00): نسخة «٤ من نفس القسم»
        # خرّبت التوزيع — الصفر طلع من ٨٫٢٪ لـ٦١٫٨٪ في بناء 10:50.
        _most = [m for m in most if m['id'] != it['id']
                 and (m.get('slug') or '') not in FRONT_HIDE][:8]
        if len(_most) < 6:
            _have = {m['id'] for m in _most}
            for _x in sections.get(it['section'], []):
                if _x['id'] != it['id'] and _x['id'] not in _have:
                    _most.append(_x)
                    _have.add(_x['id'])
                if len(_most) >= 8:
                    break
        it['first_seen'] = _FSMAP.get(it['slug'])
        _fsv = it.get('first_seen')
        _fsdt = None
        if isinstance(_fsv, str) and _fsv.strip():
            try:
                _fsdt = datetime.datetime.fromisoformat(_fsv.strip())
            except ValueError:
                _fsdt = None
        _pnote_mod = None
        _pnote_txt = ''
        # «آخر تحديث» بالوقت الحقيقي مش وقت البناء (main 22/12 10:37): خبر قديم مكتوب
        # عليه «آخر تحديث: النهاردة» بيقول للقارئ إننا بنضحك عليه. مفيش تعديل حقيقي =
        # الجملة تختفي بدل ما تتقال غلط.
        # «آخر تحديث» بقى في الهيدر وحده، ومن updated_at بتاع المحرر (main 26/12 15:00):
        # رقم واحد للصفحة، ومفيش وقت بناء على وش الصفحة. الفوتر ما بيكرّرش السطر.
        _pnote_txt = ''
        # (main 27/12 10:47) قاعدة واحدة في كل الصفحات: «نُشرت» = وقت بناءنا إحنا.
        # الفرعين «أول نشر لنا لهذه المادة» و«وقت النشر غير معلوم» اتشالوا: أي استثناء
        # بيخلّي صفحة تقول حاجة غير الباقي، والقارئ بيشك إن فيه غلط. وقت المصدر (dt)
        # يفضل في البيانات للترتيب والتدقيق، ومش بيتطبع على الصفحة.
        _pub = f'نُشرت هذه المادة في {day(NOW)} الساعة {clock(NOW)} بتوقيت القاهرة. '
        _note = (f'<p class="pnote">{_pub}'
                 f'{_pnote_txt}تجد سياسة التصحيح في '
                 '<a href="/corrections/">سجل التصحيحات</a>.</p>')
        # نصّنا وحده على الصفحة: لا نص جهة أخرى، ولا إسناد لها، ولا قائمة مصادر
        _ev_val = it.get('event_date') or EVENT_DATES.get(str(it.get('slug') or ''))
        if _ev_val:
            _evd = None
            try:
                _evd = datetime.date.fromisoformat(str(_ev_val)[:10])
            except ValueError:
                _evd = None
            if _evd is not None:
                _note = _note.replace('</p>', '</p>\n<p class="pnote pnote-event">تاريخ الحدث: %s.</p>' % day(_evd), 1)
        _sl_hit = SOURCE_LINES.get(it.get('slug') or '')
        if _sl_hit:
            it['src_line'] = _sl_hit
        # صورة المصدر عند نقطة الاستخدام (main 25/12 07:51): التمريرات اللي فوق بتتنادى
        # على قوائم مختلفة، وصفحة الخبر كانت تطلع بالختم. هنا، قبل الريندر مباشرة،
        # الصورة الحقيقية وكريدتها من نفس الخريطة اللي og:image بيقراها.
        _sl_sp = (it.get('slug') or '').strip()
        _sp_img = SOURCE_PHOTOS.get(_sl_sp)
        # (main 1/1 11:36) أربع معلومات على سطر واحد: إصابة/غياب، وطول الخرطة،
        # والمفتاح اللي الريندر طلبه بالحرف وأقرب مفتاح في الخرطة، ومسار ملف
        # الكروت وحجمه، وقيم page_image/image/img_library. الغياب من غير السطر ده
        # كان معناه «مش عارفين»، والسطر بيطبع في كل بناء.
        if _sl_sp in _CARD_SLUGS:
            _CARD_DIAG[0] += 1
            if not _sp_img:
                _CARD_DIAG[1] += 1
                try:
                    import difflib as _dl
                    _near = _dl.get_close_matches(_sl_sp, list(SOURCE_PHOTOS.keys()), n=1, cutoff=0.7)
                except Exception:
                    _near = []
                print('card map MISS: %r | map=%d | nearest=%r | cards_file=%s (%d bytes) | card_slugs=%d | card slug(s) seen=%d | page_image=%r | image=%r | library=%s'
                      % (_sl_sp, len(SOURCE_PHOTOS), (_near[0] if _near else ''), _CARDS_PATH, _CARDS_SIZE,
                         len(_CARD_SLUGS), _CARD_DIAG[0], it.get('page_image'), it.get('image'),
                         bool(it.get('img_library'))), file=sys.stderr)
        if _sp_img:
            it['image'] = _sp_img
            it['thumb'] = _sp_img
            it['page_image'] = _sp_img
            it['img_local'] = True
            it['img_source_photo'] = True
            # (main 1/1 11:14) العلم والكابشن بيتحطّوا هنا مع الصورة نفسها:
            # قبل كده الصورة تتحط هنا والعلم في تمريرة تانية، فالحارس تحت
            # ما شافوش وبدّل الصورة بفريم القسم (كوبا ١/١، تلات محاولات).
            it['img_library'] = True
            it['img_none'] = False
            it['img_caption'] = SOURCE_CAPTIONS.get(_sl_sp) or ''
            _sp_cr = SOURCE_CREDITS.get(_sl_sp)
            if _sp_cr:
                it['img_credit'] = _sp_cr
            _sp_cu = str(SOURCE_CREDIT_URLS.get(_sl_sp) or '')
            if _sp_cu:
                it['img_credit_url'] = _sp_cu
            _SP_AT_USE[0] += 1
        # فريم الصفحة لازم يتحدد **قبل** الرندر: p_story بيقرا page_image وقت الكتابة،
        # فأي تعيين بعده بيضيع (main 28/12 06:00 — الفريم يدخل صفحة الخبر).
        if (it.get('slug') or '').strip() in EXCLUDED_PHOTOS:
            # main 29/12 06:53: صورة مرفوضة على الصفحة تتشال، والصفحة تاخد فريم قسمها.
            it['image'] = None
            it['page_image'] = None
            it['thumb'] = ''
            it['img_credit'] = ''
            it['img_caption'] = ''
            it['img_credit_url'] = ''
            it['img_credit_short'] = ''
        _cur_pre = str(it.get('page_image') or it.get('image') or '')
        # (main 28/12 18:41) `no_image` لازم يطلع بلا صورة خالص: لا صورة مصدر،
        # ولا فريم قسم، ولا كريدت. البوابة كانت بتشيل الصورة هنا بس الفريم كان
        # بيرجع يتعيّن بعدها، فالصفحة تفضل بصورة.
        if (it.get('slug') or '').strip() in NO_IMAGE_SLUGS:
            it['image'] = None
            it['page_image'] = None
            it['thumb'] = ''
            it['img_none'] = True
            it['img_caption'] = ''
            it['img_credit'] = ''
            it['img_credit_url'] = ''
            it['img_credit_short'] = ''
            _cur_pre = ''
        if (not _cur_pre or '/assets/lib/neutral.jpg' in _cur_pre
                or '/assets/fallback/' in _cur_pre) and not it.get('img_library'):
            _fr_pre = section_frame_for(it) if (it.get('slug') or '').strip() not in NO_IMAGE_SLUGS else None
            if _fr_pre:
                it['page_image'] = _fr_pre
                it['img_caption'] = 'صورة تعبيرية'
                it['img_illustrative'] = True
        b = R.p_story(it, NOW, rel_items, _most, ar_tags(it), _note)
        if it.get('slug') in _CLEARED:
            # العدّاد من الصفحة نفسها مش من الفهرس (main 22/12 18:24).
            if 'class="pfig"' in b:
                _cleared_with += 1
            else:
                _cleared_without += 1
        if it['kind'] != 'video' and _pbody_empty(b):
            if it['slug'] not in EMPTY_BODY:
                EMPTY_BODY.append(it['slug'])
            print('EMPTY BODY REFUSED (late) %s' % it['slug'], file=sys.stderr)
            continue
        # صفحة بلا صورة حقيقية: البطاقة التوضيحية لهذا الخبر إن وُجدت، وإلا فلا صورة
        # (main 30/12 09:48) وقت التعديل الموثّق من سجل التعديل كان بيوصل للـJSON-LD بس،
        # مش للسطر الظاهر: صفحة اتغيّر متنها النهاردة كانت بتفضل بختم نشر ١٧ ديسمبر
        # ومفيش عليها «آخر تحديث». الاتنين بقوا من نفس المصدر، وده بيحصل قبل رسم المتن.
        if not str(it.get('updated_at') or '').strip():
            _mt0 = _modified_at(it['slug'])
            if _mt0 and _iso_later(_mt0, str(it.get('dt') or '')):
                it['updated_at'] = _mt0

        if not it.get('page_image') and not it.get('image'):
            _ex = explain_for(it)
            if _ex:
                it['page_image'] = _ex
                it['img_caption'] = it.get('img_caption') or 'رسم توضيحي'

        # (main 29/12 18:37) صورة الخبر الحقيقية هي الـog:image؛ ثمبنيل يوتيوب آخر حل.
        # قبل كده أي خبر kind=video كان بياخد الثمبنيل بلا شرط، فالصفحة صورتها حقيقية
        # ولما حد يشارك اللينك يطلع ثمبنيل ٤٨٠×٣٦٠ بكتابة محروقة.
        _og_real = ''
        for _k in ('page_image', 'image'):
            _v = str(it.get(_k) or '')
            if _v and '/assets/lib/neutral.jpg' not in _v and '/assets/og/' not in _v:
                _og_real = _v
                break
        if _og_real:
            img, og_w, og_h = _og_real, None, None
        elif it['kind'] == 'video':
            img, og_w, og_h = (BASE + '/assets/news/yt-%s.jpg' % it['video_id']), 480, 360
        elif ((it.get('slug') or '') in PHOTO_RIGHTS
              or (it.get('img_library') and it.get('img_licence') and it.get('img_credit_url'))) and it.get('image'):
            # صورة بترخيص مسجّل فقط؛ وإلا بطاقة القسم.
            # صور المكتبة بترخيصها المسجّل (img_licence + رابط الترخيص) تدخل هنا كمان (main 23:44)
            img, og_w, og_h = it['image'], None, None
        else:
            img, og_w, og_h = og_card(it), 1200, 630
        body_len = sum(len(x) for x in (it.get('ed_body') or []))
        thin_single = False  # صفحاتنا مفهرسة: العنوان والمقدمة نصّنا، ونضيف الفقرات حين تُكتب
        # حارس النص: عنواننا ومقدّمتنا يُطبعان كما كتبناهما، بلا تحويل أرقام أو فواصل
        if it.get('edited'):
            for _fld in ('headline', 'standfirst'):
                _val = it.get(_fld) or ''
                if _val and e(_val) not in b:
                    TEXT_MISMATCH.append(it['slug'] + ':' + _fld)
                    print('TEXT MISMATCH %s %s' % (it['slug'], _fld), file=sys.stderr)
            for _p in (it.get('ed_body') or []):
                if e(_p) not in b:
                    TEXT_MISMATCH.append(it['slug'] + ':body')
                    print('TEXT MISMATCH %s body' % it['slug'], file=sys.stderr)
            # حارس التسريب: لا اسم جهة ولا أثر لنصّها في صفحة المادة
            try:
                _html = b  # نص الصفحة الذي كتبناه للتو
                for _leak in ('كما نشرتها', 'المادة الأصلية عند', 'من نشر الخبر'):
                    if _leak in _html:
                        TEXT_MISMATCH.append(it['slug'] + ':leak')
                        print('LEAK %s %s' % (it['slug'], _leak), file=sys.stderr)
                _su = (it.get('source_url') or '').strip()
                if _su and _su in _html:
                    TEXT_MISMATCH.append(it['slug'] + ':source-url')
                    print('LEAK %s source url' % it['slug'], file=sys.stderr)
            except Exception as _exc:
                print('leak check failed', _exc, file=sys.stderr)
        if (it.get('slug') or '') in ('amrw-slama-aan-rHyl-mHmd-mnyr-qa-ala-fn-fy-qlwb-alnas',
                                       'hal-syty-yfrd-altaadl-ala-lyfrbwl-fy-aldwry-alanjlyzy-a4eb',
                                       'altalym-alaaly-nhw-138-alf-talb-wafd-mn-119-dwla-baljamaat-a-30f0'):
            try:
                with open(os.path.join(DIST, '_pfig-diag.txt'), 'a', encoding='utf-8') as _wdf:
                    _wdf.write('WRITE %s|in_b=%s|len_b=%d|page_image=%r\n'
                               % (it.get('slug'), '<figure class="pfig">' in b, len(b),
                                  it.get('page_image')))
            except Exception:
                pass
        if os.environ.get('ASRAR_FAST') == '1':
            continue
        write('news/%s/index.html' % it['slug'],
              R.page(it['headline'] + ' | ' + R.SITE['agency'], (it['standfirst'] or it['headline'])[:155],
                     '/news/%s/' % it['slug'], b, NOW, sections, it['section'],
                     article_jsonld(it), 'article', img, noindex=thin_single, og_w=og_w, og_h=og_h,
                     source_url=(it.get('source_url') or '')))
        WRITTEN.add(it['slug'])
        WRITTEN_ITEMS.append(it)
        if _tpl_stale:
            _TPL_DONE.add(it['slug'])

    # سطر الإسقاط (main 24/12 16:05): الرقم لازم يبان كل بناء، مش يختفي.
    try:
        _secs = {}
        if True:
            for _r in _NO_PAGE_ROWS:
                _s = _r.get('section') or '?'
                _secs[_s] = _secs.get(_s, 0) + 1
            print('wire no page: %d row(s) - the desk did not write them; by section: %s'
                  % (len(_NO_PAGE_ROWS), ', '.join('%s %d' % (k, v) for k, v in
                                          sorted(_secs.items(), key=lambda kv: -kv[1]))), file=sys.stderr)
            print('editorial only: on - a wire row without a desk write gets no page', file=sys.stderr)
            state['wire_no_page'] = len(_NO_PAGE_ROWS)
            state['wire_no_page_by_section'] = _secs
            state['wire_no_page_rows'] = _NO_PAGE_ROWS
            state['unpublished_all'] = ([{'slug': _s, 'reason': 'excluded'} for _s in sorted(UNPUBLISH)]
                                        + [{'slug': _r.get('slug'), 'section': _r.get('section'),
                                            'reason': 'not written by desk'} for _r in _NO_PAGE_ROWS])
    except Exception as _np_exc:
        print('wire no page: counter failed (%s)' % str(_np_exc)[:80], file=sys.stderr)

    # سطر إثبات حالة الطبعة (main 23/12 06:05): الطبعة بتتحسب قديمة بعد 20 دقيقة،
    # فأي تأخير في الطابور بيقتلها قبل ما تتطبق. السطر ده بيطلع الحالة والعدد والعمر
    # في build-notes عشان الرقم يبان بدل ما يختفي.
    try:
        _egen = str(EDIT_STATE.get('generated_at') or '')
        _eage = -1
        if _egen:
            try:
                _eg = datetime.datetime.fromisoformat(_egen.replace('Z', '+00:00'))
                if _eg.tzinfo is None:
                    _eg = _eg.replace(tzinfo=D.TZ)
                _eage = int((NOW - _eg.astimezone(D.TZ)).total_seconds() // 60)
            except Exception:
                _eage = -1
        _ns = globals().get('_NO_SRC_TIME') or []
        _or_ = globals().get('_OLD_ROWS') or []
        if _or_:
            print('edition: rows older than 48h (counted, NOT dropped): %d (%s)'
                  % (len(_or_), ', '.join('%s=%.1fh' % (x[0][:28], x[2]) for x in _or_[:6])), file=sys.stderr)
        if _ns:
            print('edition: rows with unknown source time: %d (%s)'
                  % (len(_ns), ', '.join(_ns[:10])), file=sys.stderr)
        print('edition: merged %d rows (state=%s, age=%d min)'
              % (int(EDIT_STATE.get('rows') or 0),
                 str(EDIT_STATE.get('state') or 'unknown'), _eage), file=sys.stderr)
    except Exception as _eexc:
        print('edition: state unreadable (%r)' % (_eexc,), file=sys.stderr)

    try:
        print('edition: %d part(s) stamped in the future (max +%d min), %d skipped'
              % (int(ED_FUT.get('parts') or 0), int(ED_FUT.get('lead') or 0),
                 int(ED_FUT.get('skipped') or 0)), file=sys.stderr)
    except Exception as _fexc:
        print('edition: future count unreadable (%r)' % (_fexc,), file=sys.stderr)
    try:
        _slots_rep = list(EDIT_STATE.get('slots') or [])
        _bad = [r for r in _slots_rep if r.get('status') in ('fell_back', 'rejected')]
        _by = {}
        for _r in _bad:
            _k = str(_r.get('status') or '?')
            _by[_k] = _by.get(_k, 0) + 1
        print('edition: %d row(s) not applied (%s) first: %s'
              % (len(_bad),
                 ', '.join('%s=%d' % (k, v) for k, v in sorted(_by.items())) or 'none',
                 ', '.join('%s(%s)' % (r.get('slug'), r.get('reason')) for r in _bad[:5]) or '-'),
              file=sys.stderr)
        _app_rep = [r for r in _slots_rep if str(r.get('status') or '').startswith('applied')]
        print('edition: %d page(s) with a typographic header (no photo): %s'
              % (len(TYPO_HEAD), ', '.join(sorted(TYPO_HEAD)[:5]) or '-'),
              file=sys.stderr)
        print('edition: %d row(s) applied / %d page(s) written / %d applied row(s) with no image'
              % (len(_app_rep), len(WRITTEN),
                 len([r for r in _app_rep
                      if r.get('status') == 'applied_from_page' and not r.get('has_image')])),
              file=sys.stderr)
    except Exception as _fexc2:
        print('edition: fell_back count unreadable (%r)' % (_fexc2,), file=sys.stderr)
    try:
        print('edition: %d slug(s) in more than one slot (%d row(s), max %d) first: %s'
              % (int(ED_DUP.get('slugs') or 0), int(ED_DUP.get('rows') or 0),
                 int(ED_DUP.get('max') or 0),
                 ', '.join(ED_DUP.get('first') or []) or '-'), file=sys.stderr)
    except Exception as _dexc:
        print('edition: dup count unreadable (%r)' % (_dexc,), file=sys.stderr)

    if _cleared:
        print('frame guard: %d page(s) left without any image / %d with fallback removed only / %d item(s) scanned / %d duplicate frame(s) kept'
              % (_cleared_without, _cleared_with, _cleared, _KEPT_DUP[0]), file=sys.stderr)
    # نسخة القالب للصفحات اللي اتكتبت في البناء ده بس — على دفعات، والبناء ما يطولش
    if _TPL_DONE:
        try:
            _mp = os.path.join(ROOT, 'content/modified.json')
            _md = json.load(open(_mp, encoding='utf-8'))
            _ms = _md.get('slugs') or {}
            _tn = 0
            for _s2 in _TPL_DONE:
                _e2 = _ms.get(_s2)
                if isinstance(_e2, dict):
                    _e2['tpl'] = TPL_VER
                    _tn += 1
            _md['slugs'] = _ms
            json.dump(_md, open(_mp, 'w', encoding='utf-8'), ensure_ascii=False)
            print('tpl: %d page(s) rewritten at version %d' % (_tn, TPL_VER), file=sys.stderr)
        except Exception as _texc:
            print('tpl: SKIPPED - %r' % (_texc,), file=sys.stderr)

    # الفهرس يُبنى من الصفحات المكتوبة فعلًا، لا من الصفوف المطبَّقة (main 18/12 19:00):
    # أي سلاج في الفهرس لازم يكون ملفه موجودًا، وإلا وصل القارئ إلى 404.
    try:
        _idxp = os.path.join(DIST, 'assets/search-index.json')
        _idx_all = json.load(open(_idxp, encoding='utf-8'))
        # الأرشيف يعني أن الصفحة نُشرت قبل اليوم وتُستعاد بعد البناء، فلا تُسقط من الفهرس
        try:
            _arch_by_slug = {}
            for _r0 in load_archive().values():
                _s0 = (_r0 or {}).get('slug')
                if _s0 and _s0 not in _arch_by_slug:
                    _arch_by_slug[_s0] = _r0
            _arch_slugs = set(_arch_by_slug)
        except Exception:
            _arch_by_slug, _arch_slugs = {}, set()
        _keep, _dropped = [], []
        for _r in _idx_all:
            _sl = str(_r.get('u') or '')
            _sl = _sl[6:].strip('/') if _sl.startswith('/news/') else ''
            if _sl and (_sl in WRITTEN or _sl in _arch_slugs
                        or os.path.exists(os.path.join(DIST, 'news', _sl, 'index.html'))):
                _keep.append(_r)
            else:
                _dropped.append(_sl)
        # صفحات الأرشيف الموجودة فعلًا في الريبو (docs) وكانت غايبة عن الفهرس: تُعاد،
        # وإلا خرج خبر منشور من البحث لمجرد أنه خرج من الموجة (main 18/12 19:00).
        _have_u = {str(r.get('u') or '') for r in _keep}
        _restored = 0
        for _s in sorted(_arch_slugs):
            if not _s:
                continue
            _u = '/news/%s/' % _s
            if _u in _have_u:
                continue
            if not os.path.exists(os.path.join(ROOT, 'docs', 'news', _s, 'index.html')):
                continue
            _rec = _arch_by_slug.get(_s)
            if not _rec:
                continue
            try:
                _dt = datetime.datetime.fromisoformat(_rec.get('dt'))
            except Exception:
                _dt = NOW
            _keep.append({'t': _rec.get('headline') or '', 'u': _u, 'd': clock(_dt),
                          'n': SEC_NAME.get(_rec.get('section') or '', '')})
            _have_u.add(_u)
            _restored += 1
        if _restored:
            print('index restored from the archive: %d rows' % _restored, file=sys.stderr)
        if _dropped or _restored:
            print('index dropped, page not written: %d rows' % len(_dropped), file=sys.stderr)
            for _s in _dropped[:20]:
                print('index dropped, page not written: %s' % _s, file=sys.stderr)
            json.dump(_keep, open(_idxp, 'w', encoding='utf-8'), ensure_ascii=False)
        state['index_dropped_no_page'] = _dropped
        state['index_restored_from_archive'] = _restored
    except Exception as _exc:
        print('index trim failed: %r' % (_exc,), file=sys.stderr)
    # صفوف الطبعة التي قالت applied وبلا صفحة على القرص: تُبلَّغ صراحةً
    _row_missing = [r.get('slug') for r in (EDIT_STATE.get('slots') or [])
                    if r.get('status') in ('applied', 'created') and r.get('slug')
                    and not os.path.exists(os.path.join(DIST, 'news', r.get('slug'), 'index.html'))]
    if _row_missing:
        print('editorial row applied but no page written: %d rows' % len(_row_missing), file=sys.stderr)
        for _s in _row_missing[:20]:
            print('editorial row applied but no page written: %s' % _s, file=sys.stderr)
    state['editorial_rows_without_page'] = _row_missing

    # روابط قديمة: تحويل دائم إلى الرابط الثابت للخبر
    written = {it['slug'] for it in items + older
               if (not EDITORIAL_ONLY) or it.get('edited') or it.get('kind') == 'video'}
    # صفحات الأرشيف بترجع لـdocs بعد البناء من الـworkflow: الخانة اللي صفحتها في الأرشيف
    # مش معلّقة، وصفحتها مش ناقصة — الفحص القديم كان يعلنها عطل كل بناء.
    try:
        _arch_slugs = {(_r.get('slug') or '') for _r in (load_archive() or {}).values()}
    except Exception:
        _arch_slugs = set()
    # خانة طُبّقت في بناء سابق وما زالت بلا صفحة: عطل صامت يُقال في التقرير
    for _e in _prev_slots:
        _sl = str(_e.get('slug') or '')
        if not _sl or _sl in WRITTEN or _sl in _arch_slugs:
            continue
        _sec = str(_e.get('section') or '')
        if not _sec and str(_e.get('slot') or '').startswith('section:'):
            _sec = str(_e['slot']).split(':', 1)[1]
        ORPHAN_SLOTS.append({'slot': _e.get('slot'), 'slug': _sl, 'section': _sec})
    if ORPHAN_SLOTS:
        print('ORPHAN SLOTS (applied earlier, still no page): '
              + ', '.join('%s [%s]' % (o['slug'], o['section'] or o['slot']) for o in ORPHAN_SLOTS),
              file=sys.stderr)
    # الحالة تُكتب في آخر البناء: نحدّثها هنا بعد أن صارت الصفحات معروفة
    state['orphan_slots'] = list(ORPHAN_SLOTS)
    state['empty_body_refused'] = list(EMPTY_BODY)
    # عدّاد الفريمات على القرص بعد حلقة الصفحات (main 28/12 06:40): الفريم بيتعين قبل
    # الرندر، والسؤال هل وصل للملف. الرقم ده من الصفحات نفسها، مش من عدّاد التعيين.
    try:
        import glob as _g0, re as _re0
        _frw = 0
        _frw_ex = []
        for _fp0 in _g0.glob(os.path.join(DIST, 'news', '*', 'index.html')):
            try:
                _ft0 = open(_fp0, encoding='utf-8').read()
            except OSError:
                continue
            if _re0.search(r'<figure class="pfig">[\s\S]{0,600}?<img[^>]+src="/assets/fallback/', _ft0):
                _frw += 1
                if len(_frw_ex) < 3:
                    _frw_ex.append(os.path.basename(os.path.dirname(_fp0)))
        print('page frames: %d page(s) carry a section-frame figure on disk after the page loop (e.g. %s)'
              % (_frw, ', '.join(_frw_ex[:3])), file=sys.stderr)
    except Exception as _e0:
        print('page frames: disk count failed %r' % (_e0,), file=sys.stderr)
    state['written_count'] = len(WRITTEN)
    _pub_keep = save_published_index(WRITTEN, _prev_news)
    save_source_urls()
    save_first_seen(WRITTEN, NOW)
    save_pub_time(WRITTEN, NOW)
    # لوج المفاتيح الميتة بيتكتب في الآخر: البناء بيمسح docs في النص (rmtree) فكتابته
    # بدري كانت بتضيع (main 20/12 16:35).
    _report_dead_overrides(items, older)
    # sitemap_index.xml بقى index حقيقي (main 24/12 19:17) فمش بيتسجل في المحذوفات.
    write_ed_source_log()
    write_deleted_list()
    state['published_index'] = len(_pub_keep)
    # قاعدة دائمة: صفحة نُشرت تبقى. الطبعة تحدّد الواجهة والأقسام، والأرشيف يحدّد ما يوجد.
    try:
        _st = load_archive()
        _by_slug = {}
        for _k, _r in _st.items():
            _s0 = _r.get('slug') or ''
            if _s0:
                _by_slug.setdefault(_s0, _k)
        _added = 0
        _updated = 0
        for _it in WRITTEN_ITEMS:
            _sl = _it.get('slug') or ''
            if not _sl:
                continue
            _paras = list(_it.get('ed_body') or _it.get('body') or [])
            _sid = _by_slug.get(_sl)
            if _sid:
                # سجل موجود بنصّ أقصر من الصفحة المنشورة: يُرفع إلى نصّ الصفحة
                _rec = _st.get(_sid) or {}
                if len(_rec.get('body') or []) < len(_paras):
                    _rec['body'] = _paras[:40]
                    _rec['body_chars'] = sum(len(x) for x in _paras)
                    _rec['headline'] = _it.get('headline') or _rec.get('headline') or ''
                    _rec['standfirst'] = _it.get('standfirst') or _rec.get('standfirst') or ''
                    _st[_sid] = _rec
                    _updated += 1
                continue
            _sid = _it.get('id') or ('k' + hashlib.sha1(_sl.encode()).hexdigest()[:8])
            if _sid in _st:
                continue
            _st[_sid] = {
                'id': _sid, 'slug': _sl, 'slugs_seen': [_sl],
                'section': _it.get('section') or 'akhbar',
                'headline': _it.get('headline') or '',
                'standfirst': _it.get('standfirst') or '',
                'dt': iso(_it['dt']), 'published_at': _publication_iso(_it),
                'source_name': _it.get('source_name') or '',
                'source_url': _it.get('source_url') or '',
                'body': _paras[:40], 'body_chars': sum(len(x) for x in _paras),
                'sources': _it.get('sources') or [],
                'image': _it.get('image') or '',
                'kind': _it.get('kind') or 'text',
                'video_id': _it.get('video_id'),
                'src_blocks': [], 'src_all': [],
            }
            _by_slug[_sl] = _sid
            _added += 1
        if _added or _updated:
            save_archive(_st)
        state['archived_from_edition'] = _added
        state['archive_text_upgraded'] = _updated
    except Exception as _exc:
        state['archived_from_edition'] = -1
        print('archive of published pages failed: %s' % _exc, file=sys.stderr)
    # ما نُشر ولم يبق له أثر: يُقال في التقرير ولا يوقف البناء
    # إعادة الصفحات اللي كانت موجودة قبل البناء ولم تُكتب الآن (ما عدا المسحوبة بقرار المالك)
    if _prev_news:
        _restored = 0
        _psrc = os.path.join(_prev_news, 'news')
        try:
            for _d in sorted(os.listdir(_psrc)):
                _f = os.path.join(_psrc, _d, 'index.html')
                if not os.path.isfile(_f) or ('news/' + _d) in UNPUBLISH:
                    continue
                _dst = os.path.join(_news_dir, _d, 'index.html')
                if os.path.exists(_dst):
                    continue
                # ملف فيه علامات تعارض جيت لا يُعاد أبدًا: القرّاء شافوا العلامات على
                # github.io (main 17/12 11:06). الصفحة تُبنى من المصدر أو ما تُنشرش.
                try:
                    _raw = open(_f, encoding='utf-8', errors='replace').read()
                except Exception:
                    continue
                if '<<<<<<<' in _raw or '>>>>>>>' in _raw:
                    print('prev-news restore skipped a conflicted file: %s' % _d, file=sys.stderr)
                    continue
                os.makedirs(os.path.dirname(_dst), exist_ok=True)
                shutil.copy(_f, _dst)
                _restored += 1
        except Exception as _ex:
            print('prev-news restore skipped: %s' % _ex, file=sys.stderr)
        shutil.rmtree(_prev_news, ignore_errors=True)
        print('news: %d page(s) restored from the previous build (no 404)' % _restored, file=sys.stderr)

    if PUBLISHED_SLUGS:
        # استمرار الصفحات المنشورة (main 18/12 05:10): أي صفحة موجودة في فهرس الموقع
        # ولم تُكتب في البناء ده تُعاد من الأرشيف، إلا لو اتسحبت صراحة أو بقت تحويل.
        # مفيش سقوط بالسكوت: السقوط كان بيحصل مرة واحدة فالصفحة تضيع للأبد.
        _arc_by_slug = {}
        for _r in (load_archive() or {}).values():
            _s0 = _r.get('slug') or ''
            if _s0 and _s0 not in _arc_by_slug:
                _arc_by_slug[_s0] = _r
        _redir_now = set()
        try:
            _rm3 = json.load(open(os.path.join(ROOT, 'content/redirects.json'), encoding='utf-8'))
            _redir_now |= {str(k).strip().strip('/') for k in (_rm3.get('links') or {})}
        except Exception:
            pass
        try:
            _al3 = _alias_map()
            if isinstance(_al3, dict):
                _redir_now |= {str(k).strip().strip('/') for k in _al3}
        except Exception:
            pass
        _revived = []
        for _s in list(PUBLISHED_SLUGS):
            if _s in WRITTEN or _s in UNPUBLISH or _s in _redir_now:
                continue
            _rec = _arc_by_slug.get(_s)
            if not _rec:
                continue
            try:
                _body3 = list(_rec.get('body') or [])
                if not _body3:
                    continue
                _dt3 = D.pub_dt(_rec.get('published_at')) or D.pub_dt(_rec.get('dt')) or NOW
                _real3 = bool(_parse_publication_time(_rec.get('published_at')))
                _it3 = {'id': _s, 'slug': _s, 'section': _rec.get('section') or 'akhbar',
                        'headline': _rec.get('headline') or '', 'standfirst': _rec.get('standfirst') or '',
                        'dt': _dt3, 'time_real': _real3, 'ed_body': _body3, 'body': _body3,
                        'body_chars': sum(len(x) for x in _body3), 'sources': [], 'src_all': [],
                        'src_blocks': [], 'video_id': _rec.get('video_id'), 'image': _rec.get('image') or '',
                        'kind': _rec.get('kind') or 'text', 'source_name': _rec.get('source_name') or '',
                        'source_url': _rec.get('source_url') or '', 'edited': True}
                # رقم واحد للـ«آخر تحديث» في الصفحة: الهيدر، ومش وقت بناء (main 26/12 15:00)
                _pnote3 = ''
                # (main 27/12 10:19) نفس القاعدة في مسار الإحياء: السطر = وقت بناءنا.
                # (main 27/12 10:47) مسار الإحياء زي كل مسار: وقت بناءنا، ومفيش «غير معلوم».
                _note3 = ('<p class="pnote">نُشرت هذه المادة في %s الساعة %s بتوقيت القاهرة. '
                          % (day(NOW), clock(NOW))
                          + _pnote3 + 'تجد سياسة التصحيح في '
                            '<a href="/corrections/">سجل التصحيحات</a>.</p>')
                _b3 = R.p_story(_it3, NOW, [], [], ar_tags(_it3), _note3)
                if _it3['kind'] != 'video' and _pbody_empty(_b3):
                    print('REVIVE SKIPPED (empty body) %s' % _s, file=sys.stderr)
                    continue
                write('news/%s/index.html' % _s, R.page(_it3['headline'] + ' | ' + R.SITE['agency'],
                      (_it3['standfirst'] or _it3['headline'])[:155], '/news/%s/' % _s, _b3, NOW,
                      sections, _it3['section'], article_jsonld(_it3), 'article',
                      _it3.get('image') or og_card(_it3), noindex=False,
                      source_url=(_it3.get('source_url') or '')))
                WRITTEN.add(_s)
                _revived.append(_s)
            except Exception as _ex:
                print('REVIVE FAILED %s: %r' % (_s, _ex), file=sys.stderr)
        if _revived:
            print('published pages revived from the archive: %d' % len(_revived), file=sys.stderr)
        state['published_set'] = dict(state.get('published_set') or {})
        state['published_set']['revived'] = len(_revived)
        state['published_set']['revived_slugs'] = _revived[:50]
        _miss = [_s for _s in PUBLISHED_SLUGS
                 if _s not in WRITTEN and _s not in UNPUBLISH and _s not in _redir_now]
        state['published_set'].update({'missing': len(_miss), 'missing_slugs': _miss[:20]})
        for _s in _miss:
            print('PAGE DROPPED %s (no archive record or empty body)' % _s, file=sys.stderr)
        if _miss:
            print('PUBLISHED BUT GONE: %d: %s' % (len(_miss), ', '.join(_miss[:10])), file=sys.stderr)
    for _sid, _rec in load_archive().items():
        _slug = _rec.get('slug')
        if _slug not in written:
            continue
        for _old in _rec.get('slugs_seen') or []:
            if _old and _slug and _old != _slug:
                write('news/%s/index.html' % _old, redirect_page(BASE + '/news/%s/' % _slug))

    try:
        _alias = _alias_map()
    except Exception:
        _alias = {}
    try:
        _ed = json.load(open(EDITORIAL, encoding='utf-8'))
        _ee = _ed.get('entries') if isinstance(_ed, dict) else _ed
        for _e in _ee or []:
            _o = _e.get('supersedes')
            if isinstance(_o, list):
                _o = _o[0] if _o else None
            if _o and _e.get('slug') and _o != _e.get('slug'):
                _alias[_o] = _e.get('slug')
    except Exception:
        pass
    _an = 0
    for _old, _new in (_alias or {}).items():
        if not _old or not _new or _old == _new:
            continue
        if _old in UNPUBLISH or _new in UNPUBLISH:
            continue
        if os.path.exists(os.path.join(DIST, 'news', _new, 'index.html')):
            write('news/%s/index.html' % _old, redirect_page(BASE + '/news/%s/' % _new))
            _an += 1
    if _an:
        print('slug aliases: %d' % _an)

    # السحب لازم يمسح الملف القديم (main 17:51): unpublish بيشيل الصفحة من القوائم
    # بس، وملفها اللي اتكتب في بناء سابق بيفضل مخدوم من docs. نمسحه قبل التحويلات.
    _up_del = 0
    _up_404 = []
    for _u in UNPUBLISH:
        _us = str(_u or '').strip().strip('/')
        if not _us.startswith('news/'):
            continue
        _f = os.path.join(DIST, _us, 'index.html')
        if os.path.exists(_f):
            try:
                os.remove(_f)
                _up_del += 1
            except Exception:
                pass
        _t = UNPUBLISH_TARGETS.get(_u) or UNPUBLISH_TARGETS.get('/' + _us + '/')
        if _t:
            _tu = _t if _t.startswith('http') else BASE + (_t if _t.startswith('/') else '/' + _t)
            write('%s/index.html' % _us, redirect_page(_tu))
        else:
            _up_404.append(_us)
    if _up_del:
        print('unpublish: removed %d stale page file(s) from docs' % _up_del)
    if _up_404:
        print('unpublish: %d withdrawn page(s) answer 404 (no redirect_to): %s'
              % (len(_up_404), ', '.join(_up_404)))

    # روابط شاركناها ولم يبق لها صفحة: تحويل إلى القسم، فلا يقع القارئ على لا شيء
    try:
        _rmap = json.load(open(os.path.join(ROOT, 'content/redirects.json'), encoding='utf-8'))
    except Exception:
        _rmap = {}
    _rn = 0
    for _old, _target in (_rmap.get('links') or {}).items():
        if not _old or not _target:
            continue
        # تحويل صريح يسبق السحب: الرابط المسحوب يوصل إلى الصفحة الصحيحة بدل 404
        # تحويل دمج (هدفه صفحة خبر) يحلّ محل الصفحة لو اتبنت في البناء ده (main 18/12 03:29):
        # الصفحتين بقوا صفحة واحدة، والتانية تخدم تحويلًا لا مقالًا كاملًا.
        _old_page = os.path.join(DIST, 'news', _old, 'index.html')
        if os.path.exists(_old_page):
            if not str(_target).startswith('/news/'):
                continue
            try:
                os.remove(_old_page)
            except Exception:
                continue
        _u = _target if _target.startswith('http') else BASE + _target
        write('news/%s/index.html' % _old, redirect_page(_u))
        _rn += 1
    if _rn:
        print('section redirects: %d' % _rn)

    # قاعدة عامة (main 17:28): أي سلاگ في الواير مبقاش له صفحة، والخبر نفسه منشور
    # بسلاگ تاني (نفس رابط المصدر) → تحويل تلقائي بدل 404. مش يدوي كل مرة.
    try:
        _by_url = {}
        for _it in items:
            _su = str(_it.get('source_url') or '').strip()
            _sl = str(_it.get('slug') or '').strip()
            if _su and _sl and os.path.exists(os.path.join(DIST, 'news', _sl, 'index.html')):
                _by_url.setdefault(_su, _sl)
        _auto = 0
        for _w in (state.get('wire') or []):
            _sl = str(_w.get('slug') or '').strip()
            _su = str(_w.get('url') or '').strip()
            if not _sl or not _su:
                continue
            if os.path.exists(os.path.join(DIST, 'news', _sl, 'index.html')):
                continue
            _tgt = _by_url.get(_su)
            if _tgt and _tgt != _sl:
                write('news/%s/index.html' % _sl, redirect_page(BASE + '/news/%s/' % _tgt))
                _auto += 1
        if _auto:
            print('wire auto-redirects: %d' % _auto)
    except Exception as _ex:
        print('wire auto-redirects skipped: %s' % _ex)

    # نفس الخبر بسلاگ تاني: صف ديسك بسلاج غير سلاج الواير كان بيخلي لينك الخبر القديم
    # يموت (main 18:12). التحويل بالعنوان لما رابط المصدر ما يطابقش.
    try:
        _by_head = {}
        for _it in list(items) + list(older):
            _h = str(_it.get('headline') or '').strip()
            _sl = str(_it.get('slug') or '').strip()
            if _h and _sl and os.path.exists(os.path.join(DIST, 'news', _sl, 'index.html')):
                _by_head.setdefault(_h, _sl)
        _arch_head = {}
        for _r in (load_archive() or {}).values():
            _sl = str(_r.get('slug') or '').strip()
            _h = str(_r.get('headline') or '').strip()
            if _sl and _h:
                _arch_head[_sl] = _h
        _moved = 0
        for _old in sorted(str(x) for x in (PUBLISHED_SLUGS or set())):
            if not _old or _old in UNPUBLISH:
                continue
            if os.path.exists(os.path.join(DIST, 'news', _old, 'index.html')):
                continue
            _h = _arch_head.get(_old) or ''
            _new = _by_head.get(_h) if _h else None
            if _new and _new != _old:
                write('news/%s/index.html' % _old, redirect_page(BASE + '/news/%s/' % _new))
                _moved += 1
        if _moved:
            print('headline redirects: %d old slug(s) go to the current page' % _moved, file=sys.stderr)
    except Exception as _ex:
        print('headline redirects skipped: %s' % _ex, file=sys.stderr)

    # سلَغ محرر مالوش صفحة: تحويل تلقائي ببصمة الواقعة (مكان + نوع حادث + كلمتين مشتركتين)،
    # نفس بصمة فلتر التكرار اللي طلعت صفر إيجابية كاذبة على ٢١٤٧ صف (main 20/12 14:25).
    # لو البصمة مش مطابقة: مفيش تحويل — الصف يتسجل في ed-missing.log وينتظر قرار بشري.
    try:
        _pub_items = [it for it in items
                      if os.path.exists(os.path.join(DIST, 'news', str(it.get('slug') or ''), 'index.html'))]
        _ed_auto = []
        # (main 2/1 08:05) الدمج ما يحصلش على صفحة ليها متن ومتنها مختلف: خبرين بيتكلموا
        # عن نفس الحدث بعنوانين متشابهين لسه خبرين لو لكل واحد متن معتبر مختلف.
        _arch_body = {}
        try:
            for _r0 in (load_archive() or {}).values():
                if isinstance(_r0, dict) and _r0.get('slug'):
                    _arch_body[str(_r0['slug'])] = _r0.get('body') or []
        except Exception:
            _arch_body = {}
        _no_merge = 0
        for _e in (ED_MERGED.get('entries') or []):
            _old = str((_e or {}).get('slug') or '').strip()
            if not _old or os.path.exists(os.path.join(DIST, 'news', _old, 'index.html')):
                continue
            _h = str((_e or {}).get('headline') or (_e or {}).get('title') or '')
            _sig = _ev_sig(_h)
            _w = _ev_norm_set(_h)
            _w_old = _ev_words(_h)
            for _it in _pub_items:
                _ih = str(_it.get('headline') or '')
                _match = False
                if _sig and _ev_sig(_ih) == _sig and len(_w & _ev_norm_set(_ih)) >= 2:
                    _match = True
                    _why = '%s + %s' % (_sig[0], _sig[1])
                elif _ev_dup(_w_old, _ev_words(_ih)):
                    # نفس العنوان تقريبًا (٣ كلمات مشتركة و٦٠٪ على الأقل) — للأخبار المصرية
                    # اللي مالهاش مكان أجنبي في البصمة
                    _match = True
                    _why = 'title-overlap'
                if not _match:
                    continue
                _new = str(_it.get('slug') or '').strip()
                if not _new or _new == _old:
                    continue
                # متن قديم معتبر ومتن تاني معتبر ومختلفين: مش خبر واحد — مفيش تحويل.
                _ob = _arch_body.get(_old) or []
                _tb = _it.get('body') or []
                if len(_ob) >= 5 and len(_tb) >= 5:
                    _o0 = str(_ob[0])[:120]
                    _t0 = str(_tb[0])[:120]
                    if _o0 and _t0 and _o0 != _t0:
                        _no_merge += 1
                        print('step note: no merge %s -> %s (both pages carry their own body: %d / %d paragraphs)'
                              % (_old[-24:], _new[-24:], len(_ob), len(_tb)), file=sys.stderr)
                        continue
                write('news/%s/index.html' % _old, redirect_page(BASE + '/news/%s/' % _new))
                _ed_auto.append('%s | %s | %s | %s' % (iso(NOW), _old, _new, _why))
                break
        print('edition merge guard: %d row(s) kept their own page (both bodies substantial and different)'
              % _no_merge, file=sys.stderr)
        if _ed_auto:
            with open(os.path.join(DIST, 'auto-redirects.log'), 'a', encoding='utf-8') as _af:
                for _l in _ed_auto:
                    _af.write(_l + '\n')
            print('edition auto-redirects: %d' % len(_ed_auto), file=sys.stderr)
    except Exception as _ex:
        print('edition auto-redirects skipped: %s' % _ex, file=sys.stderr)


    # حارس التعارض: أي ملف منشور فيه علامات تعارض جيت يتشال فورًا، والبناء يفشل لو فضل واحد
    try:
        _bad = []
        for _root, _dirs, _files in os.walk(DIST):
            for _n in _files:
                if not (_n.endswith('.html') or _n.endswith('.json')):
                    continue
                _fp = os.path.join(_root, _n)
                try:
                    _txt = open(_fp, encoding='utf-8', errors='replace').read()
                except Exception:
                    continue
                if '<<<<<<<' in _txt or '>>>>>>>' in _txt:
                    _bad.append(_fp)
                    try:
                        os.remove(_fp)
                    except Exception:
                        pass
        if _bad:
            print('CONFLICT MARKERS removed from %d file(s): %s'
                  % (len(_bad), ', '.join(os.path.relpath(x, DIST) for x in _bad[:10])), file=sys.stderr)
        _left = []
        for _root, _dirs, _files in os.walk(DIST):
            for _n in _files:
                if not (_n.endswith('.html') or _n.endswith('.json')):
                    continue
                _fp = os.path.join(_root, _n)
                try:
                    _txt = open(_fp, encoding='utf-8', errors='replace').read()
                except Exception:
                    continue
                if '<<<<<<<' in _txt or '>>>>>>>' in _txt:
                    _left.append(_fp)
        if _left:
            print('REFUSING TO PUBLISH: conflict markers still present in %d file(s)' % len(_left), file=sys.stderr)
            sys.exit(1)
    except SystemExit:
        raise
    except Exception as _ex:
        print('conflict guard skipped: %s' % _ex, file=sys.stderr)

    emit_store_redirects()
    check_store_redirects()
    write_redirects_file()

    if _before_pages:
        _stale = [d for d in sorted(_before_pages)
                  if os.path.exists(os.path.join(_news_dir, d, 'index.html'))
                  and os.path.getmtime(os.path.join(_news_dir, d, 'index.html')) < _T0
                  and ('news/' + d) not in UNPUBLISH]
        if _stale:
            print('news: %d page(s) kept from an earlier build (not written now, no 404): %s'
                  % (len(_stale), ', '.join(_stale[:6])))

    # (main 1/1 16:13 / 16:17) التنطيف فلتر مش كنس: التحويل الشرعي بيفضل، والكذب بيتشال.
    # معايير الحذف: الهدف ملفه مش موجود، أو الهدف صفحة تحويل تانية (سلسلة)،
    # أو عنوان الصفحة الهدف ما بيشاركش ولا كلمة مع عنوان السلَغ المسجل. اللي ماينفش الحكم عليه بيفضل.
    _stub_gone = []
    _stub_kept = 0
    _stub_unk = 0
    try:
        _head_of = {}
        for _r in (load_archive() or {}).values():
            _rs = str((_r or {}).get('slug') or '').strip()
            _rh = str((_r or {}).get('headline') or '').strip()
            if _rs and _rh:
                _head_of.setdefault(_rs, _rh)

        def _toks_ar(x):
            _x = re.sub(r'[\u064B-\u0652\u0670\u0640]', '', str(x or ''))
            _x = re.sub(r'[\u0622\u0623\u0625\u0627]', '\u0627', _x)
            _x = re.sub(r'\u0649', '\u064a', _x)
            return {t for t in re.split(r'[^\u0621-\u064A0-9A-Za-z]+', _x) if len(t) >= 3}

        for _d in sorted(_before_pages or set()):
            _fp = os.path.join(_news_dir, _d, 'index.html')
            if not os.path.exists(_fp):
                continue
            if os.path.getmtime(_fp) >= _T0:
                continue
            if ('news/' + _d) in UNPUBLISH:
                continue
            try:
                _txt = open(_fp, encoding='utf-8', errors='replace').read()
            except Exception:
                continue
            if 'http-equiv="refresh"' not in _txt:
                continue
            if '<article' in _txt:
                continue
            _m = re.search(r'content="0;url=([^"]+)"', _txt)
            _tgt = (_m.group(1) or '').strip() if _m else ''
            _rel = _tgt[len(BASE):] if _tgt.startswith(BASE) else _tgt
            _tf = os.path.join(DIST, _rel.strip('/'), 'index.html') if _rel.startswith('/') else ''
            _why = ''
            if not _tf or not os.path.exists(_tf):
                _why = 'target missing'
            else:
                try:
                    _tt = open(_tf, encoding='utf-8', errors='replace').read()
                except Exception:
                    _tt = ''
                if 'http-equiv="refresh"' in _tt or '<article' not in _tt:
                    _why = 'target is a stub'
                else:
                    _h1 = re.search(r'<h1[^>]*>([\s\S]*?)</h1>', _tt)
                    _hnew = re.sub(r'<[^>]+>', '', _h1.group(1)) if _h1 else ''
                    _hold = _head_of.get(_d) or ''
                    if not _hold or not _hnew:
                        _stub_unk += 1
                        continue
                    if _toks_ar(_hold) & _toks_ar(_hnew):
                        _stub_kept += 1
                        continue
                    _why = 'target headline unrelated'
            try:
                os.remove(_fp)
                _stub_gone.append('%s (%s)' % (_d, _why))
            except Exception:
                pass
        print('redirect stubs: kept %d (target matches) \u00b7 removed %d (target missing or unrelated)'
              ' \u00b7 unjudged %d (no recorded headline)%s'
              % (_stub_kept, len(_stub_gone), _stub_unk,
                 (' \u00b7 ' + '; '.join(_stub_gone[:6])) if _stub_gone else ''), file=sys.stderr)
    except Exception as _ex:
        print('redirect stub filter skipped: %r' % (_ex,), file=sys.stderr)

    _check_ads()

    # صفحات ثابتة
    for key, path in (('about', '/about/'), ('standards', '/standards/'), ('contact', '/contact/'),
                      ('privacy', '/privacy/')):
        p = pages[key]
        html_body = ''.join(p['html']).replace('{{BUILT}}', day(NOW))
        pb = (f'<div class="page"><div class="kicker">{e(p["kicker"])}</div><h1>{e(p["title"])}</h1>'
              f'<p class="lede-p">{e(p["lede"])}</p>{html_body}</div>')
        write(path.strip('/') + '/index.html',
              R.page(p['title'] + ' | ' + R.SITE['agency'], p['lede'][:155], path, pb, NOW, sections, '', org_jsonld() if key == 'about' else ''))
    c = pages['corrections']
    def _corr(i):
        # رابط فاضي تحت التصحيح بيبان كأنه عطل — السطر بلا رابط ما بيرسمش سطر رابط (main 20/12 23:51)
        lnk = str(i.get('link') or '').strip()
        lab = str(i.get('linkLabel') or '').strip()
        tail = ('<a href="%s" rel="noopener" target="_blank">%s</a>' % (e(lnk), e(lab or lnk))) if lnk else ''
        return ('<article><div class="when">%s</div><h3>%s</h3><p>%s</p>%s</article>'
                % (e(i['when']), e(i['title']), e(i['body']), tail))
    logs = ''.join(_corr(i) for i in c['items'])
    cb = (f'<div class="page"><div class="kicker">{e(c["kicker"])}</div><h1>{e(c["title"])}</h1>'
          f'<p class="lede-p">{e(c["lede"])}</p><div class="callout">{c["policy"]}</div>'
          f'<div class="log">{logs}</div></div>')
    write('corrections/index.html', R.page(c['title'] + ' | ' + R.SITE['agency'], c['lede'][:155], '/corrections/', cb, NOW, sections, ''))

    # 404
    nf = '<div class="page"><div class="kicker">خطأ ٤٠٤</div><h1>الصفحة غير موجودة</h1><p class="lede-p">الرابط الذي فتحته لا يطابق أي مادة منشورة. ربما تغيّر عنوان المادة أو حُذفت.</p><p><a href="/">العودة إلى الصفحة الرئيسية</a></p></div>'
    write('404.html', R.page('الصفحة غير موجودة | ' + R.SITE['agency'], 'الرابط غير موجود.', '/404.html', nf, NOW, sections, '', noindex=True))

    # feed.xml
    def rfc(dt):
        return dt.astimezone(datetime.timezone.utc).strftime('%a, %d %b %Y %H:%M:%S +0000')
    ents = ''.join(
        f'<item><title>{e(i["headline"])}</title><link>{BASE}/news/{i["slug"]}/</link>'
        f'<guid isPermaLink="true">{BASE}/news/{i["slug"]}/</guid>'
        + (f'<pubDate>{rfc(i["dt"])}</pubDate>' if i.get('time_real') else '')
        +
        f'<category>{e(SEC_NAME[i["section"]])}</category><description>{e(i["standfirst"])}</description></item>'
        for i in [x for x in items if x.get('edited')][:40])
    write('feed.xml', f'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>
<title>{e(R.SITE["agency"])}</title><link>{BASE}/</link><description>{e(R.SITE["desc"])}</description>
<language>ar</language><lastBuildDate>{rfc(NOW)}</lastBuildDate>
<atom:link href="{BASE}/feed.xml" rel="self" type="application/rss+xml"/>{ents}</channel></rss>''')

    # فيد لكل قسم (main 20/12 18:15): الرئيسية ليها فيد والأقسام لأ، والمُجمِّعات والمواقع
    # اللي بتتابع مجال واحد محتاجة فيد للقسم. نفس القالب، بمواد القسم اللي ليها صفحة بس
    # (عشان ما نبعتش لينك بيوصل ٤٠٤)، وبحد ٤٠ مادة زي الرئيسية.
    def _feed_ok(x):
        if not x.get('slug'):
            return False
        if not EDITORIAL_ONLY:
            return True
        if x.get('edited') or x.get('kind') == 'video':
            return True
        return (x.get('slug') or '') in PUBLISHED_SLUGS

    _feeds = 0
    for _fsec, _flist in sections.items():
        _fi = [x for x in _flist if _feed_ok(x)][:40]
        if not _fi:
            continue
        _fents = ''.join(
            f'<item><title>{e(i["headline"])}</title><link>{BASE}/news/{i["slug"]}/</link>'
            f'<guid isPermaLink="true">{BASE}/news/{i["slug"]}/</guid>'
            + (f'<pubDate>{rfc(i["dt"])}</pubDate>' if i.get('time_real') else '')
            + f'<category>{e(SEC_NAME.get(i["section"]) or i["section"])}</category>'
            f'<description>{e(i["standfirst"])}</description></item>'
            for i in _fi)
        write('section/%s/feed.xml' % _fsec, f'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>
<title>{e(R.SITE["agency"])} — {e(SEC_NAME.get(_fsec) or _fsec)}</title><link>{BASE}/section/{_fsec}/</link>
<description>{e(R.SITE["desc"])}</description>
<language>ar</language><lastBuildDate>{rfc(NOW)}</lastBuildDate>
<atom:link href="{BASE}/section/{_fsec}/feed.xml" rel="self" type="application/rss+xml"/>{_fents}</channel></rss>''')
        _feeds += 1
    if _feeds:
        print('section feeds: %d' % _feeds, file=sys.stderr)

    # رخصة CC تُعرض لاتينية كما تُكتب (main 21/12 12:01): «CC BY-SA 3.0» مش ٣.٠.
    try:
        _ar2lat = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')
        _lic_n = 0
        _lic_scan = 0
        for _lp in glob.glob(os.path.join(DIST, '**', '*.html'), recursive=True):
            _lic_scan += 1
            try:
                _lt = open(_lp, encoding='utf-8').read()
            except OSError:
                continue
            if 'CC' not in _lt:
                continue
            _lt2 = re.sub(r'(CC[ -]BY[ -]SA?)\s*([٠-٩][٠-٩.]*)',
                          lambda m: m.group(1) + ' ' + m.group(2).translate(_ar2lat), _lt)
            if 'CC' in _lt2:
                _lt2 = re.sub(r'(licenses/by[ -]?[a-z]*/)([٠-٩][٠-٩.]*)',
                              lambda m: m.group(1) + m.group(2).translate(_ar2lat), _lt2)
            _lt2 = re.sub(r'(\([^()]*/[^()]*\))',
                          lambda m: m.group(1).translate(_ar2lat), _lt2)
            _lt2 = re.sub(r'(href="[^"]*")',
                          lambda m: m.group(1).translate(_ar2lat), _lt2)
            if _lt2 != _lt:
                open(_lp, 'w', encoding='utf-8').write(_lt2)
                _lic_n += 1
        try:
            with open(os.path.join(DIST, 'license-pass.json'), 'w', encoding='utf-8') as _lf:
                _lf.write(json.dumps({'scanned': _lic_scan, 'fixed': _lic_n}, ensure_ascii=False))
        except OSError:
            pass
        if _lic_n:
            print('license digits latin: %d page(s)' % _lic_n, file=sys.stderr)
    except Exception as _lex:
        print('license digits pass skipped: %r' % (_lex,), file=sys.stderr)

    # sitemap + robots
    # lastmod حقيقي مش وقت البناء (main 20/12 11:14): ٦٣ رابط كانوا بيقولوا لجوجل
    # «اتغيرنا» كل بناء، فحصة الزحف بتتصرف على صفحات ترقيم مالهاش قيمة.
    _all_dt = [_it.get('dt') for _it in (items + older) if _it.get('dt')]
    _newest_all = max(_all_dt) if _all_dt else NOW
    _sec_newest = {}
    for _it in (items + older):
        _sx = _it.get('section')
        _dx = _it.get('dt')
        if _sx and _dx and (_sx not in _sec_newest or _dx > _sec_newest[_sx]):
            _sec_newest[_sx] = _dx
    urls = [('/', _newest_all, 'hourly', '1.0'), ('/urgent/', _newest_all, 'hourly', '0.9')]
    urls += [('/live/', _newest_all, 'hourly', '0.7')]
    # (main 30/12 09:47) صفحة المباريات بتتولّد كل بناء من content/fixtures.json وبتتحدّث
    # يوميًا — بتتضاف للسايت ماب، وآخر تعديل ليها تاريخ الملف نفسه مش وقت البناء.
    _fxg_dt = None
    try:
        _fxg = json.load(open(os.path.join(ROOT, 'content/fixtures.json'), encoding='utf-8')).get('generated_at')
        if _fxg:
            _fxg_dt = datetime.datetime.fromisoformat(str(_fxg).replace('Z', '+00:00'))
            if _fxg_dt.tzinfo is None:
                _fxg_dt = _fxg_dt.replace(tzinfo=D.TZ)
    except Exception as _fxe:
        print('match sitemap date: %r' % (_fxe,), file=sys.stderr)
    urls += [('/match/', _fxg_dt or _newest_all, 'daily', '0.8')]
    try:
        import json as _j
        _lv = _j.load(open(os.path.join(ROOT, 'content/live.json'), encoding='utf-8'))
        urls += [('/live/%s/' % _m['id'], _newest_all, 'hourly', '0.6')
                 for _m in (_lv.get('matches') or []) if _m.get('live') and _m.get('id')]
        # صفحات الماتشات الكبيرة /match/<id>/ في السايت ماب (main 21/12 13:58)
        try:
            _gdir2 = os.path.join(ROOT, 'gen')
            if _gdir2 not in sys.path:
                sys.path.insert(0, _gdir2)
            import live as _LIVEX
            _bids = []
            try:
                with open(os.path.join(DIST, 'live-big.json'), encoding='utf-8') as _bf:
                    _bids = [str(_x) for _x in (json.load(_bf).get('ids') or [])]
            except Exception:
                _bids = []
            if not _bids:
                _bids = [str(_m['id']) for _m in _LIVEX.pick_big(_lv.get('matches') or [], 10) if _m.get('id')]
            urls += [('/match/%s/' % _bid, _newest_all, 'daily', '0.6') for _bid in _bids]
        except Exception as _exc2:
            print('match sitemap failed: %r' % (_exc2,), file=sys.stderr)
    except Exception:
        pass
    urls += [('/section/%s/' % s, _sec_newest.get(s, _newest_all), 'hourly', '0.8') for s in sections]
    # صفحات الترقيم: آخر تعديل حقيقي = أحدث خبر على الصفحة نفسها (main 20/12 11:14).
    for _ss, _sn in (globals().get('SEC_PAGES') or {}).items():
        _ssl = sections.get(_ss) or []
        for _pn in range(2, int(_sn) + 1):
            _pgd = [x.get('dt') for x in _ssl[(_pn - 1) * PER:_pn * PER] if x.get('dt')]
            urls.append(('/section/%s/page/%d/' % (_ss, _pn), max(_pgd) if _pgd else _newest_all, 'daily', '0.5'))
    _su = {}
    for _it in items + older:
        if (_it.get('edited') or _it.get('kind') == 'video') and _it['slug'] not in _su:
            _su[_it['slug']] = _it
    def _is_redir_stub(_sl):
        # أي صفحة تحويلة (meta-refresh + noindex) ما تبقاش في السايت ماب (main 21/12 00:44)
        try:
            with open(os.path.join(DIST, 'news', _sl, 'index.html'), encoding='utf-8') as _fh:
                return 'http-equiv="refresh"' in _fh.read(800)
        except Exception:
            return False
    # lastmod = وقت النشر الحقيقي (main 28/12 15:35). لو الوقت مش معروف، None
    # والحقل يتشال من الخريطة بدل ما يعلن وقت البناء كأنه تعديل.
    # (main 28/12 17:21) lastmod = أول ظهور للصفحة عندنا، لأن ده اللي الصفحة نفسها
    # بتقوله. القيمة القديمة كانت وقت المصدر، ولما المصدر مالهوش وقت كان الحقل
    # بيقع على وقت البناء — فخبر من ١٥ ديسمبر بيعلن نفسه جديد كل بناء في خريطة الأخبار.
    _LM_BUILD = [0]

    def _lm_time(_it):
        # (main 28/12 17:22) نفس سلسلة الصفحة بالحرف (`_pub_mod`): dt → أول ظهور →
        # وقت الطبعة. `published_at` مش مستخدم هنا لأنه بيقع على وقت البناء لما
        # المصدر مالهوش وقت — وده اللي كان بيخلّي خبر ١٥ ديسمبر يقول «اتعدّل النهاردة».
        _sl9 = _it.get('slug') or ''
        _t9 = None
        if _it.get('time_real') is not False:
            _t9 = _parse_publication_time(_it.get('dt') or _it.get('dt_src'))
        # وقت البناء مش وقت نشر (main 28/12 17:44): خطوة لاحقة بتحط dt = NOW
        # للصفوف اللي ملهاش وقت، فالخريطة كانت بتاخده وتعلن خبر ١٥ ديسمبر جديدًا.
        if _t9 is not None:
            try:
                _age9 = abs((NOW - _t9.astimezone(NOW.tzinfo)).total_seconds())
            except Exception:
                _age9 = 10 ** 9
            if _age9 < 900:
                _LM_BUILD[0] += 1
                _t9 = None
        if _t9 is None:
            try:
                _t9 = _parse_publication_time(first_seen_cached(_sl9))
            except Exception:
                _t9 = None
        if _t9 is None:
            try:
                _t9 = _parse_publication_time(_edition_published(_sl9))
            except Exception:
                _t9 = None
        return _t9
    urls += [('/news/%s/' % _it['slug'], _lm_time(_it), 'daily', '0.7')
             for _it in _su.values()
             if _it['slug'] not in _redir_slugs and not _is_redir_stub(_it['slug'])]
    print('sitemap: %d news url(s) carried a build-time date and were re-dated from the page record'
          % _LM_BUILD[0], file=sys.stderr)
    # الصفحات الثابتة: تاريخ ثابت يتحدّث لما نصّها يتغيّر، مش وقت البناء.
    # (docs بيتكتب كل بناء، فتاريخ الكوميت بتاعه = وقت البناء عمليًا.)
    _static_dt = datetime.datetime(2026, 12, 16, tzinfo=D.TZ)
    urls += [('/about/', _static_dt, 'monthly', '0.5'),
             ('/standards/', _static_dt, 'monthly', '0.5'),
             ('/corrections/', _static_dt, 'weekly', '0.5'), ('/contact/', _static_dt, 'monthly', '0.4')]
    def _lastmod(dt):
        # lastmod with the time, not just the date: Google uses it for crawl scheduling
        # (main 30/12 10:05) التاريخ ممكن يوصل نص ISO مش datetime — ده اللي وقّع البناء
        # كله بـ'str' object has no attribute 'tzinfo'. التحويل هنا، والنص الغلط يرجع None
        # بدل ما يوقف الموقع: الغياب أخف من بناء أحمر.
        if dt is None:
            return None
        if isinstance(dt, str):
            _s0 = dt.strip()
            if not _s0:
                return None
            try:
                dt = datetime.datetime.fromisoformat(_s0.replace('Z', '+00:00'))
            except ValueError:
                return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=D.TZ)
        return dt.astimezone(D.TZ).isoformat(timespec='seconds')

    def _lmt(dt):
        # الحقل نفسه: فاضي = ما نكتبوش خالص (main 28/12 15:35)
        _v = _lastmod(dt)
        return '<lastmod>%s</lastmod>' % _v if _v else ''
    # السحب في الآخر خالص، والحذف نفسه بقى خطوة الووركفلو بس (main 21/12 02:33).
    # اللي بيفضل هنا حاجتين الووركفلو مش بيعملهم: صفحات التحويل (الووركفلو بيتخطى
    # أي صف فيه redirect_to)، وسطر السجل اللي خطوة الاسترجاع الأخيرة بتقارن بيه.
    for _us in sorted(UNPUBLISH):
        _tgt = str(UNPUBLISH_TARGETS.get(_us) or '').strip()
        if _tgt:
            _url = _tgt if _tgt.startswith('http') else BASE + '/' + _tgt.strip('/') + '/'
            try:
                _udir = os.path.join(DIST, 'news', _us)
                os.makedirs(_udir, exist_ok=True)
                with open(os.path.join(_udir, 'index.html'), 'w', encoding='utf-8') as _fh:
                    _fh.write(redirect_page(_url))
            except OSError as _exc:
                print('unpublish redirect failed %s: %r' % (_us, _exc), file=sys.stderr)
        else:
            record_deleted('news/%s/index.html' % _us, 'unpublish')
    write_deleted_list()  # بعد الحذف: خطوة الاسترجاع في النشر بتحترم _deleted.txt (main 21/12 02:24)
    # كل <loc> لازم يكون له ملف فعلي على القرص (main 21/12 00:45) — 404 ما يبقاش في السايت ماب
    def _has_file(_p):
        _rel = str(_p or '').strip('/')
        _f = os.path.join(DIST, _rel, 'index.html') if _rel else os.path.join(DIST, 'index.html')
        return os.path.exists(_f)
    _before_n = len(urls)
    # (main 1/1 14:37) الرقم لوحده مش دليل: «اتشال ٢٣» مش بيقول أي ٢٣، واللي اتشال
    # غلط مش بيبان. السطر بيسمّي اللي اتشال، والأول ٤٠ بس عشان اللوج يفضل مقروء.
    _dropped = [_p for (_p, _d, _c, _pr) in urls if not _has_file(_p)]
    urls = [(_p, _d, _c, _pr) for (_p, _d, _c, _pr) in urls if _has_file(_p)]
    if len(urls) != _before_n:
        print('sitemap: dropped %d url(s) with no file: %s'
              % (_before_n - len(urls), ', '.join(_dropped[:40])), file=sys.stderr)
    # كل صفحة أخبار موجودة على القرص لازم تكون في السايت ماب (main 22/12 2:39): صفحة
    # منشورة ومش معلنة = محتوى مستني جوجل يلاقيه لوحده. الاستثناءات بس: المسحوبة،
    # وصفحات التحويل (noindex)، وأي مسار مش صفحة خبر.
    _sm_paths = {_p for (_p, _d, _c, _pr) in urls}
    _fsm = load_first_seen()
    _added = 0
    try:
        _ndirs = sorted(os.listdir(os.path.join(DIST, 'news')))
    except OSError:
        _ndirs = []
    for _d2 in _ndirs:
        _p2 = '/news/%s/' % _d2
        if _p2 in _sm_paths or _d2 in UNPUBLISH:
            continue
        _f2 = os.path.join(DIST, 'news', _d2, 'index.html')
        if not os.path.isfile(_f2):
            continue
        try:
            with open(_f2, encoding='utf-8') as _fh2:
                if 'http-equiv="refresh"' in _fh2.read(800):
                    continue
        except OSError:
            continue
        _d3 = None
        try:
            _fs = str(_fsm.get(_d2) or '')
            if _fs:
                _d3 = datetime.datetime.fromisoformat(_fs)
        except ValueError:
            _d3 = None
        # (main 28/12 18:20) ملف الصفحة بيتكتب من جديد في كل بناء، فـmtime بتاعه
        # = وقت البناء. كان آخر ملاذ هنا، وده اللي كان بيخلي صفحات ١٥-١٨ ديسمبر
        # تعلن نفسها جديدة في خريطة الأخبار كل بناء. الترتيب: أول ظهور → وقت الطبعة،
        # ومفيش mtime خالص. مفيش تاريخ = مفيش lastmod.
        if _d3 is None:
            try:
                _d3 = _parse_publication_time(_edition_published(_d2))
            except Exception:
                _d3 = None
        urls.append((_p2, _d3, 'daily', '0.6'))
        _sm_paths.add(_p2)
        _added += 1
    # (main 1/1 14:00) صفحات الماتشات محتوى حقيقي بنتايج وهدّافين، ومكانش ولا واحدة
    # منها في الخريطة: موجودة ومخفية عن جوجل. الفهرس وكل ماتش بيدخلوا، حتى اللي
    # لسه بلا نتيجة — الخريطة إعلان للزاحف، مش قايمة اللي القارئ بيشوفه.
    try:
        _ldirs = sorted(os.listdir(os.path.join(DIST, 'live')))
    except OSError:
        _ldirs = []
    if os.path.isfile(os.path.join(DIST, 'live', 'index.html')):
        urls.append(('/live/', None, 'daily', '0.7'))
        _sm_paths.add('/live/')
    for _l3 in _ldirs:
        _p3 = '/live/%s/' % _l3
        if _p3 in _sm_paths:
            continue
        if not os.path.isfile(os.path.join(DIST, 'live', _l3, 'index.html')):
            continue
        urls.append((_p3, None, 'daily', '0.5'))
        _sm_paths.add(_p3)

    # «missing» بيعدّ الصفحات الحقيقية بس: المسحوبة وصفحات التحويل مستثناة بقاعدة،
    # فعدّها كناقصة كان بيطلع ١١٢ ويوهم إن فيه شغل مهدور (main 22/12 3:06).
    _news_disk = 0
    _excluded = 0
    for _x2 in _ndirs:
        _f3 = os.path.join(DIST, 'news', _x2, 'index.html')
        if not os.path.isfile(_f3):
            continue
        _news_disk += 1
        if _x2 in UNPUBLISH:
            _excluded += 1
            continue
        try:
            with open(_f3, encoding='utf-8') as _fh3:
                if 'http-equiv="refresh"' in _fh3.read(800):
                    _excluded += 1
        except OSError:
            pass
    _news_sm = len([1 for (_p3, _d4, _c4, _p4) in urls if _p3.startswith('/news/')])
    print('sitemap: %d news pages on disk / %d in sitemap / %d missing (%d added this build, %d excluded)'
          % (_news_disk, _news_sm, max(0, _news_disk - _news_sm - _excluded), _added, _excluded),
          file=sys.stderr)
    # main 24/12 20:53: سلَغ فيه حروف عربي (واحد من ٢٥١٢) كان بيطلع في الخريطة كـURL
    # غير ASCII، فأدوات الفحص بتفشل عليه وتحسبه ميت وهو شغال. الصفحة ما تتغيّرش —
    # الـURL اللي اتنشر يفضل زي ما هو — والخريطة تعلن صيغة percent-encoded صالحة.
    _NONASCII = [0]

    def _loc(p):
        u = BASE + p
        if all(ord(ch) < 128 for ch in u):
            return u
        _NONASCII[0] += 1
        return urllib.parse.quote(u, safe=':/')

    sm = ''.join(f'<url><loc>{_loc(p)}</loc>{_lmt(d)}<changefreq>{c}</changefreq><priority>{pr}</priority></url>'
                 for p, d, c, pr in urls)
    write('sitemap.xml', f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{sm}</urlset>')
    # (main 27/12 10:47) تمريرة الصفحات المجمّدة: أي صفحة خبر على القرص ما اتبنتش في
    # التشغيلة دي (خبر خرج من الواير وصفوف المكتب) بتفضل بنصّها القديم، وسطر نشرها يفضل
    # بالشكل القديم. التمريرة بتصلّح السطر بس، وبوقت الصفحة هي (بصمة آخر بناء ليها) —
    # مش وقت التمريرة: كتابة NOW هنا بتقول للقارئ إن الصفحة اتجددت وهي ما اتجددتش.
    # idempotent: السطر المظبوط بيتساب زي ما هو، فتشغيلها مرتين ما بيغيّرش حاجة.
    # وبتمسح من الـsitemap صفحات التحويل (noindex) والصفحات المسحوبة بقرار المحرر.
    try:
        _RET = {}
        try:
            with open(os.path.join(ROOT, 'content/retired.json'), encoding='utf-8') as _rh:
                for _r in (json.load(_rh).get('slugs') or []):
                    _rs = str((_r or {}).get('slug') if isinstance(_r, dict) else _r or '').strip()
                    if _rs:
                        _RET[_rs] = str((_r or {}).get('reason') or '') if isinstance(_r, dict) else ''
        except (OSError, ValueError):
            _RET = {}
        # (main 2/1 07:50) الصفحات اللي اترفضت تحويلتها بتتقفل هنا كمان: noindex وخروج
        # من الـsitemap، وإلا تفضل نص خبر على عنوان خبر تاني للأبد.
        for _rs2 in REDIRECT_REFUSED:
            _RET.setdefault(_rs2, 'redirect refused')
        _st = {'pages': 0, 'fixed': 0, 'ok': 0, 'skipped': 0, 'stubs': 0, 'retired': 0}
        _smpath = os.path.join(DIST, 'sitemap.xml')
        try:
            with open(_smpath, encoding='utf-8') as _fh:
                _smtxt = _fh.read()
        except OSError:
            _smtxt = None
        _drop = []
        try:
            _ndirs = sorted(os.listdir(os.path.join(DIST, 'news')))
        except OSError:
            _ndirs = []
        for _sd in _ndirs:
            _sf = os.path.join(DIST, 'news', _sd, 'index.html')
            if not os.path.isfile(_sf):
                continue
            try:
                with open(_sf, encoding='utf-8') as _fh:
                    _sh = _fh.read()
            except OSError:
                continue
            # (main 27/12 11:11) الفحص بعد الكتابة والتسجيل، وقبل شرط WRITTEN: الصفحة
            # اللي بتتكتب كـredirect أو بتتسحب في نفس البناء بتتسجل في WRITTEN، وكان
            # الشرط بيعدّيها فبتفضل في الـsitemap. الشرط بيتخطى سطر النشر بس، مش الفحص.
            if _sd in _RET:
                _drop.append('/news/%s/' % _sd)
                if 'content="noindex' not in _sh:
                    _sh2 = re.sub(r'<meta name="robots" content="[^"]*">',
                                  '<meta name="robots" content="noindex,follow">', _sh, count=1)
                    if _sh2 == _sh:
                        _sh2 = _sh.replace('<meta charset="utf-8">',
                                           '<meta charset="utf-8"><meta name="robots" content="noindex,follow">', 1)
                    try:
                        with open(_sf, 'w', encoding='utf-8') as _fh:
                            _fh.write(_sh2)
                        _st['retired'] += 1
                    except OSError as _exc:
                        print('retired noindex failed %s: %r' % (_sd, _exc), file=sys.stderr)
                continue
            if 'http-equiv="refresh"' in _sh[:800]:
                _st['stubs'] += 1
                _drop.append('/news/%s/' % _sd)
                continue
            if _sd in WRITTEN:
                continue
            _st['pages'] += 1
            _pm = re.search(r'<p class="pnote">(.*?)</p>', _sh, re.S)
            if not _pm:
                _st['skipped'] += 1
                continue
            _pt = _pm.group(1)
            if (_pt.startswith('نُشرت هذه المادة في ')
                    and 'وقت النشر' not in _pt and 'أول نشر لنا' not in _pt):
                _st['ok'] += 1
                continue
            _tm = re.search(r'<time[^>]*datetime="([^"]+)"', _sh)
            _sdt = None
            if _tm:
                try:
                    _sdt = datetime.datetime.fromisoformat(_tm.group(1))
                except ValueError:
                    _sdt = None
            if _sdt is None:
                _st['skipped'] += 1
                continue
            _tail = 'تجد سياسة التصحيح في <a href="/corrections/">سجل التصحيحات</a>.'
            _cut = _pt.find('تجد سياسة التصحيح')
            if _cut > 0:
                _tail = _pt[_cut:]
            _newp = ('<p class="pnote">نُشرت هذه المادة في %s الساعة %s بتوقيت القاهرة. %s</p>'
                     % (day(_sdt), clock(_sdt), _tail))
            try:
                with open(_sf, 'w', encoding='utf-8') as _fh:
                    _fh.write(_sh.replace(_pm.group(0), _newp, 1))
                _st['fixed'] += 1
            except OSError as _exc:
                print('stale note rewrite failed %s: %r' % (_sd, _exc), file=sys.stderr)
        _n0 = _n1 = -1
        _nfound = -1
        if _drop and _smtxt:
            _n0 = _smtxt.count('<url>')
            # (main 27/12 11:39) كم واحدة من قائمة الشيل موجودة في الملف فعلًا؟ الفرق بين
            # «القائمة فيها ١٤١» و«الملف نزل ٥» لازم يبان في السطر نفسه، مش يتفسّر بالتخمين.
            _nfound = sum(1 for _p in _drop if (BASE + _p) in _smtxt)
            for _p in _drop:
                _smtxt = re.sub(r'<url><loc>%s</loc>.*?</url>' % re.escape(BASE + _p), '', _smtxt)
            _n1 = _smtxt.count('<url>')
            if _n1 != _n0:
                try:
                    with open(_smpath, 'w', encoding='utf-8') as _fh:
                        _fh.write(_smtxt)
                except OSError as _exc:
                    print('sitemap drop failed: %r' % (_exc,), file=sys.stderr)
                print('sitemap drop: %d page(s) removed from the map (redirect stubs + retired)'
                      % (_n0 - _n1,), file=sys.stderr)
        _disk = -1
        try:
            with open(_smpath, encoding='utf-8') as _fh:
                _disk = _fh.read().count('<loc>')
        except OSError:
            _disk = -1
        print('stale pages: %d not built this run, %d note(s) rewritten to their own build stamp, '
              '%d already correct, %d skipped, %d redirect stub(s), %d retired page(s) marked noindex, '
              'drop list %d, in the map %d, urls %d -> %d, on disk %d'
              % (_st['pages'], _st['fixed'], _st['ok'], _st['skipped'], _st['stubs'], _st['retired'],
                 len(_drop), _nfound, _n0, _n1, _disk),
              file=sys.stderr)
    except Exception as _exc:
        print('stale page pass failed: %r' % (_exc,), file=sys.stderr)
    # سايت ماب مقصوص (main 24/12 11:28): جوجل بيقول على الكبير (٢٣٤٦ رابط) «تعذّر جلب
    # الملف» و«آخر قراءة فاضي». بنجرب نفس المحتوى بآخر ٥٠٠ رابط: لو الصغير اتقرا،
    # المشكلة في الحجم مش في الوصول. أي فشل هنا مايوقفش البناء.
    try:
        _recent = sorted(urls, key=lambda x: str(x[1] or ''), reverse=True)[:500]
        _rsm = ''.join(f'<url><loc>{_loc(p)}</loc>{_lmt(d)}<changefreq>{c}</changefreq><priority>{pr}</priority></url>'
                       for p, d, c, pr in _recent)
        write('sitemap-recent.xml', f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{_rsm}</urlset>')
        print('sitemap: recent %d url(s) (cap 500) at /sitemap-recent.xml' % len(_recent), file=sys.stderr)
    except Exception as _rex2:
        print('sitemap: recent failed (%r) - the main sitemap is unaffected' % (_rex2,), file=sys.stderr)
    # سايت ماب أخبار (main 24/12 10:17): آخر ٤٨ ساعة بس بوسوم news:news — ده اللي
    # بيخلي جوجل يقرا الأخبار طازة بدل ما يستنى يزحف كل الصفحات. أي فشل هنا مايوقفش
    # البناء: السايت ماب القديم بيفضل شغال.
    try:
        _tmap = {}
        for _it5 in list(items) + list(older):
            _s5 = str(_it5.get('slug') or '')
            _h5 = str(_it5.get('headline') or '').strip()
            if _s5 and _h5:
                _tmap[_s5] = _h5
        _cut = NOW - datetime.timedelta(hours=48)
        _ns = []
        _NS_STUB = [0]
        for _p5, _d5, _c5, _pr5 in urls:
            if not _p5.startswith('/news/'):
                continue
            _s6 = _p5[len('/news/'):].strip('/')
            # (main 28/12 22:30) صفحة ريدايركت (noindex) مالهاش لازمة في news-sitemap:
            # جوجل بياخدها خبر فاضي. الصفحة نفسها ما تتغيّرش، بتتشال من الخريطة بس.
            try:
                with open(os.path.join(DIST, 'news', _s6, 'index.html'), encoding='utf-8') as _fh6:
                    if 'http-equiv="refresh"' in _fh6.read(800):
                        _NS_STUB[0] = int(_NS_STUB[0]) + 1
                        continue
            except OSError:
                pass
            _h6 = _tmap.get(_s6)
            if not _h6:
                continue
            _dd5 = _d5
            if _dd5 is None:
                continue
            if getattr(_dd5, 'tzinfo', None) is None:
                _dd5 = _dd5.replace(tzinfo=D.TZ)
            if _dd5 < _cut:
                continue
            _ns.append((_dd5, _p5, _h6))
        _ns.sort(key=lambda x: x[0], reverse=True)
        _ns = _ns[:1000]
        print('sitemap: news redirect stubs excluded: %d' % _NS_STUB[0], file=sys.stderr)

        def _xesc(v):
            return (str(v).replace('&', '&amp;').replace('<', '&lt;')
                    .replace('>', '&gt;').replace('"', '&quot;'))
        # lastmod لكل رابط (main 24/12 19:17): publication_date هي الأهم في news،
        # بس lastmod بتحسّن الإشارة. نفس تاريخ النشر، مفيش تاريخ تعديل منفصل عندنا.
        _nbody = ''.join(
            '<url><loc>%s%s</loc>%s<news:news><news:publication>'
            '<news:name>الأسرار</news:name><news:language>ar</news:language>'
            '</news:publication><news:publication_date>%s</news:publication_date>'
            '<news:title>%s</news:title></news:news></url>'
            % (_loc(_pp5), '', _lmt(_dd6), _dd6.isoformat(timespec='seconds'), _xesc(_hh5))
            for (_dd6, _pp5, _hh5) in _ns)
        write('news-sitemap.xml',
              '<?xml version="1.0" encoding="UTF-8"?>\n'
              '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
              'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">'
              + _nbody + '</urlset>')
        print('sitemap: news %d url(s) in the last 48h (cap 1000)' % len(_ns), file=sys.stderr)
    except Exception as _nsexc:
        print('sitemap: news failed (%r) - the main sitemap is unaffected' % (_nsexc,), file=sys.stderr)
    # sitemap_index.xml (main 24/12 19:17): كان ٤٠٤ بمحتوى HTML للخطأ — نقطة دخول واحدة
    # شغالة أحسن من ملف فاشل موجود. بيشاور على الموجود فعلاً على القرص بس.
    try:
        # (main 27/12 20:09) الفهرس بيشاور على sitemap.xml بس. news-sitemap.xml
        # وsitemap-recent.xml بيفضلوا موجودين على القرص زي ما هما — بيتشالوا من
        # الفهرس بس، مش من الموقع.
        _smfiles = [_f6 for _f6 in ('sitemap.xml',)
                    if os.path.exists(os.path.join(DIST, _f6))]
        _idx = ''.join('<sitemap><loc>%s/%s</loc><lastmod>%s</lastmod></sitemap>'
                       % (BASE, _f6, NOW.isoformat(timespec='seconds')) for _f6 in _smfiles)
        write('sitemap_index.xml',
              '<?xml version="1.0" encoding="UTF-8"?>\n'
              '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
              + _idx + '</sitemapindex>')
        print('sitemap: index %d sitemap(s) at /sitemap_index.xml (%s)'
              % (len(_smfiles), ', '.join(_smfiles)), file=sys.stderr)
        if _NONASCII[0]:
            print('sitemap: %d url(s) percent-encoded (non-ascii slug kept as published)'
                  % _NONASCII[0], file=sys.stderr)
    except Exception as _ixexc:
        print('sitemap: index failed (%r)' % (_ixexc,), file=sys.stderr)
    # فيد RSS من الموجة الحالية (main 24/12 11:45): الفيد الساكن كان آخره ١٤ ديسمبر،
    # والقارئ اللي يفتحه يفتكر الموقع واقف. بيتولّد كل بناء زي السايت ماب.
    try:
        _fr = [x for x in items if x.get('slug') and x.get('headline')]
        _fr.sort(key=lambda x: str(x.get('dt') or ''), reverse=True)
        _fr = _fr[:50]

        def _rfc(_d):
            try:
                _u = _d.astimezone(datetime.timezone.utc) if getattr(_d, 'tzinfo', None) else _d
                return _u.strftime('%a, %d %b %Y %H:%M:%S +0000')
            except Exception:
                return ''

        if not _fr:
            print('sitemap: feed skipped - no rows in this build, the previous feed.xml is untouched',
                  file=sys.stderr)
        else:
            _fi = ''.join(
                '<item><title>%s</title><link>%s/news/%s/</link>'
                '<guid isPermaLink="true">%s/news/%s/</guid><pubDate>%s</pubDate>%s<description>%s</description></item>'
                % (_xesc(x.get('headline') or ''), BASE, x['slug'], BASE, x['slug'], _rfc(x.get('dt')),
                   ('<category>%s</category>' % _xesc(SEC_NAME.get(x.get('section') or '', x.get('section') or '')))
                   if x.get('section') else '',
                   _xesc(x.get('standfirst') or ''))
                for x in _fr)
            write('feed.xml',
                  '<?xml version="1.0" encoding="UTF-8"?>\n'
                  '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>\n'
                  '<title>الأسرار</title><link>%s/</link><description>موقع إخباري عربي مستقل: موجز أخبار على مدار اليوم، كل مادة بوقتها.</description>\n'
                  '<language>ar</language><lastBuildDate>%s</lastBuildDate>\n'
                  '<atom:link href="%s/feed.xml" rel="self" type="application/rss+xml"/>%s</channel></rss>'
                  % (BASE, _rfc(NOW), BASE, _fi))
            print('sitemap: feed %d item(s), newest %s' % (len(_fr), _rfc(_fr[0].get('dt'))), file=sys.stderr)
    except Exception as _fex:
        print('sitemap: feed failed (%r) - the previous feed.xml is untouched' % (_fex,), file=sys.stderr)
    # (main 27/12 20:09) سطر Sitemap واحد في robots: الفهرس. سطور news-sitemap
    # وsitemap-recent كانت زيادة، والملفين نفسهم لسه موجودين ومخدومين.
    write('robots.txt', f'User-agent: *\nAllow: /\nDisallow: /wire-state.json\nDisallow: /wire-version.json\nDisallow: /assets/search-index.json\n\nSitemap: {BASE}/sitemap_index.xml\n')
    # توثيق Search Console لـpages.dev (main 18/12 01:40): ملف تحقق في الجذر
    write('googlef9f3ecbd3e398a5f.html', 'google-site-verification: googlef9f3ecbd3e398a5f.html\n')
    # حالة طوابير التثبيت: حِمل فشل ثلاث تشغيلات يظهر في التقرير كسطر واضح (قرار المالك 16/12)
    try:
        _rep = json.load(open(os.path.join(ROOT, 'content/install-report.json'), encoding='utf-8'))
        _st = _rep.get('stale') or []
        if _st:
            state['install_stale'] = _st
            print('INSTALL STALE: %d payload(s) stopped retrying and waiting for a decision: %s'
                  % (len(_st), ', '.join(_st)), file=sys.stderr)
    except Exception:
        pass
    # مؤشر الطبعة: عدد الصفوف في ملف الطبعة مقابل عدد الصفحات المبنية منها.
    # الفرق يعني صفوفًا دخلت الملف وما وصلتش الموقع — يُعلن أحمر، لا ok (قرار المالك 16/12).
    _edf_dt = None
    try:
        _edf = json.load(open(EDITORIAL, encoding='utf-8'))
        _g = str(_edf.get('generated_at') or '')
        if _g:
            _edf_dt = datetime.datetime.fromisoformat(_g.replace('Z', '+00:00'))
            # (main 30/12 10:10) نفس فئة العطل اللي وقّعت البناء: تاريخ ممكن يوصل نص.
            if isinstance(_edf_dt, str):
                _edf_dt = datetime.datetime.fromisoformat(_edf_dt.replace('Z', '+00:00'))
            if _edf_dt.tzinfo is None:
                _edf_dt = _edf_dt.replace(tzinfo=D.TZ)
        _ed_rows = _edf.get('entries') or []
        # المؤشر يقيس الطبعة المنشورة فعلاً (الملف الأساس + ملفات content/ed معاً)،
        # لا الملف الأساس وحده: صفوف الأجزاء كانت تُحسب ناقصة.
        if ED_MERGED.get('entries'):
            _ed_rows = ED_MERGED['entries']
        _ed_slugs = [str(e.get('slug') or '').strip() for e in _ed_rows
                     if e.get('slot') and str(e.get('slug') or '').strip()]
        _ed_missing = [x for x in _ed_slugs
                       if x not in _arch_slugs
                       and not os.path.exists(os.path.join(DIST, 'news', x, 'index.html'))]
        state['editorial_rows'] = len(_ed_slugs)
        # ممنوع يفضل صامت: أي صف طبعة مالهوش صفحة يتكتب باسمه (main 20/12 14:21)
        if _ed_missing:
            _heads = {}
            for _e in _ed_rows:
                _s = str((_e or {}).get('slug') or '').strip()
                if _s and _s not in _heads:
                    _heads[_s] = str((_e or {}).get('headline') or (_e or {}).get('title') or '')[:70]
            try:
                with open(os.path.join(DIST, 'ed-missing.log'), 'a', encoding='utf-8') as _mf:
                    for _x in _ed_missing:
                        _mf.write('%s | %s | %s\n' % (iso(NOW), _x, _heads.get(_x, '')))
                print('ED MISSING PAGES (%d): %s' % (len(_ed_missing), ', '.join(_ed_missing[:8])),
                      file=sys.stderr)
            except Exception as _mex:
                print('ed-missing log failed: %r' % (_mex,), file=sys.stderr)
        state['editorial_pages'] = len(_ed_slugs) - len(_ed_missing)
        state['editorial_state'] = EDIT_STATE.get('state')
        state['editorial_age_min'] = round((NOW - _edf_dt).total_seconds() / 60.0, 1) if _edf_dt else None
        if _ed_missing:
            state['editorial_missing'] = _ed_missing[:40]
            state['state'] = 'inconsistent'
            print('EDITORIAL INCONSISTENT: %d row(s) in the edition have no page: %s'
                  % (len(_ed_missing), ', '.join(_ed_missing[:6])), file=sys.stderr)
    except Exception as _exc:
        print('editorial indicator failed: %s' % _exc, file=sys.stderr)
    # الملف الكامل (2 ميجا) يفضل في الريبو فقط: مش محتاج ينتشر على الدومين.
    try:
        with open(os.path.join(ROOT, 'content/wire-state-full.json'), 'w', encoding='utf-8') as _wf:
            json.dump(state, _wf, ensure_ascii=False)
    except Exception as _exc:
        print('full state write failed: %r' % (_exc,), file=sys.stderr)
    _slim_keys = ('state', 'hash', 'last_change', 'checked', 'built_at', 'items', 'written_count',
                  'newest', 'editorial_rows', 'editorial_pages', 'editorial_state',
                  'editorial_missing', 'install_stale', 'unpublished',
                  'quiet_feeds', 'skipped_feeds', 'orphan_slots', 'wire_fallback', 'wire_recent_stale')
    _slim = {k: state[k] for k in _slim_keys if k in state}
    _slim['feeds'] = state.get('feeds') or {}
    _slim['feeds_count'] = len(_slim['feeds'])
    # رجوع كامل (main 16:24): الملف المنشور = الحالة الكاملة بمصفوفة الصفوف.
    # الديسكان بيقراوا القائمة منه، فمفيش تصغير قبل ما النشر يرجع.
    _rows = state.get('wire') or []
    if ED_MERGED.get('entries'):
        # وقت البناء الحقيقي وعدد صفوف اللايف جوّه الملف نفسه (main 21:32):
        # نفس المقياس اللي في wire-version.json، عشان pages.dev وgithub.io يتقاسوا بنفس المسطرة.
        ED_MERGED['built_at'] = iso(NOW)
        ED_MERGED['items'] = len(items)
        try:
            ED_MERGED['hash'] = digest
        except Exception:
            pass
        _ep = os.path.join(DIST, 'edition.json')
        with open(_ep + '.tmp', 'w', encoding='utf-8') as _fh:
            _fh.write(json.dumps(ED_MERGED, ensure_ascii=False))
        os.replace(_ep + '.tmp', _ep)
        print('edition.json written: %d rows' % ED_MERGED.get('count', 0))
        print('source photos applied at point of use: %d rows' % _SP_AT_USE[0])

    # تقرير الطبعة (main 20/12 02:50): مفيش صمت. كل ملف طبعة وكل صف — صفحة أو سبب مكتوب،
    # وعلامة لو الطبعة قديمة. الحادثة: دفعات المحرر بعد ٢٠:٥٠ ما وصلتش للريبو ومحدش عرف.
    try:
        _parts = list(ED_MERGED.get('parts') or [])
        _gen = str(ED_MERGED.get('generated_at') or '')
        _gdt = _parse_publication_time(_gen)
        _age = int((NOW - _gdt).total_seconds() // 60) if _gdt is not None else None
        _slots = list(EDIT_STATE.get('slots') or [])
        _noeffect = [r for r in _slots if str(r.get('status')) not in
                     ('applied', 'created', 're_sectioned', 'applied_from_page', 'archive_emitted')]
        _resec = [r for r in _slots if str(r.get('status')) == 're_sectioned']
        _inst_times = [v for v in (ED_INST or {}).values() if v]
        _rep = {
            'built_at': iso(NOW),
            'edition_generated_at': _gen,
            'edition_age_minutes': _age,
            'edition_stale': bool(_age is not None and _age > 120),
            'build_ignores_after_minutes': int(EDITORIAL_STALE_AFTER // 60),
            'state': EDIT_STATE.get('state') or '',
            'newest_part_at': max(_inst_times) if _inst_times else '',
            'part_count': len(_parts),
            'parts': _parts,
            'rows': ED_MERGED.get('count', 0),
            'applied': len(EDIT_STATE.get('applied') or []),
            'rows_without_effect_count': len(_noeffect),
            'rows_without_effect': _noeffect[:60],
            'sections_overridden_count': len(_resec),
            'sections_overridden': _resec[:80],
            'items': len(items),
        }
        _rp = os.path.join(DIST, 'edition-report.json')
        with open(_rp + '.tmp', 'w', encoding='utf-8') as _fh:
            _fh.write(json.dumps(_rep, ensure_ascii=False))
        os.replace(_rp + '.tmp', _rp)
        print('edition report: %d parts, %d rows, %d without effect, stale=%s'
              % (len(_parts), ED_MERGED.get('count', 0), len(_noeffect), _rep['edition_stale']),
              file=sys.stderr)
        if _rep['edition_stale']:
            print('EDITION STALE: newest edition %s is %s minutes old' % (_gen, _age),
                  file=sys.stderr)
    except Exception as _rex:
        print('edition report skipped: %r' % (_rex,), file=sys.stderr)

    if not _rows:
        print('STATE GUARD FAILED: the published wire has no rows - refusing to publish',
              file=sys.stderr)
        sys.exit(3)
    _tmp = os.path.join(DIST, 'wire-state.json.tmp')
    with open(_tmp, 'w', encoding='utf-8') as _fh:
        _fh.write(json.dumps(state, ensure_ascii=False))
    os.replace(_tmp, os.path.join(DIST, 'wire-state.json'))
    # نسخة الواير الحديث على مسار النشر، مشتقة من الواير المنشور نفسه (main 21/12 10:45)
    try:
        _cut = NOW - datetime.timedelta(minutes=RECENT_MIN)
        _rec = []
        for _r in (state.get('wire') or []):
            _d = D.pub_dt(_r.get('dt'))
            if _d is None or _d < _cut:
                continue
            _ttl = _r.get('title') or ''
            _url = _r.get('url') or _r.get('source_url') or ''
            _rec.append({'slug': _r.get('slug'), 'section': _r.get('section'),
                         'headline': _ttl, 'title': _ttl,
                         'standfirst': _r.get('standfirst') or '',
                         'dt': _r.get('dt'),
                         'source_name': _r.get('source_name') or '',
                         'source_url': _url, 'url': _url,
                         'body': [], 'body_chars': 0,
                         'image': _r.get('image') if str(_r.get('image') or '').startswith('http') else ''})
        _rec.sort(key=lambda r: r.get('dt') or '', reverse=True)
        # الملف الرسمي بيتكتب في كل بناء (main 24/12 11:24): الشرط اللي كان هنا وقّف
        # التحديث، والملف قعد على 10:55 أربع بنايات ورا بعض.
        _newest2 = None
        for _r in _rec:
            _d0 = D.pub_dt(_r.get('dt'))
            if _d0 is not None and (_newest2 is None or _d0 > _newest2):
                _newest2 = _d0
        _payload2 = {'generated_at': iso(NOW),
                     'newest_source_item_at': iso(_newest2) if _newest2 else '',
                     'official_path': BASE + '/wire-recent.json',
                     'minutes': RECENT_MIN, 'items': _rec, 'source': 'wire-state'}
        _blob = json.dumps(_payload2, ensure_ascii=False)
        # content/wire-recent.json اتشال نهائيًا (main 24/12 10:38): مسار واحد رسمي هو /wire-recent.json
        for _dst in (os.path.join(DIST, 'wire-recent.json'),):
            try:
                with open(_dst + '.tmp', 'w', encoding='utf-8') as _fh:
                    _fh.write(_blob)
                os.replace(_dst + '.tmp', _dst)
            except Exception as _w2:
                print('wire-recent write failed (%s): %r' % (_dst, _w2), file=sys.stderr)
        _age2 = ((NOW - _newest2).total_seconds() / 3600.0) if _newest2 else None
        print('wire recent: newest_source_item_at=%s age=%s rows=%d official=%s/wire-recent.json (from wire-state)'
              % (iso(_newest2) if _newest2 else 'unknown',
                 ('%.1fh' % _age2) if _age2 is not None else 'unknown', len(_rec), BASE),
              file=sys.stderr)
        print('wire-recent published: %d rows from wire-state at %s' % (len(_rec), iso(NOW)),
              file=sys.stderr)
        print('wire recent: newest_source_item_at=%s rows=%d source=wire-state dst=%s'
              % (iso(_newest2) if _newest2 else 'unknown', len(_rec),
                 os.path.join(DIST, 'wire-recent.json')), file=sys.stderr)
    except Exception as _wrx:
        print('wire-recent publish skipped: %r' % (_wrx,), file=sys.stderr)
    if EMPTY_BODY:
        print('EMPTY BODY REFUSED (%d): %s' % (len(EMPTY_BODY), ', '.join(EMPTY_BODY)), file=sys.stderr)
    print('page frames: %d page(s) took their section frame, %d excluded (crime/death), %d seal (no section table)'
          % (FRAME_STATS['frame'], FRAME_STATS['excluded'], FRAME_STATS['seal']), file=sys.stderr)
    # (main 1/1 12:11) الرقم بيتطبع كل بناء، والغياب مش معلومة.
    print('place frame: %d page(s) took a place-scoped frame' % (FRAME_STATS.get('place', 0),), file=sys.stderr)
    # بصمة صغيرة تقرأها الصفحة كل دقيقة: تغيّر البناء يعرف من هنا، لا من تحميل الحالة كلها
    write('wire-version.json', json.dumps({'built_at': iso(NOW), 'hash': digest,
                                           'items': len(items),
                                           'newest': _newest_iso},
                                          ensure_ascii=False))
    # زمن البناء (main 24/12 17:54): الوعد إن الخبر ينزل في ٥–٨ دقايق، فلازم الرقم
    # يبان كل بناء بدل ما يفضل انطباع. البداية من أول سطر في الملف.
    try:
        print('photos: %d auto-wired by slug, %d with no matching slug'
              % (_PH_AUTO[0], _PH_AUTO[1]), file=sys.stderr)
        # أنواع الحوادث في هذا البناء: الرقم اللي بيحكم إن الفريم يطابق النوع
        if HW_STATS:
            print('hawadeth frames: ' + ', '.join('%s=%d' % (_k, HW_STATS[_k]) for _k in sorted(HW_STATS)),
                  file=sys.stderr)
        # (main 28/12 22:37) كل مكان في البناء بيعتمد على السلَغ بيقول رقمه كل بناء:
        # الصفوف والصور والعناصر اللي خريطة السلَغ أنقذتها. من غير الرقم ده، رابعة
        # زي كوبا بتحصل من غير ما حد ياخد باله (main 26/12 20:05: الغياب مش معلومة).
        print('slug alias rescue: rows %d photos %d items %d'
              % (int(SLUG_RESCUE.get('rows') or 0), int(SLUG_RESCUE.get('photos') or 0),
                 int(SLUG_RESCUE.get('items') or 0)), file=sys.stderr)
        _q = _run_queue_seconds()
        print('build duration: %.1fs (queue=%s wait=%.1fs feeds=%.1fs rest=%.1fs)' % (
            time.time() - _BUILD_T0, ('%.0fs' % _q) if _q is not None else 'unmeasured',
            _PH['wait'], _PH['feeds'],
            max(0.0, time.time() - _BUILD_T0 - _PH['wait'] - _PH['feeds'])), file=sys.stderr)
    except Exception:
        pass
    print(json.dumps({'items': len(items), 'sections': counts, 'pages': len(items) + len(sections) + 6,
                      'base': BASE, 'built': NOW.isoformat(), 'hash': digest, 'last_change': iso(last_change)}, ensure_ascii=False))


def merge_content_from_main():
    """دمج محتوى main في شجرة العمل بعد رفض الدفع: لا يُفقد رابط مثبّت ولا صورة."""
    import subprocess

    def _load(rel):
        try:
            return json.load(open(os.path.join(ROOT, rel), encoding='utf-8'))
        except Exception:
            return None

    def _theirs(rel):
        try:
            raw = subprocess.check_output(['git', 'show', 'origin/main:' + rel], cwd=ROOT)
            return json.loads(raw.decode('utf-8'))
        except Exception:
            return None

    ours, base = _load('content/6-archive.json'), _theirs('content/6-archive.json')
    if isinstance(ours, dict) and isinstance(base, dict):
        merged = dict(base.get('stories') or {})
        for sid, rec in (ours.get('stories') or {}).items():
            if sid in merged:
                keep = dict(rec)
                keep['slug'] = merged[sid].get('slug') or rec.get('slug')
                seen = list(dict.fromkeys((merged[sid].get('slugs_seen') or [])
                                          + (rec.get('slugs_seen') or [])))
                keep['slugs_seen'] = seen
                merged[sid] = keep
            else:
                merged[sid] = rec
        ours['stories'] = merged
        json.dump(ours, open(os.path.join(ROOT, 'content/6-archive.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False, sort_keys=True)

    ours, base = _load('content/images.json'), _theirs('content/images.json')
    if isinstance(ours, dict) and isinstance(base, dict):
        merged = dict(base)
        merged.update(ours)
        json.dump(merged, open(os.path.join(ROOT, 'content/images.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False, sort_keys=True)
    print('content merged with main')


ED_REJECTED_STALE = set()


def post_build_checks():
    """حارسين تحذير بس (main 26/12 17:05): سلَغ في content/ed/ مش لايف بعد البناء،
    وتحديث في updates عدّى ساعتين والصفحة مش محدثة. الاتنين بيطبعوا سطر في build-notes
    وبيكمّلوا البناء — الصفحة اللي بتضيع في صمت هي المشكلة، مش اللي بتفشل بصوت."""
    import glob as _g
    from datetime import datetime as _dtm
    nd = os.path.join(DIST, 'news')
    try:
        have = set(os.listdir(nd))
    except OSError:
        have = set()
    # (main 30/12 09:03) الأرشيف مابيدخلش الفحص ده: الملف اتكتب دلوقتي (mtime جديد) لكن
    # طابعه قديم عمدًا، والبناء بيتخطاه كجزء قديم. الفحص كان بياخد منه صفوف مالهاش
    # أي طريق تتطبق، ويعدّها «أحدث نص مش ظاهر» — فوقّع ٦ صفحات من ١١٦ ووقف البناء.
    files = [f for f in sorted(_g.glob(os.path.join(ROOT, 'content/ed/*.json')))
             if (time.time() - os.path.getmtime(f)) < 24 * 3600
             and os.path.basename(f) != '_archive.json']
    seen, miss = set(), []
    for f in files:
        try:
            d = json.load(open(f, encoding='utf-8'))
        except Exception:
            continue
        rows = []
        if isinstance(d, dict):
            for k in ('entries', 'rows', 'items', 'updates'):
                if isinstance(d.get(k), list):
                    rows += [r for r in d[k] if isinstance(r, dict)]
            for pt in (d.get('parts') or []):
                if isinstance(pt, dict):
                    for k in ('entries', 'rows'):
                        if isinstance(pt.get(k), list):
                            rows += [r for r in pt[k] if isinstance(r, dict)]
        elif isinstance(d, list):
            rows = [r for r in d if isinstance(r, dict)]
        for r in rows:
            s = str(r.get('slug') or '').strip()
            if not s or s in seen:
                continue
            seen.add(s)
            if s in UNPUBLISH or not _slug_ok(s):
                continue
            if s not in have:
                miss.append((s, os.path.basename(f)))
    print('ed slug not live: %d of %d slug(s) from %d ed file(s) in the last 24h'
          % (len(miss), len(seen), len(files)), file=sys.stderr)
    for s, f in miss[:60]:
        print('ed slug not live: %s (%s)' % (s, f), file=sys.stderr)
    now = _dtm.now()
    upd = []
    for f in files:
        if not os.path.basename(f).startswith('desk-'):
            continue
        try:
            d = json.load(open(f, encoding='utf-8'))
        except Exception:
            continue
        us = d.get('updates') if isinstance(d, dict) else None
        if not us:
            continue
        gen = str(d.get('generated_at') or '')
        try:
            g = _dtm.fromisoformat(gen.replace('Z', '+00:00')).replace(tzinfo=None)
        except Exception:
            g = _dtm.fromtimestamp(os.path.getmtime(f))
        age = (now - g).total_seconds() / 3600.0
        if age < 2:
            continue
        for u in us:
            if not isinstance(u, dict):
                continue
            s = str(u.get('slug') or '').strip()
            if not s or s in UNPUBLISH:
                continue
            try:
                _h = open(os.path.join(nd, s, 'index.html'), encoding='utf-8').read()
            except OSError:
                upd.append((s, os.path.basename(f), age, 'page missing'))
                continue
            _m = re.search(r'"dateModified"\s*:\s*"([^"]+)"', _h)
            _mod = ''
            if _m:
                try:
                    _mod = _dtm.fromisoformat(_m.group(1).replace('Z', '+00:00')).replace(tzinfo=None).isoformat()
                except Exception:
                    _mod = _m.group(1)
            if _mod and _mod >= g.isoformat():
                continue
            _fact = re.sub(r'\s+', ' ', str(u.get('new_fact') or ''))[:90]
            upd.append((s, os.path.basename(f), age, _fact))
    # updated_at مكتوب في ملف طبعة ومالوش أثر على الصفحة (main 26/12 17:21):
    # ده كان بيحصل لما صفّ أقدم يغطي على الأحدث في الدمج، والصفحة تفضل بتاريخ قديم.
    _uval = {}
    for f in files:
        try:
            d = json.load(open(f, encoding='utf-8'))
        except Exception:
            continue
        rows = []
        if isinstance(d, dict):
            for k in ('entries', 'rows', 'items', 'parts'):
                v = d.get(k)
                if isinstance(v, list):
                    for x in v:
                        if isinstance(x, dict) and isinstance(x.get('entries'), list):
                            rows += [r for r in x['entries'] if isinstance(r, dict)]
                        elif isinstance(x, dict):
                            rows.append(x)
        elif isinstance(d, list):
            rows = [r for r in d if isinstance(r, dict)]
        for r in rows:
            s = str(r.get('slug') or '').strip()
            u = str(r.get('updated_at') or '').strip()
            if not s or not u:
                continue
            # (main 27/12 08:40) الطابع الزمني مش دليل على إن الجسم نزل: صفحة أبو عيسى
            # كان طابعها محدّث وجسمها قديم والفحص قال «تمام». بنخزّن بصمة نصية من جسم
            # الصف الأحدث ونقارنها بنص الصفحة المبنية نفسها.
            _b = r.get('body')
            if isinstance(_b, list):
                _bt = ' '.join(str(x) for x in _b if x)
            else:
                _bt = str(_b or '')
            _bt = re.sub(r'\s+', ' ', _bt)
            # (main 30/12 10:49) البصمة من أول المتن بتعدي على متن مقطوع: أول فقرة في
            # التحديث بتتكرر في المتن القديم، فالصفحة «بتطابق» وآخر فقرتين ضايعين.
            # البصمة بقت من آخر فقرة (الجديد نفسه) + أول فقرة، والفحص بيطلب **كل**
            # الشرايح مش واحدة منهم.
            _paras0 = [_bt] if not isinstance(_b, list) else [str(x) for x in _b if str(x).strip()]
            _paras0 = [re.sub(r'\s+', ' ', str(x)).strip() for x in _paras0 if str(x).strip()]
            _fps = []
            if _paras0:
                _tail = _paras0[-1]
                for _cand in re.findall(r'[^\d٠-٩]{40,}', _tail):
                    _fps.append(_cand.strip()[-40:])
                    break
            for _cand in re.findall(r'[^\d٠-٩]{40,}', ' '.join(_paras0[:2]) or _bt):
                _fps.append(_cand.strip()[:40])
                if len(_fps) >= 3:
                    break
            _fp = '|'.join([x for x in _fps if x])
            _okey = str(r.get('authored_at') or u)
            if s not in _uval or _iso_later(_okey, _uval[s][0]):
                _uval[s] = (_okey, os.path.basename(f), _fp, len(_paras0))
    _bad_upd = []
    _bad_body = []
    _diff_body = []
    _stub_body = []
    _checked_body = 0
    for s, _uv in _uval.items():
        if s in UNPUBLISH:
            continue
        u, fn = _uv[0], _uv[1]
        _fp = _uv[2] if len(_uv) > 2 else ''
        _row_paras = _uv[3] if len(_uv) > 3 else 0
        try:
            _h = open(os.path.join(nd, s, 'index.html'), encoding='utf-8').read()
        except OSError:
            continue
        _checked_body += 1
        # (main 30/12 11:05) الأداة نفسها كانت بتخلط تلات حالات مختلفة في رقم واحد:
        # (أ) متن ناقص فعلًا — الصفحة فيها فقرات أقل من الصف، (ب) صفحة تحويل/ستَب،
        # (ج) نفس عدد الفقرات بس صياغة مختلفة. التلاتة كانوا بيتحسبوا «متن ضايع».
        # الحارس الأحمر بيتحسب على (أ) بس؛ (ب) و(ج) بيطلعوا سطرين لوحدهم للعلم.
        _pbody = re.search(r'<div class="pbody">([\s\S]*?)</div>', _h)
        if not _pbody:
            _stub_body.append((s, fn))
            continue
        _page_paras = len(re.findall(r'<p[ >]', _pbody.group(1)))
        # الفحص الحقيقي (main 27/12 08:40): نص الصف الأحدث موجود في الصفحة المبنية؟
        if _fp:
            _htxt = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', _h))
            _want_sl = [x for x in _fp.split('|') if x]
            _hits = [x for x in _want_sl if x in _htxt]
            # (main 30/12 10:49) كل شرائح البصمة لازم تكون موجودة: وجود أول فقرة مش دليل
            # على إن التحديث نزل — آخر فقرة هي اللي بتحمل الجديد.
            if _want_sl and len(_hits) < len(_want_sl):
                _miss = ' · '.join([x for x in _want_sl if x not in _htxt])[:80]
                if _row_paras and _page_paras < _row_paras:
                    _bad_body.append((s, fn, _miss))
                else:
                    _diff_body.append((s, fn, _miss))
        _m = re.search(r'"dateModified"\s*:\s*"([^"]+)"', _h)
        if not _m:
            _bad_upd.append((s, fn, u, 'no dateModified'))
            continue
        if _iso_later(u, _m.group(1)):
            _bad_upd.append((s, fn, u, _m.group(1)))
    print('update body not shown: %d page(s) whose newest edition text is not in the page'
          % len(_bad_body), file=sys.stderr)
    for s, fn, fp in _bad_body[:40]:
        print('update body not shown: %s (%s, missing text: %s)' % (s, fn, fp), file=sys.stderr)
    # حارس بيمنع الضرر لازم مايبقاش هو نفسه ضرر (main 27/12 08:52): صفحة واحدة
    # مش بتظهر طبعة أحدث مش سبب لوقف نشر الموقع كله. الحارس بيطبع صفحة صفحة،
    # وبيفشّل البناء بس لو النسبة عدّت ٥٪ — ساعتها العيب في البناء مش في صفحة.
    _bpct = (100.0 * len(_bad_body) / _checked_body) if _checked_body else 0.0
    print('update body not shown: %d of %d page(s) checked (%.1f%%)'
          % (len(_bad_body), _checked_body, _bpct), file=sys.stderr)
    for _sB2, _fnB2, _fpB2 in _bad_body[:40]:
        print('update body not shown: %s (%s, missing text: %s)' % (_sB2, _fnB2, _fpB2), file=sys.stderr)

    # (main 30/12 09:48) صفحة وقت تعديلها أحدث من نشرها بأكتر من ٣ ساعات لازم يبان عليها
    # «آخر تحديث». السطر بيتطبع في كل بناء، و`0` معلومة مش غياب. الحارس بيبقى إلزامي
    # بعد ما الرقم يوصل ٠ — الأحمر على تمريرة لسه بتتظبط بيوقف الموقع بلا سبب.
    _upd_bad = 0
    _upd_scan = 0
    try:
        for _sp in glob.glob(os.path.join(nd, '*', 'index.html')):
            try:
                _hh = open(_sp, encoding='utf-8').read()
            except OSError:
                continue
            _dp = re.search(r'"datePublished"\s*:\s*"([^"]+)"', _hh)
            _dm = re.search(r'"dateModified"\s*:\s*"([^"]+)"', _hh)
            if not (_dp and _dm):
                continue
            _upd_scan += 1
            try:
                _a0 = datetime.datetime.fromisoformat(_dp.group(1).replace('Z', '+00:00'))
                _b0 = datetime.datetime.fromisoformat(_dm.group(1).replace('Z', '+00:00'))
            except ValueError:
                continue
            if (_b0 - _a0).total_seconds() > 3 * 3600 and 'آخر تحديث' not in _hh:
                _upd_bad += 1
    except Exception as _uexc:
        print('update line missing: scan failed (%r)' % (_uexc,), file=sys.stderr)
    print('update line missing: %d of %d page(s) with a newer update than the publish time'
          % (_upd_bad, _upd_scan), file=sys.stderr)
    # (main 30/12 10:21) صف طبعة مسجّل «متطبق» ومتنه مش في صفحته = الشغل ضاع في صمت.
    # السطر بيتطبع كل بناء **بالأسماء**، ومنفصل عن حارس الـ٥٪ اللي فوق. يبقى أحمر لما
    # الرقم يوصل ٠ — الأحمر على تمريرة معروفة العيب بيوقف الموقع بلا سبب (main 08:13).
    print('edition parts skipped future-stamped: %d%s'
          % (int(ED_FUT.get('skipped') or 0),
             (' - ' + ' · '.join(ED_FUT.get('names') or [])) if ED_FUT.get('skipped') else ' - none'),
          file=sys.stderr)
    print('applied part text differs: %d page(s) with the same paragraph count but different '
          'wording%s' % (len(_diff_body),
                         (' - ' + ' · '.join(x[0] for x in _diff_body[:20])) if _diff_body else ' - none'),
          file=sys.stderr)
    print('applied part page is a stub: %d page(s) with no article body%s'
          % (len(_stub_body),
             (' - ' + ' · '.join(x[0] for x in _stub_body[:20])) if _stub_body else ' - none'),
          file=sys.stderr)
    _app_missing = [s for (s, _fn, _fp) in _bad_body]
    print('applied part text missing: %d of %d applied page(s)%s'
          % (len(_app_missing), _checked_body,
             (' - ' + ' · '.join(_app_missing[:40])) if _app_missing else ' - none'),
          file=sys.stderr)
    # (main 30/12 10:55) القاعدة النسبية بدل الأحمر على أي رقم: الحارس مهمته يمنع النشر
    # الغلط، مش يمنع النشر. صفحة واحدة متنها ناقص مش سبب كافي إن ٢٠٠ خبر ما ينزلوش.
    # دايماً بيطبع العدد والأسماء؛ وأحمر لما العدد يعدي ٣ صفحات. ولو فضل فوق ٣ بناءين
    # ورا بعض، السطر بيقول كده بالاسم — ساعتها المشكلة مسار مش صفحة.
    _app_prev = 0
    try:
        _app_prev = int((json.load(open(os.path.join(ROOT, 'content/applied-missing.json'),
                                        encoding='utf-8')) or {}).get('count') or 0)
    except Exception:
        _app_prev = 0
    try:
        json.dump({'count': len(_app_missing), 'slugs': _app_missing[:40], 'at': iso(NOW)},
                  open(os.path.join(ROOT, 'content/applied-missing.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False)
    except Exception as _amx:
        print('applied part text missing: counter file not written (%r)' % (_amx,), file=sys.stderr)
    if _app_missing and _app_prev > 3:
        print('applied part text missing: STUCK - over 3 for two builds in a row (%d then %d) - '
              'this is the apply path, not one page' % (_app_prev, len(_app_missing)), file=sys.stderr)
    if len(_app_missing) > 3:
        print('BUILD FAILED: %d applied edition row(s) whose newest text is not on the page - '
              'over 3, so the build itself is wrong, not one page' % len(_app_missing),
              file=sys.stderr)
        sys.exit(1)

    # الحالة تتكتب هنا: الصفحات اتكتبت، والفحص فوق شافها. لو البناء وقع قبل السطر ده،
    # الحالة تفضل زي ما هي والبناء اللي بعده يعيد نفس الصفوف بدل ما يعديها.
    try:
        if ED_STATE_PENDING[0]:
            json.dump(ED_STATE_PENDING[0], open(EDITORIAL_STATE, 'w', encoding='utf-8'),
                      ensure_ascii=False)
            print('editorial state: written after the pages - %d row(s)'
                  % len(ED_STATE_PENDING[0]['entries']), file=sys.stderr)
        else:
            print('editorial state: NOT written - nothing staged this build', file=sys.stderr)
    except Exception as _stx:
        print('editorial state: WRITE FAILED %r' % (_stx,), file=sys.stderr)

    if _checked_body and (len(_bad_body) / float(_checked_body)) > 0.05:
        print('BUILD FAILED: %d of %d page(s) (%.1f%%) do not show their newest edition text - '
              'over 5%%, so the build itself is wrong, not one page' % (len(_bad_body), _checked_body, _bpct),
              file=sys.stderr)
        sys.exit(1)
    # (main 27/12 09:05) حقل updates كان بيُكتب وبيضيع بصمت: ٢٣ تحديث، صفر وصلوا من
    # مساره. السطر ده بيقارن تحديثات آخر ٤٨ ساعة بنص الصفحة المبنية وبيسمّي اللي ضاع.
    _du_tot = _du_miss = 0
    try:
        _dd = os.path.join(ROOT, 'content/ed')
        for _dn in sorted(os.listdir(_dd)):
            if not (_dn.startswith('desk-') and _dn.endswith('.json')):
                continue
            try:
                _dp = json.load(open(os.path.join(_dd, _dn), encoding='utf-8'))
            except Exception:
                continue
            _dg = str(_dp.get('generated_at') or '')
            try:
                _age_h = (now - _dtm.fromisoformat(_dg.replace('Z', '+00:00')).replace(tzinfo=None)).total_seconds() / 3600.0
            except Exception:
                continue
            if _age_h > 48:
                continue
            for _du in (_dp.get('updates') or []):
                if not isinstance(_du, dict):
                    continue
                _ds = str(_du.get('slug') or '').strip()
                _df = str(_du.get('new_fact') or '').strip()
                if not _ds or not _df or _ds in UNPUBLISH:
                    continue
                _du_tot += 1
                try:
                    _dh = open(os.path.join(nd, _ds, 'index.html'), encoding='utf-8').read()
                except OSError:
                    _du_miss += 1
                    print('desk update not shown: %s (%s, page missing)' % (_ds, _dn), file=sys.stderr)
                    continue
                _dtxt = _upd_norm(re.sub(r'<[^>]+>', ' ', _dh))
                if not _upd_seen(_df, _dtxt):
                    _du_miss += 1
                    print('desk update not shown: %s (%s, %s)' % (_ds, _dn, _df[:60]), file=sys.stderr)
    except Exception as _due:
        print('desk update not shown: SKIPPED (%r)' % (_due,), file=sys.stderr)
    print('desk update not shown: %d of %d update(s) from the last 48h' % (_du_miss, _du_tot), file=sys.stderr)
    print('update not shown: %d page(s) older than their updated_at' % len(_bad_upd), file=sys.stderr)
    for s, fn, u, got in _bad_upd[:40]:
        print('update not shown: %s (%s, file %s vs page %s)' % (s, fn, u, got), file=sys.stderr)
    print('update not applied: %d stale desk update(s)' % len(upd), file=sys.stderr)
    # (main 27/12 06:21) رفض صف لسلَغ عنده صفحة = فشل البناء، مش تحذير.
    if ED_REJECTED_STALE:
        print('BUILD FAILED: %d rejected row(s) left a live page stale: %s'
              % (len(ED_REJECTED_STALE), ', '.join(sorted(ED_REJECTED_STALE))[:500]),
              file=sys.stderr)
        sys.exit(1)
    # عدّاد الختم (main 26/12 20:09): الختم مش صورة، والنسبة دي هي المقياس الحقيقي
    # بدل نسبة «صور المصدر». بيتطبع كل بناء ولو صفر.
    try:
        # main 26/12 20:34: الرقم القديم كان بيخلط الختم بالفريمات، لأن الختم نفسه
        # مساره /assets/lib/neutral.jpg والفريمات /assets/fallback/neutral-*.jpg —
        # الاتنين فيهم «neutral». الفصل بقى: الختم = اللوجو بالظبط، والفريمات سطر تاني،
        # والرقم اللي بنتابعه من دلوقتي هو تنوّع الفريمات مش نسبتهم.
        _seal_n = _lib_n = _seal_tot = 0
        _lib_use = {}
        for _dn2 in os.listdir(nd):
            _pth = os.path.join(nd, _dn2, 'index.html')
            if not os.path.isfile(_pth):
                continue
            try:
                _hh = open(_pth, encoding='utf-8').read()
            except OSError:
                continue
            _im = [x for x in re.findall(r'<img[^>]+src="([^"]+)"', _hh) if 'logo' not in x]
            if not _im:
                continue
            _seal_tot += 1
            _i0 = str(_im[0]).split('?')[0].strip()
            if _i0.rstrip('/').endswith('/lib/neutral.jpg'):
                _seal_n += 1
            elif '/assets/fallback/' in _i0:
                _lib_n += 1
                _ln0 = os.path.basename(_i0)
                _lib_use[_ln0] = _lib_use.get(_ln0, 0) + 1
        # صورة واحدة على أكتر من خبر (main 26/12 20:11): الصورة اللي على خبر تاني
        # مش صورة للخبر ده. العدّاد ده بيورّي اللي دخل قبل الحارس.
        try:
            _use = {}
            for _dn3 in os.listdir(nd):
                _p3 = os.path.join(nd, _dn3, 'index.html')
                if not os.path.isfile(_p3):
                    continue
                try:
                    _h3 = open(_p3, encoding='utf-8').read()
                except OSError:
                    continue
                # صور المصادر بس: فريم المكتبة بطبيعته بيخدم كذا خبر، والممنوع
                # إن صورة مصدر واحدة تتحط على أخبار ملهاش علاقة.
                _i3 = [x for x in re.findall(r'<img[^>]+src="([^"]+)"', _h3)
                       if '/assets/news/' in x]
                if _i3:
                    _m4 = re.search(r'class="pchip"[^>]*>([^<]+)<', _h3)
                    _use.setdefault(_i3[0], []).append(
                        (_dn3, (_m4.group(1).strip() if _m4 else '?')))
            # المقياس الصح (main 26/12 20:14): صورة واحدة على أخبار من **أقسام مختلفة**.
            # صورتين لنفس الحدث/الشخص في نفس القسم سليمة. وصورة على ٣٠+ صفحة مش
            # صورة مصدر — دي فريم افتراضي متخزن في assets/news، فبنستثنيه.
            _dup_imgs = {k: v for k, v in _use.items()
                         if len(v) > 1 and len(v) <= 30 and len({s for _sl, s in v}) > 1}
            _dup_pages = sum(len(v) for v in _dup_imgs.values())
            print('photo dup across sections: %d page(s) (%d image(s))'
                  % (_dup_pages, len(_dup_imgs)), file=sys.stderr)
        except Exception as _dx:
            print('photo dup pages: SKIPPED (%r)' % (_dx,), file=sys.stderr)
    except Exception as _sx:
        print('seal as fallback: SKIPPED (%r)' % (_sx,), file=sys.stderr)
    # سطر العدّاد في آخر البناء (main 26/12 17:30): السطر اللي جوه main() بيقع بره
    # نافذة build-notes فمكانش بيوصل. بنقرا الكاش اللي البناء كتبه ونطبع الخلاصة هنا،
    # ومعاها اسم الصندوق اللي طلع فعلًا في الرئيسية.
    try:
        _gc = json.load(open(GOAT_CACHE, encoding='utf-8'))
        _gh = _gc.get('hits') or {}
        _gp = {k: v for k, v in _gh.items() if (v or 0) > 0}
        print('goatcounter: %d path(s) in cache, %d with views, top %s'
              % (len(_gh), len(_gp), sorted(_gp.items(), key=lambda kv: -kv[1])[:3]),
              file=sys.stderr)
    except FileNotFoundError:
        print('goatcounter: no cache file - counter not read this build (fallback list)', file=sys.stderr)
    except Exception as _gce:
        print('goatcounter: cache unreadable (%r)' % (_gce,), file=sys.stderr)
    try:
        _hm = open(os.path.join(DIST, 'index.html'), encoding='utf-8').read()
        print('goatcounter: home box = %s'
              % ('الأكثر قراءة' if 'الأكثر قراءة' in _hm else 'مختارات المحرر'), file=sys.stderr)
    except Exception:
        pass
    for s, f, age, fact in upd[:40]:
        print('update not applied: %s (%s, %.1fh) - %s' % (s, f, age, fact), file=sys.stderr)


if __name__ == '__main__':
    if '--merge-content' in sys.argv:
        merge_content_from_main()
    else:
        main()
        # الحارسين التحذيريين بعد البناء (main 26/12 17:05): تحذير بس، عمره ما يوقف بناء
        try:
            post_build_checks()
        except Exception as _pbc:
            print('ed slug not live: SKIPPED (%r)' % (_pbc,), file=sys.stderr)
        # العدّاد بيقيس صفحات مش تكرارات (main 22/12 2:47): الرقم القديم كان بيعدّ
        # كل onerror في كل ملف فطلع ١٦٨٠٤ على موقع فيه ١٩٢٩ صفحة. الرقم المستحيل
        # أسوأ من مفيش رقم، فلو العدد طلع أكبر من صفحات الموقع البناء بيقول FAILED.
        try:
            import re as _re3
            _nd = os.path.join(DIST, 'news')
            _pages = [_x for _x in os.listdir(_nd)
                      if os.path.isfile(os.path.join(_nd, _x, 'index.html'))]
            _with = 0
            _frames = {}
            for _dn in _pages:
                try:
                    _h = open(os.path.join(_nd, _dn, 'index.html'), encoding='utf-8').read()
                except OSError:
                    continue
                _ms = _re3.findall(r"this\.onerror=null;this\.src='([^']*)'", _h)
                if not _ms:
                    continue
                _with += 1
                for _m2 in set(_ms):
                    _frames[_m2] = _frames.get(_m2, 0) + 1
            if _with > len(_pages):
                print('onerror: FAILED - %d pages counted, only %d news pages exist'
                      % (_with, len(_pages)), file=sys.stderr)
            else:
                print('onerror: %d distinct fallbacks across %d pages (of %d news pages)'
                      % (len(_frames), _with, len(_pages)), file=sys.stderr)
        except Exception as _exc:
            print('onerror: SKIPPED (%r)' % (_exc,), file=sys.stderr)
    try:
        check_links()
    except SystemExit:
        raise
    except Exception as _cl:
        print('links: SKIPPED (%r)' % (_cl,), file=sys.stderr)
    # (main 31/12 16:02) العدّاد بقى بيقيس **أخبار** مش صفوف، والمقام قبل الرقم:
    # عدد الأجزاء والصفوف اللي اتفحصت، وبعده عدد السلَغ المختلفة. سطر لوج بس.
    try:
        print('edition: section override scanned %d part row(s) of %d row(s) \u00b7 %d slug(s) disagree with the wire \u00b7 override %s \u00b7 dropped %d stale row(s)'
              % (SEC_SCAN[1], SEC_SCAN[0], len(SEC_MIS),
                 'ON' if SEC_OVERRIDE_ON else 'OFF', len(SEC_DROP)), file=sys.stderr)
        print('edition: override kept %d editorial section(s) over the wire%s'
              % (len(SEC_KEPT), (': ' + ' \u00b7 '.join('%s %s' % (k, v[1]) for k, v in SEC_KEPT[:8]))
                 if SEC_KEPT else ''), file=sys.stderr)
        if SEC_MIS:
            print('edition: section override slugs %s'
                  % ' \u00b7 '.join('%s %s\u2192%s' % (k, v[0], v[1])
                                     for k, v in list(SEC_MIS.items())[:6]), file=sys.stderr)
    except Exception as _so_exc:
        print('section override: line failed (%r)' % (_so_exc,), file=sys.stderr)
    fb_usage_flush()
