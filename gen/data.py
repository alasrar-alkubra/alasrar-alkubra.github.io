"""طبقة البيانات: قراءة الموجز، وسحب مصادر حية، وتنسيق الوقت والأسماء."""
import json, os, re, html, hashlib, datetime, urllib.request
from email.utils import parsedate_to_datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TZ = datetime.timezone(datetime.timedelta(hours=2))
UA = 'Mozilla/5.0 (Linux; Android 13; SM-A536B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Mobile Safari/537.36'
YT_CHANNEL = 'UCKKI5UmiAbPG5kJNMLwYP9g'
YT_URL = 'https://www.youtube.com/channel/' + YT_CHANNEL

AR = '٠١٢٣٤٥٦٧٨٩'
MONTHS = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر']
DAYS = ['الاثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت', 'الأحد']

def ar(s):
    # أرقام غربية في الموقع كله: العين الواحدة لا ترى ٤:٣٣ و4:33 معًا
    return str(s)

def clock(dt):
    h = dt.hour % 12
    if h == 0:
        h = 12
    return '%s:%s %s' % (ar(h), ar('%02d' % dt.minute), 'ص' if dt.hour < 12 else 'م')

def when(dt, now=None):
    """وقت الخبر كما يقرأه القارئ (main 20/12 02:39): خبر النهاردة وقته وحده، وخبر من يوم
    سابق تاريخه «14 ديسمبر»، وخبر من سنة سابقة «14 ديسمبر 2025». قارئ بيشوف «6:32 م» على
    خبر من 14 ديسمبر بيفتكره النهاردة."""
    if not dt:
        return ''
    if getattr(dt, 'tzinfo', None) is None:
        dt = dt.replace(tzinfo=TZ)
    if now is None:
        now = datetime.datetime.now(TZ)
    if getattr(now, 'tzinfo', None) is None:
        now = now.replace(tzinfo=TZ)
    d = dt.astimezone(TZ)
    n = now.astimezone(TZ)
    if d.date() == n.date():
        return clock(dt)
    if d.year == n.year:
        return '%d %s' % (d.day, MONTHS[d.month - 1])
    return '%d %s %d' % (d.day, MONTHS[d.month - 1], d.year)


def pub_dt(s, now=None):
    """وقت النشر: مصدر واحد لكل توقيت في الموقع.
    بعض المصادر تكتب توقيت القاهرة وتسمّيه GMT، فيتقدم الخبر ساعتين ويظهر
    بوقت لم يأت بعد. نقرأ الوقت كما ورد، وإن تجاوز لحظة البناء نعيد تفسيره
    بتوقيت القاهرة. ولا يظهر خبر بوقت لاحق لوقت آخر تحديث للصفحة."""
    s = (s or '').strip()
    if not s:
        return None
    try:
        dt = parsedate_to_datetime(s)
    except Exception:
        try:
            dt = datetime.datetime.fromisoformat(s.replace('Z', '+00:00'))
        except Exception:
            # تواريخ رقمية زي 12/16/2026 3:18:56 PM (فيد مصراوي): مش RFC ولا ISO.
            # الشهر أولًا لما أول رقم 12 أو أقل والتاني أكبر منه، وإلا اليوم أولًا.
            dt = None
            _m = re.match(r'^(\d{1,2})/(\d{1,2})/(\d{4})(?:\s+(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([AaPp][Mm])?)?$', s)
            if _m:
                _a, _b, _y = int(_m.group(1)), int(_m.group(2)), int(_m.group(3))
                _mo, _da = (_a, _b) if _a <= 12 and (_b > 12 or _a <= 12) else (_b, _a)
                _hh, _mi, _ss = int(_m.group(4) or 0), int(_m.group(5) or 0), int(_m.group(6) or 0)
                _ap = (_m.group(7) or '').upper()
                if _ap == 'PM' and _hh < 12:
                    _hh += 12
                if _ap == 'AM' and _hh == 12:
                    _hh = 0
                try:
                    dt = datetime.datetime(_y, _mo, _da, _hh, _mi, _ss, tzinfo=TZ)
                except Exception:
                    dt = None
            if dt is None:
                return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    wall = dt.replace(tzinfo=None)
    dt = dt.astimezone(TZ)
    now = now or datetime.datetime.now(TZ)
    limit = now + datetime.timedelta(minutes=2)
    if dt > limit:
        dt = wall.replace(tzinfo=TZ) if wall <= limit.replace(tzinfo=None) else now
    return dt

def day(dt):
    # اليوم محسوب من التاريخ نفسه، لا من نص ثابت
    return ar('%s %d %s %d' % (DAYS[dt.weekday()], dt.day, MONTHS[dt.month - 1], dt.year))

def rel(dt, now):
    d = now - dt
    m = int(d.total_seconds() // 60)
    if m < 1: return 'الآن'
    if m < 60: return 'قبل %s دقيقة' % ar(m)
    h = m // 60
    if h == 1: return 'قبل ساعة'
    if h == 2: return 'قبل ساعتين'
    if h < 24: return 'قبل %s ساعات' % ar(h)
    if h < 48: return 'أمس'
    return day(dt)

def iso(dt):
    return dt.isoformat(timespec='minutes')

def strip_tags(s):
    s = re.sub(r'<[^>]+>', ' ', s or '')
    s = html.unescape(s)
    return re.sub(r'\s+', ' ', s).strip()

def fetch(url, timeout=25, ua=None):
    req = urllib.request.Request(url, headers={'User-Agent': ua or UA, 'Accept-Language': 'ar,en;q=0.7'})
    return urllib.request.urlopen(req, timeout=timeout).read()

def rss(url, ua=None, timeout=25):
    raw = fetch(url, ua=ua, timeout=timeout).decode('utf-8', 'replace')
    out = []
    for it in re.findall(r'<item[ >](.*?)</item>', raw, re.S):
        def g(t):
            m = re.search(r'<%s[^>]*>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</%s>' % (t, t), it, re.S)
            return html.unescape(m.group(1)).strip() if m else ''
        link = g('link')
        if not link: continue
        dt = pub_dt(g('pubDate'))
        if dt is None:
            continue
        body = strip_tags(g('content:encoded'))
        # صورة المصدر نفسه: نُشير إلى رابطها ولا نستضيفها
        img = ''
        cands = (re.findall(r'<media:content[^>]*url="([^"]+)"', it)
                 + re.findall(r'<media:thumbnail[^>]*url="([^"]+)"', it)
                 + re.findall(r'<enclosure[^>]*url="([^"]+)"', it)
                 + re.findall(r'<img[^>]+src="([^"]+)"', it))
        for c in cands:
            c = html.unescape(c).strip()
            if re.search(r'\.(?:jpe?g|png|webp)(?:\?|$)', c, re.I) or 'image' in c.lower():
                img = c
                break
        out.append({'title': strip_tags(g('title')), 'link': link, 'desc': strip_tags(g('description')),
                    'body': body, 'cat': g('category'), 'dt': dt, 'img': img})
    return out

TRANS = {'ا':'a','أ':'a','إ':'a','آ':'a','ب':'b','ت':'t','ث':'th','ج':'j','ح':'h','خ':'kh','د':'d','ذ':'dh',
         'ر':'r','ز':'z','س':'s','ش':'sh','ص':'s','ض':'d','ط':'t','ظ':'z','ع':'a','غ':'gh','ف':'f','ق':'q',
         'ك':'k','ل':'l','م':'m','ن':'n','ه':'h','و':'w','ي':'y','ى':'a','ة':'a','ء':'','ئ':'e','ؤ':'o','ﻻ':'la'}

def slug(text, salt=''):
    t = ''.join(TRANS.get(c, c if c.isascii() else '') for c in text)
    t = re.sub(r'[^A-Za-z0-9]+', '-', t).strip('-').lower()
    t = re.sub(r'-{2,}', '-', t)[:60].strip('-')
    if not t: t = 'item'
    return t + '-' + salt

KEY = [
 ('teknologia', 'ذكاء اصطناعي|هاتف|إنترنت|جوجل|أبل|مايكروسوفت|تطبيق|رقمي|اختراق|هجمات إلكترونية|روبوت|ناسا|تلسكوب|إنفيديا|ميتا|بيانات|شبكات|منصة|درب التبانة|ثقب أسود|ثقوب سوداء|مجرة|فلك|فلكي|كواكب|نيزك|مذنب|مسبار|الفضاء|مرصد|فيزياء|كيمياء|علم الأحياء|بيولوجيا'),
 ('sihha', 'صحة|مرض|لقاح|فيروس|علاج|دواء|مستشفى|سرطان|وباء|طبي|أنيميا|سمنة|إشعاعي|دراسة'),
 ('riyada', 'مباراة|الدوري|كأس|منتخب|فريق|لاعب|كرة|هدف|الأهلي|الزمالك|بيراميدز|هدفًا|ملعب|الجبلاية'),
 ('iqtisad', 'اقتصاد|دولار|أسعار|بورصة|نفط|استثمار|تجارة|تضخم|بنك|عملة|تمويل|ميزانية|ذهب|جنيه|فائدة|التموين|الخبز'),
 ('tarikh', 'تاريخ|جغرافيا|أثري|حضارة|متحف|آثار|اليونسكو|معبد|هرم|مقبرة|نقوش|دير|قلعة'),
 ('misr', 'مصر|القاهرة|السيسي|الجنيه|الأزهر|الإسكندرية|المحافظات|التعليم|التموين|وزارة الصحة'),
 ('siyasa', 'برلمان|انتخابات|رئيس الوزراء|وزير|حكومة|مجلس النواب|الكنيست|ترامب|بوتين|خامنئي|الشرع|سياسة|دبلوماسي|إسرائيل|نتنياهو|أولمرت|آيزنكوت|إيزنكوت|الصهيوني|المعارضة الإسرائيلية'),
 ('arabi', 'السعودية|الإمارات|لبنان|سوريا|اليمن|العراق|الأردن|فلسطين|غزة|ليبيا|تونس|الجزائر|المغرب|السودان|قطر|الكويت|البحرين|عُمان|بيروت|دمشق|صنعاء|بغداد|دارفور|الرياض|جدة'),
]
CATMAP = {'سياسة': 'siyasa', 'رياضة': 'riyada', 'اقتصاد': 'iqtisad', 'علوم': 'teknologia', 'موسوعة': 'tarikh', 'أخبار': ''}

def _rx(pat):
    parts = [p for p in pat.split('|') if p]
    pre = '(?:ال|وال|بال|لل|و|ب|ل|ف|ك)?'
    return re.compile('|'.join('(?<![\\w])' + pre + p + '(?![\\w])' for p in parts))


KEY_RX = [(sec, _rx(pat)) for sec, pat in KEY]
EGYPT = _rx('مصر|القاهرة|الجيزة|الإسكندرية|السيسي|مدبولي|الأزهر|النيل|السد العالي|سيناء|الصعيد|الدلتا|المحافظات|التموين|المصريين|مصري')
# محافظة أو مدينة أو إدارة أمنية مصرية: الخبر مصري مهما كان العنوان
GEO_EG = _rx('الفيوم|الجيزة|الإسكندرية|القاهرة|بني سويف|المنيا|أسيوط|سوهاج|قنا|الأقصر|أسوان|البحر الأحمر|الوادي الجديد|مطروح|البحيرة|كفر الشيخ|الغربية|المنوفية|القليوبية|الشرقية|الدقهلية|دمياط|بورسعيد|الإسماعيلية|السويس|شمال سيناء|جنوب سيناء|العريش|شبرا|المحلة|طنطا|الزقازيق|بنها|دمنهور|المنصورة|مدينة نصر|المعادي|حلوان|الوراق|إمبابة|فيصل|الهرم|أمن الفيوم|مديرية الأمن|إدارة البحث الجنائي')
HAW = _rx('حادث|حوادث|مصرع|إصابات|أصيب|إصابة في|ضبط|حبس|جريمة|حريق|غرق|النيابة|محكمة|جنح|جنايات|سجن|مخدرات|قتل|قتيل|مشاجرة|اعتداء|سرقة')
# قسم عالمي لا يقبل إلا فعلًا خارجيًا
FOREIGN = _rx('أمريكا|واشنطن|ترامب|إسرائيل|غزة|فلسطين|لبنان|سوريا|العراق|إيران|تركيا|روسيا|أوكرانيا|الصين|اليابان|كوريا|الهند|باكستان|أوروبا|الاتحاد الأوروبي|الناتو|بريطانيا|فرنسا|ألمانيا|إيطاليا|إسبانيا|كندا|البرازيل|المكسيك|فنزويلا|الأرجنتين|السعودية|الإمارات|قطر|الكويت|البحرين|عُمان|اليمن|السودان|ليبيا|تونس|الجزائر|المغرب|موريتانيا|الصومال|إثيوبيا|كينيا|نيجيريا|أفريقيا|آسيا|أستراليا|نيوزيلندا')
# مصر تكون موضوع الخبر لا مجرد كلمة عابرة: نبدأ بمصر، أو يقع الحدث فيها، أو تكون الجهة مصرية
EGYPT_HEAD = re.compile(r'^\s*(مصر|المصريون|المصري|القاهرة|الإسكندرية|الجيزة|السيسي|مدبولي|الأزهر)')
EGYPT_PLACE = re.compile(r'(?:^|[\s،:.])(في مصر|بمصر|داخل مصر|أنحاء مصر)(?:[\s،:.]|$)')
EGYPT_INST = re.compile(r'المصرية|السيسي|مدبولي|الأزهر|السد العالي|النيابة العامة|وزارة الداخلية')
FOREIGN_PLACE = re.compile(r'إيران|أوكرانيا|روسيا|الصين|أمريكا|الولايات المتحدة|فرنسا|تركيا|إسرائيل|السعودية|الإمارات|قطر|الكويت|اليمن|سوريا|لبنان|العراق|ليبيا|تونس|الجزائر|المغرب|السودان|بريطانيا|ألمانيا|الهند|باكستان|أفغانستان|فلسطين|غزة|اليابان|كوريا|إيطاليا|إسبانيا|نيجيريا|إثيوبيا|النيجر|مالي|الصومال')


FOREIGN_HERE = re.compile(r'(?:في|ب|داخل|إلى)\s+(?:' + FOREIGN_PLACE.pattern + r')')
EGYPT_WORD = re.compile(r'(?:^|[\s«"\'\-(])مصر(?:[\s»"\'\-):،.]|$)')
EGYPT_ADJ = re.compile(r'مصري|مصرية|المصري|المصرية|المصريون|مصرياً|مصريا')


def egypt_subject(title):
    """مصر موضوع الخبر: تبدأ به، أو يقع الحدث فيها، أو تكون فاعلة/صاحبة الشأن، لا مجرد ذكر."""
    t = (title or '').strip()
    if not t:
        return False
    if EGYPT_HEAD.match(t) or EGYPT_PLACE.search(t):
        return True
    mentions = bool(EGYPT_WORD.search(t) or EGYPT_ADJ.search(t) or EGYPT_INST.search(t))
    if not mentions:
        return False
    # ذكر مصر مع بلد أجنبي آخر في العنوان، ومصر ليست البداية ولا مكان الحدث: الخبر عن غيرها
    if FOREIGN_PLACE.search(t) and not EGYPT_PLACE.search(t):
        return False
    return True
HIST = _rx('تاريخ|نابليون|حضارة|آثار|متحف|مومياء|قديما|قديماً|الحملة الفرنسية')


def classify(title, desc, hint=''):
    if hint in CATMAP and CATMAP[hint]:
        return CATMAP[hint]
    text = title + ' ' + desc
    score = {}
    for sec, rx in KEY_RX:
        n = len(rx.findall(text))
        if not n:
            continue
        score[sec] = n + 2 * len(rx.findall(title))
    if HIST.search(title):
        return 'tarikh'
    if GEO_EG.search(title + ' ' + desc):
        return 'hawadeth' if HAW.search(title + ' ' + desc) else 'misr'
    best = max(score.items(), key=lambda kv: kv[1])[0] if score else 'akhbar'
    if egypt_subject(title) and best not in ('riyada', 'tarikh'):
        return 'misr'
    if best == 'misr':
        # مجرد ذكر مصر لا يكفي: نُعيد الخبر إلى قسمه الحقيقي
        score.pop('misr', None)
        best = max(score.items(), key=lambda kv: kv[1])[0] if score else ('alami' if FOREIGN.search(title or '') else 'akhbar')
    return best

def clean_paras(desc):
    lines = [l.strip() for l in re.split(r'\n+', desc or '')]
    keep = []
    for l in lines:
        if not l: continue
        if l.startswith('#') or l.startswith('تابع') or l.startswith('اشترك'): continue
        keep.append(l)
    return keep

def urls_in(text):
    return re.findall(r'https?://[^\s\)\]»،]+', text or '')
