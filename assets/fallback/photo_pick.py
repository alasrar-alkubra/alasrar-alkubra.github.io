# -*- coding: utf-8 -*-
"""photo_pick.py — يختار لكل خبر صورة حقيقية من المكتبة المحلية، أو لا صورة.

يستدعيه البناء هكذا:

    import photo_pick
    res = photo_pick.pick(entry, used=set())
    # res = {'action': 'photo', 'id', 'file', 'credit_ar', 'licence', 'licence_url', 'author',
    #        'caption_ar', 'why'}            أو
    #       {'action': 'card', 'why': '...'}

لا يحتاج أي مكتبة خارجية، ولا شبكة: يقرأ index.json وsubjects.json من مجلد الملف نفسه.
"""
import json
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))
_INDEX = {'frames': None, 'by_id': None, 'subjects': None}

AR_DIAC = re.compile(r'[\u064B-\u0652\u0670\u0640]')


def norm(s):
    """تطبيع عربي: بلا تشكيل ولا تطويل، وألف/ياء/هاء موحّدة."""
    s = AR_DIAC.sub('', s or '')
    s = s.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
    s = s.replace('ى', 'ي').replace('ة', 'ه')
    return ' '.join(s.split())


def _load():
    if _INDEX['frames'] is None:
        with open(os.path.join(BASE, 'index.json'), encoding='utf-8') as fh:
            data = json.load(fh)
        frames = data['frames'] if isinstance(data, dict) else data
        _INDEX['frames'] = frames
        _INDEX['by_id'] = {f['id']: f for f in frames}
        with open(os.path.join(BASE, 'subjects.json'), encoding='utf-8') as fh:
            _INDEX['subjects'] = json.load(fh)['subjects']
        for s in _INDEX['subjects']:
            s['_n'] = [norm(a) for a in s['aliases']]
    return _INDEX


def _text(entry):
    """(العنوان، بقية الخبر): الاسم في العنوان أقوى من الاسم في المتن."""
    head = norm(entry.get('headline') or entry.get('title') or '')
    rest = [entry.get('standfirst') or entry.get('summary') or '']
    body = entry.get('body') or []
    if isinstance(body, list):
        rest.extend(body[:1])
    elif isinstance(body, str):
        rest.append(body[:400])
    return head, norm(' '.join(rest))


PREFIX = '\u0644\u0628\u0648\u0643\u0641'   # ل ب و ك ف: حروف تُلصق بالاسم في العربية


def _find(text, a):
    """موضع الاسم في النص، مع السماح بحرف جر ملتصق (بالرياض، لمصر، وغزة)."""
    pat = r'(?:^|[^\u0621-\u064A]|[' + PREFIX + r'])(' + re.escape(a) + r')(?![\u0621-\u064A])'
    m = re.search(pat, text)
    return m.start(1) if m else -1


def _hits(head, rest, subjects):
    """مطابقات العنوان أولاً؛ الموضوعات العامة (شيء/ظاهرة) لا تُطابق إلا في العنوان."""
    out = []
    for s in subjects:
        best = None
        for a in s['_n']:
            if len(a) < 3:
                continue
            pos = _find(head, a)
            if pos >= 0:
                best = (0, pos) if best is None else min(best, (0, pos))
                continue
            # المكان والشخص والجهة من العنوان وحده (قاعدة المكتب: المكان يُقرأ من العنوان،
            # لا من المتن؛ ومن هنا دخلت صورة الخليج على خبر استثمار في موزمبيق).
        if best is not None:
            out.append((best[0], best[1], len(max(s['_n'], key=len)), s))
    return out



# لا تُستخدم هذه الصورة لهذه الكلمات: مدينة على خبر حادث توهّم أنها مسرحه،
# ومصفاة عامة على خبر مصفاة باسمها، ومبنى مؤسسة على خبر لقاء دبلوماسي.
VETO = {
    'belgrade-city': ['ذخيرة', 'قتيل', 'قتلى', 'مصنع'],
    'belgrade-city-2': ['ذخيرة', 'قتيل', 'قتلى', 'مصنع'],
    'airport-apron': ['إطار', 'الإطارات', 'الكرة الطائرة', 'كرة الطائرة', 'الطائرة الشراعية', 'طائرة ورقية'],
    'damascus-ablaq': ['الأمن السوري', 'شرطة', 'اعتقال', 'توقيف', 'أوقف'],
    'moscow-st-basil': ['أوديسا', 'سفن شحن'],
    'washington-capitol': ['عبد العاطي', 'باكستان', 'بحثا'],
    'oil-refinery': ['دانجوتي', 'هرمز', 'ناقلات نفط'],
    'darfur-el-fasher': ['عقوبات', 'مجلس الأمن'],
    'zamalek-sc': ['ديربي'],
    # 15 Dec: صورة سوق الخضار العامة على أخبار ضبط ومصادرة، لا على أخبار الأسعار
    'food-market': ['ضبط', 'ضبطت', 'مصادرة', 'مصادره', 'مجهولة المصدر', 'منتهية الصلاحية',
                    'فاسدة', 'تهريب', 'حجز', 'احتكار', 'اعدام', 'إعدام'],
    # 15 Dec: مبنى مجلس النواب المصري على أخبار برلمانات أخرى
    'parliament-of-egypt': ['البرلمان العربي', 'البرلمان الأوروبي', 'البرلمان الأفريقي', 'برلمان الكويت',
                             'النواب الكويتي', 'البرلمان الكويتي', 'مجلس النواب الكويتي', 'البرلمان الإيراني',
                             'مجلس النواب الإيراني', 'البرلمان العراقي', 'مجلس النواب العراقي', 'الكنيست'],
    # 15 Dec: «سيول» في عنوان كوريا عاصمة لا فيضاناً
    'weather-flood': ['كوريا', 'بيونغ يانغ', 'بيونغ يانج', 'سيول الكورية'],
    # 14 Dec: صور عامة ظهرت على أخبار ليست عنها
    'medicine-pills': ['هيئة الدواء', 'مطهر', 'محلول', 'لقاح', 'عبوات مجهولة'],
    'tehran-milad-night': ['عبد العاطي', 'باكستان'],
    'alexandria-corniche': ['للأسمنت', 'أسمنت', 'رأس المال'],
    'alexandria-2': ['للأسمنت', 'أسمنت', 'رأس المال'],
    'alexandria-harbour': ['للأسمنت', 'أسمنت', 'رأس المال'],
    'luxor-temple-gate': ['مقبرة', 'اكتشاف', 'آثار', 'توابيت'],
    # 14 Dec: «النيل» في «النيل الأبيض» ولاية سودانية، لا نهر القاهرة
    'weather-snow': ['حقنة', 'حقن', 'لقاح', 'إنفلونزا', 'انفلونزا', 'زكام', 'نزلة', 'أعراض'],
    'weather-rain': ['شح الأمطار', 'شح المطر', 'قلة الأمطار', 'ندرة الأمطار', 'انحباس', 'جفاف'],
    'weather-lightning': ['شح الأمطار', 'شح المطر', 'قلة الأمطار', 'ندرة الأمطار', 'انحباس', 'جفاف'],
    'nile-cairo': ['النيل الأبيض', 'النيل الأزرق', 'السودان', 'الخرطوم', 'جوبا', 'إثيوبيا', 'أوغندا', 'كينيا', 'ورد النيل', 'سوهاج'],
}

# خبر حادث (قتل، قصف، انفجار، هجوم، مظاهرة، مباراة، جنازة، اكتشاف أثري، حريق، غرق، اعتقال،
# محاكمة، ضبط، سرقة، حادث طريق...): لا صورة بديلة عليه. الشخص المُسمّى في العنوان يبقى،
# وصورة المكان العامة تبقى فقط إذا كانت مصرّحاً بأنها «صورة عامة» (general_view).
INCIDENT = (
    'استهداف', 'استهدف', 'استهدفت', 'تفجير', 'اعتداء', 'اعتداءات',
    'قتل', 'قتيل', 'قتلى', 'مقتل', 'مصرع', 'مصاب', 'مصابين', 'إصابة', 'أصيب', 'جرحى',
    'انفجار', 'قصف', 'غارة', 'هجوم', 'إطلاق نار', 'اشتباك', 'مظاهرة', 'احتجاز', 'جنازة',
    'تشييع', 'مباراة', 'يفوز', 'فوز', 'محاكمة', 'اعتقال', 'توقيف', 'ضبط', 'حريق', 'غرق',
    'زلزال', 'اعتداء', 'إعدام', 'اكتشاف', 'اقتحام', 'سرقة', 'جريمة', 'حادث', 'تصادم',
    'حبس', 'تجديد حبس', 'نيابة', 'محكمة', 'تدمير', 'دمر', 'قصف',
)


def _incident(head):
    return any(norm(w) in head for w in INCIDENT)


# خبر ضبط أو تهريب أو حجز: موضوعه البضاعة أو الحيوان، لا المدينة التي وقع فيها.
# وصورة المدينة العامة عليه حشو لا خبر، ولو كان اسم المدينة في العنوان
# («إعادة 10 صقور نادرة ضُبطت في مطار القاهرة»: القاهرة هنا ظرف لا موضوع).
SEIZURE = ('ضبط', 'ضبطت', 'مصادره', 'مصادرة', 'تهريب', 'احباط', 'حجز')
ANIMAL = ('صقر', 'صقور', 'طير', 'طيور', 'حيوان', 'حيوانات', 'كلب', 'كلاب', 'اسد', 'اسود',
          'خيل', 'خيول', 'مواشي', 'اسماك', 'جمل', 'جمال', 'غزال', 'غزلان', 'تمساح', 'افعي')


def _has(head, words):
    """مطابقة بالكلمة لا بالجزء: «شح» لا تُطابق «ترشح»، و«قتل» تُطابق «مقتل» من _find."""
    return any(_find(head, norm(w)) >= 0 for w in words)


def _seizure_or_animal(head):
    return _has(head, SEIZURE + ANIMAL)


# المكان داخل اسم جهة أو شركة ليس ذكراً للمكان: «نادي قطر»، «شركة الإسكندرية للأسمنت»،
# «مطار القاهرة». صورة المدينة على خبر النادي أو الشركة حشو، ولا تُقرأ على أنها الخبر.
# فعالية داخل مؤسسة (يوم علمي، مؤتمر، ندوة، محاضرة، ورشة، تكريم): صورة المبنى أو اللافتة
# تقف مكان المؤسسة المسمّاة، وهي ممنوعة (القسم 2، البند 6). الحدث في المؤسسة يأخذ بطاقة.
INSTITUTION_EVENT = ('يوم علمي', 'مؤتمر', 'ندوة', 'محاضرة', 'ورشة', 'احتفال', 'تكريم', 'افتتاح', 'ملتقى')

# «النيل» في «جائزة النيل» و«ورد النيل» و«النيل الأبيض» ليس النهر. الإطار لا يُستخدم
# إلا إذا كان الخبر عن النهر: نهر، مياه، فيضان، سد، جفاف، شح.
FRAME_REQUIRES = {'nile-cairo': ('نهر', 'مياه', 'فيضان', 'سد', 'جفاف', 'شح')}

NAME_MARKERS = ('نادي', 'شركه', 'بنك', 'هيئه', 'مؤسسه', 'جامعه', 'مصنع', 'مستشفي', 'فريق', 'مطار')


def _place_is_counterparty(head, aliases):
    """المكان بعد «مع» طرفٌ في اتفاق أو مباحثات، لا موضوع الخبر: صورة المدينة عليه حشو."""
    for a in aliases:
        for m in re.finditer(re.escape(a), head):
            before = head[:m.start()].split()
            if before and before[-1] == 'مع':
                return True
    return False


def _place_in_name(head, aliases):
    """كل ظهور للمكان في العنوان ملتصق باسم جهة/شركة قبله."""
    for a in aliases:
        for m in re.finditer(re.escape(a), head):
            before = head[:m.start()]
            w = before.split()[-1] if before.split() else ''
            w2 = w
            while w2.startswith('ال'):
                w2 = w2[2:]
            if w in NAME_MARKERS or w2 in NAME_MARKERS:
                return True
    return False

MAX_REPEAT = 3

# الشيء المسمّى في العنوان: إطار الشيء يُسمح له على صف حادث أو ضبط فقط إذا كان العنوان
# يسمّي الشيء نفسه - هاتف، بيانات، شرائح، أوراق. رف الخضار على خبر ضبط اللحوم يبقى ممنوعاً
# لأن الرف ليس مسمّىً في العنوان، والموبايل على خبر بيع بيانات العملاء مسموح لأنه هو الخبر.
NAMED_THING = ('هاتف', 'الهاتف', 'الهواتف', 'موبايل', 'بيانات', 'بيانات عملاء', 'شريحة', 'شرائح',
               'أوراق', 'مستندات', 'وثائق', 'صيدلية', 'الصيدلية', 'صيدليات',
               'ميكروباص', 'الميكروباص', 'ميكروباصات',
               'قطار', 'القطار', 'القطارات',
               'مخبز', 'المخبز', 'مخابز')


# إطار شيء مصوَّر خارج مصر (صيدلية أميركية، ممر مستشفى في نيو أورلينز) يصلح لخبر عام عن
# الدواء أو المستشفيات، ولا يصلح لخبر يسمّي مكاناً مصرياً بعينه: يُقرأ بلداً آخر.
# سليمان، 16/12: «not fine on a story specifically about an Egyptian pharmacy».
EGYPT_SECTIONS = ('misr', 'محليات', 'مصر', 'egypt')

# الحكم على «الخبر مصري» لا يأتي من العنوان وحده: عنوان بلا مكان على قسم مصر مصريٌّ،
# وكذلك خبر يحمل مكاناً مصرياً في مقدمة أو متن أو حقل مكان من الوير.
def _story_is_egypt(entry, head, rest):
    sec = str(entry.get('section') or '').strip().lower()
    if sec in EGYPT_SECTIONS:
        return True
    ctry = str(entry.get('country') or '').strip().lower()
    if ctry in ('مصر', 'egypt', 'eg'):
        return True
    ctx = ' '.join([head, rest,
                    str(entry.get('place') or ''), str(entry.get('governorate') or ''),
                    str(entry.get('city') or ''), str(entry.get('standfirst') or ''),
                    str(entry.get('summary') or '')])
    return _has(norm(ctx), EGYPT_PLACES)

EGYPT_PLACES = (
    'القاهرة', 'الجيزة', 'الإسكندرية', 'الاسكندرية', 'الدقهلية', 'المنصورة', 'البحيرة', 'دمنهور',
    'كفر الشيخ', 'الغربية', 'طنطا', 'المحلة', 'المنوفية', 'شبين الكوم', 'القليوبية', 'بنها',
    'الشرقية', 'الزقازيق', 'دمياط', 'بورسعيد', 'الإسماعيلية', 'الاسماعيلية', 'السويس', 'شمال سيناء',
    'العريش', 'جنوب سيناء', 'شرم الشيخ', 'الفيوم', 'بني سويف', 'المنيا', 'أسيوط', 'اسيوط', 'سوهاج',
    'قنا', 'الأقصر', 'الاقصر', 'أسوان', 'اسوان', 'البحر الأحمر', 'الغردقة', 'الوادي الجديد',
    'مطروح', 'مرسى مطروح', 'العلمين'
)

# سليمان، 16/12: «الفريم اللي بيطابق الموضوع يغلب مشهد المدينة العام لما الموضوع نفسه هو الخبر».
# الكورنيش لا يقول شيئاً عن صيدلية، والصيدلية تقول. المكان صار آخر الترتيب.
PRIORITY = {'person': 0, 'org': 1, 'object': 2, 'phenomenon': 3, 'place': 4}


# --- 16/12، قرار سليمان: صورة مدينة أو دولة ممنوعة على خبر دولة تانية ---------------
# «تل أبيب» جنب خبر عن دمشق تُقرأ علاقةً غير موجودة، ولو كُتب تحتها «صورة عامة».
# الدولة المقصودة في الخبر تُقرأ من أول مكان مسمّى في العنوان؛ وإطار من دولة أخرى يُحجب.
def _country_by_subject(idx):
    if _INDEX.get('country') is not None:
        return _INDEX['country']
    m = {}
    for s in idx['subjects']:
        cs = set()
        for f in s['frames']:
            fr = idx['by_id'].get(f)
            if fr and fr.get('country'):
                cs.add(fr['country'])
        if len(cs) == 1:
            m[s['label']] = cs.pop()
    _INDEX['country'] = m
    return m


# 17/12: دولة الفاعل ليست مكان الخبر. «إسرائيل تقتل عبد الرحمن أبو عون» أول مكان فيها
# إسرائيل، لكن الخبر عن غزة؛ فصورة تل أبيب عليه تُقرأ خطأً. المكان المتبوع بفعل عنف
# يُسجَّل «دولة فاعل»، وإطارها يُحجب على صفوف الحادث.
VIOLENCE_AFTER = ('تقتل', 'قتل', 'قتلت', 'قصفت', 'تقصف', 'قصف', 'هاجمت', 'تهاجم', 'استهدفت',
                  'تستهدف', 'ضربت', 'تدمر', 'دمرت', 'اقتحمت', 'اعتقلت', 'توغل')


def _actor_country(idx, head):
    cm = _country_by_subject(idx)
    for h in sorted(_hits(head, '', idx['subjects']), key=lambda x: x[1]):
        lab = h[3]['label']
        if lab not in cm:
            continue
        after = head[h[1]:]
        word = after.split()[1] if len(after.split()) > 1 else ''
        if word in VIOLENCE_AFTER:
            return cm[lab]
    return None


def _story_country(idx, head):
    cm = _country_by_subject(idx)
    best = None
    for h in _hits(head, '', idx['subjects']):
        if h[3]['label'] in cm and (best is None or h[1] < best[1]):
            best = h
    return cm.get(best[3]['label']) if best else None


# --- 16/12، قرار سليمان: خبر رياضي مالوش صورة رياضية ياخد فريم القسم ----------------
# بوابة جدة القديمة على خبر لاعب لا تُقرأ رياضة ولا تُضيف. الاستثناء: خبر عن ملعب أو
# مدينة مستضيفة، وساعتها صورة المدينة ليها معنى.
SPORT_SECTION = ('riyada', 'sport', 'sports', 'رياضه')
SPORT_WORDS = ('مباراه', 'مباريات', 'الدوري', 'كاس', 'لاعب', 'لاعبين', 'لاعبه', 'فريق', 'منتخب',
               'اولمبياد', 'بطوله', 'مونديال', 'مدرب', 'تصفيات', 'جودو', 'ملاكمه', 'تنس',
               'سباحه', 'العاب', 'ملعب', 'استاد')
SPORT_FRAMES = {'sport-stadium', 'sport-stadium-2', 'sport-football', 'sport-football-2',
                'zamalek-sc'}
# الاستثناء: خبر عن ملعب أو مدينة مستضيفة - أي عنوان فيه ملعب/استضافة أو اسم بطولة مع مكان،
# فصورة المدينة ساعتها ليها معنى (شرم الشيخ وبطولة الجودو). خبر لاعب في نادي مدينة لا يمرّ.
HOST_WORDS = ('ملعب', 'استاد', 'صاله', 'يستضيف', 'تستضيف', 'استضافه',
              'بطوله', 'دوري', 'كاس', 'اولمبياد', 'مونديال', 'دوره')


def _is_sport(entry, head):
    sec = str(entry.get('section') or '').strip().lower()
    if sec in SPORT_SECTION:
        return True
    return _has(head, SPORT_WORDS)


# 17/12: مدينة داخل نفس البلد. «أسوان: افتتاح محطة وقود» كانت تاخد مسجد القاهرة لأن
# قاعدة الدولة تمرّ (الاتنين مصر). المدينة المسمّاة في العنوان تحدد إطار المكان المسموح؛
# وأسماء الدول في الأسماء المستعارة (مصر، سوريا…) لا تُعدّ مدينة، فخبر «مصر: الأسعار»
# يفضل مفتوح لكل إطار مصري.
COUNTRY_ALIASES = {'مصر', 'سوريا', 'لبنان', 'العراق', 'ايران', 'إيران', 'تركيا', 'السعوديه',
                   'السعودية', 'الكويت', 'قطر', 'الامارات', 'الإمارات', 'الاردن', 'الأردن',
                   'اليمن', 'روسيا', 'اوكرانيا', 'أوكرانيا', 'الصين', 'اليابان', 'فرنسا',
                   'بريطانيا', 'امريكا', 'أمريكا', 'اسرائيل', 'إسرائيل', 'ليبيا', 'السودان',
                   'بيلاروسيا', 'صربيا', 'بلجيكا', 'كوبا', 'افغانستان', 'أفغانستان', 'الصومال',
                   'كوريا الشماليه', 'كوريا الشمالية', 'الفاتيكان', 'الولايات المتحده',
                   'الولايات المتحدة'}


# 18/12: مدن ومراكز مصرية معروفة بالاسم وليس لها إطار في المكتبة. مش موجودة لتُصوَّر،
# لكن لتُحجب: صورة مشهد مكان (قمين، ورشة، محطة) على خبر يسمّي «القناطر الخيرية» تُقرأ
# على أنها المكان نفسه. القائمة للتسمية فقط، ولا تضيف أي إطار.
EGYPT_PLACES = (
    'القناطر الخيرية', 'شبرا الخيمة', 'بنها', 'طنطا', 'المحلة الكبرى', 'كفر الزيات', 'زفتى',
    'المنصورة', 'ميت غمر', 'طلخا', 'دكرنس', 'دمياط', 'كفر سعد', 'الزقازيق', 'بلبيس', 'أبو حماد',
    'منيا القمح', 'شبين الكوم', 'أشمون', 'قويسنا', 'الباجور', 'كفر الشيخ', 'دسوق', 'فوة',
    'بلطيم', 'سيدي سالم', 'دمنهور', 'كفر الدوار', 'إيتاي البارود', 'رشيد', 'أبو المطامير',
    'الإسماعيلية', 'فايد', 'أبو صوير', 'القنطرة', 'بورسعيد', 'السويس', 'العريش', 'بئر العبد',
    'رفح', 'الشيخ زويد', 'الطور', 'سانت كاترين', 'شرم الشيخ', 'دهب', 'نويبع', 'رأس سدر',
    'أبو زنيمة', 'الغردقة', 'سفاجا', 'القصير', 'مرسى علم', 'رأس غارب', 'المنيا', 'ملوي',
    'سمالوط', 'بني مزار', 'مطاي', 'أبو قرقاص', 'العدوة', 'مغاغة', 'أسيوط', 'أبنوب', 'منفلوط',
    'ديروط', 'القوصية', 'أبو تيج', 'صدفا', 'سوهاج', 'طهطا', 'جرجا', 'أخميم', 'البلينا',
    'المراغة', 'المنشأة', 'قنا', 'نجع حمادي', 'دشنا', 'قفط', 'قوص', 'الأقصر', 'أرمنت',
    'إسنا', 'أسوان', 'كوم أمبو', 'دراو', 'إدفو', 'الرديسية', 'نصر النوبة', 'الخارجة', 'الداخلة',
    'الفرافرة', 'الباويطي', 'بني سويف', 'الواسطى', 'ناصر', 'ببا', 'الفشن', 'سمسطا', 'الفيوم',
    'سنورس', 'إطسا', 'طامية', 'أبشواي', 'يوسف الصديق', 'الجيزة', 'الحوامدية', 'البدرشين',
    'العياط', 'الصف', 'أطفيح', 'كرداسة', 'أوسيم', 'الوراق', 'الخصوص', 'شبين القناطر',
    'قليوب', 'القاهرة', 'المعادي', 'حلوان', 'مدينة نصر', 'العبور', 'بدر', 'الشروق', 'بني سويف الجديدة'
)


def _story_cities(idx, head):
    out = set()
    for name in EGYPT_PLACES:
        if _find(head, norm(name)) >= 0:
            out.add(name)
    for s in idx['subjects']:
        if s['kind'] != 'place':
            continue
        for a in s['aliases']:
            na = norm(a)
            if na in COUNTRY_ALIASES:
                continue
            if _find(head, na) >= 0:
                places = set()
                for fid in s['frames']:
                    fr = idx['by_id'].get(fid)
                    if fr and fr.get('place'):
                        places.add(fr['place'])
                out |= places
                break
    return out


def pick(entry, used=None):
    used = used or set()
    idx = _load()
    head, rest = _text(entry)
    text = head + ' ' + rest
    hits = _hits(head, rest, idx['subjects'])
    if not hits:
        return {'action': 'card', 'why': 'no named subject in the library'}
    # العنوان قبل المتن، ثم نوع الموضوع (شخص، مكان، جهة، ظاهرة، شيء)، ثم الاسم الأطول
    # العنوان أولاً، ثم أول ما ذُكر في العنوان، ثم نوع الموضوع، ثم الاسم الأطول
    # الترتيب: العنوان قبل المتن، ثم نوع الموضوع، ثم موضعه في العنوان.
    # كان الموضع قبل النوع، فمكان في أول العنوان يغلب موضوعاً أدقّ في آخره:
    # «الإسكندرية: صيدلية السيوف…» كانت تأخذ كورنيش الإسكندرية لا الصيدلية.
    # 17/12: اسم الدولة وحده ليس موضوعاً. «مصر: ارتفاع أسعار الخضار» كانت تاخد مسجد
    # القاهرة لأن «مصر» في أول العنوان؛ الاسم المحدَّد (خضار، صيدلية، ميكروباص) يسبق
    # الاسم العام للدولة.
    def _specific(s_):
        for a in s_['aliases']:
            na = norm(a)
            if na in COUNTRY_ALIASES:
                continue
            if _find(head, na) >= 0:
                return True
        return False
    hits.sort(key=lambda h: (h[0], 0 if _specific(h[3]) else 1,
                             PRIORITY.get(h[3]['kind'], 9), h[1], -h[2]))
    inc = _incident(head)
    egypt_story = _story_is_egypt(entry, head, rest)
    story_country = _story_country(idx, head)
    sport_story = _is_sport(entry, head)
    actor_country = _actor_country(idx, head) if inc else None
    story_cities = _story_cities(idx, head)
    # used قد يكون مجموعة أو عدّاداً {id: عدد}. العدّاد يسمح بتكرار إطار المكان العام
    # (شارع/مدينة) على صفوف الحادث داخل الصفحة، بحد أقصى MAX_REPEAT، مع تعليق الأرشيف.
    # المجموعة تعني «لا تكرار» كما كان.
    counting = isinstance(used, dict)
    skipped_used = []
    blocked = {}
    for _, _pos, _n, s in hits:
        for fid in s['frames']:
            f = idx['by_id'].get(fid)
            if not f:
                continue
            if counting:
                cnt = int(used.get(fid, 0))
                repeatable = (inc and s['kind'] == 'place' and f.get('general_view'))
                if cnt and not (repeatable and cnt < MAX_REPEAT):
                    skipped_used.append(fid)
                    continue
            elif fid in used:
                skipped_used.append(fid)
                continue
            # لا صورة بديلة على خبر حادث: لا شيء (object) ولا ظاهرة، ولا معلم ضيّق،
            # إلا صورة مكان مصرّح بأنها عامة (general_view).
            # إطار مصرّح بأنه «صورة عامة» (general_view) يمرّ على خبر الحادث:
            # سماء مدينة عريضة، أو أرض ملعب فارغة. ما لا يمرّ هو المعلم الضيّق والحشد.
            # 18/12، قرار سليمان: صور Pexels/Unsplash مشاهد عامة، ممنوعة على خبر يسمّي
            # مدينة أو مؤسسة بعينها. تصلح لموضوع (مصنع، مدرسة، ورشة) لا لخبر «القاهرة: …».
            # 18/12 (تعديل سليمان): الحجب يقع على الصورة اللي بتصوّر مكاناً (مبنى، شارع،
            # ميدان، أفق، معلم) ومالهاش `place` نتحقق بيه. صورة شيء (عيش، فلوس، ماكينة،
            # أدوية) تمرّ على أي خبر بتعليق «صورة تعبيرية» ولو العنوان سمّى مدينة.
            # 18/12: مشهد مكان مصري على خبر غير مصري. «كيم يفتتح مصنعاً في سينويجو» أخد
            # قمين طوب مصري لأن دولة الخبر مش في المكتبة. المشهد المكاني المصري يحتاج
            # دليلاً على أن الخبر مصري؛ صور الأشياء (ماكينة، عيش، فلوس) تفضل حرة.
            if (f.get('depicts_place') and f.get('country') == 'Egypt'
                    and not egypt_story):
                blocked['egypt_place_scene_on_foreign_story'] = blocked.get('egypt_place_scene_on_foreign_story', 0) + 1
                continue
            if (f.get('depicts_place') and not f.get('place')
                    and (story_cities or any(_place_in_name(head, hh[3]['_n']) for hh in hits))):
                blocked['place_scene_on_named_place'] = blocked.get('place_scene_on_named_place', 0) + 1
                continue
            if story_cities and f.get('place') and f['place'] not in story_cities:
                blocked['other_city'] = blocked.get('other_city', 0) + 1
                continue
            if actor_country and f.get('country') == actor_country:
                blocked['actor_country_on_incident'] = blocked.get('actor_country_on_incident', 0) + 1
                continue
            if story_country and f.get('country') and f['country'] != story_country:
                blocked['other_country'] = blocked.get('other_country', 0) + 1
                continue
            if sport_story and fid not in SPORT_FRAMES and not (
                    s['kind'] == 'place' and _has(head, HOST_WORDS)):
                blocked['sports_no_sport_frame'] = blocked.get('sports_no_sport_frame', 0) + 1
                continue
            if inc and s['kind'] in ('object', 'phenomenon') and not f.get('general_view'):
                # استثناء ضيّق: شيء يسمّيه العنوان بنفسه يمرّ، ويُعلَّم «صورة تعبيرية».
                if not (s['kind'] == 'object' and _has(head, NAMED_THING)):
                    blocked['incident_object'] = blocked.get('incident_object', 0) + 1
                    continue
            # على خبر الحادث: صورة مدينة عريضة مصرّح بها (wide_view) فقط.
            # معلم بعينه — مسجد أو كنيسة أو برج — لا يصلح: يُقرأ على أنه مسرح الحادث.
            if inc and s['kind'] == 'place' and not f.get('wide_view'):
                blocked['incident_landmark'] = blocked.get('incident_landmark', 0) + 1
                continue
            if s['kind'] == 'place' and f.get('general_view') and _seizure_or_animal(head):
                blocked['seizure'] = blocked.get('seizure', 0) + 1
                continue
            _req = FRAME_REQUIRES.get(fid)
            if _req and not _has(head, _req):
                continue
            if s['kind'] == 'object' and _has(head, INSTITUTION_EVENT):
                blocked['institution_event'] = blocked.get('institution_event', 0) + 1
                continue
            if s['kind'] == 'place' and _place_in_name(head, s['_n']):
                blocked['place_in_name'] = blocked.get('place_in_name', 0) + 1
                continue
            if s['kind'] == 'place' and _place_is_counterparty(head, s['_n']):
                blocked['place_counterparty'] = blocked.get('place_counterparty', 0) + 1
                continue
            if f.get('foreign_place') and egypt_story:
                blocked['foreign_object_on_egypt_place'] = blocked.get('foreign_object_on_egypt_place', 0) + 1
                continue
            if any(norm(w) in text for w in VETO.get(fid, ())):
                blocked['veto'] = blocked.get('veto', 0) + 1
                continue
            # الفريم العام ليس المكان: على خبر يسمّي مكاناً أو محلاً بعينه يُكتب تحته
            # «صورة تعبيرية»، لأن الكريديت وحده لا يمنع القارئ من ظنه المكان نفسه.
            _rep = (s['kind'] == 'object') or bool(f.get('general_view'))
            # الصورة العامة للمكان تُعلَّم «صورة عامة» بنصّها، لا «صورة تعبيرية»:
            # قاعدة أشرف أن صور المحافظات والمدن تظهر معلَّمة «صورة عامة» صراحةً.
            # كان كل general_view يخرج «صورة تعبيرية»، فما ظهرت «صورة عامة» على الموقع أبداً.
            if s['kind'] == 'object':
                _cap = 'صورة تعبيرية'
            elif f.get('general_view'):
                _cap = f.get('caption_ar') or 'صورة عامة'
            else:
                _cap = f.get('caption_ar')
            return {
                'action': 'photo',
                'representative': _rep,
                'id': fid,
                'file': '/assets/fallback/' + os.path.basename(f['file']),
                'credit_ar': f.get('credit_ar'),
                'licence': f.get('licence'),
                'licence_url': f.get('licence_url'),
                'author': f.get('author'),
                'caption_ar': _cap,
                'kind': s['kind'],
                'why': 'matched %s «%s»' % (s['kind'], s['label']),
            }
    # السبب الحقيقي للبطاقة، لا رسالة ثابتة: كان كل انسداد يخرج بعبارة «استُخدمت على
    # هذه الصفحة» حتى ومجموعة الاستخدام فارغة — وهي سبب مضلّل أبلغ عنه مكتب الموقع.
    if blocked and not skipped_used:
        why = 'every true frame for this subject is blocked on this kind of story (%s)' % ', '.join(
            '%s x%d' % (k, v) for k, v in sorted(blocked.items()))
    elif skipped_used and not blocked:
        why = 'the true frame for this subject is already used on this page'
    elif skipped_used and blocked:
        why = 'no free true frame left: %d already used on this page, %d blocked (%s)' % (
            len(skipped_used), sum(blocked.values()), ', '.join(sorted(blocked)))
    else:
        why = 'no frame left for this subject'
    return {'action': 'card', 'why': why}


if __name__ == '__main__':
    import sys
    entries = json.load(open(sys.argv[1], encoding='utf-8'))
    if isinstance(entries, dict):
        entries = entries['entries']
    used, n = set(), 0
    for e in entries:
        r = pick(e, used)
        if r['action'] == 'photo':
            used.add(r['id'])
            n += 1
        print('%-7s %-26s %s' % (r['action'], r.get('id') or '', (e.get('headline') or '')[:60]))
    print('---', n, 'photos of', len(entries))
