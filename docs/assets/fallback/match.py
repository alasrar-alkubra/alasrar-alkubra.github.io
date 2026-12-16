# -*- coding: utf-8 -*-
"""Pick a licence-cleared picture for a story, or refuse and leave the card.

Rule: a picture is used only when it shows what the story names. A place photo
needs the story to name that place; a portrait needs the story to name that
person in its headline; an object photo needs the object to be the story's
subject and the frame to claim no place. A specific event (crime, accident,
attack, match, funeral) never takes a stand-in picture.

    from match import Matcher
    m = Matcher("index.json")
    m.pick({"title": "...", "text": "...", "section": "arabi"})
    -> {"action": "photo", "id": ..., "file": ..., "why": ...}
    -> {"action": "seal-card", "why": ...}
"""
import json, os, re

# Arabic and English names that fix a place. Value is (place, country) as it
# appears in the index.
PLACES = {
    'القاهرة': ('Cairo', 'Egypt'), 'الجيزة': ('Giza', 'Egypt'), 'الإسكندرية': ('Alexandria', 'Egypt'),
    'الاسكندرية': ('Alexandria', 'Egypt'), 'الأقصر': ('Luxor', 'Egypt'), 'الاقصر': ('Luxor', 'Egypt'),
    'أسوان': ('Aswan', 'Egypt'), 'اسوان': ('Aswan', 'Egypt'), 'الفيوم': ('Fayoum', 'Egypt'),
    'الوادي الجديد': ('New Valley', 'Egypt'), 'القليوبية': ('Qalyubia', 'Egypt'),
    'بورسعيد': ('Port Said', 'Egypt'), 'السويس': ('Suez', 'Egypt'), 'الإسماعيلية': ('Ismailia', 'Egypt'),
    'المنصورة': ('Mansoura', 'Egypt'), 'طنطا': ('Tanta', 'Egypt'), 'أسيوط': ('Asyut', 'Egypt'),
    'سوهاج': ('Sohag', 'Egypt'), 'المنيا': ('Minya', 'Egypt'), 'شرم الشيخ': ('Sharm el-Sheikh', 'Egypt'),
    'الغردقة': ('Hurghada', 'Egypt'), 'سيوة': ('Siwa', 'Egypt'), 'أبو سمبل': ('Abu Simbel', 'Egypt'),
    'سقارة': ('Saqqara', 'Egypt'), 'أبو صير': ('Abusir', 'Egypt'),
    'الرياض': ('Riyadh', 'Saudi Arabia'), 'جدة': ('Jeddah', 'Saudi Arabia'), 'مكة': ('Mecca', 'Saudi Arabia'),
    'صنعاء': ('Sanaa', 'Yemen'), 'عدن': ('Aden', 'Yemen'), 'الحديدة': ('Hodeidah', 'Yemen'),
    'القدس': ('Jerusalem', 'Israel'), 'تل أبيب': ('Tel Aviv', 'Israel'), 'تل ابيب': ('Tel Aviv', 'Israel'),
    'غزة': ('Gaza', 'Palestine'), 'رام الله': ('Ramallah', 'Palestine'),
    'دمشق': ('Damascus', 'Syria'), 'حلب': ('Aleppo', 'Syria'),
    'بغداد': ('Baghdad', 'Iraq'), 'البصرة': ('Basra', 'Iraq'), 'أربيل': ('Erbil', 'Iraq'),
    'كييف': ('Kyiv', 'Ukraine'), 'خاركيف': ('Kharkiv', 'Ukraine'), 'أوديسا': ('Odesa', 'Ukraine'),
    'موسكو': ('Moscow', 'Russia'), 'واشنطن': ('Washington', 'United States'),
    'إستانبول': ('Istanbul', 'Turkey'), 'اسطنبول': ('Istanbul', 'Turkey'), 'أنقرة': ('Ankara', 'Turkey'),
    'الخرطوم': ('Khartoum', 'Sudan'), 'دارفور': ('Darfur', 'Sudan'), 'بورتسودان': ('Port Sudan', 'Sudan'),
    'طرابلس': ('Tripoli', 'Libya'), 'بنغازي': ('Benghazi', 'Libya'), 'بيروت': ('Beirut', 'Lebanon'),
    'طهران': ('Tehran', 'Iran'), 'تبريز': ('Tabriz', 'Iran'), 'هرمز': ('Strait of Hormuz', 'Iran'),
    'عمّان': ('Amman', 'Jordan'), 'عمان': ('Amman', 'Jordan'), 'البتراء': ('Petra', 'Jordan'),
    'الرباط': ('Rabat', 'Morocco'), 'الدار البيضاء': ('Casablanca', 'Morocco'),
    'الجزائر العاصمة': ('Algiers', 'Algeria'), 'تونس العاصمة': ('Tunis', 'Tunisia'),
    'الدوحة': ('Doha', 'Qatar'), 'أبوظبي': ('Abu Dhabi', 'UAE'), 'دبي': ('Dubai', 'UAE'),
    'الكويت': ('Kuwait City', 'Kuwait'), 'مسقط': ('Muscat', 'Oman'), 'مقديشو': ('Mogadishu', 'Somalia'),
    'جوبا': ('Juba', 'South Sudan'), 'بروكسل': ('Brussels', 'Belgium'), 'بلغراد': ('Belgrade', 'Serbia'),
    'نوفي ساد': ('Novi Sad', 'Serbia'), 'باريس': ('Paris', 'France'), 'برلين': ('Berlin', 'Germany'),
    'لندن': ('London', 'Britain'), 'بيونغ يانغ': ('Pyongyang', 'North Korea'), 'طوكيو': ('Tokyo', 'Japan'),
    'سول': ('Seoul', 'South Korea'), 'بكين': ('Beijing', 'China'), 'دلهي': ('Delhi', 'India'),
    'إسلام آباد': ('Islamabad', 'Pakistan'), 'كابول': ('Kabul', 'Afghanistan'),
    'كوبنهاغن': ('Copenhagen', 'Denmark'), 'مدريد': ('Madrid', 'Spain'), 'روما': ('Rome', 'Italy'),
    'أثينا': ('Athens', 'Greece'), 'جنيف': ('Geneva', 'Switzerland'),
    'أديس أبابا': ('Addis Ababa', 'Ethiopia'), 'باكو': ('Baku', 'Azerbaijan'),
    'بلغراد ': ('Belgrade', 'Serbia'),
}
COUNTRIES = {
    'مصر': 'Egypt', 'السعودية': 'Saudi Arabia', 'اليمن': 'Yemen', 'إسرائيل': 'Israel',
    'فلسطين': 'Palestine', 'سوريا': 'Syria', 'العراق': 'Iraq', 'أوكرانيا': 'Ukraine', 'روسيا': 'Russia',
    'أمريكا': 'United States', 'الولايات المتحدة': 'United States', 'تركيا': 'Turkey', 'السودان': 'Sudan',
    'ليبيا': 'Libya', 'لبنان': 'Lebanon', 'إيران': 'Iran', 'الأردن': 'Jordan', 'المغرب': 'Morocco',
    'الجزائر': 'Algeria', 'تونس': 'Tunisia', 'قطر': 'Qatar', 'الإمارات': 'UAE', 'الكويت': 'Kuwait',
    'عمان': 'Oman', 'الصومال': 'Somalia', 'جنوب السودان': 'South Sudan', 'بلجيكا': 'Belgium',
    'صربيا': 'Serbia', 'فرنسا': 'France', 'ألمانيا': 'Germany', 'بريطانيا': 'Britain',
    'كوريا الشمالية': 'North Korea', 'اليابان': 'Japan', 'كوريا الجنوبية': 'South Korea',
    'الصين': 'China', 'الهند': 'India', 'باكستان': 'Pakistan', 'أفغانستان': 'Afghanistan',
    'الدنمارك': 'Denmark', 'إسبانيا': 'Spain', 'إيطاليا': 'Italy', 'اليونان': 'Greece',
    'سويسرا': 'Switzerland', 'إثيوبيا': 'Ethiopia', 'أذربيجان': 'Azerbaijan',
}
PEOPLE = {
    'ترامب': 'Donald Trump', 'نتنياهو': 'Benjamin Netanyahu', 'آيزنكوت': 'Gadi Eisenkot',
    'ايزنكوت': 'Gadi Eisenkot', 'أردوغان': 'Recep Tayyip Erdogan', 'اردوغان': 'Recep Tayyip Erdogan',
    'السيسي': 'Abdel Fattah el-Sisi', 'رونالدو': 'Cristiano Ronaldo', 'محمد صلاح': 'Mohamed Salah',
    'بوتين': 'Vladimir Putin', 'زيلينسكي': 'Volodymyr Zelensky', 'خامنئي': 'Ali Khamenei',
    'محمد بن سلمان': 'Mohammed bin Salman', 'عباس': 'Mahmoud Abbas', 'ماسك': 'Elon Musk',
    'ماكرون': 'Emmanuel Macron', 'شي جين': 'Xi Jinping',
}
# A stand-in picture next to one of these would be read as the scene itself.
EVENTS = ('استهداف', 'هجمات', 'هجوم', 'ضربات', 'غارة', 'غارات', 'قصف', 'اشتعال',
          'اكتشاف', 'مقبرة', 'آثار',
          'قتيل', 'قتلى', 'مقتل', 'جريح', 'انفجار', 'تفجير', 'حادث', 'سقوط', 'تحطم', 'غرق',
          'مشاجرة', 'هجوم', 'إطلاق نار', 'اطلاق نار', 'اشتباك', 'اشتباكات', 'حريق', 'جنازة',
          'تشييع', 'مظاهر', 'مظاهرة', 'مظاهرات', 'احتجاج', 'احتجاجات', 'محاكمة', 'اعتقال', 'ضبط',
          'مباراة', 'مباريات', 'يفوز', 'فوز', 'خسارة', 'إصابة', 'اصابة', 'عملية عسكرية', 'غارة', 'قصف',
          'ديربي', 'هدف', 'أهداف', 'الدوري', 'بطولة')


def _norm(s):
    return re.sub(r'\s+', ' ', (s or '')).strip()

def has_term(text, term):
    """Whole-word match that tolerates the Arabic article and one-letter prefixes
    (ب، و، ل، ك، ف) so "بالرياض" matches "الرياض" but "متداول" does not match "تداول"."""
    if not term:
        return False
    pre = r'[\u0621-\u064A]'
    forms = [re.escape(term), r'\u0627\u0644' + re.escape(term)]
    for f in forms:
        pat = r'(?<!' + pre + r')[\u0648\u0628\u0644\u0643\u0641]?' + f + r'(?!' + pre + r')'
        if re.search(pat, text):
            return True
    return False


class Matcher:
    def __init__(self, path=None):
        path = path or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'index.json')
        d = json.load(open(path, encoding='utf-8'))
        self.frames = d['frames']
        self.rule = d.get('rule', '')

    def story(self, s):
        title = _norm(s.get('title'))
        text = _norm(s.get('text'))
        places = []
        for k, v in PLACES.items():
            if has_term(title, k):
                if v not in places:
                    places.append(v)
        countries = []
        for k, v in COUNTRIES.items():
            if has_term(title, k):
                if v not in countries:
                    countries.append(v)
        people = []
        for k, v in PEOPLE.items():
            if has_term(title, k):
                if v not in people:
                    people.append(v)
        is_event = any(w in title for w in EVENTS)
        return {'title': title, 'text': text, 'places': places,
                'countries': countries, 'people': people, 'event': is_event}

    def pick(self, s, used=None):
        used = set(used or ())
        if s.get('own_photo'):
            return {'action': 'own-photo'}
        st = self.story(s)
        # A portrait is the person, not a scene: it stays usable on an incident
        # story when the headline names that person.
        for f in self.frames:
            if f['id'] in used or f['kind'] != 'portrait':
                continue
            if set(f.get('people') or []) & set(st['people']):
                return {'action': 'photo', 'id': f['id'], 'file': f['file'],
                        'why': 'portrait of ' + ', '.join(f['people'])}
        if st['event']:
            # An event story takes a picture of the place only when the frame is a
            # wide skyline of the place the headline names: it cannot be read as
            # the scene itself. A landmark frame would imply the site of the event.
            for f in self.frames:
                if f['id'] in used or not f.get('wide') or not f.get('place'):
                    continue
                if f.get('wide_type') != 'skyline':
                    continue  # a coast or beach view is a mood shot, not the city as a setting
                if (f['place'], f['country']) in st['places']:
                    return {'action': 'photo', 'id': f['id'], 'file': f['file'],
                            'why': 'wide view of ' + f['place'] + ', the place the story names'}
            return {'action': 'seal-card',
                    'why': 'a specific event needs its own photograph, not a stand-in'}
        # 1. portrait: the person is named in the headline
        for f in self.frames:
            if f['id'] in used or f['kind'] != 'portrait':
                continue
            if set(f.get('people') or []) & set(st['people']):
                return {'action': 'photo', 'id': f['id'], 'file': f['file'],
                        'why': 'portrait of ' + ', '.join(f['people'])}
        # 2. place: the frame's own place is named by the story
        for f in self.frames:
            if f['id'] in used or f['kind'] != 'place' or not f.get('place'):
                continue
            if (f['place'], f['country']) in st['places']:
                return {'action': 'photo', 'id': f['id'], 'file': f['file'],
                        'why': 'place ' + f['place'] + ', ' + f['country']}
        # 3. object: the frame names the subject, claims no place, and the story
        #    is not about a particular place of its own
        if st['places']:
            return {'action': 'seal-card',
                    'why': 'story names a place and no frame shows it'}
        for f in self.frames:
            if f['id'] in used or f['kind'] != 'object' or f.get('place') or f.get('country'):
                continue
            terms = f.get('match_terms')
            if terms is None:
                terms = f.get('aliases') or []
            hit = [a for a in terms if has_term(st['title'], a)]
            if hit:
                return {'action': 'photo', 'id': f['id'], 'file': f['file'],
                        'why': 'subject ' + hit[0]}
        return {'action': 'seal-card', 'why': 'no frame shows what this story is about'}


if __name__ == '__main__':
    import sys
    m = Matcher()
    for s in json.load(open(sys.argv[1], encoding='utf-8')):
        r = m.pick({'title': s['title'], 'text': s.get('body', '')[:600]})
        print('%-58s %-6s %s' % (s['title'][:58], r['action'], r.get('id') or r.get('why')))
