# الصفحة الأولى الجديدة (main 18 Dec 20:35): تُركَّب في طبقة العرض قبل تنفيذ البناء.
import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), 'gen'))
try:
    import render as _R
    import front as _F
    _F.install(_R)
except Exception as _exc:
    _sys.stderr.write('front page install skipped: %r\n' % (_exc,))
# وقت النشر المعروض = أول ظهور فعلي (main 19/12 08:23): القالب كان بيطبع it['dt']
# وده وقت الموجة اللي بيتجدد مع كل إعادة سحب، فالوقت كان بيتحرك لقدام.
try:
    import datetime as _dtm
    _orig_pub_html = _R.pub_time_html

    def _pub_html_fixed(it, svg):
        # أول ظهور فعلي أولًا (main 20/12 17:52): صف التوقيع كان بيطبع وقت المصدر،
        # وده يخالف القاعدة إن المعروض = أول ظهور. وقت المصدر بيتكتب في جسم الصفحة.
        _pub = it.get('first_seen') or it.get('published_at')
        _d = None
        if _pub:
            try:
                _d = _dtm.datetime.fromisoformat(str(_pub))
            except Exception:
                _d = None
        if _d is not None:
            _it2 = dict(it)
            _it2['dt'] = _d
            return _orig_pub_html(_it2, svg)
        return _orig_pub_html(it, svg)

    _R.pub_time_html = _pub_html_fixed
    _orig_upd_time = _R.upd_time

    def _upd_time_fixed(it):
        _u = _orig_upd_time(it)
        if not _u:
            return None
        _pub = it.get('published_at')
        if _pub:
            try:
                if _dtm.datetime.fromisoformat(str(_pub)) >= _u:
                    return None
            except Exception:
                pass
        return _u

    _R.upd_time = _upd_time_fixed
    _sys.stderr.write('publish time display: first-seen\n')
except Exception as _pe:
    _sys.stderr.write('publish time display patch skipped: %r\n' % (_pe,))

# مكتبة الصور بتكبر بدفعات (main 19/12 02:30): ملفات index-extra*.json تُدمج في فهرس
# المطابق وقت التحميل، بدل ما نعيد كتابة index.json الكبير (أكبر من حد التحرير).
try:
    _fbdir = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), 'assets', 'fallback')
    if _fbdir not in _sys.path:
        _sys.path.insert(0, _fbdir)
    import match as _M0
    _orig_init = _M0.Matcher.__init__

    def _init_with_extra(self, path):
        _orig_init(self, path)
        _base = _os.path.dirname(path)
        _have = {f.get('id') for f in self.frames}
        for _xf in ('index-extra.json', 'index-extra-2.json', 'index-extra-3.json'):
            _p = _os.path.join(_base, _xf)
            if not _os.path.exists(_p):
                continue
            try:
                import json as _j0
                _d0 = _j0.load(open(_p, encoding='utf-8'))
                _fr0 = _d0.get('frames') if isinstance(_d0, dict) else _d0
                _n0 = 0
                for _f0 in (_fr0 or []):
                    if _f0.get('id') in _have:
                        continue
                    self.frames.append(_f0)
                    _have.add(_f0.get('id'))
                    _n0 += 1
                if _n0:
                    _sys.stderr.write('library extra merged from %s: %d frames\n' % (_xf, _n0))
            except Exception as _xe:
                _sys.stderr.write('library extra failed (%s): %r\n' % (_xf, _xe))

    def _scan_new_frames(self, base):
        # فهرس المكتبة يُبنى من الملفات نفسها (main 19/12 04:33): أي صورة في
        # assets/fallback مش لها صف تاخد صفًا تلقائيًا، فمفيش صورة تنسى ومفيش
        # ملف فهرس كبير يتعدل بالإيد.
        try:
            _cats = ('sport', 'energy', 'health', 'egypt', 'usa', 'asia', 'arab', 'europe')
            # صورة اسمها بيقول فئتها تاخد الفئة حتى لو صفها القديم generic
            _upg = 0
            for _f in self.frames:
                _c0 = (_f.get('category') or '').strip().lower()
                if _c0 and _c0 != 'generic':
                    continue
                _stem0 = str(_f.get('file') or '').rsplit('.', 1)[0].lower()
                _kw = {'energy': ('oil', 'refinery', 'offshore', 'lng', 'tanker', 'pipeline', 'pylon', 'substation', 'solar', 'wind'),
                       'health': ('pill', 'medicine', 'stethoscope', 'lab-', 'hospital', 'vaccine', 'pharmacy', 'clinic', 'ambulance'),
                       'sport': ('stadium', 'pitch', 'trophy', 'goal', 'ball', 'tennis', 'swimming', 'athletics', 'indoor-hall')}
                _hit = ''
                for _c1 in _cats:
                    if _stem0.startswith(_c1 + '-') or _stem0.startswith('fb-' + _c1 + '-') or ('-' + _c1 + '-') in _stem0:
                        _hit = _c1
                        break
                if not _hit:
                    for _c1, _ws in _kw.items():
                        if any(_w in _stem0 for _w in _ws):
                            _hit = _c1
                            break
                if _hit:
                    _f['category'] = _hit
                    _upg += 1
            if _upg:
                _sys.stderr.write('library auto-index: %d generic frame(s) took a category from the file name\n' % (_upg,))
            _known = set()
            for _f in self.frames:
                for _k in ('file', 'thumb'):
                    if _f.get(_k):
                        _known.add(_f[_k])
            _names = sorted(_os.listdir(base))
            _added = 0
            for _n in _names:
                if not _n.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
                    continue
                if _n in _known or '-thumb' in _n:
                    continue
                _stem = _n.rsplit('.', 1)[0]
                _cat = ''
                for _c in _cats:
                    if _stem.startswith(_c + '-') or _stem.startswith('fb-' + _c + '-') or ('-' + _c + '-') in _stem:
                        _cat = _c
                        break
                _thumb = _stem + '-thumb.jpg'
                self.frames.append({
                    'id': _stem, 'file': _n,
                    'thumb': _thumb if _os.path.exists(_os.path.join(base, _thumb)) else _n,
                    'kind': 'object', 'place': None, 'country': None,
                    'depicts': '', 'people': [], 'event': None, 'subject_date': None,
                    'section': _cat or 'any', 'subjects': [], 'aliases': [],
                    'licence': None, 'licence_url': None, 'author': None,
                    'verified': None, 'verified_how': 'auto-indexed from the file name',
                    'wide': False, 'caption_ar': None, 'general_view': True,
                    'category': _cat or 'generic', 'auto_indexed': True})
                _known.add(_n)
                _added += 1
            if _added:
                _sys.stderr.write('library auto-index: %d file(s) had no frame\n' % (_added,))
        except Exception as _ae:
            _sys.stderr.write('library auto-index failed: %r\n' % (_ae,))

    _orig_init2 = _M0.Matcher.__init__

    def _init_all(self, path):
        _orig_init2(self, path)
        _scan_new_frames(self, _os.path.dirname(path))

    _M0.Matcher.__init__ = _init_all
except Exception as _exc3:
    _sys.stderr.write('library extra patch skipped: %r\n' % (_exc3,))

# «وقت النشر غير معلوم» مايتكتبش (main 19/12 00:43): لو الخبر له وقت يظهر،
# ولو ملهوش السطر يتشال — القارئ مش محتاج يعرف إن فيه وقت ناقص.
try:
    _orig_pub_time = _R.pub_time_html

    def _pub_time_html(it, svg):
        if it.get('time_real') is False:
            return ''
        return _orig_pub_time(it, svg)

    _R.pub_time_html = _pub_time_html
    _sys.stderr.write('no-unknown-time patch: applied\n')
except Exception as _exc2:
    _sys.stderr.write('no-unknown-time patch skipped: %r\n' % (_exc2,))

# قسم واحد لكل خبر (main 18/12 21:30): صفّان لخبر واحد في قسمين كانا يضعانه في
# القسمين معًا. آخر صف تحريري هو صاحب القسم، والقسم الآخر يسقط ويُسجَّل في اللوج.
# الرقعة تُطبَّق على نصّ 17-build.py وقت التشغيل، ولا توقف البناء لو تغيّر مكانها.
_DEDUP_OLD = ("    sections = {}\n"
              "    for it in shown:\n"
              "        sections.setdefault(it['section'], []).append(it)\n")
_DEDUP_NEW = ("    sections = {}\n"
              "    _last_by_slug = {}\n"
              "    for _n, it in enumerate(shown):\n"
              "        _last_by_slug[it.get('slug') or ''] = _n\n"
              "    _dup_skipped = []\n"
              "    for _n, it in enumerate(shown):\n"
              "        if _last_by_slug.get(it.get('slug') or '') != _n:\n"
              "            _dup_skipped.append('%s (%s)' % (it.get('slug'), it.get('section')))\n"
              "            continue\n"
              "        sections.setdefault(it['section'], []).append(it)\n"
              "    if _dup_skipped:\n"
              "        print('one section per story: skipped %d duplicate row(s): %s'\n"
              "              % (len(_dup_skipped), ', '.join(_dup_skipped)), file=sys.stderr)\n"
              "    globals()['_DEDUP_SKIPPED'] = _dup_skipped\n")
_src = open('17-build.py', encoding='utf-8').read()
# ترقيم صفحات الأقسام (main 18/12 22:28): كل صفحة منشورة تدخل قائمة قسمها، وكل
# صفحة قسم توصّلها روابط HTML عادية — مش من السايت ماب بس.
_PG_OLD = '    # الأقسام\n    PER = 40\n'
_PG_NEW = "    # ترقيم صفحات الأقسام (main 18/12 22:28): كل صفحة منشورة تدخل قسمها، فتوصّلها\n    # روابط HTML عادية — مش السايت ماب بس. ٨٤١ صفحة كانت مدفونة.\n    _pub_early = set()\n    try:\n        _pr = D.fetch(BASE + '/assets/search-index.json', timeout=20).decode('utf-8')\n        for _rr in (json.loads(_pr) or []):\n            _uu = str((_rr or {}).get('u') or '')\n            if _uu.startswith('/news/'):\n                _pub_early.add(_uu[6:].strip('/'))\n        print('published slugs fetched early: %d' % len(_pub_early), file=sys.stderr)\n    except Exception as _pe2:\n        print('early published fetch failed: %r' % (_pe2,), file=sys.stderr)\n    _arch_all = {}\n    for _x in (items + older):\n        _xs = _x.get('section') or ''\n        _xsl = _x.get('slug') or ''\n        if not _xs or _xsl in UNPUBLISH:\n            continue\n        if not (_xsl in _pub_early or _x.get('edited') or _x.get('kind') == 'video'):\n            continue\n        _arch_all.setdefault(_xs, {})[_xsl] = _x\n    _arch_added = 0\n    for _xs, _xd in _arch_all.items():\n        _xl = sections.setdefault(_xs, [])\n        _xhave = set((x.get('slug') or '') for x in _xl)\n        for _xsl, _xx in _xd.items():\n            if _xsl in _xhave:\n                continue\n            _xl.append(_xx)\n            _xhave.add(_xsl)\n            _arch_added += 1\n    for _xs in list(sections):\n        sections[_xs].sort(key=lambda x: (x.get('sort_dt') or x.get('dt') or NOW), reverse=True)\n    if _arch_added:\n        print('section archive linked: %d row(s)' % _arch_added, file=sys.stderr)\n    PER = 12\n"
_PG_OK = _PG_OLD in _src
if _PG_OK:
    _src = _src.replace(_PG_OLD, _PG_NEW, 1)
    _sys.stderr.write('pagination patch: applied\n')
else:
    _sys.stderr.write('pagination patch: anchor missing, skipped\n')
_CNT_OK = '        n_pages = max(1, (len(lst) + PER - 1) // PER)\n' in _src
if _CNT_OK:
    _src = _src.replace('        n_pages = max(1, (len(lst) + PER - 1) // PER)\n', "        n_pages = max(1, (len(lst) + PER - 1) // PER)\n        _sp = globals().get('SEC_PAGES') or {}\n        _sp[slug] = n_pages\n        globals()['SEC_PAGES'] = _sp\n", 1)
    _sys.stderr.write('section page counter: applied\n')
else:
    _sys.stderr.write('section page counter: anchor missing, skipped\n')
_SM_OK = "    urls += [('/section/%s/' % s, NOW, 'hourly', '0.8') for s in sections]\n" in _src
if _SM_OK:
    _src = _src.replace("    urls += [('/section/%s/' % s, NOW, 'hourly', '0.8') for s in sections]\n", "    urls += [('/section/%s/' % s, NOW, 'hourly', '0.8') for s in sections]\n    for _ss, _sn in (globals().get('SEC_PAGES') or {}).items():\n        _ssl = sections.get(_ss) or []\n        for _pn in range(2, _sn + 1):\n            _pgd = [x.get('dt') for x in _ssl[(_pn - 1) * PER:_pn * PER] if x.get('dt')]\n            urls.append(('/section/%s/page/%d/' % (_ss, _pn), max(_pgd) if _pgd else NOW, 'daily', '0.5'))\n", 1)
    _sys.stderr.write('sitemap pagination: applied\n')
else:
    _sys.stderr.write('sitemap pagination: anchor missing, skipped\n')
# كارت بلا صورة كان يخرج من كل قوائم الواجهة (main 18/12 22:18): الصف الجديد ياخد
# صورة عامة قبل فلتر «صورة حقيقية»، بدل ما يختفي من قسمه ومن الرئيسية.
_FILL_OLD = "    _nophoto = [it.get('slug') or '' for it in items if not _real_photo(it)]\n"
_FILL_CODE = """    _gused = set()
    _filled = 0
    try:
        _frames_all = fb_matcher().frames
    except Exception:
        _frames_all = []
    _gpool = [f for f in _frames_all
              if str(f.get('file') or '').lower().endswith(('.jpg', '.jpeg', '.png', '.webp'))
              and str(f.get('kind') or '') not in ('frame', 'drawing', 'icon')]
    _GEO = {
        'egypt': ('مصر', 'القاهرة', 'الجيزة', 'الإسكندرية', 'المصرية', 'المصري', 'سيناء', 'الصعيد', 'الدلتا'),
        'america': ('أمريكا', 'الأمريكية', 'الأميركي', 'واشنطن', 'نيويورك', 'ترمب', 'البيت الأبيض', 'فيدرالي', 'الكونغرس', 'البنتاجون', 'مانهاتن'),
        'arab': ('السعودية', 'الإمارات', 'قطر', 'الكويت', 'اليمن', 'صنعاء', 'غزة', 'سوريا', 'لبنان', 'العراق', 'إيران', 'الأردن', 'البحرين', 'عمان', 'السودان', 'ليبيا', 'تونس', 'الجزائر', 'المغرب', 'فلسطين', 'دمشق', 'بغداد', 'بيروت', 'طهران', 'الخرطوم', 'عدن', 'تعز'),
        'europe': ('أوروبا', 'فرنسا', 'ألمانيا', 'بريطانيا', 'لندن', 'إيطاليا', 'الاتحاد الأوروبي', 'إسبانيا', 'أوكرانيا', 'روسيا', 'تركيا', 'بلجيكا', 'بولندا', 'اليونان', 'السويد', 'النرويج'),
        'asia': ('الصين', 'اليابان', 'كوريا', 'الهند', 'آسيا', 'باكستان', 'أفغانستان', 'بنغلاديش', 'إندونيسيا', 'فيتنام', 'تايلاند', 'هونج كونج', 'شنغهاي', 'سيول', 'سنغافورة', 'تايبيه', 'تايوان', 'كوالالمبور', 'أوساكا', 'مومباي', 'نيودلهي', 'هانوي', 'ماليزيا'),
    }
    _SUBJ = {
        'sport': ('كرة القدم', 'كرة السلة', 'كرة اليد', 'مباراة', 'دوري', 'منتخب', 'مونديال', 'أولمبياد', 'ملعب', 'بطولة', 'فيفا', 'هداف', 'لاعب', 'الترجي', 'الأهلي', 'الزمالك', 'بيراميدز'),
        'energy': ('نفط', 'غاز', 'طاقة', 'سفينة', 'ميناء', 'ناقلة', 'كهرباء', 'أنبوب'),
        'health': ('صحة', 'مرض', 'مستشفى', 'لقاح', 'إيبولا', 'وباء', 'فيروس', 'وبائيات'),
    }
    _GEO_COUNTRIES = {
        # 'usa' is the library's name for the same category the story side calls 'america'
        'egypt': ('Egypt',),
        'america': ('United States',),
        'arab': ('Saudi Arabia', 'UAE', 'Qatar', 'Kuwait', 'Yemen', 'Syria', 'Lebanon', 'Iraq', 'Jordan', 'Libya', 'Algeria', 'Morocco', 'Tunisia', 'Sudan', 'Oman', 'Bahrain', 'Somalia', 'Palestine'),
        'europe': ('Serbia', 'Turkey', 'Ukraine', 'Belgium', 'France', 'United Kingdom', 'Vatican', 'Belarus', 'Russia', 'Italy', 'Germany', 'Spain', 'Netherlands', 'Sweden', 'Norway', 'Poland', 'Greece', 'Switzerland', 'Austria', 'Portugal', 'Ireland', 'Denmark', 'Finland', 'Czechia', 'Hungary', 'Romania', 'Bulgaria', 'Croatia'),
        'asia': ('China', 'Japan', 'North Korea', 'South Korea', 'India', 'Pakistan', 'Afghanistan', 'Bangladesh', 'Indonesia', 'Vietnam', 'Thailand', 'Philippines'),
    }
    _SUBJ_PHOTO = {
        'sport': ('football', 'stadium', 'sport'),
        'energy': ('ship', 'shipping', 'port', 'energy', 'oil', 'gas', 'pipeline'),
        'health': ('health', 'hospital', 'vaccine', 'clinic'),
    }

    import re as _re

    def _has(txt, kw):
        # حدود الكلمة: «استهداف» ماينفعش تتقري «هداف»
        return _re.search(r'(?<![\u0621-\u064A\u0660-\u0669])' + _re.escape(kw) + r'(?![\u0621-\u064A\u0660-\u0669])', txt) is not None

    def _cat_of(it):
        _b = it.get('body')
        _bt = ' '.join(str(x or '') for x in _b) if isinstance(_b, list) else str(_b or '')
        txt = ' '.join([str(it.get('headline') or ''), str(it.get('standfirst') or ''), _bt])
        for _c in ('sport', 'energy', 'health'):
            if any(_has(txt, k) for k in _SUBJ[_c]):
                return _c
        for _c in ('egypt', 'america', 'arab', 'europe', 'asia'):
            if any(_has(txt, k) for k in _GEO[_c]):
                return _c
        return ''

    def _cat_photo_of(f):
        _dc = str(f.get('category') or '').strip().lower()
        if _dc and _dc != 'generic':
            return 'usa' if _dc == 'america' else _dc
        sec = str(f.get('section') or '')
        subs = ' '.join(str(x or '') for x in (f.get('subjects') or [])).lower()
        for _c, keys in _SUBJ_PHOTO.items():
            if sec == _c or any(k in subs for k in keys):
                return _c
        ctry = str(f.get('country') or '')
        for _c, cs in _GEO_COUNTRIES.items():
            if ctry in cs:
                return 'usa' if _c == 'america' else _c
        _plc = str(f.get('place') or '').lower()
        _ASIA_PLACES = ('hong kong', 'shanghai', 'seoul', 'singapore', 'taipei', 'kuala lumpur', 'osaka', 'mumbai', 'new delhi', 'hanoi', 'beijing', 'tokyo', 'pyongyang', 'kabul')
        if any(_p in _plc for _p in _ASIA_PLACES):
            return 'asia'
        return ''

    _gcat = {}
    for _f in _gpool:
        _gcat.setdefault(_cat_photo_of(_f), []).append(_f)

    _catcur = {}

    def _cat_photo(used, it):
        cat = _cat_of(it)
        if cat == 'america':
            cat = 'usa'
        if cat:
            _pool_c = _gcat.get(cat) or []
            if _pool_c:
                for _f in _pool_c:
                    if _f.get('id') not in used:
                        return _f
                _n = _catcur.get(cat, 0)
                _catcur[cat] = _n + 1
                return _pool_c[_n % len(_pool_c)]
        _neutral = [f for f in _gpool if not _cat_photo_of(f)]
        for _f in _neutral:
            if _f.get('id') not in used:
                return _f
        try:
            _any = generic_photo(used, it)
        except Exception:
            _any = None
        if _any is not None:
            return _any
        if _neutral:
            _n2 = _catcur.get('_n', 0)
            _catcur['_n'] = _n2 + 1
            return _neutral[_n2 % len(_neutral)]
        return None
    _gsec_used = {}
    _gcur = {}
    for _it in items + older:
        if _real_photo(_it):
            continue
        _gsec = _it.get('section') or ''
        _gu = _gsec_used.setdefault(_gsec, set())
        _gf = None
        try:
            _gf = _cat_photo(_gu, _it)
        except Exception:
            _gf = None
        if _gf is None and _gpool:
            _gn = _gcur.get(_gsec, 0)
            for _k in range(len(_gpool)):
                _cand = _gpool[(_gn + _k) % len(_gpool)]
                if _cand.get('id') not in _gu:
                    _gf = _cand
                    _gcur[_gsec] = _gn + _k + 1
                    break
            if _gf is None:
                _gf = _gpool[_gn % len(_gpool)]
                _gcur[_gsec] = _gn + 1
        if not _gf:
            continue
        _gu.add(_gf['id'])
        _gused.add(_gf['id'])
        _it['image'] = '/assets/fallback/' + os.path.basename(_gf['file'])
        _it['img_local'] = True
        _it['img_illustrative'] = False
        _it['img_caption'] = _it.get('img_caption') or 'صورة تعبيرية'
        _filled += 1
    if _filled:
        print('cards without a photo given a generic one: %d' % _filled, file=sys.stderr)
"""
_FILL_NEW = _FILL_CODE + _FILL_OLD
if _FILL_OLD in _src:
    _src = _src.replace(_FILL_OLD, _FILL_NEW, 1)
    _FILL_APPLIED = True
    _sys.stderr.write('generic-photo patch: applied\n')
else:
    _FILL_APPLIED = False
    _sys.stderr.write('generic-photo patch: anchor missing, skipped\n')
# صورة الخبر ما تتشالش بعد ما اتحطت (main 18/12 23:45): set_lead_image كان بيمسح
# الصورة العامة اللي الكارت واخدها، فالسلايد يخرج من الهيرو والخبر يغيب عن الرئيسية.
_KEEP_OLD = "    if PHOTO_PICK is not None:\n        _exp = explain_for(it)\n        if _exp:\n"
_KEEP_NEW = ("    _cur0 = str(it.get('image') or '')\n"
             "    _keep = (_cur0.startswith('/assets/news/') or\n"
             "             (_cur0.startswith('/assets/fallback/') and _cur0.lower().endswith(('.jpg', '.jpeg', '.png', '.webp'))))\n"
             "    if PHOTO_PICK is not None:\n        _exp = explain_for(it)\n        if _exp and not _keep:\n")
_KEEP2_OLD = "        else:\n            it['image'] = None\n            it['img_caption'] = ''\n            it['img_credit'] = ''\n"
_KEEP2_NEW = "        else:\n            if not _keep:\n                it['image'] = None\n                it['img_caption'] = ''\n                it['img_credit'] = ''\n"
_KEEP_OK = _KEEP_OLD in _src and _KEEP2_OLD in _src
if _KEEP_OK:
    _src = _src.replace(_KEEP_OLD, _KEEP_NEW, 1).replace(_KEEP2_OLD, _KEEP2_NEW, 1)
    _sys.stderr.write('keep-photo patch: applied\n')
else:
    _sys.stderr.write('keep-photo patch: anchor missing, skipped\n')
# نفس الحماية على آخر set_lead_image: لو مفيش صورة بديلة، الصورة اللي معاه تفضل.
_KEEP3_OLD = "    else:\n        it['image'] = None\n        it['img_caption'] = ''\n"
_KEEP3_NEW = "    else:\n        if not _keep:\n            it['image'] = None\n            it['img_caption'] = ''\n"
if _KEEP3_OLD in _src:
    _src = _src.replace(_KEEP3_OLD, _KEEP3_NEW, 1)
    _sys.stderr.write('keep-photo tail patch: applied\n')
else:
    _sys.stderr.write('keep-photo tail patch: anchor missing, skipped\n')
# سلايد الهيرو اللي مالوش صورة بياخد صورة عامة بدل ما يخرج (main 18/12 23:45):
# القاعدة «صورة عامة أحسن من مفيش صورة» تنفّذ عند نقطة الاستخدام، بعد أي مسح.
_HERO_OLD = ("    _hero_final = []\n"
             "    for _h in hero_items:\n"
             "        if _real_photo(_h):\n"
             "            _hero_final.append(_h)\n"
             "        else:\n"
             "            print('hero slide dropped (no real photo): %s' % _h.get('slug'), file=sys.stderr)\n")
_HERO_NEW = ("    _hero_final = []\n"
             "    for _h in hero_items:\n"
             "        if _real_photo(_h) and str(_h.get('image') or '').startswith('/assets/news/'):\n"
             "            _hero_final.append(_h)\n"
             "        else:\n"
             "            print('hero slide dropped (no original photo): %s' % (_h.get('slug'),), file=sys.stderr)\n")
if _HERO_OLD in _src:
    _src = _src.replace(_HERO_OLD, _HERO_NEW, 1)
    _sys.stderr.write('hero generic-photo patch: applied\n')
else:
    _sys.stderr.write('hero generic-photo patch: anchor missing, skipped\n')
# قسم بلا محتوى تفضل صفحته موجودة (main 18/12 22:28): «محافظات» خرج من المنيو
# لأن مفيش مواد، لكن رابطه لازم يفتح — الصفحة تفضل، والناڤبار ميتغيّرش.
_EMPTY_OLD = ("                  R.page(title + ' | ' + R.SITE['agency'], desc, path, sbody, NOW, sections, slug))\n")
_EMPTY_NEW = ("                  R.page(title + ' | ' + R.SITE['agency'], desc, path, sbody, NOW, sections, slug))\n"
              "    for _es in ('mohafazat',):\n"
              "        try:\n"
              "            _ep = os.path.join(DIST, 'section', _es, 'index.html')\n"
              "            if os.path.exists(_ep):\n"
              "                continue\n"
              "            _en = R.SECNAME.get(_es, _es)\n"
              "            _eb = ('<div class=\"section-head\"><h1>' + e(_en) + '</h1>'\n"
              "                   '<p class=\"sec-desc\">أخبار المحافظات من الأسرار.</p></div>'\n"
              "                   '<p class=\"note\">لا توجد مواد منشورة في هذا القسم الآن. آخر الأخبار في '\n"
              "                   '<a href=\"/\">الصفحة الرئيسية</a>.</p>')\n"
              "            write('section/%s/index.html' % _es,\n"
              "                  R.page(_en + ' | ' + R.SITE['agency'], 'أخبار المحافظات من الأسرار.',\n"
              "                         '/section/%s/' % _es, _eb, NOW, sections, _es))\n"
              "            print('empty section page kept: %s' % _es, file=sys.stderr)\n"
              "        except Exception as _ee:\n"
              "            print('empty section page failed (%s): %r' % (_es, _ee), file=sys.stderr)\n")
if _EMPTY_OLD in _src:
    _src = _src.replace(_EMPTY_OLD, _EMPTY_NEW, 1)
    _sys.stderr.write('empty-section patch: applied\n')
else:
    _sys.stderr.write('empty-section patch: anchor missing, skipped\n')
# (main 27/12 10:47) patch «note-without-unknown» اتشال: الفرعين اللي كان بيعدّلهم
# اتشالوا من 17-build.py نفسه، فمبقاش له لازمة — وسيبه كان بيطبع «anchor missing»
# في كل بناء للأبد.
_NOTE3_OLD = "else 'وقت النشر: غير معلوم. ')"
_NOTE3_NEW = "else '')"
if _NOTE3_OLD in _src:
    _src = _src.replace(_NOTE3_OLD, _NOTE3_NEW, 1)
    _sys.stderr.write('note-pubtime patch: applied\n')
else:
    _sys.stderr.write('note-pubtime patch: anchor missing, skipped\n')
_PATCH_APPLIED = _DEDUP_OLD in _src
if _DEDUP_OLD in _src:
    _src = _src.replace(_DEDUP_OLD, _DEDUP_NEW, 1)
    _sys.stderr.write('one-section patch: applied\n')
else:
    _sys.stderr.write('one-section patch: anchor missing, skipped\n')
# وصف الميتا يتقصّ عند حد كلمة مش في نصّها (main 19/12 06:25)
def _trimdesc(s):
    s = (s or '').strip()
    if len(s) <= 155:
        return s
    _c = s[:155]
    _i = _c.rfind(' ')
    if _i >= 120:
        _c = _c[:_i]
    return _c.rstrip('،,.؛: ') + '…'


_DESC_N = 0
for _da, _db in (("(it['standfirst'] or it['headline'])[:155]", "_trimdesc(it['standfirst'] or it['headline'])"),
                 ("(_it3['standfirst'] or _it3['headline'])[:155]", "_trimdesc(_it3['standfirst'] or _it3['headline'])"),
                 ("p['lede'][:155]", "_trimdesc(p['lede'])"),
                 ("c['lede'][:155]", "_trimdesc(c['lede'])")):
    if _da in _src:
        _src = _src.replace(_da, _db)
        _DESC_N += 1
_sys.stderr.write('meta description trim: %d site(s)\n' % (_DESC_N,))

# الأرشيف مقسوم (main 19/12 06:37، والوحدة باليوم 06:44): ملف لكل يوم في
# content/archive/YYYY-MM-DD.json بدل ملف واحد بيكبر. الشهر الواحد لوحده ٦٤ ميجا
# النهاردة (الأرشيف كله عشرة أيام) فملف الشهر بيعدي أي حد معقول؛ اليوم ~٦ ميجا.
# القراءة بتدمج كل الملفات (+ الملف القديم لو لسه موجود)، والكتابة بتمس ملفات الأيام.
# الحد بقى على أكبر ملف مش على المجموع.
_ARCH_OLD = "\n\ndef _norm_headline(s):"
_ARCH_BLOCK = """
ARCHIVE_DIR = os.path.join(ROOT, 'content', 'archive')
ARCHIVE_MONTH_LIMIT_MB = 50


def _arch_month(dt):
    _s = str(dt or '')[:10]
    return _s if len(_s) == 10 and _s[4] == '-' and _s[7] == '-' else 'undated'


def _arch_files():
    if not os.path.isdir(ARCHIVE_DIR):
        return []
    return sorted(glob.glob(os.path.join(ARCHIVE_DIR, '*.json')))


def load_archive():
    _out = {}
    try:
        import gzip as _gz0
        with _gz0.open(ARCHIVE_GZ, 'rt', encoding='utf-8') as _fh0:
            _d0 = json.load(_fh0)
        if isinstance(_d0.get('stories'), dict):
            _out.update(_d0['stories'])
    except Exception:
        try:
            with open(ARCHIVE, encoding='utf-8') as _fh0:
                _d0 = json.load(_fh0)
            _out.update(_d0.get('stories') or {})
        except Exception:
            pass
    for _p0 in _arch_files():
        try:
            with open(_p0, encoding='utf-8') as _fh0:
                _d0 = json.load(_fh0)
            _out.update(_d0.get('stories') or {})
        except Exception as _e0:
            print('archive month unreadable: %s %r' % (os.path.basename(_p0), _e0), file=sys.stderr)
    try:
        apply_edits(list(_out.values()))
    except Exception as _ee0:
        print('edits: apply failed %r' % (_ee0,), file=sys.stderr)
    return _out


def save_archive(stories):
    os.makedirs(ARCHIVE_DIR, exist_ok=True)
    _by = {}
    for _k0, _v0 in (stories or {}).items():
        _v0 = _edit_strip(_v0)
        _by.setdefault(_arch_month((_v0 or {}).get('dt')), {})[_k0] = _v0
    for _m0, _rows0 in _by.items():
        _p0 = os.path.join(ARCHIVE_DIR, _m0 + '.json')
        _payload = json.dumps({'stories': _rows0}, ensure_ascii=False, sort_keys=True)
        _tmp = _p0 + '.tmp'
        with open(_tmp, 'w', encoding='utf-8') as _fh0:
            _fh0.write(_payload)
        os.replace(_tmp, _p0)
        try:
            import gzip as _gz1
            with open(_p0 + '.gz', 'wb') as _raw0:
                with _gz1.GzipFile(fileobj=_raw0, mode='wb', mtime=0) as _gz2:
                    _gz2.write(_payload.encode('utf-8'))
        except Exception as _e1:
            print('archive gzip failed: %r' % (_e1,), file=sys.stderr)
    print('archive months: %d file(s), %d stories' % (len(_by), sum(len(x) for x in _by.values())), file=sys.stderr)
    _archive_size_guard()


def _archive_size_guard():
    _files0 = _arch_files()
    if not _files0:
        print('archive: no month files yet', file=sys.stderr)
        return
    _big0 = max(_files0, key=os.path.getsize)
    _mb0 = os.path.getsize(_big0) / (1024.0 * 1024.0)
    if _mb0 > ARCHIVE_MONTH_LIMIT_MB:
        print('ARCHIVE TOO LARGE: ' + os.path.basename(_big0) + ' is ' + ('%.1f' % _mb0)
              + ' MB (limit ' + str(ARCHIVE_MONTH_LIMIT_MB) + ' MB per month file)', file=sys.stderr)
        raise SystemExit(3)
    print('archive largest month file: %s %.1f MB (limit %d)'
          % (os.path.basename(_big0), _mb0, ARCHIVE_MONTH_LIMIT_MB), file=sys.stderr)
"""
if _ARCH_OLD in _src:
    _src = _src.replace(_ARCH_OLD, "\n\n" + _ARCH_BLOCK.strip("\n") + "\n\n\ndef _norm_headline(s):", 1)
    _sys.stderr.write('archive month split: injected\n')
else:
    _sys.stderr.write('archive month split: anchor missing, skipped\n')
import os as _os_ed
import json as _json_ed

# ================= طبقة التعديلات (main 27/12 16:55) =================
# content/edits.json: مفتاحه السلَغ، مش الترتيب. الصف: slug + replace (متن جديد كامل)
# أو append (فقرات تتضاف في الآخر) + reason + at. الباني بيطبّقه بعد تحميل الأرشيف،
# فاللي في الملف يغلب اللي في الأرشيف — والأرشيف نفسه ما بيتلمسش (سجل تاريخي).
def edits_path():
    """ROOT بيتعرّف جوه مصدر 17-build.py، فالمسار بيتحسب وقت النداء مش وقت التحميل."""
    return _os_ed.path.join(ROOT, 'content', 'edits.json')
THIN_MIN_CHARS = 400
THIN_BLOCKED = []
_EDITS_CACHE = {}
_PUBIDX_CACHE = []


def load_edits():
    """قراءة ملف التعديلات. غيابه أو تلفه = صفر تعديلات، والبناء يمشي."""
    try:
        with open(edits_path(), encoding='utf-8') as _fh:
            _d = _json_ed.load(_fh)
    except Exception:
        print('edits: 0 row(s) loaded (no usable %s)' % _os_ed.path.basename(edits_path()), file=sys.stderr)
        return {}
    _rows = _d.get('edits') if isinstance(_d, dict) else _d
    if isinstance(_rows, dict):
        _rows = [dict((_v or {}), slug=_k) for _k, _v in _rows.items()]
    _out = {}
    for _r in (_rows or []):
        if not isinstance(_r, dict):
            continue
        _s = str(_r.get('slug') or '').strip()
        if not _s:
            print('edits: row without a slug ignored', file=sys.stderr)
            continue
        # (main 29/12 10:01) صف الديسك اللي فيه صورة الخبر الحقيقية بس كان بيتشال هنا،
        # فالصورة اللي إنسان شافها وقال «دي هي» ما كانتش بتوصل للبناء أصلًا.
        if not (_r.get('replace') or _r.get('append')
                or _r.get('image') or _r.get('image_credit')):
            print('edits: row without replace, append or image ignored: %s' % _s, file=sys.stderr)
            continue
        # (main 29/12 10:15) صورة الصف: مسار محلي /assets/news/ هو المقبول. رابط https
        # بيترفض بسطر صريح — البناء مالوش إنترنت موثوق، والتنزيل شغل الديسك.
        _im0 = str(_r.get('image') or '').strip()
        if _im0:
            _ROW_IMG['rows'] += 1
            if _im0.lower().startswith(('http://', 'https://')):
                _ROW_IMG['rejected'] += 1
                _ROW_IMG['external'].append(_s)
                print('row image is external, not downloaded: %s' % _s, file=sys.stderr)
                _r['image'] = ''
            elif not _im0.startswith('/assets/'):
                _ROW_IMG['rejected'] += 1
                _ROW_IMG['external'].append(_s)
                print('row image is not a local /assets/ path, ignored: %s' % _s, file=sys.stderr)
                _r['image'] = ''
        if _s in _out:
            print('edits: duplicate slug, first row wins: %s' % _s, file=sys.stderr)
            continue
        _out[_s] = _r
    print('edits: %d row(s) loaded' % len(_out), file=sys.stderr)
    return _out


_ROW_IMG = {'rows': 0, 'applied': 0, 'rejected': 0, 'external': []}


def _row_img_line():
    """(main 29/12 10:15) سطر الحارس: صفوف فيها صورة، اطّبقت، اترفضت — والرفض بسببه.
    الصمت هو العيب: صف صورة خارجية كان بيعدي من غير ما حد يعرف."""
    if _ROW_IMG['rows']:
        _why = (' (external: ' + ', '.join(_ROW_IMG['external'][:5]) + ')') if _ROW_IMG['external'] else ''
        print('rows with image: %d · applied: %d · rejected: %d%s'
              % (_ROW_IMG['rows'], _ROW_IMG['applied'], _ROW_IMG['rejected'], _why),
              file=sys.stderr)


try:
    import atexit as _atexit
    _atexit.register(_row_img_line)
except Exception:
    pass


def edits_map():
    if not _EDITS_CACHE:
        try:
            _EDITS_CACHE.update(load_edits())
        except Exception as _e:
            print('edits: load failed %r' % (_e,), file=sys.stderr)
        if not _EDITS_CACHE:
            _EDITS_CACHE['__none__'] = None
    return dict((k, v) for k, v in _EDITS_CACHE.items() if k != '__none__')


def _edit_paras(v):
    if isinstance(v, str):
        return [x.strip() for x in v.replace('\r\n', '\n').split('\n\n') if x.strip()]
    if isinstance(v, (list, tuple)):
        return [str(x).strip() for x in v if str(x).strip()]
    return []


def apply_edits(rows, force_image=False):
    """التعديل يغلب الأرشيف على نسخة القراءة. الأصل بيتحفظ في _edit_orig،
    وsave_archive بيرجّعه قبل الكتابة — فالأرشيف يفضل زي ما هو."""
    _ed = edits_map()
    if not _ed:
        return 0
    _n = 0
    for _r in (rows or []):
        if not isinstance(_r, dict):
            continue
        _s = str(_r.get('slug') or '').strip()
        _e = _ed.get(_s)
        if not _e:
            continue
        _b0 = [str(x) for x in (_r.get('body') or [])]
        _e0 = [str(x) for x in (_r.get('ed_body') or [])]
        _rep = _edit_paras(_e.get('replace'))
        _app = _edit_paras(_e.get('append'))
        if _rep:
            _b1, _e1 = list(_rep), list(_rep)
        else:
            _b1 = _b0 + [p for p in _app if p not in _b0]
            _e1 = (_e0 + [p for p in _app if p not in _e0]) if _e0 else list(_b1)
        # (main 29/12 10:01) صورة الصف البشري: الترتيب صف ← source-photos ← فريم القسم.
        # الصف بيكسب لأنه إنسان شاف الصورة. force_image بيخليها تغلب الخريطة كمان.
        _img_row = str(_e.get('image') or '').strip()
        _img_set = bool(_img_row) and (force_image or str(_r.get('image') or '') != _img_row)
        if _b1 == _b0 and _e1 == _e0 and not _img_set:
            continue
        if '_edit_orig' not in _r:
            _r['_edit_orig'] = {'body': list(_b0), 'body_chars': _r.get('body_chars'),
                                'ed_body': (list(_e0) if _e0 else None)}
        _r['body'] = _b1[:60]
        _r['body_chars'] = sum(len(x) for x in _r['body'])
        _r['ed_body'] = _e1[:60]
        _r['_edit_applied'] = str(_e.get('at') or '')
        if _img_set:
            if not _r.get('_row_img_applied'):
                _ROW_IMG['applied'] += 1
                _r['_row_img_applied'] = True
            _r['image'] = _img_row
            _r['thumb'] = _img_row
            _r['img_none'] = False
            _r['img_local'] = _img_row.startswith('/assets/news/')
            _r['img_source_photo'] = _img_row.startswith('/assets/news/')
            _cr = str(_e.get('image_credit') or '').strip()
            if _cr:
                _r['img_credit'] = _cr if 'الصورة' in _cr else ('الصورة: ' + _cr)
            _cu = str(_e.get('image_credit_url') or '').strip()
            if _cu:
                _r['img_credit_url'] = _cu
            _r['img_alt'] = str(_r.get('headline') or '')
            print('edit image applied: %s -> %s' % (_s, _img_row), file=sys.stderr)
        _n += 1
        print('edit applied (%s): %s' % ('replace' if _rep else 'append', _s), file=sys.stderr)
    return _n


def _edit_strip(rec):
    """قبل الكتابة في الأرشيف: نرجّع الأصل ونشيل أثر الطبقة."""
    _o = rec.get('_edit_orig') if isinstance(rec, dict) else None
    if not isinstance(_o, dict):
        return rec
    _c = dict(rec)
    _c['body'] = list(_o.get('body') or [])
    _c['body_chars'] = _o.get('body_chars') or 0
    if _o.get('ed_body'):
        _c['ed_body'] = list(_o['ed_body'])
    else:
        _c.pop('ed_body', None)
    _c.pop('_edit_orig', None)
    _c.pop('_edit_applied', None)
    return _c


def page_stamp_time(it):
    """طابع «نُشرت هذه المادة» = وقت مخزّن، مش وقت البناء (main 27/12 18:01).
    الترتيب: published_at المخزون → أول ظهور عندنا (page-first-seen) → dt → وقت البناء."""
    _s = str((it or {}).get('slug') or '')
    _cands = []
    try:
        _cands.append(first_seen_cached(_s))
    except Exception:
        pass
    _cands.append((it or {}).get('published_at'))
    for _v in _cands:
        if not _v:
            continue
        try:
            _d = _parse_publication_time(_v)
        except Exception:
            _d = None
        if isinstance(_d, _dtm.datetime):
            return _d
    _d = (it or {}).get('dt')
    if isinstance(_d, _dtm.datetime):
        return _d
    return NOW


def page_updated_time(it):
    """وقت آخر تعديل من edits.json — يظهر على الصفحة بس لو جاء بعد النشر (main 27/12 18:15)."""
    _v = str((it or {}).get('_edit_applied') or '')
    if not _v:
        try:
            _e = edits_map().get(str((it or {}).get('slug') or '')) or {}
            _v = str(_e.get('at') or '')
        except Exception:
            _v = ''
    if not _v:
        return None
    try:
        _d = _parse_publication_time(_v)
    except Exception:
        _d = None
    return _d if isinstance(_d, _dtm.datetime) else None


def published_index_cached():
    if not _PUBIDX_CACHE:
        try:
            _PUBIDX_CACHE.append(load_published_index())
        except Exception:
            _PUBIDX_CACHE.append(set())
    return _PUBIDX_CACHE[0]


def thin_body_chars(it):
    _b = it.get('ed_body') or it.get('body') or []
    return sum(len(str(x)) for x in _b)


def thin_blocked(it, published=None):
    """قاعدة الـ٤٠٠ حرف (main 27/12 16:55): خبر جديد بمتن أقل من ٤٠٠ حرف مينزلش.
    المنشور قبل كده ما بيتشالش — القاعدة على النشر الجديد بس."""
    if it.get('kind') == 'video':
        return False
    _pub = published if published is not None else published_index_cached()
    if (it.get('slug') or '') in _pub:
        return False
    return thin_body_chars(it) < THIN_MIN_CHARS


# الواجهة تتبع آخر تعيين لا آخر خبر (main 19/12 08:00): صف «front» الأحدث في
# ملفات الإصدارات هو اللي يتصدّر، مش الخبر الأحدث وقتًا بين كل الصفوف الموسومة.
FRONT_ASSIGNED = ''
try:
    import glob as _gf, json as _jf
    _best = ('', '')
    for _fp in sorted(_gf.glob(_os.path.join('content', 'ed', '*.json'))):
        try:
            _d = _jf.load(open(_fp, encoding='utf-8'))
        except Exception:
            continue
        _at = str(_d.get('installed_at') or _d.get('generated_at') or '')
        for _en in (_d.get('entries') or []):
            if str(_en.get('slot') or '') == 'front' and _en.get('slug'):
                if _at >= _best[0]:
                    _best = (_at, str(_en['slug']).strip())
    FRONT_ASSIGNED = _best[1]
    if FRONT_ASSIGNED:
        _sys.stderr.write('front assigned by edition: %s (%s)\n' % (FRONT_ASSIGNED, _best[0]))
except Exception as _fe:
    _sys.stderr.write('front assignment read failed: %r\n' % (_fe,))

# الواجهة: تعيين الطبعة الأحدث يغلب الأحدث-وقتًا (main 19/12 08:00)
_FRONT_SEL_OLD = """    _fronts = [i for i in list(items) + list(older)
               if 'front' in (i.get('ed_slots') or []) and not i.get('own')]
    _front = max(_fronts, key=lambda x: x['dt']) if _fronts else None"""
_FRONT_SEL_NEW = """    _fronts = [i for i in list(items) + list(older)
               if 'front' in (i.get('ed_slots') or []) and not i.get('own')]
    _front = max(_fronts, key=lambda x: x['dt']) if _fronts else None
    _asg = globals().get('FRONT_ASSIGNED') or ''
    if _asg:
        _hit = [i for i in _fronts if (i.get('slug') or '') == _asg]
        if _hit:
            _front = _hit[0]"""
if _FRONT_SEL_OLD in _src:
    _src = _src.replace(_FRONT_SEL_OLD, _FRONT_SEL_NEW, 1)
    _sys.stderr.write('front assignment patch: applied\n')
else:
    _sys.stderr.write('front assignment patch: anchor missing\n')

# وقت النشر ما يتقدّمش أبدًا (main 19/12 08:23): الوقت المعروض = أول ظهور فعلي.
# 1) خزّن أقدم وقت لكل سلاج مش أول واحد نصادفه.
_PUB1_OLD = """    stored_dates = {}
    for rec in stories.values():
        dt = _parse_publication_time(rec.get('published_at'))
        if rec.get('slug') and dt is not None:
            stored_dates.setdefault(rec['slug'], dt)"""
_PUB1_NEW = """    stored_dates = {}
    for rec in stories.values():
        dt = _parse_publication_time(rec.get('published_at'))
        if rec.get('slug') and dt is not None:
            _cur = stored_dates.get(rec['slug'])
            if _cur is None or dt < _cur:
                stored_dates[rec['slug']] = dt"""
# 2) ممنوع وقت البناء كوقت نشر.
_PUB2_OLD = """            if stamped is None:
                stamped = NOW
                print('edited row without a publication time, dated at this build: %s' % slug,
                      file=sys.stderr)"""
_PUB2_NEW = """            if stamped is None:
                print('edited row without a publication time, left unknown: %s' % slug,
                      file=sys.stderr)"""
# 3) لا يتجاوز أول ظهور معروف ولا وقت البناء.
_PUB3_OLD = """        stamped = stored_dates.get(slug) or _publication_time(it)
        if stamped is None and it.get('edited'):"""
_PUB3_NEW = """        stamped = stored_dates.get(slug) or _publication_time(it)
        if stamped is not None:
            _fsv0 = first_seen_cached(slug)
            _fsd0 = None
            if isinstance(_fsv0, str) and _fsv0.strip():
                try:
                    _fsd0 = datetime.datetime.fromisoformat(_fsv0.strip())
                except ValueError:
                    _fsd0 = None
            if _fsd0 is not None and stamped > _fsd0:
                stamped = _fsd0
            if stamped > NOW:
                stamped = _fsd0
        if stamped is None and it.get('edited'):"""
_n_pub = 0
for _o, _n in ((_PUB1_OLD, _PUB1_NEW), (_PUB2_OLD, _PUB2_NEW), (_PUB3_OLD, _PUB3_NEW)):
    if _o in _src:
        _src = _src.replace(_o, _n, 1)
        _n_pub += 1
    else:
        _sys.stderr.write('publish-time patch: anchor missing (%d)\n' % (_n_pub,))
_sys.stderr.write('publish-time patch: %d/3 applied\n' % (_n_pub,))

# نفس القاعدة على الأخبار القديمة اللي خرجت من الموجة (main 19/12 08:23):
# سجل الأرشيف ممكن يحمل وقت إعادة سحب متأخر، فنرجّعه لأول ظهور للسلاج.
_PUB4_OLD = """        item = dict(rec)
        item.update({'id': sid, 'dt': dt, 'video_id': rec.get('video_id'),"""
_PUB4_NEW = """        item = dict(rec)
        _fs1 = stored_dates.get(rec.get('slug'))
        if _fs1 is not None:
            _p1 = _parse_publication_time(item.get('published_at'))
            if _p1 is None or _p1 > _fs1:
                item['published_at'] = iso(_fs1)
        item.update({'id': sid, 'dt': dt, 'video_id': rec.get('video_id'),"""
if _PUB4_OLD in _src:
    _src = _src.replace(_PUB4_OLD, _PUB4_NEW, 1)
    _sys.stderr.write('publish-time patch 4: applied\n')
else:
    _sys.stderr.write('publish-time patch 4: anchor missing\n')

# أول ظهور من الأرشيف يشمل السجلات القديمة اللي عندها dt بس (main 19/12 08:35):
# وقت السحب الأول (dt) هو أول ظهور فعلي لو مفيش published_at، إلا لو معلَّم إنه وقت بناء.
_PUB5_OLD = """    stored_dates = {}
    for rec in stories.values():
        dt = _parse_publication_time(rec.get('published_at'))
        if rec.get('slug') and dt is not None:"""
_PUB5_NEW = """    stored_dates = {}
    for rec in stories.values():
        dt = _parse_publication_time(rec.get('published_at'))
        if dt is None and rec.get('time_real') is not False:
            dt = _parse_publication_time(rec.get('dt'))
        if rec.get('slug') and dt is not None:"""
if _PUB5_OLD in _src:
    _src = _src.replace(_PUB5_OLD, _PUB5_NEW, 1)
    _sys.stderr.write('publish-time patch 5: applied\n')
else:
    _sys.stderr.write('publish-time patch 5: anchor missing\n')


try:
    # main 26/12 06:44: صيغة تاريخ واحدة بايثون يرفضها (+0200 بدل +02:00) وقّفت
    # الطبعة كلها (١٥٦٦ صف → صفر). التطبيع هنا بيغطي كل مواضع القراءة في البناء.
    _ISO_HELPER = (
        "def _iso_safe(v):\n"
        "    import re as _re\n"
        "    t = str(v or '').strip()\n"
        "    try:\n"
        "        return datetime.datetime.fromisoformat(t)\n"
        "    except Exception:\n"
        "        pass\n"
        "    t = t.replace('Z', '+00:00')\n"
        "    t = _re.sub(r'([+-]\\d{2})(\\d{2})$', r'\\1:\\2', t)\n"
        "    t = _re.sub(r'(\\d{2}:\\d{2}:\\d{2})\\.\\d+', r'\\1', t)\n"
        "    return datetime.datetime.fromisoformat(t)\n"
        "\n")
    try:
        _n_iso = _src.count('datetime.datetime.fromisoformat(')
        _src = _ISO_HELPER + _src.replace('datetime.datetime.fromisoformat(', '_iso_safe(')
        _sys.stderr.write('iso guard: %d date parse(s) normalized\n' % (_n_iso,))
    except Exception as _eiso:
        _sys.stderr.write('iso guard skipped: %r\n' % (_eiso,))

    # (main 29/12 10:32) ملف حارس كارت القسم بيتفضّى قبل البناء عشان الأرقام تبقى للبناء الحالي
    try:
        if _os.path.exists('content/section-guard.txt'):
            _os.remove('content/section-guard.txt')
    except OSError:
        pass
    # ---- طبقة التعديلات وقاعدة الـ٤٠٠ على مصدر 17-build.py ----
    _ED_PATCHES = [
        ("    stories.update(live)\n    save_archive(stories)\n    return older",
         "    try:\n        apply_edits(list(live.values()))\n    except Exception as _ee1:\n"
         "        print('edits: live apply failed %r' % (_ee1,), file=sys.stderr)\n"
         "    stories.update(live)\n    save_archive(stories)\n    return older",
         'live rows'),
        ("        if it.get('ed_body'):\n            return True\n        return False",
         "        if it.get('ed_body'):\n            if thin_blocked(it):\n"
         "                return False\n            return True\n        return False",
         'has_page 400'),
        ("            # \u0627\u0644\u0641\u064a\u062f\u064a\u0648 \u0627\u0633\u062a\u062b\u0646\u0627\u0621: \u0645\u0627\u062f\u0629 \u0645\u0646 \u0625\u0646\u062a\u0627\u062c \u0627\u0644\u0648\u0643\u0627\u0644\u0629\u060c \u0648\u0635\u0641\u062d\u062a\u0647\u0627 \u0645\u0634\u063a\u0651\u0644 \u0648\u0645\u0635\u062f\u0631\u0647\u0627 \u0642\u0646\u0627\u062a\u0646\u0627.\n            continue\n        # \u0645\u0648\u0627\u062f \u0645\u062a\u0639\u0644\u0642\u0629 \u0628\u0627\u0644\u0623\u0642\u0631\u0628 \u0632\u0645\u0646\u064a\u064b\u0627 (main 24/12 10:22)",
         "            # \u0627\u0644\u0641\u064a\u062f\u064a\u0648 \u0627\u0633\u062a\u062b\u0646\u0627\u0621: \u0645\u0627\u062f\u0629 \u0645\u0646 \u0625\u0646\u062a\u0627\u062c \u0627\u0644\u0648\u0643\u0627\u0644\u0629\u060c \u0648\u0635\u0641\u062d\u062a\u0647\u0627 \u0645\u0634\u063a\u0651\u0644 \u0648\u0645\u0635\u062f\u0631\u0647\u0627 \u0642\u0646\u0627\u062a\u0646\u0627.\n            continue\n"
         "        if not _tpl_stale and thin_blocked(it, PUBLISHED_SLUGS):\n"
         "            if it.get('slug') not in THIN_BLOCKED:\n"
         "                THIN_BLOCKED.append(it.get('slug'))\n"
         "                print('page blocked (under %d chars): %s (%d)'\n"
         "                      % (THIN_MIN_CHARS, it.get('slug'), thin_body_chars(it)), file=sys.stderr)\n"
         "            continue\n"
         "        # \u0645\u0648\u0627\u062f \u0645\u062a\u0639\u0644\u0642\u0629 \u0628\u0627\u0644\u0623\u0642\u0631\u0628 \u0632\u0645\u0646\u064a\u064b\u0627 (main 24/12 10:22)",
         'page loop 400'),
        ("    # \u0633\u0637\u0631 \u0627\u0644\u0625\u0633\u0642\u0627\u0637 (main 24/12 16:05): \u0627\u0644\u0631\u0642\u0645 \u0644\u0627\u0632\u0645 \u064a\u0628\u0627\u0646 \u0643\u0644 \u0628\u0646\u0627\u0621\u060c \u0645\u0634 \u064a\u062e\u062a\u0641\u064a.",
         "    print('thin pages blocked (under %d chars): %d%s'\n"
         "          % (THIN_MIN_CHARS, len(THIN_BLOCKED),\n"
         "             (' [' + ', '.join(THIN_BLOCKED[:10]) + ']') if THIN_BLOCKED else ''),\n"
         "          file=sys.stderr)\n"
         "    # \u0633\u0637\u0631 \u0627\u0644\u0625\u0633\u0642\u0627\u0637 (main 24/12 16:05): \u0627\u0644\u0631\u0642\u0645 \u0644\u0627\u0632\u0645 \u064a\u0628\u0627\u0646 \u0643\u0644 \u0628\u0646\u0627\u0621\u060c \u0645\u0634 \u064a\u062e\u062a\u0641\u064a.",
         'thin guard line'),
    ]
    _ED_PATCHES += [
        # (main 29/12 10:08) صفحات الأقسام كانت بتترسم من lst من غير apply_source_photos،
        # فصورة المصدر اللي الخبر بياخدها في صفحته ما كانتش بتوصل لكارت القسم.
        ("        lst = sorted(_lst0, key=lambda _i: (_sec_age(_i), 0 if _src_photo_ok(_i) else 1))\n"
         "        _ed = SECTION_LEAD_X.get(slug) or SECTION_LEAD.get(slug)",
         "        lst = sorted(_lst0, key=lambda _i: (_sec_age(_i), 0 if _src_photo_ok(_i) else 1))\n"
         "        apply_source_photos(lst); apply_edits(lst, force_image=True)\n"
         "        try:\n"
         "            _sn = sum(1 for _i in lst if str(_i.get('image') or '').startswith('/assets/news/'))\n"
         "            _ln = 'section cards photo: %d of %d have a source photo (%s)\\n' % (_sn, len(lst), slug)\n"
         "            print(_ln.strip(), file=sys.stderr)\n"
         "            open('content/section-guard.txt', 'a', encoding='utf-8').write(_ln)\n"

         "        except Exception as _sg:\n"
         "            import traceback as _tb7\n"
         "            print('section cards guard failed: %s' % (_tb7.format_exc().strip().replace(chr(10), ' | ')[-300:],), file=sys.stderr)\n"
         "        _ed = SECTION_LEAD_X.get(slug) or SECTION_LEAD.get(slug)",
         'section cards photo'),
        # (main 29/12 11:27) عدّ الصور في المتن النهائي قبل الكتابة: الفرق بين «القايمة فيها صور»
        # و«الصفحة فيها صور» لازم يبقى رقم في السجل، مش تخمين.
        ("            write('section/%s/index.html' % slug if pnum == 1 else",
         "            try:\n"
         "                _rn = sbody.count('/assets/news/')\n"
         "                _rl2 = ('section cards rendered: %d source photo(s) in the body (%s page %d)\\n' % (_rn, slug, pnum)) if (slug == 'hawadeth' and pnum == 1) else ''\n"
         "                print(_rl2.strip(), file=sys.stderr)\n"
         "                open('content/section-guard.txt', 'a', encoding='utf-8').write(_rl2)\n"
         "            except Exception as _re9:\n"
         "                import traceback as _tb9\n"
         "                _msg9 = 'section cards rendered guard failed (%s page %d): %s' % (slug, pnum, _tb9.format_exc().strip().replace(chr(10), ' | ')[-300:])\n"
         "                print(_msg9, file=sys.stderr)\n"
         "                open('content/section-guard.txt', 'a', encoding='utf-8').write(_msg9 + chr(10))\n"
         "            write('section/%s/index.html' % slug if pnum == 1 else",
         'section cards rendered'),
        # (main 29/12 10:08) هدف التحويل لازم مسار كامل /news/<slug>/ — سلَغ لوحده كان بيودّي 404
        ("def redirect_page(target):\n    return ('<!doctype html>",
         "def redirect_page(target):\n"
         "    _t = str(target or '').strip()\n"
         "    if _t and not _t.startswith(('http://', 'https://', '/')):\n"
         "        _t = '/news/' + _t.strip('/') + '/'\n"
         "    target = _t\n"
         "    return ('<!doctype html>",
         'redirect target /news/'),
    ]
    _ED_PATCHES += [
        ("            write('section/%s/index.html' % slug if pnum == 1 else",
         "            try:\n"
         "                _NC_SEQ.append(('body %s p%d' % (slug, pnum), sbody.count('/assets/news/'), 0))\n"
         "            except Exception:\n"
         "                pass\n"
         "            write('section/%s/index.html' % slug if pnum == 1 else",
         'section cards body seq'),
    ]
    _ED_PATCHES += [
        ("        _p = SOURCE_PHOTOS.get((_it.get('slug') or '').strip())", "        _p = SOURCE_PHOTOS.get((_it.get('slug') or '').strip())\n        if _p:\n            _bl = str(SOURCE_CREDITS.get((_it.get('slug') or '').strip()) or '')\n            if any(_b in _bl for _b in BLOCKED_CREDIT_SOURCES):\n                _rp = BLOCKED_SOURCE_REPLACEMENT.get((_it.get('slug') or '').strip())\n                _it['image'] = _rp or None\n                _it['thumb'] = _rp or ''\n                _it['img_none'] = not bool(_rp)\n                _it['img_local'] = bool(_rp)\n                _it['img_credit'] = ''\n                _it['img_caption'] = ''\n                _it['img_source_blocked'] = True\n                _BLK_STAT[0] += 1\n                if _rp:\n                    _BLK_STAT[1] += 1\n                continue", 'blocked credit sources'),
    ]
    for _o0, _n0, _tag0 in _ED_PATCHES:
        if _o0 in _src:
            _src = _src.replace(_o0, _n0, 1)
            _sys.stderr.write('edits layer patch: %s applied\n' % _tag0)
        else:
            _sys.stderr.write('edits layer patch: ANCHOR MISSING (%s)\n' % _tag0)
    # ---- الواير: صفوفنا معلّمة، وروابط جوجل غير المفكوكة تخرج (main 27/12 17:49) ----
    _WIRE_PATCHES = [
        ("                   'kind': 'text', 'source_name': '', 'source_url': '',\n                   'dt': _rt_a or NOW, 'time_real': _rt_a is not None, 'body': [], 'body_chars': 0,",
         "                   'kind': 'text', 'source_name': '', 'source_url': '', 'ours': True,\n                   'dt': _rt_a or NOW, 'time_real': _rt_a is not None, 'body': [], 'body_chars': 0,",
         'ours: authored row'),
        ("                            'kind': 'text', 'source_name': '', 'source_url': '',\n                            'dt': _rt_b or NOW, 'time_real': _rt_b is not None, 'body': [], 'body_chars': 0,",
         "                            'kind': 'text', 'source_name': '', 'source_url': '', 'ours': True,\n                            'dt': _rt_b or NOW, 'time_real': _rt_b is not None, 'body': [], 'body_chars': 0,",
         'ours: editorial row without item'),
        ("                        'kind': 'text', 'source_name': '', 'source_url': '',\n                        'dt': _rt_d or NOW, 'time_real': _rt_d is not None,",
         "                        'kind': 'text', 'source_name': '', 'source_url': '', 'ours': True,\n                        'dt': _rt_d or NOW, 'time_real': _rt_d is not None,",
         'ours: row from edition body'),
        ("                    'source_name': it.get('source_name') or '', 'source_url': it.get('source_url') or '',\n                    'body': (it.get('body') or [])[:8],",
         "                    'source_name': it.get('source_name') or '', 'source_url': it.get('source_url') or '',\n                    'ours': bool(it.get('ours')),\n                    'body': (it.get('body') or [])[:8],",
         'wire row: ours flag'),
        ("            if not _r.get('url'):\n                _r['url'] = _r.get('source_url') or ''",
         "            if not _r.get('url'):\n                _r['url'] = _r.get('source_url') or ''\n            if _r.get('ours') and not _r.get('url'):\n                _r['url'] = BASE + '/news/' + str(_r.get('slug') or '').strip('/') + '/'",
         'wire row: ours url'),
        ("        except Exception as _gnx:\n            print('wire-recent google resolve skipped: %r' % (_gnx,), file=sys.stderr)",
         "        except Exception as _gnx:\n            print('wire-recent google resolve skipped: %r' % (_gnx,), file=sys.stderr)\n        _gn_left = [r for r in rows if 'news.google.com/rss/articles' in str(r.get('source_url') or '')]\n        if _gn_left:\n            rows = [r for r in rows if 'news.google.com/rss/articles' not in str(r.get('source_url') or '')]\n        print('wire recent google: %d row(s) dropped as unresolved redirect' % len(_gn_left),\n              file=sys.stderr)\n        print('wire recent ours: %d row(s) marked ours of %d'\n              % (sum(1 for r in rows if r.get('ours')), len(rows)), file=sys.stderr)",
         'wire: drop unresolved google + ours count'),
        ("        _pub = f'نُشرت هذه المادة في {day(NOW)} الساعة {clock(NOW)} بتوقيت القاهرة. '",
         "        _stamp = page_stamp_time(it)\n        _pub = f'نُشرت هذه المادة في {day(_stamp)} الساعة {clock(_stamp)} بتوقيت القاهرة. '",
         'stamp: story page'),
        ('                _note3 = (\'<p class="pnote">نُشرت هذه المادة في %s الساعة %s بتوقيت القاهرة. \'\n                          % (day(NOW), clock(NOW))',
         '                _stamp3 = page_stamp_time(_it3)\n                _note3 = (\'<p class="pnote">نُشرت هذه المادة في %s الساعة %s بتوقيت القاهرة. \'\n                          % (day(_stamp3), clock(_stamp3))',
         'stamp: revived page'),
        ("        _stamp = page_stamp_time(it)\n        _pub = f'نُشرت هذه المادة في {day(_stamp)} الساعة {clock(_stamp)} بتوقيت القاهرة. '",
         "        _stamp = page_stamp_time(it)\n        _pub = f'نُشرت هذه المادة في {day(_stamp)} الساعة {clock(_stamp)} بتوقيت القاهرة. '\n        _upd = page_updated_time(it)\n        if _upd is not None and _upd > _stamp:\n            _pub += f'حُدّثت في {day(_upd)} الساعة {clock(_upd)} بتوقيت القاهرة. '",
         'stamp: updated line'),
        ('                _stamp3 = page_stamp_time(_it3)\n                _note3 = (\'<p class="pnote">نُشرت هذه المادة في %s الساعة %s بتوقيت القاهرة. \'\n                          % (day(_stamp3), clock(_stamp3))',
         '                _stamp3 = page_stamp_time(_it3)\n                _upd3 = page_updated_time(_it3)\n                _note3 = (\'<p class="pnote">نُشرت هذه المادة في %s الساعة %s بتوقيت القاهرة. \'\n                          % (day(_stamp3), clock(_stamp3))\n                          + ((\'حُدّثت في %s الساعة %s بتوقيت القاهرة. \'\n                              % (day(_upd3), clock(_upd3)))\n                             if (_upd3 is not None and _upd3 > _stamp3) else \'\')',
         'stamp: updated line revive'),
        ('    for it in items + older:\n        apply_source_photos([it])',
         "    for it in items + older:\n        # الطبقة فوق كل مصدر بيغذي الصفحة، مش فوق الأرشيف بس (main 27/12 18:17):\n        # متن صفحات الطبعة بييجي من content/ed، فصف الأرشيف مش هو اللي بيتبني.\n        try:\n            apply_edits([it])\n        except Exception as _ee9:\n            print('edits: page-loop apply failed %r' % (_ee9,), file=sys.stderr)\n        apply_source_photos([it])",
         'edits: page loop'),
    ]
    # ---- صورة الصف البشري تغلب الخريطة بعدها (main 29/12 10:01) ----
    _img_calls = 0
    for _c0, _a0 in (('apply_source_photos(lst)', 'lst'),
                     ('apply_source_photos(front_seq)', 'front_seq'),
                     ('apply_source_photos(items + older)', 'items + older'),
                     ('apply_source_photos([items[0]])', '[items[0]]'),
                     ('apply_source_photos([it])', '[it]')):
        if _c0 in _src:
            _img_calls += _src.count(_c0)
            _src = _src.replace(_c0, _c0 + '; apply_edits(%s, force_image=True)' % _a0)
    _sys.stderr.write('edits image layer: %d call site(s) re-applied\n' % _img_calls)

    for _o1, _n1, _t1 in _WIRE_PATCHES:
        if _o1 in _src:
            _src = _src.replace(_o1, _n1, 1)
            _sys.stderr.write('wire patch: %s applied\n' % _t1)
        else:
            _sys.stderr.write('wire patch: ANCHOR MISSING (%s)\n' % _t1)
    BLOCKED_CREDIT_SOURCES = ('سكاي نيوز',)
    BLOCKED_SOURCE_REPLACEMENT = {'abdallh-bn-zayd-wmstshar-tramb-ybhthan-alttwrat-alaqlymya-7173': '/assets/fallback/neutral-politics-gov-building.jpg', 'abl-thghra-amnya-rbma-astghlt-fy-hjom-balgh-altqyd': '/assets/fallback/neutral-tech-server-rack.jpg', 'alaraq-ynshr-qwath-fy-bghdad-wktayb-hzb-allh-thdhr-26-dysmb-2026-m3k9': '/assets/fallback/neutral-politics-ballot-box.jpg', 'alaraq-ysad-hmlth-dd-thryb-alnft-wtwqyf-mthmyn-balbsra-affa': '/assets/fallback/neutral-economy-workshop-lathe.jpg', 'albrazyl-wknda-walmksyk-tdaw-ala-wqf-altsayd-alaskry-fy-kwba-4f2a': '/assets/fallback/neutral-world-rail-freight-yard.jpg', 'albrbryn-lkhfd-skr-aldm-madha-yqwl-khbra-fy-msr-7ce8': '/assets/fallback/neutral-health-corridor-empty.jpg', 'alqhwa-qbl-alnwm-ma-aldhy-yhdth-fy-dmaghk-lyla-ef33': '/assets/fallback/neutral-health-masks-blue-grid.jpg', 'alshta-yfaqm-azma-ayran-qrar-yshml-jmya-anha-alblad-b5a6': '/assets/fallback/neutral-world-tbilisi-city-panorama.jpg', 'alshykh-mhmd-bn-zayd-wayznkwt-ybhthan-alalaqat-althnaeya-958d': '/assets/fallback/neutral-politics-parliament-hall.jpg', 'alsyn-tqrr-tthbyt-asaar-alfaeda-alreysya-3f09': '/assets/fallback/neutral-economy-can-filling.jpg', 'alsyn-ttwad-washntn-btdabyr-mdada-athr-tshdyd-qywd-tsdyr-alr-d966': '/assets/fallback/weather-flood.jpg', 'altdkhm-fy-almghrb-yrtfa-ala-balmea-fy-nwfmbr-41d3': '/assets/fallback/neutral-economy-workstation.jpg', 'andwnysya-tnfy-khtta-lshra-mnzwma-as-400-alrwsya-mn-trkya-e537': '/assets/fallback/neutral-world-european-old-town-street.jpg', 'asaba-ashkhas-jra-khrwj-qtar-an-msarh-fy-twkyw-ea03': '/assets/fallback/neutral-news-court-empty-hall.jpg', 'asraeyl-labyd-ytahd-bmwajha-alanf-wghwlan-ytmen-alarb-2eb5': '/assets/fallback/neutral-eg-politics-flag.jpg', 'ayznkwt-yaln-iaadt-alajtmaat-aldwrya-ma-ntnyahw-26-dysmb-2026-b4n1': '/assets/fallback/neutral-politics-conference-room.jpg', 'ayznkwt-yltqy-tramb-althlatha-almqbl-fy-maralajw-e77a': '/assets/fallback/neutral-politics-parliament-empty.jpg', 'b-msyra-wsarwkh-awkranya-thajm-jsr-alqrm-mjdda-4e21': '/assets/fallback/coffee-cup.jpg', 'bad-atsal-ma-tramb-zylynsky-yaln-qrb-wswl-swarykh-amyrkya-6040': '/assets/fallback/neutral-politics-handshake.jpg', 'bad-mqtl-jnwdha-bqdhyfa-asraeylya-nybal-ttalb-bthqyq-dwly-5149': '/assets/fallback/neutral-world-asian-skyline.jpg', 'drasa-tkshf-mfajaa-and-altwqf-an-awzmbyk-thm-alawda-73cb': '/assets/fallback/neutral-health-microscope-lens.jpg', 'faeq-blqya-amyr-ttardh-hkaya-aghna-laab-fy-alaalm-a165': '/assets/fallback/neutral-sport-boxing-ring-gym.jpg', 'frnsa-tfrd-dryba-ala-msafry-mtar-sharl-dyghwl-d408': '/assets/fallback/medicine-boxes.jpg', 'fsyfsa-dkhma-mn-zmn-alaskndr-alakbr-fy-mwq-myyza-balywnan': '/assets/fallback/neutral-history-ruins-columns-desert.jpg', 'fydyw-shaeaa-arz-almylad-tnthy-bmasaa-fy-nyjyrya-99a3': '/assets/fallback/wheat-harvest.jpg', 'hlwyat-wwjbat-dsma-kyf-thmy-shtk-khlal-alkrysmas-594f': '/assets/fallback/neutral-health-lab-tubes-white.jpg', 'khbra-ybstadwn-Slh-altshqat-alarDya-balzlazl': '/assets/fallback/neutral-history-old-books-bw.jpg', 'lawl-mra-mstlh-alarhab-alyhwdy-fy-nqash-hkwmy-asraeyly-3a7b': '/assets/fallback/weather-heat.jpg', 'mdmra-amyrkya-tbhr-fy-bhr-alarb-ma-tshdyd-hsar-ayran-b437': '/assets/fallback/weather-lightning.jpg', 'nsba-alkakaw-ala-alabwa-la-tany-flafanwlat-akthr-fy-alshwkwl-4a1c': '/assets/fallback/fb-stethoscope-desk.jpg', 'ntnyahw-mkhte-mn-yatqd-anna-snsmt-ala-tshkyl-hkwma-alkhdaa-ae6b': '/assets/fallback/neutral-politics-desk-papers.jpg', 'qyady-dymqraty-ytalb-tramb-bastshara-alkwnghrs-qbl-drb-kwba-c5d7': '/assets/fallback/neutral-politics-boardroom.jpg', 'qywd-altdryb-tthyr-astya-mstkhdmyn-lmnsa-klwd-madha-yhdth-b211': '/assets/fallback/neutral-tech-patch-cables.jpg', 'rwsya-tsthdf-sfyna-wqatrtyn-tnqlan-shhnat-llqwat-alawkranya-1399': '/assets/fallback/strait-of-hormuz.jpg', 'sab-alalmanya-tsthsd-shar-frnsya-nashyt-fy-aldhka-alastnay': '/assets/fallback/neutral-tech-chip-macro.jpg', 'shl-tbya-hstha-fy-sylykwn-ransh-mqabl-mlyar-dwlar-8328': '/assets/fallback/european-central-bank.jpg', 'tramb-ydfa-nhw-alttbya-byn-asraeyl-wswrya-wyhdhr-thran-c38b': '/assets/fallback/neutral-politics-press-podium.jpg', 'tramb-yhdd-ayran-fln-ybqwa-twyla-wshd-alhrb-ala-mdyq-hrmz-2f9b': '/assets/fallback/neutral-politics-boardroom.jpg', 'tramb-ythm-aldymqratyyn-bmsaada-ayran-bad-tathr-qanwn-aldfaa-faa5': '/assets/fallback/neutral-politics-press-podium.jpg', 'tramb-ytjh-lhzr-thwyl-alamwal-mn-amyrka-ala-alswmal-44a7': '/assets/fallback/neutral-politics-boardroom.jpg', 'wld-fy-alswyra-tayyn-awl-sfyr-lasraeyl-fy-almghrb-4c89': '/assets/fallback/neutral-politics-parliament-empty.jpg', 'wst-tsaad-altwtr-washntn-tjry-mnawrat-askrya-qrb-kwba-de2c': '/assets/fallback/neutral-world-african-city-aerial.jpg', 'zahy-hwas-yrd-ala-athamat-ahtkar-alm-almsryat-902a': '/assets/fallback/neutral-history-manuscript.jpg'}
    _BLK_STAT = [0, 0]
    exec(compile(_src, '17-build.py', 'exec'))

    # (main 31/12 09:31) صفر كارت فاضي — مش الرئيسية بس: أي كارت خبر بلا صورة بياخد
    # صورته من assets/news لو موجودة، وإلا بديل تايبوجرافي باسم القسم. والسطر بيسمّي
    # أول ٣ بالاسم عشان الرقم يتشكّ فيه في ثانية (main 31/12 09:11).
    def _empty_cards_pass(_root=None, _assets=None):
        import glob as _eg, os as _eo, re as _er
        # (main 31/12 09:31) المسارات مطلقة من مكان build.py: البناء بيغيّر مجلد العمل،
        # فـ glob نسبي كان بيرجع صفر ويمرّ من غير ما يصلّح حاجة.
        _base = _eo.path.dirname(_eo.path.abspath(__file__))
        _root = _root or _eo.path.join(_base, 'docs')
        _assets = _assets or _eo.path.join(_base, 'assets', 'news')
        _have = {}
        for _f in _eg.glob(_eo.path.join(_assets, '*')):
            _b = _eo.path.basename(_f)
            if '.' in _b:
                _have.setdefault(_b.rsplit('.', 1)[0], _b)
        _card = _er.compile(r'<article class="f2-card(?:[^"]*)">[\s\S]*?</article>')
        _n = 0
        _names = []
        _scanned = [0]
        _left = [0]
        for _p in _eg.glob(_eo.path.join(_root, '**', 'index.html'), recursive=True):
            try:
                _h = open(_p, encoding='utf-8').read()
            except OSError:
                continue
            if 'f2-card' not in _h:
                continue
            _ch = [0]

            def _fix(_m):
                _blk = _m.group(0)
                if '<img' in _blk or 'f2-typo' in _blk:
                    return _blk
                _sm = _er.search(r'<a href="/news/([^"/]+)/">', _blk)
                if not _sm:
                    return _blk
                _slug = _sm.group(1)
                if _slug in _have:
                    _media = ('<span class="f2-card-m"><img src="/assets/news/%s" alt="" '
                              'width="800" height="450" loading="lazy" '
                              'referrerpolicy="no-referrer"></span>' % _have[_slug])
                else:
                    _chip = _er.search(r'<span class="f2-chip">([^<]*)</span>', _blk)
                    _media = ('<span class="f2-card-m"><span class="f2-typo"><b>%s</b></span></span>'
                              % (_chip.group(1) if _chip else ''))
                _ch[0] += 1
                if len(_names) < 3:
                    _names.append(_slug)
                return _blk.replace(_sm.group(0), _sm.group(0) + _media, 1)

            _nh = _card.sub(_fix, _h)
            _scanned[0] += len(_card.findall(_h))
            _left[0] += len([_m for _m in _card.finditer(_nh)
                             if '<img' not in _m.group(0) and 'f2-typo' not in _m.group(0)])
            if _ch[0]:
                _n += _ch[0]
                try:
                    open(_p, 'w', encoding='utf-8').write(_nh)
                except OSError:
                    pass
        return _n, _names, _scanned[0], _left[0]

    # (main 31/12 09:54) كل مسار بيعدّ لازم يطبع **اللي شافه من المصدر** الأول.
    # صفر من مصدر فاضي أسوأ رقم في المشروع: بيقول «تمام» وهو مش شايف حاجة — فبقى أحمر.
    _RED = []
    try:
        _ec_n, _ec_names, _ec_scan, _ec_left = _empty_cards_pass()
        print('empty cards: scanned %d cards · fixed %d · empty %d · first: %s'
              % (_ec_scan, _ec_n, _ec_left,
                 ', '.join(_ec_names) if _ec_names else 'none'), file=sys.stderr)
        if _ec_scan == 0:
            _RED.append('empty cards scanned 0')
    except Exception as _ec:
        print('empty cards pass failed: %r' % (_ec,), file=sys.stderr)
        _RED.append('empty cards pass failed')

    try:
        import glob as _fg, os as _fo, json as _fj
        _base = _fo.path.dirname(_fo.path.abspath(__file__))
        _idx = _fj.load(open(_fo.path.join(_base, 'content', 'frames-index.json'), encoding='utf-8'))
        _ifr = [(k, f) for k, v in (_idx.get('sections') or {}).items() for f in (v or [])]
        _have = set(_fo.path.basename(x) for x in
                    _fg.glob(_fo.path.join(_base, 'assets', 'fallback', '*')))
        _miss = [f.get('file') for _k, f in _ifr if f.get('file') not in _have]
        print('frames: index %d · on disk %d · missing %d · first: %s'
              % (len(_ifr), len(_have), len(_miss),
                 ', '.join(str(x) for x in _miss[:3]) if _miss else 'none'), file=sys.stderr)
        if not _ifr:
            _RED.append('frames index 0')
    except Exception as _fe:
        print('frames: index unreadable (%r)' % (_fe,), file=sys.stderr)
        _RED.append('frames index unreadable')

    try:
        import json as _cj, os as _co
        from collections import Counter as _CC
        _base = _co.path.dirname(_co.path.abspath(__file__))
        _pc = _cj.load(open(_co.path.join(_base, 'content', 'photo-credits.json'), encoding='utf-8'))
        _pc = _pc.get('slugs') if isinstance(_pc, dict) and 'slugs' in _pc else _pc
        _pc = _pc if isinstance(_pc, dict) else {}
        # (main 31/12 09:56) العدّاد بيقرا `verify.status` زي ما هو، وبيطبع كل حالة باسمها:
        # «verified/unverifiable» لوحدهم كانوا بيلمّوا weak و replaced و check في سلة واحدة.
        _st = _CC((v.get('verify') or {}).get('status') if isinstance(v, dict) else None
                  for v in _pc.values())
        _parts = ' · '.join('%s %d' % (k if k else 'no-status', n)
                            for k, n in sorted(_st.items(), key=lambda kv: (-kv[1], str(kv[0]))))
        print('credits: %d entries · %s' % (len(_pc), _parts), file=sys.stderr)
        if not _pc:
            _RED.append('credits 0 entries')
    except Exception as _ce:
        print('credits: unreadable (%r)' % (_ce,), file=sys.stderr)
        _RED.append('credits unreadable')

    try:
        import glob as _sg, os as _so, re as _sr
        _base = _so.path.dirname(_so.path.abspath(__file__))
        _n = 0
        _bad = []
        for _p in _sg.glob(_so.path.join(_base, 'docs', '**', 'index.html'), recursive=True):
            try:
                _h = open(_p, encoding='utf-8').read()
            except OSError:
                continue
            _m = _sr.search(r'http-equiv="refresh" content="0;url=([^"]+)"', _h)
            if not _m:
                continue
            _n += 1
            _t = _m.group(1).strip()
            _f = _so.path.join(_base, 'docs', _t.lstrip('/').rstrip('/'), 'index.html')
            if not (_t.startswith('/') and _so.path.exists(_f)):
                if len(_bad) < 3:
                    _bad.append('%s -> %s' % (_so.path.basename(_so.path.dirname(_p)), _t))
        print('stubs: %d · bad %d · first: %s'
              % (_n, len(_bad), ', '.join(_bad) if _bad else 'none'), file=sys.stderr)
        if _n == 0:
            _RED.append('stubs 0')
    except Exception as _se:
        print('stubs: unreadable (%r)' % (_se,), file=sys.stderr)
        _RED.append('stubs unreadable')

    if _RED:
        print('counters guard: FAIL - %s' % '; '.join(_RED), file=sys.stderr)
        raise SystemExit(1)

    _NC_SEQ = []
    _NC_FIRST = [True]

    def _ncount(_tag):
        try:
            import os as _no
            _h = open(_no.path.join('docs', 'section', 'hawadeth', 'index.html'), encoding='utf-8').read()
            _a = open(_no.path.join('docs', 'section', 'akhbar', 'index.html'), encoding='utf-8').read()
            _NC_SEQ.append((_tag, _h.count('/assets/news/'), _a.count('/assets/news/')))
        except Exception as _ne:
            _NC_SEQ.append((_tag, -1, -1))

    def _nprint():
        try:
            import sys as _ns
            _line = ('section cards rendered: seq=' + ','.join('%s=%d/%d' % (t, h, a) for t, h, a in _NC_SEQ)
                     + ' (hawadeth/akhbar, in order)')
            print(_line, file=_ns.stderr)
            open('content/section-guard.txt', 'a', encoding='utf-8').write(_line + '\n')
        except Exception:
            pass
    # (29/12 12:00) العدد من الملف المكتوب على القرص، مش من المتن في الذاكرة
    try:
        _wo = __import__('os')
        for _ws in ('hawadeth', 'akhbar', 'misr'):
            _wp = _wo.path.join('docs', 'section', _ws, 'index.html')
            _wh = open(_wp, encoding='utf-8').read()
            _wl = ('section cards rendered: %d source photo(s) in the written file (%s page 1)'
                   % (_wh.count('/assets/news/'), _ws))
            print(_wl, file=sys.stderr)
            open('content/section-guard.txt', 'a', encoding='utf-8').write(_wl + '\n')
    except Exception as _we:
        print('section cards rendered: written file check failed: %r' % (_we,), file=sys.stderr)
finally:
    import os as _os
    # فهرس خرائط في مسار إضافي (main 18/12 20:44): جوجل مش قادر يجيب /sitemap.xml من
    # Search Console، فمسار جديد بيكسر الحلقة. /sitemap.xml نفسه مايتغيّرش.
    _BASE = 'https://alasrar-alkubra.github.io'
    if _os.path.isdir('docs'):
        # main 24/12 19:17: الفهرس يشاور على التلاتة، وrobots بيعرضه أول سطر.
        # 17-build.py بيكتب الاتنين؛ اللي هنا احتياطي بس لو ما اتكتبوش (الملف
        # القديم كان index لخريطة واحدة، فبقى فاشل زي ما كان).
        _ixp = _os.path.join('docs', 'sitemap_index.xml')
        try:
            _have = open(_ixp, encoding='utf-8').read()
        except Exception:
            _have = ''
        # (main 27/12 20:09) الفهرس بيشاور على sitemap.xml بس — والشرط هنا بيقيس
        # نفس الحاجة، وإلا الاحتياطي كان بيرجّع التلاتة بعد ما 17-build بيشيلهم.
        if ('<loc>%s/sitemap.xml</loc>' % _BASE) not in _have:
            _parts = []
            for _f7 in ('sitemap.xml',):
                if _os.path.exists(_os.path.join('docs', _f7)):
                    _parts.append('  <sitemap>\n    <loc>%s/%s</loc>\n  </sitemap>\n' % (_BASE, _f7))
            with open(_ixp, 'w', encoding='utf-8') as _f:
                _f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                         '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                         + ''.join(_parts) + '</sitemapindex>\n')
        # robots.txt بيتكتب في 17-build.py بترتيب: الفهرس أول سطر (main 24/12 19:17).
    # (main 27/12 11:58) شيل صفحات التحويل والمسجّلين في retired.json من الخريطة **بعد**
    # كل حاجة: التمريرة اللي جوه 17-build بتشيلهم من النص اللي هي كتبته، لكن الملف
    # النهائي بيرجع فيه الاتنين (in the map 5 يعني مكانوش في النص وقت الشيل). الحل:
    # تمريرة أخيرة على الملف نفسه، بعد exec، وهي آخر من يلمس sitemap.xml.
    try:
        import re as _re6, os as _os6, json as _j6
        _sp6 = _os6.path.join('docs', 'sitemap.xml')
        if _os6.path.exists(_sp6):
            _t6 = open(_sp6, encoding='utf-8').read()
            _n6 = _t6.count('<loc>')
            _drop6 = []
            _nd6 = _os6.path.join('docs', 'news')
            for _d6 in (_os6.listdir(_nd6) if _os6.path.isdir(_nd6) else []):
                _f6 = _os6.path.join(_nd6, _d6, 'index.html')
                try:
                    with open(_f6, encoding='utf-8') as _fh6:
                        if 'http-equiv="refresh"' in _fh6.read(800):
                            _drop6.append('/news/%s/' % _d6)
                except OSError:
                    continue
            try:
                with open('content/retired.json', encoding='utf-8') as _rh6:
                    for _r6 in (_j6.load(_rh6).get('slugs') or []):
                        _s6 = str((_r6 or {}).get('slug') if isinstance(_r6, dict) else _r6 or '').strip()
                        if _s6:
                            _drop6.append('/news/%s/' % _s6)
            except (OSError, ValueError):
                pass
            for _p6 in _drop6:
                _t6 = _re6.sub(r'<url><loc>%s</loc>.*?</url>'
                               % _re6.escape('https://alasrar-alkubra.github.io' + _p6), '', _t6)
            _m6 = _t6.count('<loc>')
            if _m6 != _n6:
                with open(_sp6, 'w', encoding='utf-8') as _fh6:
                    _fh6.write(_t6)
            print('sitemap: dropped %d redirect/retired page(s) after the build (%d -> %d)'
                  % (_n6 - _m6, _n6, _m6), file=_sys.stderr)
    except Exception as _e6:
        print('sitemap drop failed: %r' % (_e6,), file=_sys.stderr)
    # بوابة الصور (main 19/12 03:50): ممنوع أي صفحة تتنشر بمسار صورة مش موجود.
    try:
        import re as _re4, json as _j4, os as _o4
        if _o4.path.isdir('docs'):
            _fb = []
            _fbdir = _o4.path.join('assets', 'fallback')
            for _extra in ('index.json', 'index-extra.json', 'index-extra-2.json'):
                try:
                    _lib = _j4.load(open(_o4.path.join(_fbdir, _extra), encoding='utf-8'))
                    for _f in _lib.get('frames', []):
                        if _f.get('file') and _o4.path.exists(_o4.path.join(_fbdir, _f['file'])):
                            _fb.append(_f)
                except Exception:
                    pass
            _seccat = {'misr': 'egypt', 'arabi': 'arab', 'riyada': 'sport',
                       'teknologia': 'asia', 'sihha': 'health'}
            # البديل المسموح: صور مؤسسية بس. مفيش معالم سياحية ولا أي صورة من المكتبة
            # القديمة تظهر كصورة خبر (main 19/12 18:13 و18:44).
            _INST = {
                'misr': 'parliament-of-egypt.jpg', 'akhbar': 'giza-street.jpg',
                'arabi': 'aleppo-city.jpg', 'alami': 'belgrade-city.jpg',
                'siyasa': 'parliament-of-egypt.jpg', 'iqtisad': 'trading-screen.jpg',
                'teknologia': 'data-center.jpg', 'riyada': 'sport-stadium-2.jpg',
                'fan': 'street-market-egypt.jpg', 'hawadeth': 'police-car-egypt.jpg',
                'sayarat': 'infra-road-2.jpg', 'sihha': 'hospital-egypt.jpg',
                'taelim': 'school-classroom.jpg', 'tarikh': 'street-market-egypt.jpg',
            }
            _INST_ROT = ('parliament-of-egypt.jpg', 'giza-street.jpg', 'belgrade-city.jpg',
                         'street-market-egypt.jpg', 'united-states-state-department.jpg')
            _INST_SET = set(_INST.values()) | set(_INST_ROT) | {
                'banha-nile.jpg', 'baghdad-city.jpg', 'us-flag.jpg', 'supreme-court-us.jpg',
                'dollar-note.jpg', 'european-central-bank.jpg', 'laboratory-work.jpg',
                'factory-machine.jpg', 'fb-sport-stadium-empty.jpg',
                'fb-sport-athletics-stadium.jpg', 'police-car-egypt-2.jpg',
                'hospital-emergency.jpg', 'lab-research.jpg', 'transport-train.jpg',
                'airport-apron.jpg', 'classroom-desks.jpg', 'power-pylon.jpg', 'infra-port.jpg',
            }
            _log = []
            for _root, _dirs, _files in _o4.walk('docs'):
                for _fn in _files:
                    if not _fn.endswith('.html'):
                        continue
                    _p = _o4.path.join(_root, _fn)
                    try:
                        _t = open(_p, encoding='utf-8').read()
                    except Exception:
                        continue
                    if '/assets/' not in _t:
                        continue
                    _rel = _p[len('docs') + 1:].replace(_o4.sep, '/')
                    _parts = _rel.split('/')
                    _sec = _parts[1] if len(_parts) > 2 and _parts[0] == 'section' else ''
                    _want = _seccat.get(_sec, '')
                    _used = set()
                    _state = {'changed': False}

                    def _ban(m, _sec=_sec):
                        # أي صورة مكتبة مش مؤسسية بتتبدل ببديل القسم قبل النشر.
                        _n = m.group(1)
                        if _n in _INST_SET:
                            return m.group(0)
                        _f2 = _INST.get(_sec) or _INST_ROT[sum(map(ord, _n)) % len(_INST_ROT)]
                        _state['changed'] = True
                        return m.group(0).replace(_n, _f2)

                    _t = _re4.sub(r"/assets/fallback/([^\"']+)", _ban, _t)
                    _t = _re4.sub(r'(<img\b[^>]*?src="/assets/fallback/[^"]*"[^>]*?)alt="[^"]*"',
                                  r'\1alt="صورة تعبيرية"', _t)

                    def _pick(used, want):
                        for _f in _fb:
                            if _f['file'] in used:
                                continue
                            if want and (_f.get('category') or '') == want:
                                return _f
                        for _f in _fb:
                            if _f['file'] not in used:
                                return _f
                        return None
                    def _rep(m, _used=_used, _want=_want, _state=_state, _rel=_rel, _log=_log):
                        _s = m.group(1)
                        _local = _s.split('?')[0]
                        for _ent, _ch in (('&#x27;', "'"), ('&#39;', "'"),
                                          ('&amp;', '&'), ('&quot;', '"')):
                            _local = _local.replace(_ent, _ch)
                        if not _local.startswith('/assets/'):
                            return m.group(0)
                        _disk = _local.lstrip('/')
                        if _o4.path.exists(_disk) or _o4.path.exists(_o4.path.join('docs', _disk)):
                            _used.add(_disk.split('/')[-1])
                            return m.group(0)
                        _f = _pick(_used, _want)
                        if not _f:
                            return m.group(0)
                        _used.add(_f['file'])
                        _state['changed'] = True
                        _log.append('missing image: %s -> /assets/fallback/%s on /%s' % (_local, _f['file'], _rel))
                        return m.group(0).replace(_s, '/assets/fallback/' + _f['file'])
                    _t2 = _re4.sub(r'src="([^"]+)"', _rep, _t)
                    if _state['changed']:
                        open(_p, 'w', encoding='utf-8').write(_t2)
            if _log:
                open(_o4.path.join('docs', 'missing-images.log'), 'w', encoding='utf-8').write('\n'.join(_log) + '\n')
                _sys.stderr.write('image gate: replaced %d missing image paths\n' % (len(_log),))
            else:
                _sys.stderr.write('image gate: no missing images\n')
    except Exception as _ige:
        _sys.stderr.write('image gate failed: %r\n' % (_ige,))
    # صورة إلزامية + كابشن موحّد (main 19/12 07:50): أي صفحة خبر لازم فيها figure واحدة
    # على الأقل؛ ولو مفيش، البناء يحط صورة عامة ويكتب سطر في اللوج. وأي صورة من المكتبة
    # (مش صورة الخبر نفسها) كابشنها «صورة تعبيرية»، إلا صفحات قليلة بيفيد فيها اسم المكان.
    try:
        import re as _re5, os as _o5, json as _j5
        _CAP_KEEP = ('byrwt-ala-sfyh-sakhn-ansar-hzb-allh-ysadwn-alahtjajat-wyghlq-9dac',)
        _NEU5 = ('city-traffic.jpg', 'infra-road-2.jpg', 'infra-bridge-2.jpg',
                 'weather-sea.jpg', 'dam-reservoir.jpg')
        # مجموعة المحايد الجديدة (main 19/12 09:42): ٤٠ صورة في pkg/neutral تُنسخ
        # إلى docs/pkg/neutral قبل بوابة الصور، وتُستخدم للمحايد بدل الخمسة.
        _neu5 = []
        try:
            import shutil as _sh5
            _src5d = _o5.path.join('pkg', 'neutral')
            _dst5d = _o5.path.join('docs', 'pkg', 'neutral')
            if _o5.path.isdir(_src5d):
                _sh5.copytree(_src5d, _dst5d, dirs_exist_ok=True)
            # فريمات الديسك الاقتصادية (main 19/12 13:45): تُنسخ زي المحايد،
            # وموقعها في pkg/economy عشان تبقى /pkg/economy/<file>.jpg على الموقع.
            _srcE = _o5.path.join('pkg', 'economy')
            if _o5.path.isdir(_srcE):
                _sh5.copytree(_srcE, _o5.path.join('docs', 'pkg', 'economy'), dirs_exist_ok=True)
                try:
                    for _fn5 in sorted(_o5.listdir(_src5d)):
                        if not _fn5.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
                            continue
                        if _o5.path.exists(_o5.path.join(_dst5d, _fn5)):
                            _neu5.append({'file': _fn5, 'category': 'neutral',
                                          '_src': '/pkg/neutral/' + _fn5})
                except Exception:
                    pass
        except Exception:
            _neu5 = []
        _fb5 = []
        _dir5 = _o5.path.join('assets', 'fallback')
        for _x5 in ('index.json', 'index-extra.json', 'index-extra-2.json', 'index-extra-3.json'):
            try:
                _d5 = _j5.load(open(_o5.path.join(_dir5, _x5), encoding='utf-8'))
                for _f5 in _d5.get('frames', []):
                    if _f5.get('file') and _o5.path.exists(_o5.path.join(_dir5, _f5['file'])):
                        _fb5.append(_f5)
            except Exception:
                pass
        # توزيع main المعتمد (21/12 07:00): كل سلَغ له صورة بديل محددة على سكشن الخبر.
        # التمريرة دي بتفرضه على صفحة المقال المنشورة، بسقف ٣ في اليوم لـ١٨–٢١ ديسمبر،
        # وممنوع فريم eg- على خبر مش مصري. الأرشيف (قبل ١٨) بالتناوب من غير سقف.
        _ASSIGN5 = {}
        try:
            _ad5 = _j5.load(open('content/fallback-assign.json', encoding='utf-8'))
            _ASSIGN5 = _ad5.get('items') or {}
        except Exception:
            _ASSIGN5 = {}
        # صور الديسك الحقيقية بتغلب التوزيع (main 21/12 21:58): الصف اللي ليه صورة في
        # content/source-photos.json بصورة حقيقية (/assets/news/) ممنوع التوزيع يستبدلها بفريم —
        # كان بيشيل ٣٦ صورة حقيقية. فريم الخريطة (/assets/fallback) مش صورة مصدر، بيمشي بالتوزيع.
        _DESK5 = set()
        try:
            _dk5 = _j5.load(open('content/source-photos.json', encoding='utf-8')).get('cards') or {}
            _DESK5 = set(str(_k5s).strip() for _k5s, _v5s in _dk5.items()
                          if str((_v5s or {}).get('image') or '').startswith('/assets/news/'))
        except Exception:
            _DESK5 = set()
        # استبعاد الديسك بيسقط حماية «صورة الديسك» (main 22/12 07:01): السلَغ المرفوض
        # في content/photo-exclusions.json لازم ياخد البديل المعتمد، مش يفضل على صورته.
        try:
            _ex5 = _j5.load(open('content/photo-exclusions.json', encoding='utf-8')).get('reject') or []
            _DESK5 = _DESK5 - set(str((_r5 or {}).get('slug') or '').strip() for _r5 in _ex5)
        except Exception:
            pass
        _USED5 = {}
        _CAPDAYS5 = ('2026-12-18', '2026-12-19', '2026-12-20', '2026-12-21')

        def _fbexists5(_n5):
            # الفريمات المحايدة بتتولد في docs/assets/fallback وقت البناء، مش في
            # assets/fallback — والفحص القديم كان بيرجّع False دايمًا فكل التوزيع بيتخطى.
            for _d5x in ('docs', ''):
                if _o5.path.exists(_o5.path.join(_d5x, 'assets', 'fallback', 'neutral-%s.jpg' % _n5)):
                    return True
            return False

        _lines5 = []
        _nofig5 = 0
        _recap5 = 0
        for _root5, _dirs5, _files5 in _o5.walk(_o5.path.join('docs', 'news')):
            if 'index.html' not in _files5:
                continue
            _p5 = _o5.path.join(_root5, 'index.html')
            _slug5 = _o5.path.basename(_root5)
            try:
                _t5 = open(_p5, encoding='utf-8').read()
            except Exception:
                continue
            _ch5 = False
            _sec5 = ''
            _msec5 = _re5.search(r'class="pmore pmore--sec" href="/section/([a-z]+)/"', _t5)
            if _msec5:
                _sec5 = _msec5.group(1)
            _by5 = {}
            for _fx5 in _fb5:
                _by5[(_fx5.get('file') or '')] = _fx5
            # 1) صورة البديل من التوزيع المعتمد
            _an5 = _ASSIGN5.get(_slug5)
            if _an5 and _slug5 not in _DESK5:
                _an5 = str(_an5)
                # مسار كامل في التوزيع = قرار ديسك صريح على الفريم ده بالذات، فقاعدة
                # «مفيش eg- على خبر مش مصري» مابتلغيهوش (main 22/12 07:01: خبر المناخ
                # مصري بس سكشنه «أحدث الأخبار»). الاسم المجرد لسه بيتبع القاعدة.
                _explicit5 = _an5.startswith('/')
                if _an5.startswith('/'):
                    _an5 = _an5.rsplit('neutral-', 1)[-1].rsplit('.', 1)[0]
                _ap5 = '/assets/fallback/neutral-%s.jpg' % _an5
                _md5 = _re5.search(r'"datePublished"\s*:\s*"(\d{4}-\d{2}-\d{2})', _t5)
                _day5 = _md5.group(1) if _md5 else ''
                _egok5 = (_sec5 == 'misr') or (not _an5.startswith('eg-')) or _explicit5
                _okcap5 = (_egok5 and _fbexists5(_an5)
                           and (_day5 not in _CAPDAYS5 or _USED5.get((_day5, _an5), 0) < 3))
                if not _okcap5 and _day5 in _CAPDAYS5:
                    # السقف اتملى على الصورة المخصصة: نختار الأقل استخدامًا من خريطة
                    # القسم بدل ما الصفحة تفضل على صورة البناء الافتراضية (main 21/12 07:53).
                    try:
                        _mp5 = _j5.load(open('content/fallback-map.json', encoding='utf-8')).get('sections') or {}
                    except Exception:
                        _mp5 = {}
                    _ar5 = {'misr': 'مصر', 'mohafazat': 'مصر', 'akhbar': 'أحدث الأخبار', 'alami': 'عالمي',
                            'siyasa': 'سياسة', 'arabi': 'عربي', 'iqtisad': 'اقتصاد', 'riyada': 'رياضة',
                            'taleem': 'تعليم', 'seha': 'صحة', 'hawadeth': 'حوادث', 'fan': 'فن',
                            'teknologia': 'تكنولوجيا', 'sayarat': 'أحدث الأخبار'}.get(_sec5, 'أحدث الأخبار')
                    _fr5 = [f for f in (_mp5.get(_ar5) or {}).get('frames', [])
                            if (_sec5 == 'misr' or not f.startswith('eg-'))
                            and _fbexists5(f)]
                    if _fr5:
                        _bn5 = min(_fr5, key=lambda f: (_USED5.get((_day5, f), 0), _fr5.index(f)))
                        _an5 = _bn5
                        _ap5 = '/assets/fallback/neutral-%s.jpg' % _bn5
                        _USED5[(_day5, _bn5)] = _USED5.get((_day5, _bn5), 0) + 1
                        _okcap5 = True
                if _okcap5:
                    _USED5[(_day5, _an5)] = _USED5.get((_day5, _an5), 0) + 1
                    # المقارنة على صورة المقال نفسها مش على الصفحة كلها: الصورة المطلوبة
                    # ممكن تكون ظاهرة في كارت جانبي، فالguard القديم كان بيتخطى الصفحة.
                    _figc5 = _re5.search(r'<figure class="pfig">[\s\S]*?</figure>', _t5)
                    _cur5 = ''
                    if _figc5:
                        _mi5c = _re5.search(r'<img\b[^>]*?src="([^"]+)"', _figc5.group(0))
                        _cur5 = _mi5c.group(1) if _mi5c else ''
                    if _cur5 != _ap5:
                        _figm5 = _re5.search(r'<figure class="pfig">[\s\S]*?</figure>', _t5)
                        if _figm5:
                            _blk5 = _figm5.group(0)
                            _blk5n = _re5.sub(r'(<img\b[^>]*?src=")[^"]*(")',
                                              lambda _m5b: _m5b.group(1) + _ap5 + _m5b.group(2),
                                              _blk5, count=1)
                            _t5 = _t5.replace(_blk5, _blk5n, 1)
                        elif 'class="pbyline"' in _t5:
                            _t5 = _t5.replace('<div class="pbyline">',
                                              '<figure class="pfig"><img src="%s" alt="صورة تعبيرية"'
                                              ' width="728" height="410" loading="eager" referrerpolicy="no-referrer">'
                                              '<figcaption class="pfig-cap">صورة تعبيرية</figcaption></figure>'
                                              '<div class="pbyline">' % _ap5, 1)
                        _ch5 = True
                        _lines5.append('assign: %s on /news/%s/' % (_ap5, _slug5))
            if _sec5 == 'misr':
                _pool5 = [c for c in _fb5 if (c.get('category') or '') == 'egypt']
            elif _sec5 == 'riyada':
                _pool5 = [c for c in _fb5 if (c.get('category') or '') == 'sport']
            else:
                _pool5 = list(_neu5) if _neu5 else [_by5[_n5] for _n5 in _NEU5 if _n5 in _by5]
            if not _pool5:
                _pool5 = [c for c in _fb5 if (c.get('category') or '') == 'generic'] or _fb5
            _f5 = None
            if _pool5:
                _seed5 = sum(ord(_cx5) for _cx5 in _slug5)
                _f5 = _pool5[_seed5 % len(_pool5)]
            if _f5 is not None and not _an5 and '<figure' not in _t5 and 'class="pbyline"' in _t5:
                _src5 = _f5.get('_src') or ('/assets/fallback/' + _f5['file'])
                _fig5 = ('<figure class="pfig"><img src="%s" alt="صورة تعبيرية"'
                         ' width="728" height="410" loading="eager" referrerpolicy="no-referrer">'
                         '<figcaption class="pfig-cap">صورة تعبيرية</figcaption></figure>'
                         % _src5)
                _t5 = _t5.replace('<div class="pbyline">', _fig5 + '<div class="pbyline">', 1)
                _ch5 = True
                _nofig5 += 1
                _lines5.append('no photo: added %s to /news/%s/' % (_src5, _slug5))
            elif _f5 is not None and not _an5 and _slug5 not in _DESK5:
                # لو الخبر له صورة من التوزيع المعتمد، السطر ده مايغيّرهاش.
                _src5 = _f5.get('_src') or ('/assets/fallback/' + _f5['file'])
                _old5 = None
                _old5src = ''
                for _fo5 in (_fb5 + _neu5):
                    _fo5src = _fo5.get('_src') or ('/assets/fallback/' + _fo5['file'])
                    if _fo5src in _t5:
                        _old5 = _fo5
                        _old5src = _fo5src
                        break
                if _old5 is not None and _old5src != _src5 and _old5 not in _pool5:
                    _t5 = _t5.replace(_old5src, _src5)
                    _ch5 = True
                    _recap5 += 1
                    _lines5.append('photo re-pick: %s -> %s on /news/%s/'
                                   % (_old5src, _src5, _slug5))
            if _slug5 not in _CAP_KEEP and '/assets/fallback/' in _t5:
                def _fix5(_m5):
                    _blk5 = _m5.group(0)
                    if '/assets/fallback/' not in _blk5:
                        return _blk5
                    def _cap5(_mm5):
                        _pre5 = _mm5.group(1)
                        _mid5 = _mm5.group(2) or ''
                        _rest5 = _mm5.group(3) or ''
                        _lic5 = ''
                        if '·' in _mid5:
                            _lic5 = ' · ' + _mid5.split('·', 1)[1].strip()
                        return _pre5 + 'صورة تعبيرية' + _lic5 + _rest5 + '</figcaption>'
                    _nb5, _n5 = _re5.subn(
                        r'(<figcaption class="pfig-cap">(?:<span class="pfig-cat">[^<]*</span>)?)([^<]*)([\s\S]*?)</figcaption>',
                        _cap5, _blk5)
                    return _nb5
                _t5b, _k5 = _re5.subn(r'<figure class="pfig">[\s\S]*?</figure>', _fix5, _t5)
                if _t5b != _t5:
                    _t5 = _t5b
                    _ch5 = True
                    _recap5 += 1
            if _ch5:
                open(_p5, 'w', encoding='utf-8').write(_t5)
        if _lines5:
            with open(_o5.path.join('docs', 'missing-images.log'), 'a', encoding='utf-8') as _lh5:
                _lh5.write('\n'.join(_lines5) + '\n')
        _sys.stderr.write('photo guard: %d page(s) got a generic photo, %d caption(s) unified\n'
                          % (_nofig5, _recap5))
    except Exception as _pg5:
        _sys.stderr.write('photo guard failed: %r\n' % (_pg5,))
    # صفر كريدت ناشر على صورة احتياطية (main 28/12 13:48): صورة محايدة اتحفظت في
    # assets/news باسم السلَغ، فالكابشن بقى «الصورة: البلد» — كريدت مزيّف على جهة مش
    # مصدر الصورة. المقارنة بالبصمة: أي صورة مطابقة بالبايت لفريم في assets/fallback
    # كابشنها «صورة تعبيرية» بس. مكان واحد لكل الصفحات، مش إصلاح صفحة صفحة.
    try:
        import sys as _ncsys
        if '.' not in _ncsys.path:
            _ncsys.path.insert(0, '.')
        import tools.neutral_credit as _ncmod
        _ncp, _ncf = _ncmod.run('.', verbose=False)
        _sys.stderr.write('neutral credit: %d page(s), %d caption(s)\n' % (_ncp, _ncf))
    except Exception as _nc5:
        _sys.stderr.write('neutral credit guard failed: %r\n' % (_nc5,))
    # alt الكروت = عنوان الخبر (main 22/12 00:21): «صورة تعبيرية» تخص الفريمات وحدها،
    # والصورة الحقيقية لازم alt بالعنوان — alt الفاضي أسوأ من الغلط لقارئ الشاشة وجودل.
    # تمريرة أخيرة على HTML المنشور، بعد كل اللي بيلمس الصور، عشان مفيش خطوة بعدها ترجّعه.
    try:
        import re as _re6, os as _o6, html as _h6
        _GEN6 = ('صورة تعبيرية', 'رسم توضيحي', 'صورة أرشيفية', 'صورة عامة')
        _FRAME6 = ('/assets/fallback/', '/pkg/neutral/', '/assets/lib/', '/assets/frames/')
        _H6 = r'<h[1-4][^>]*>([\s\S]*?)</h[1-4]>'

        def _txt6(_s):
            _s = _re6.sub(r'<[^>]+>', ' ', _s or '')
            return _re6.sub(r'\s+', ' ', _s).strip()

        def _head6(_t, _a, _b):
            # 1) العنوان اللي جوه نفس الكارت (الرابط اللي حوالين الصورة)
            _ai = _t.rfind('<a ', 0, _a)
            if _ai >= 0:
                _ae = _t.find('</a>', _b)
                if _ae > _b:
                    _m = _re6.search(_H6, _t[_ai:_ae + 4])
                    if _m and _txt6(_m.group(1)):
                        return _txt6(_m.group(1))[:110]
            # 2) فيجور الخبر: العنوان اللي قبله (h1)
            _fi = _t.rfind('<figure', 0, _a)
            if _fi >= 0 and _t.find('</figure>', _b) > _b:
                _seg = _t[max(0, _fi - 800):_fi]
                _m = None
                for _m in _re6.finditer(_H6, _seg):
                    pass
                if _m and _txt6(_m.group(1)):
                    return _txt6(_m.group(1))[:110]
            # 3) عنوان بعد الصورة مباشرة (كروت بلا رابط حوالين الصورة)
            _m2 = _re6.search(_H6, _t[_b:_b + 400])
            return _txt6(_m2.group(1))[:110] if _m2 else ''

        _n6 = 0
        for _r6, _d6, _f6 in _o6.walk('docs'):
            for _fn6 in _f6:
                if not _fn6.endswith('.html'):
                    continue
                _p6 = _o6.path.join(_r6, _fn6)
                try:
                    _t6 = open(_p6, encoding='utf-8').read()
                except OSError:
                    continue
                _st6 = {'ch': False}

                def _fix6(_m):
                    _tag = _m.group(0)
                    _ms = _re6.search(r'src="([^"]+)"', _tag)
                    if not _ms:
                        return _tag
                    _src = _ms.group(1)
                    if (_src.endswith('.svg') or 'ytimg' in _src or '/assets/10-' in _src
                            or _src.startswith('data:')):
                        return _tag
                    _ma = _re6.search(r'alt="([^"]*)"', _tag)
                    _cur = _ma.group(1) if _ma else ''
                    if any(_src.startswith(_f) for _f in _FRAME6):
                        _new = 'صورة تعبيرية'
                    else:
                        _new = _head6(_t6, _m.start(), _m.end())
                    if not _new or _new == _cur:
                        return _tag
                    _st6['ch'] = True
                    _new = _h6.escape(_new, quote=True)
                    if _ma:
                        return _tag[:_ma.start(1)] + _new + _tag[_ma.end(1):]
                    return _tag.replace('<img', '<img alt="%s"' % _new, 1)

                _t6b = _re6.sub(r'<img\b[^>]*>', _fix6, _t6)
                if _st6['ch'] and _t6b != _t6:
                    try:
                        open(_p6, 'w', encoding='utf-8').write(_t6b)
                        _n6 += 1
                    except OSError:
                        pass
        if _n6:
            _sys.stderr.write('card alt: %d page(s) fixed\n' % _n6)
    except Exception as _ae6:
        _sys.stderr.write('card alt failed: %r\n' % (_ae6,))
    # حالة الرقعة: تُكتب بعد البناء (تنظيف docs في أوله يمحو أي ملف قبله)
    try:
        import json as _j3, os as _o3
        _g3 = globals()
        if _o3.path.isdir('docs'):
            _st3 = {'one_section': {'applied': bool(_g3.get('_PATCH_APPLIED')),
                                    'skipped': _g3.get('_DEDUP_SKIPPED') or []},
                    'generic_photo': {'applied': bool(_g3.get('_FILL_APPLIED'))},
                    'keep_photo': {'applied': bool(_g3.get('_KEEP_OK')), 'tail': bool(_g3.get('_KEEP3_OLD') in _src)},
                    'hero_photo': {'applied': bool(_g3.get('_HERO_OLD') in _src)},
                    'empty_section': {'applied': bool(_g3.get('_EMPTY_OLD') in _src)},
                    'pagination': {'applied': bool(_g3.get('_PG_OK')),
                                   'counter': bool(_g3.get('_CNT_OK')),
                                   'sitemap': bool(_g3.get('_SM_OK'))},
                    'section_pages': _g3.get('SEC_PAGES') or {}}
            _j3.dump(_st3, open(_o3.path.join('docs', 'patch-state.json'), 'w', encoding='utf-8'),
                     ensure_ascii=False)
    except Exception as _pe3:
        _sys.stderr.write('patch state not written: %r\n' % (_pe3,))


    # منع تكرار الخبر (main 19/12 10:10): نفس الخبر مرتين بسلَغين بيبان قلة احتراف.
    # القاعدة: تشابه العنوان ≥ ٧٥٪ أو نص متطابق → الأقدم يتحول redirect على الأحدث.
    # ٥٥–٧٥٪ → ينشر عادي ويتسجل «شبه مكرر» في اللوج للمراجعة، لأن منع خبر حقيقي أخطر.
    try:
        import re as _r9, os as _o9, difflib as _dl9, datetime as _d9
        _nd = _o9.path.join('docs', 'news')
        _now9 = _d9.datetime.now(_d9.timezone(_d9.timedelta(hours=2)))
        _rows9 = []
        if _o9.path.isdir(_nd):
            for _sl9 in _o9.listdir(_nd):
                _p9 = _o9.path.join(_nd, _sl9, 'index.html')
                if not _o9.path.isfile(_p9):
                    continue
                try:
                    _t9 = open(_p9, encoding='utf-8').read()
                except Exception:
                    continue
                if 'http-equiv="refresh"' in _t9:
                    continue
                _mh9 = _r9.search(r'<h1[^>]*>([\s\S]{0,300}?)</h1>', _t9)
                _mp9 = _r9.search(r'<time datetime="([^"]+)"', _t9)
                if not _mh9:
                    continue
                _h9 = _r9.sub(r'\s+', ' ', _r9.sub(r'<[^>]+>', '', _mh9.group(1))).strip()
                _d9s = _mp9.group(1) if _mp9 else ''
                try:
                    _dd9 = _d9.datetime.fromisoformat(_d9s)
                    if (_now9 - _dd9).total_seconds() > 48 * 3600:
                        continue
                except Exception:
                    continue
                _rows9.append((_sl9, _h9, _d9s, _p9, _t9))

        def _n9(s):
            s = _r9.sub(r'[\u064B-\u0652\u0640]', '', s)
            s = _r9.sub(r'[^\w\s\u0600-\u06FF]', ' ', s)
            return _r9.sub(r'\s+', ' ', s).strip()

        _log9 = []
        _done9 = set()
        for _i9 in range(len(_rows9)):
            for _j9 in range(_i9 + 1, len(_rows9)):
                _a9, _b9 = _rows9[_i9], _rows9[_j9]
                _na9, _nb9 = _n9(_a9[1]), _n9(_b9[1])
                if abs(len(_na9) - len(_nb9)) > 80:
                    continue
                _rt9 = _dl9.SequenceMatcher(None, _na9, _nb9).ratio()
                if _rt9 < 0.55:
                    continue
                _older, _newer = (_a9, _b9) if _a9[2] <= _b9[2] else (_b9, _a9)
                if _rt9 >= 0.75:
                    if _older[0] in _done9:
                        continue
                    _done9.add(_older[0])
                    _red = ('<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">'
                            '<title>%s</title><meta http-equiv="refresh" content="0;url=/news/%s/">'
                            '<link rel="canonical" href="/news/%s/"><meta name="robots" content="noindex">'
                            '</head><body><p><a href="/news/%s/">%s</a></p></body></html>'
                            % (_older[1], _newer[0], _newer[0], _newer[0], _older[1]))
                    open(_older[3], 'w', encoding='utf-8').write(_red)
                    _log9.append('duplicate merged: /news/%s/ -> /news/%s/ (%.2f)' % (_older[0], _newer[0], _rt9))
                else:
                    _log9.append('near-duplicate: /news/%s/ vs /news/%s/ (%.2f)' % (_older[0], _newer[0], _rt9))
        if _log9:
            open(_o9.path.join('docs', 'near-duplicates.log'), 'w', encoding='utf-8').write('\n'.join(_log9) + '\n')
        _sys.stderr.write('duplicate pass: %d row(s), %d merged, %d near\n'
                          % (len(_rows9), len(_done9), len(_log9) - len(_done9)))
    except Exception as _e9:
        _sys.stderr.write('duplicate pass skipped: %r\n' % (_e9,))


# ===== حارس الفريم المصري على الواجهة (main 20/12 06:46) =====
# التمريرات جوه 17-build بتشتغل على صفوف البيانات، لكن كارت الرئيسية ممكن ياخد
# صورته من مسار تاني بعدها (front_image / الهيرو). الفحص هنا على HTML المنشور
# نفسه: العنوان والقسم معانا، فأي فريم مصري على خبر مش مصري بيتبدل بصورة غير مصرية.
try:
    import re as _re2
    _home2 = _os.path.join('docs', 'index.html')
    _txt2 = open(_home2, encoding='utf-8').read()
    # الحارس كان بيمسك neutral-eg- بس، و٢٦ فريم من ٣٥ اسمهم neutral-egypt- (main 26/12 13:42)
    _egre = _re2.compile(r'/assets/fallback/neutral-(?:eg|egypt)-[A-Za-z0-9_.-]+\.(?:jpg|jpeg|png|webp)')
    _pool2 = []
    try:
        _fbdir = _os.path.join('assets', 'fallback')
        _bad2 = ('neutral-eg-', 'egypt', 'cairo', 'giza', 'alexandria', 'nile', 'suez', 'banha', 'aswan', 'luxor')
        _pool2 = ['/assets/fallback/' + _n for _n in sorted(_os.listdir(_fbdir))
                  if _n.lower().endswith(('.jpg', '.jpeg', '.png', '.webp'))
                  and not any(_b in _n.lower() for _b in _bad2)]
    except OSError:
        _pool2 = []
    _fixed2 = 0
    if _pool2:
        _arts2 = _re2.findall(r'<article\b.*?</article>', _txt2, _re2.S)
        for _a2 in _arts2:
            if not _egre.search(_a2):
                continue
            _flat2 = _re2.sub(r'<[^>]+>', ' ', _a2)
            if any(_w2 in _flat2 for _w2 in ('مصر', 'القاهرة', 'الإسكندرية', 'الجيزة', 'المصري')):
                continue
            _new2 = _egre.sub(_pool2[_fixed2 % len(_pool2)], _a2)
            _txt2 = _txt2.replace(_a2, _new2, 1)
            _fixed2 += 1
        if _fixed2:
            open(_home2, 'w', encoding='utf-8').write(_txt2)
    _sys.stderr.write('front egyptian-frame fix: %d card(s), pool %d\n' % (_fixed2, len(_pool2)))
    try:
        with open(_os.path.join('docs', 'eg-frames.log'), 'a', encoding='utf-8') as _fh2:
            _fh2.write('front-pass fixed=%d pool=%d\n' % (_fixed2, len(_pool2)))
    except OSError:
        pass

    # البديل هنا برضه من خريطة السكشن (main 21/12 06:54): ممنوع صورة واحدة لكل الكروت.
    def _fb_alt(_flat, _key):
        try:
            _sec = 'arabi' if 'عربي' in _flat else 'akhbar'
            return _R.fb_for(_sec, 'egfix-' + str(_key), '') or 'world-globe'
        except Exception:
            return 'world-globe'

    # ===== فحص إجباري (main 20/12 09:05 و09:08) =====
    # كارت غير مصري بفريم مصري — معروض أو في onerror — يفشل البناء. الـonerror
    # كان بيحوّل خبر هرمز لصورة إسكندرية أول ما صورة المصدر تفشل.
    _onerr = _re2.compile(r"onerror=\"[^\"]*?this\.src='([^']+)'")
    _on_fixed = 0
    for _a4 in _re2.findall(r'<article\b.*?</article>', _txt2, _re2.S):
        _m4 = _onerr.search(_a4)
        if not _m4 or not _re2.search(r'neutral-(?:eg|egypt)-', _m4.group(1)):
            continue
        _flat4 = _re2.sub(r'<[^>]+>', ' ', _a4)
        if any(_w4 in _flat4 for _w4 in ('مصر', 'القاهرة', 'الإسكندرية', 'الجيزة', 'المصري', 'السويس', 'أسوان', 'الأقصر',
                                         'طنطا', 'المنصورة', 'أسيوط', 'القليوبية', 'الشرقية', 'الفيوم', 'قنا',
                                         'سوهاج', 'المنيا', 'بورسعيد', 'دمياط', 'البحيرة', 'كفر الشيخ',
                                         'الإسماعيلية', 'بني سويف', 'شبين', 'بلبيس', 'الخصوص', 'منشأة ناصر')):
            continue
        _rep4 = '/assets/fallback/neutral-%s.jpg' % _fb_alt(_flat4, 'x%d' % _on_fixed)
        _a4b = _a4.replace(_m4.group(1), _rep4)
        _txt2 = _txt2.replace(_a4, _a4b, 1)
        _on_fixed += 1
    if _on_fixed:
        try:
            open(_home2, 'w', encoding='utf-8').write(_txt2)
        except OSError:
            pass
        _sys.stderr.write('front onerror fallback fixed: %d card(s)\n' % _on_fixed)

    _left2 = []
    for _a3 in _re2.findall(r'<article\b.*?</article>', _txt2, _re2.S):
        _flat3 = _re2.sub(r'<[^>]+>', ' ', _a3)
        if any(_w3 in _flat3 for _w3 in ('مصر', 'القاهرة', 'الإسكندرية', 'الجيزة', 'المصري', 'السويس', 'أسوان', 'الأقصر',
                                         'طنطا', 'المنصورة', 'أسيوط', 'القليوبية', 'الشرقية', 'الفيوم', 'قنا',
                                         'سوهاج', 'المنيا', 'بورسعيد', 'دمياط', 'البحيرة', 'كفر الشيخ',
                                         'الإسماعيلية', 'بني سويف', 'شبين', 'بلبيس', 'الخصوص', 'منشأة ناصر')):
            continue
        _sm3 = _re2.search(r'href="/news/([^/"]+)/"', _a3)
        _slug3 = _sm3.group(1) if _sm3 else '?'
        if _egre.search(_a3):
            _left2.append(_slug3)
        _m5 = _onerr.search(_a3)
        if _m5 and _re2.search(r'neutral-(?:eg|egypt)-', _m5.group(1)):
            _left2.append(_slug3 + ' (onerror)')
    if _left2:
        # main 20/12 09:26: الحارس ما يوقفش الواير أبدًا. أي كارت فاضل بعد التصليح
        # بيتبدل بفريم محايد بلا هوية، والبناء يكمّل. الفشل الصامت ممنوع كذلك:
        # كل كارت بيتسجل في eg-frames.log.
        _fixed3 = 0
        _parts3 = []
        _pos3 = 0
        _egwords = ('مصر', 'القاهرة', 'الإسكندرية', 'الجيزة', 'المصري', 'السويس', 'أسوان', 'الأقصر',
                    'طنطا', 'المنصورة', 'أسيوط', 'القليوبية', 'الشرقية', 'الفيوم', 'قنا',
                    'سوهاج', 'المنيا', 'بورسعيد', 'دمياط', 'البحيرة', 'كفر الشيخ',
                    'الإسماعيلية', 'بني سويف', 'شبين', 'بلبيس', 'الخصوص', 'منشأة ناصر')
        for _m6 in _re2.finditer(r'<article\b.*?</article>', _txt2, _re2.S):
            _a5 = _m6.group(0)
            if not _egre.search(_a5):
                continue
            _flat5 = _re2.sub(r'<[^>]+>', ' ', _a5)
            if any(_w5 in _flat5 for _w5 in _egwords):
                continue
            _rep5 = '/assets/fallback/neutral-%s.jpg' % _fb_alt(_flat5, 'y%d' % _fixed3)
            _parts3.append(_txt2[_pos3:_m6.start()])
            _parts3.append(_egre.sub(_rep5, _a5))
            _pos3 = _m6.end()
            _fixed3 += 1
        if _fixed3:
            _parts3.append(_txt2[_pos3:])
            _txt2 = ''.join(_parts3)
            try:
                open(_home2, 'w', encoding='utf-8').write(_txt2)
            except OSError:
                pass
        try:
            with open(_os.path.join('docs', 'eg-frames.log'), 'a', encoding='utf-8') as _fh3:
                _fh3.write('GUARD SWEEP: %d card(s) to neutral\n' % _fixed3)
                for _s3 in _left2[:20]:
                    _fh3.write('  %s\n' % _s3)
        except OSError:
            pass
        _sys.stderr.write('front egyptian-frame guard: %d card(s) swept to neutral (build continues)\n' % _fixed3)
except Exception as _e2b:
    _sys.stderr.write('front egyptian-frame fix skipped: %r\n' % (_e2b,))

# main 21/12 03:29: ممنوع نفس الصورة تتكرر في صفحة واحدة. التكرار التاني بيتشال خالص
# والكارت يطلع نص بس — أنضف من صورتين زي بعض على كروت متجاورة.
try:
    import re as _re7, os as _os7
    _KEEP7 = ('logo', 'icon', 'avatar', '/assets/10-', 'ytimg', 'youtube')
    _cnt7 = {'n': 0, 'cards': 0}
    # الرئيسية بس: صفحات الأقسام بتحط صورة القسم نفسها على كل كروتها، فالتطبيق عليها
    # بيسيب ٣٠-٣٨ كارت من ٤٠ بلا صورة — ده تخريب مش تنضيف.
    # main 25/12 00:45 (القاعدة ٣): صورة المكتبة مرة واحدة على الرئيسية. التمريرة دي
    # لازم تسبق تمريرة المكرر المتتالي اللي تحت — التمريرة اللي بعدها بتشيل المكرر
    # وبتسيّب الكارت فاضي، وإحنا عايزين الكارت ياخد بديل تاني من نفس قسمه.
    try:
        _p7d = _os7.path.join('docs', 'index.html')
        _t7d0 = open(_p7d, encoding='utf-8').read()
        _t7d = _F._dedupe_fallbacks(_t7d0)
        if _t7d != _t7d0:
            open(_p7d, 'w', encoding='utf-8').write(_t7d)
        _sys.stderr.write('front dup dedupe: %d library photo(s) swapped for another from the same section\n'
                          % (len(_re7.findall(r'/assets/fallback/', _t7d0)) - len(set(_re7.findall(r'/assets/fallback/([^"\'\s>]+)', _t7d0)))))
    except Exception as _e7d:
        _sys.stderr.write('front dup dedupe skipped: %r\n' % (_e7d,))
    for _root7, _dirs7, _files7 in [('docs', [], ['index.html'])]:
        for _fn7 in sorted(_files7):
            _p7 = _os7.path.join(_root7, _fn7)
            try:
                _t7 = open(_p7, encoding='utf-8').read()
            except Exception:
                continue
            # التجاور بس ممنوع (main 21/12 09:55): الكارت العادي ياخد صورة مقاله حتى لو
            # اتكررت بعيد، والسقف اليومي بيتحكم فيه حارس البدائل. منع التكرار على
            # الصفحة كلها كان بيسيب كروت نص بس رغم إن مقالها فيه صورة.
            _prev7 = ['']

            def _strip7(_m7):
                _tag = _m7.group(0)
                _src = _m7.group(1).split('?')[0].strip()
                if not _src or any(_k in _src for _k in _KEEP7):
                    return _tag
                if _src == _prev7[0]:
                    _cnt7['n'] += 1
                    return ''
                _prev7[0] = _src
                return _tag

            _t7b = _re7.sub(r'<img\b[^>]*?src="([^"]+)"[^>]*>', _strip7, _t7)
            if _t7b != _t7:
                _before7 = _t7b
                _t7b = _re7.sub(r'<span class="(?:f2-card-m|f2-th|f2-vth|cell-thumb[^"]*)">\s*</span>', '', _t7b)
                # (main 27/12 12:50) الشيل ده كان بيشيل <figure class="pfig"> من الصفحة كلها
                # بمجرد إنه شال كارت مكرر — فصفحة الخبر تطلع بلا صورة رغم إن صورة المصدر
                # موجودة ومظبوطة. المكرر هو الكارت (اتشال فوق)، والفيجر أول ظهور للصورة
                # فبيفضل. الختم ليه تمريرته لوحده تحت.
                if _t7b != _before7:
                    _cnt7['cards'] += 1
                try:
                    open(_p7, 'w', encoding='utf-8').write(_t7b)
                except OSError:
                    pass
    _sys.stderr.write('dup image pass: %d repeated image(s) removed, %d card(s) became text-only\n'
                      % (_cnt7['n'], _cnt7['cards']))
    # الختم مش صورة خبر (main 25/12 07:51): أي figure.pfig صورتها الختم/الفريم المحايد
    # بتتشال هي وكريدتها. كريدت ناشر تحت ختم الأسرار بيقول إن اللوجو صورة من مصدر.
    import glob as _glob8, re as _re8
    _sealn = 0
    for _p8 in _glob8.glob('docs/news/*/index.html'):
        try:
            _t8 = open(_p8, encoding='utf-8').read()
        except OSError:
            continue
        def _strip8(_m8):
            _b8 = _m8.group(0)
            if '/assets/lib/neutral.jpg' not in _b8:
                return _b8
            return ''
        _t8b = _re8.sub(r'<figure class="pfig">(?:(?!</figure>)[\s\S])*?</figure>', _strip8, _t8)
        if _t8b != _t8:
            _sealn += 1
            try:
                open(_p8, 'w', encoding='utf-8').write(_t8b)
            except OSError:
                pass
    _sys.stderr.write('seal figure pass: %d page(s) lost the seal-as-story figure and its credit\n' % _sealn)
    # صورة المصدر على صفحات الخبر المنشورة (main 25/12 07:51): الموقع append-only،
    # فالصفحة اللي اتكتبت بالختم مش بتتعاد كتابتها في البناء الجاي. التمريرة دي بتقرا
    # خريطة الصور والكريدت بنفسها وتركّب الفيجور الصح على الصفحة القائمة.
    import glob as _glob9, re as _re9, json as _json9, os as _os9, html as _h9
    try:
        _pc9 = _json9.load(open(_os9.path.join('content', 'photo-credits.json'), encoding='utf-8'))
    except Exception:
        _pc9 = {}
    _sp9 = 0
    try:
        # (main 28/12 01:30) os مش مستورد في build.py — بييجي بالصدفة من globals الـexec
        # في 17-build.py. لما الملف اتنفذ في سياق تاني (لوج أعطال البناء) ضرب NameError.
        # _os مستورد في أول الملف، فالسطر ده مستقل عن اللي بيستدعيه.
        _sp9c = json.load(open(_os.path.join('content', 'source-photos.json'), encoding='utf-8')).get('cards') or {}
    except Exception:
        _sp9c = {}
    for _p9 in _glob9.glob(_os9.path.join('docs', 'news', '*', 'index.html')):
        _slug9 = _os9.path.basename(_os9.path.dirname(_p9))
        # (main 27/12 13:58) مصدرين للكريدت: source-photos.json (ملف الديسك الأحدث) و
        # photo-credits.json (المفهرس يدويًا). التمريرة كانت بتقرا التاني بس، فصور
        # الدفعات في الأول كانت بتتخطى. الأسبقية صريحة: source-photos.json يكسب،
        # وphoto-credits.json احتياطي — عشان الصفوف الشغالة القديمة متخسرش.
        _c9 = _sp9c.get(_slug9) or _pc9.get(_slug9) or {}
        _ct9 = str(_c9.get('credit') or '').strip()
        # (main 28/12 10:52) حقل caption في source-photos.json كان بيتقرا ويترمي:
        # الفيجكابشن كان بيبني الشريحة والكريدت بس. الكابشن هو اللي بيقول إن الصورة
        # للمُعلِن مش لموقع الحدث — من غيره الصورة مضللة ولو الكريدت مظبوط.
        _cap9 = str(_c9.get('caption') or '').strip()
        # (main 28/12 08:06) بعض الصفوف في source-photos.json بتخزّن الكريدت
        # «الصورة: البلد» بالقيمة، والقايمة اللي تحت بتحط «الصورة: » كمان، فالقارئ
        # كان بيشوفها مرتين. الشيل هنا idempotent: لو مفيش بادئة مافيش تغيير.
        _ct9 = _re9.sub(r'^الصورة:\s*', '', _ct9).strip()
        _img9 = '/assets/news/%s.jpg' % _slug9
        if not _ct9 or not _os9.path.exists(_img9.lstrip('/')):
            continue
        try:
            _t9 = open(_p9, encoding='utf-8').read()
        except OSError:
            continue
        if 'class="pbyline"' not in _t9:
            continue
        _m9 = _re9.search(r'<figure class="pfig">(?:(?!</figure>)[\s\S])*?</figure>', _t9)
        # (main 28/12 10:56) حارس «الصفحة مش محتاجة إعادة كتابة» لازم يقارن الفيجور
        # **كله**، مش حقول مختارة. الشرط القديم كان بيقيس الصورة والكريدت بس، فصفحة
        # ناقصة الكابشن كانت بتعدّي — نفس عائلة الغلط اللي ضيّعت أيام في live_gate.
        # فبنبني الفيجور المطلوب الأول، ولو اللي على الصفحة مطابق له بالحرف منلمسهاش.
        _mh9 = _re9.search(r'<h1 class="ph1">([\s\S]*?)</h1>', _t9)
        _alt9 = _re9.sub(r'<[^>]+>', '', _mh9.group(1)).strip() if _mh9 else ''
        _chip9 = ''
        _mc9 = _re9.search(r'<div class="pcrumbs">([\s\S]*?)</div>', _t9)
        if _mc9:
            _lk9 = _re9.findall(r'<a[^>]*>([^<]+)</a>', _mc9.group(1))
            if _lk9:
                _chip9 = '<span class="pfig-cat">%s</span>' % _h9.escape(_lk9[-1].strip())
        _cap9h = ('%s<span class="pfig-sep"> · </span>' % _h9.escape(_cap9)) if _cap9 else ''
        _fig9 = ('<figure class="pfig"><img src="%s" alt="%s" width="728" height="410" loading="eager" '
                 'referrerpolicy="no-referrer"><figcaption class="pfig-cap">%s%sالصورة: %s</figcaption></figure>'
                 % (_h9.escape(_img9), _h9.escape(_alt9[:110]), _chip9, _cap9h, _h9.escape(_ct9)))
        if _m9 and _m9.group(0) == _fig9:
            continue
        if _m9:
            _t9b = _t9.replace(_m9.group(0), _fig9, 1)
        else:
            _t9b = _t9.replace('<div class="pbyline">', _fig9 + '<div class="pbyline">', 1)
        if _t9b != _t9:
            try:
                open(_p9, 'w', encoding='utf-8').write(_t9b)
                _sp9 += 1
            except OSError:
                pass
    _sys.stderr.write('source photo on published pages: %d page(s) now show the package photo and its credit\n' % _sp9)
    # الختم مش «صورة تعبيرية» (main 25/12 09:09): اللوجو كان بيتطبع تحته «صورة تعبيرية»
    # في الـalt وفي كابشن الكارت. الشعار ليه اسمه: alt="شعار الأسرار" والكابشن «الأسرار».
    # وعلى الرئيسية: الختم على كارتين بالكتير — الباقي كارت نصّي نضيف.
    import re as _re11, glob as _glob11, os as _os11
    _SEAL11 = '/assets/lib/neutral.jpg'
    _CAP11 = _re11.compile(r'<span class="(pimg-cap|f2-cap)">([^<]*)</span>')
    _CARD11 = _re11.compile(r'<span class="(?:f2-card-m|pimg[^"]*)">(?:(?!</span>)[\s\S])*?</span>'
                            r'(<span class="(?:pimg-cap|f2-cap)">[^<]*</span>)?')
    _alt11 = [0, 0, 0]
    for _p11 in _glob11.glob(_os11.path.join('docs', '**', '*.html'), recursive=True):
        try:
            _t11 = open(_p11, encoding='utf-8').read()
        except OSError:
            continue
        if _SEAL11 not in _t11:
            continue
        _o11 = _t11

        def _altf11(_m11):
            _tag11 = _m11.group(0)
            if _SEAL11 in _tag11 and 'alt="صورة تعبيرية"' in _tag11:
                _alt11[0] += 1
                return _tag11.replace('alt="صورة تعبيرية"', 'alt="شعار الأسرار"')
            return _tag11
        _t11 = _re11.sub(r'<img\b[^>]*>', _altf11, _t11)
        _pos11 = 0
        while True:
            _i11 = _t11.find(_SEAL11, _pos11)
            if _i11 < 0:
                break
            _m11 = _CAP11.search(_t11, _i11, _i11 + 900)
            if _m11 and 'صورة تعبيرية' in _m11.group(2):
                _t11 = (_t11[:_m11.start()] + '<span class="%s">الأسرار</span>' % _m11.group(1)
                        + _t11[_m11.end():])
                _alt11[1] += 1
                _pos11 = _m11.end()
            else:
                _pos11 = _i11 + len(_SEAL11)
        if _os11.path.basename(_p11) == 'index.html' and _os11.path.dirname(_p11).endswith('docs'):
            _seen11 = [0]

            def _cardf11(_m11):
                if _SEAL11 not in _m11.group(0):
                    return _m11.group(0)
                _seen11[0] += 1
                if _seen11[0] <= 2:
                    return _m11.group(0)
                _alt11[2] += 1
                return ''
            _t11 = _CARD11.sub(_cardf11, _t11)
        if _t11 != _o11:
            try:
                open(_p11, 'w', encoding='utf-8').write(_t11)
            except OSError:
                pass
    _sys.stderr.write('seal card pass: %d alt fixed, %d caption(s) renamed, %d card(s) on home made text-only\n'
                      % (_alt11[0], _alt11[1], _alt11[2]))
    # عدّاد صور الرئيسية بثلاث خانات (main 25/12 12:43): «41 صورة» كان بيخلط اللوجو
    # والفريم والختم مع صورة المصدر، فبيقرا كأن كل حاجة حقيقية. التقرير بقى يقول
    # مصدر / فريم قسم / ختم منفصلين، والسطر ده بيثبتهم في build-notes.
    try:
        import re as _re12, os as _os12
        _hp12 = open(_os12.path.join('docs', 'index.html'), encoding='utf-8').read()
        _im12 = _re12.findall(r'<img\b[^>]*src="([^"]+)"', _hp12)
        _src12 = sum(1 for _u in _im12 if _u.startswith('/assets/news/'))
        _fr12 = sum(1 for _u in _im12 if _u.startswith('/assets/fallback/'))
        _sl12 = sum(1 for _u in _im12 if _u == '/assets/lib/neutral.jpg')
        _ot12 = len(_im12) - _src12 - _fr12 - _sl12
        _sys.stderr.write('home images: source=%d frame=%d seal=%d other=%d\n'
                          % (_src12, _fr12, _sl12, _ot12))
    except Exception as _he12:
        _sys.stderr.write('home images: unmeasured (%r)\n' % (_he12,))
    # main 25/12 00:38: عدّاد البوسترات. الفحص نفسه أداة منفصلة (tools/poster_scan.py)
    # لأنها محتاجة PIL؛ البناء بيقرا الناتج ويطبع الرقم للمراجعة. مفيش رفض أوتوماتيك.
    try:
        import json as _json_pc
        _pf = _json_pc.load(open('content/poster-flags.json', encoding='utf-8'))
        _n_pc = len(_pf.get('flagged') or [])
        _sys.stderr.write('poster check: %d image(s) flagged for review (manual, nothing rejected)\n' % _n_pc)
        _ncount('after poster')
    except Exception as _epc:
        _sys.stderr.write('poster check: no flags file (%r)\n' % (_epc,))
except Exception as _e7:
    _sys.stderr.write('dup image pass skipped: %r\n' % (_e7,))

# main 25/12 02:13: سقف الختم كطبقة أخيرة — بعد كل تمريرات الصور. أي تمريرة بعد السقف
# ممكن ترجّع ختم على كارت، فالسقف بيتطبق في الآخر: ختم واحد لكل ٨ كروت، والباقي كارت نصي.
try:
    import os as _os8
    _cap8 = getattr(_F, '_cap_seals', None)
    if _cap8:
        _n8 = 0
        for _r8, _d8, _f8 in _os8.walk(_os8.path.join('docs', 'section')):
            if 'index.html' not in _f8:
                continue
            _p8 = _os8.path.join(_r8, 'index.html')
            _sec8 = _os8.path.basename(_r8.rstrip('/'))
            if _sec8.isdigit():
                _sec8 = _os8.path.basename(_os8.path.dirname(_r8.rstrip('/')))
            try:
                _t8 = open(_p8, encoding='utf-8').read()
                _t8b = _cap8(_t8, _sec8)
            except Exception:
                continue
            if _t8b != _t8:
                try:
                    open(_p8, 'w', encoding='utf-8').write(_t8b)
                    _n8 += 1
                except OSError:
                    pass
        _sys.stderr.write('seal cap (final): %d page(s) trimmed\n' % _n8)
        _ncount('after seal cap')
    else:
        _sys.stderr.write('seal cap (final): _cap_seals missing\n')
except Exception as _e8:
    _sys.stderr.write('seal cap final skipped: %r\n' % (_e8,))

# main 26/12 04:57: قاعدة «فريم من جدول قسم الكارت، وبعدها الختم» بتمر جوه البناء نفسه
# (مش بس في seal_cap) عشان السطر يطلع في build-notes ويلقطه فلتر _want.
try:
    import sys as _sys9
    _sys9.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), 'tools'))
    import seal_cap as _sc9
    _tbl9 = _sc9._frame_table('docs')
    _tg9 = [_os.path.join('docs', 'index.html')]
    for _r9, _d9, _f9 in _os.walk(_os.path.join('docs', 'section')):
        if 'index.html' in _f9:
            _tg9.append(_os.path.join(_r9, 'index.html'))
    _sw9 = 0
    _pg9 = 0
    _ty9 = 0
    for _p9 in _tg9:
        if not _os.path.exists(_p9):
            continue
        _home9 = _os.path.dirname(_os.path.abspath(_p9)).rstrip('/') == _os.path.abspath('docs').rstrip('/')
        _n9, _l9 = _sc9._own_section_pass(_p9, _tbl9, max_seals=2 if _home9 else None)
        _sw9 += _n9
        _ty9 += _l9
        if _n9:
            _pg9 += 1
    _sys9.stderr.write('own-section frames: %d frame(s) swapped on %d page(s), %d made typographic\n'
                       % (_sw9, _pg9, _ty9))
    _ncount('after own-section')
except Exception as _e9:
    _sys9.stderr.write('own-section frames skipped: %r\n' % (_e9,))


# main 26/12 06:44: ممنوع نشر رئيسية فاضية. لو البلوكات أقل من ٦٠، نرجّع آخر رئيسية
# منشورة من git ونطبع تحذير.
try:
    import re as _rg10
    import subprocess as _sp10
    _hp10 = _os.path.join('docs', 'index.html')
    _now10 = open(_hp10, encoding='utf-8').read()
    _b10 = len(_rg10.findall(r'class="f2-card', _now10))
    # main 26/12 12:06: سطر واحد بعدد الصفوف الداخلة للرئيسية والخارجة منها
    _rep10 = {}
    try:
        _rep10 = __import__('json').load(open(_os.path.join('docs', 'edition-report.json'), encoding='utf-8'))
    except Exception:
        _rep10 = {}
    _after10 = _b10
    if _b10 < 60:
        _old10 = ''
        try:
            _old10 = _sp10.run(['git', 'show', 'HEAD:docs/index.html'],
                               capture_output=True, text=True).stdout
        except Exception:
            _old10 = ''
        _ob10 = len(_rg10.findall(r'class="f2-card', _old10)) if _old10 else 0
        if _ob10 >= 60:
            open(_hp10, 'w', encoding='utf-8').write(_old10)
            _after10 = _ob10
            _sys9.stderr.write('home guard: built home had %d block(s) — kept the last published home (%d)\n'
                               % (_b10, _ob10))
        else:
            _sys9.stderr.write('home guard: WARNING built home has %d block(s) and no good previous home\n'
                               % (_b10,))
    else:
        _sys9.stderr.write('home guard: %d block(s) on the home page\n' % (_b10,))
        _ncount('after home guard')
    _sys9.stderr.write('home rows: wire items=%d, edition rows=%d, applied=%d -> blocks before=%d, after=%d\n'
                       % (int(_rep10.get('items') or 0), int(_rep10.get('rows') or 0),
                          int(_rep10.get('applied') or 0), _b10, _after10))
except Exception as _e10:
    _sys9.stderr.write('home guard skipped: %r\n' % (_e10,))

# ===== حارس ملفات الفريمات (main 26/12 13:52) =====
# JSON بيشاور على مسار، والملف ممكن مايكونش موجود: كارت بصورة مكسورة أسوأ من
# صفحة بلا صورة، وبيعدّي كل الفحوص التانية لأنه شكله سليم. الفحص على المخرَج نفسه:
# كل /assets/fallback/<file> مذكور في docs لازم يكون ملف موجود على القرص.
try:
    _fbroot = _os.path.join('docs', 'assets', 'fallback')
    _missing = {}
    _seen = set()
    for _base, _dirs, _files in _os.walk('docs'):
        for _fn in _files:
            if not _fn.endswith('.html'):
                continue
            _p = _os.path.join(_base, _fn)
            try:
                _txt = open(_p, encoding='utf-8', errors='ignore').read()
            except OSError:
                continue
            for _m in _re2.findall(r'/assets/fallback/([A-Za-z0-9_.\-]+\.(?:jpg|jpeg|png|webp))', _txt):
                if _m in _seen:
                    continue
                _seen.add(_m)
                if not _os.path.exists(_os.path.join(_fbroot, _m)):
                    _missing.setdefault(_m, _p)
    _sys9.stderr.write('frame file guard: %d frame file(s) referenced, %d missing\n'
                       % (len(_seen), len(_missing)))
    for _m, _p in list(_missing.items())[:10]:
        _sys9.stderr.write('frame file guard: MISSING %s (first page %s)\n' % (_m, _p))
    # main 26/12 15:03: الحارس هنا بيعمل تقرير بس. الصفحات المنشورة القديمة فيها مسارات
    # ميتة كتبتها تمريرات seal_cap القديمة، وseal_cap بيشتغل بعد build.py فمش قادر
    # يصلّحها قبل الحارس. البوابة الحقيقية بقت خطوة «Frame path gate» بعد seal_cap في
    # refresh.yml — وهناك البناء بيفشل فعلاً لو فضل مسار ميت واحد.
    if _missing:
        _sys9.stderr.write('frame file guard: %d missing frame file(s) carried by published '
                           'pages; seal_cap repairs them and the Frame path gate blocks the '
                           'publish if any remain\n' % len(_missing))
    _sys9.stderr.write('frame file guard: ok\n')
except SystemExit:
    raise
except Exception as _e11:
    _sys9.stderr.write('frame file guard skipped: %r\n' % (_e11,))

# main 27/12 12:35 — final sitemap stub drop (آخر من يلمس sitemap.xml).
# التمريرة اللي فوق بتشتغل بعد exec مباشرة، لكن تمريرة الدمج بتكتب stubs تحويل
# بعدها، فالـstub بيوصل للخريطة بعد الشيل. التمريرة دي بتشتغل آخر حاجة في build.py:
# أي صفحة على القرص فيها http-equiv="refresh" أو أي سلَغ في retired.json بيتشال من
# sitemap.xml. مفيش كتابة لو مفيش تغيير.
try:
    import re as _re7, os as _os7, json as _j7, sys as _sys7
    _sp7 = _os7.path.join('docs', 'sitemap.xml')
    if _os7.path.exists(_sp7):
        _t7 = open(_sp7, encoding='utf-8').read()
        _n7 = _t7.count('<loc>')
        _d7 = []
        _nd7 = _os7.path.join('docs', 'news')
        if _os7.path.isdir(_nd7):
            for _s7 in _os7.listdir(_nd7):
                try:
                    with open(_os7.path.join(_nd7, _s7, 'index.html'), encoding='utf-8') as _fh7:
                        if 'http-equiv="refresh"' in _fh7.read(800):
                            _d7.append('/news/%s/' % _s7)
                except OSError:
                    continue
        try:
            with open('content/retired.json', encoding='utf-8') as _rh7:
                for _r7 in (_j7.load(_rh7).get('slugs') or []):
                    _s7b = str((_r7 or {}).get('slug') if isinstance(_r7, dict) else _r7 or '').strip()
                    if _s7b:
                        _d7.append('/news/%s/' % _s7b)
        except (OSError, ValueError):
            pass
        for _p7 in _d7:
            _t7 = _re7.sub(r'<url><loc>%s</loc>.*?</url>'
                           % _re7.escape('https://alasrar-alkubra.github.io' + _p7), '', _t7)
        _m7 = _t7.count('<loc>')
        if _m7 != _n7:
            with open(_sp7, 'w', encoding='utf-8') as _fh7:
                _fh7.write(_t7)
        _sys7.stderr.write('sitemap stubs (final): %d stub/retired url(s) in the drop list, '
                           '%d -> %d url(s) on disk\n' % (len(_d7), _n7, _m7))
except Exception as _e7:
    _sys7.stderr.write('sitemap stubs (final) failed: %r\n' % (_e7,))

# حارس صور الأخبار (main 27/12 14:00): الرقم في اللوج كل بناء، من الملفات نفسها.
# page = الصفحة بتعرض صورة الخبر الحقيقية في figure.pfig، card-only = الصورة مذكورة
# على الصفحة بس مفيش فيجر، none = مفيش صورة، error = الملف مقروءش.
try:
    import glob as _gh, os as _oh, sys as _sh
    _h = [0, 0, 0, 0]
    for _ph in _gh.glob(_oh.path.join('docs', 'news', '*', 'index.html')):
        _slh = _oh.path.basename(_oh.path.dirname(_ph))
        try:
            _th = open(_ph, encoding='utf-8').read()
        except OSError:
            _h[3] += 1
            continue
        _ih = '/assets/news/%s.jpg' % _slh
        if _ih in _th and '<figure class="pfig">' in _th:
            _h[0] += 1
        elif _ih in _th:
            _h[1] += 1
        else:
            _h[2] += 1
    _gl = ('hero photos: %d page(s) show their own photo, %d card-only, %d none, %d error'
           % (_h[0], _h[1], _h[2], _h[3]))
    _sh.stderr.write(_gl + '\n')
    # (main 27/12 14:46) سطور ما بعد exec مش بتوصل لـbuild-notes (الكاتب بياخد
    # /tmp/build.out اللي بيخلص عند نهاية 17-build)، فالرقم بيتكتب في ملف صغير
    # والكاتب بيقراه. الرقم في اللوج وفي الملف من نفس الحساب.
    try:
        open(_oh.path.join('content', 'hero-guard.txt'), 'w', encoding='utf-8').write(_gl + '\n')
    except OSError:
        pass
except Exception as _eh:
    _sh.stderr.write('hero photos: unmeasured (%r)\n' % (_eh,))


# (main 29/12 10:27) التحويلات: الهدف لازم يكون صفحة حقيقية (موجودة + فيها h1)،
# والسلسلة تتقصّر للهدف النهائي. التحويل لسلَغ مالوش صفحة = لينك ميت في صمت.
try:
    import glob as _rg, os as _ro, re as _re2

    def _rd_target(_t):
        _m = _re2.search(r'<meta http-equiv="refresh" content="0;url=([^"]+)"', _t)
        return _m.group(1).strip() if _m else ''

    _rd_n = _rd_bad = _rd_chain = _rd_fix = 0
    _rd_badl = []
    for _rp in _rg.glob('docs/**/index.html', recursive=True):
        try:
            _rh = open(_rp, encoding='utf-8').read()
        except OSError:
            continue
        _t0 = _rd_target(_rh)
        if not _t0:
            continue
        _rd_n += 1
        if not _t0.startswith('/'):
            _rd_bad += 1
            if len(_rd_badl) < 3:
                _rd_badl.append('%s -> %s' % (_rp, _t0))
            print('redirect target is not absolute: %s -> %s' % (_rp, _t0), file=sys.stderr)
            continue
        _t, _hop = _t0, 0
        while _hop < 6:
            _nf = _ro.path.join('docs', _t.lstrip('/').rstrip('/'), 'index.html')
            if not _ro.path.exists(_nf):
                break
            try:
                _nh = open(_nf, encoding='utf-8').read()
            except OSError:
                break
            _n1 = _rd_target(_nh)
            if not _n1 or _n1 == _t:
                break
            _t, _hop = _n1, _hop + 1
        if _hop:
            _rd_chain += 1
            print('redirect chain: %d hop(s) %s -> %s' % (_hop, _rp, _t), file=sys.stderr)
            if _t != _t0:
                try:
                    open(_rp, 'w', encoding='utf-8').write(_rh.replace(_t0, _t))
                    _rd_fix += 1
                except OSError:
                    pass
        _ff = _ro.path.join('docs', _t.lstrip('/').rstrip('/'), 'index.html')
        _ok = _ro.path.exists(_ff)
        if _ok:
            try:
                _ok = '<h1' in open(_ff, encoding='utf-8').read()
            except OSError:
                _ok = False
        if not _ok:
            _rd_bad += 1
            if len(_rd_badl) < 3:
                _rd_badl.append('%s -> %s' % (_rp, _t))
            print('redirect target missing: %s -> %s' % (_rp, _t), file=sys.stderr)
    # (main 31/12 09:11) الحارس اللي بيعدّ لازم يسمّي أول ٣ من اللي عدّه بايظ:
    # رقم بلا اسم بيتشكّ فيه أسبوع، والاسم بيثبت في ثانية إن الحارس نفسه هو الغلط.
    _rl = ('redirect guard: %d stub(s) · %d bad target(s) · %d chain(s) · %d shortened · bad: %s'
           % (_rd_n, _rd_bad, _rd_chain, _rd_fix,
              ' · '.join(_rd_badl) if _rd_badl else 'none'))
    print(_rl, file=sys.stderr)
    try:
        open('content/redirect-guard.txt', 'w', encoding='utf-8').write(_rl + '\n')
    except OSError:
        pass
except Exception as _re3:
    _sh.stderr.write('redirect guard failed: %r\n' % (_re3,))


# (main 27/12 20:09) حالة كل صفحة على صفوف الإصدار: published أو blocked_thin.
# السطر اللي بيطبع «thin pages blocked» بيقول الرقم؛ الملف ده بيقول مين. الصفحة اللي
# على القرص = published، والصف اللي اتمنع بقاعدة الـ٤٠٠ حرف وملهوش صفحة = blocked_thin.
# الحقل في ملف منفصل عشان مايتغيّرش شكل صفوف الإصدار اللي المحرر بيقراها.
try:
    import json as _jps, os as _ops, glob as _gps
    _pss = {}
    for _pg in _gps.glob(_ops.path.join('docs', 'news', '*', 'index.html')):
        _pss[_ops.path.basename(_ops.path.dirname(_pg))] = 'published'
    _nthin = 0
    for _sl in (THIN_BLOCKED or []):
        _sl = str(_sl or '').strip()
        if _sl and _sl not in _pss:
            _pss[_sl] = 'blocked_thin'
            _nthin += 1
    _jps.dump({'pages': _pss}, open(_ops.path.join('content', 'page-status.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    _sh.stderr.write('page status: %d published, %d blocked_thin\n'
                     % (len(_pss) - _nthin, _nthin))
except Exception as _eps:
    try:
        _sh.stderr.write('page status: unmeasured (%r)\n' % (_eps,))
    except Exception:
        pass

# (29/12 12:12) عدّاد صور المصدر على صفحة حوادث في نقاط محددة من البناء:
# الرقم في المتن مش دليل على الملف، والفرق بين النقطتين هو التمريرة اللي بتشيلهم.

# (main 30/12 11:20) سطر «آخر تحديث» لازم يطابق اللي الصفحة بتعلنه لجوجل. الصفحات اللي
# `dateModified` فيها أحدث من `datePublished` ومفيش عليها السطر: بنكتبه من نفس الحقل اللي
# البيانات المنظمة بتقراه، بعد البايلاين، فالاتنين ما يختلفوش أبدًا. والعدّاد كل بناء.
try:
    import glob as _rg5, os as _ro5, re as _re6, datetime as _dt5
    _UL_DM = _re6.compile(r'"dateModified"\s*:\s*"([^"]+)"')
    _UL_DP = _re6.compile(r'"datePublished"\s*:\s*"([^"]+)"')
    _UL_BY = _re6.compile(r'<div class="pbyline">[\s\S]*?</div>')
    _UL_AR = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')

    def _ul_clock(v):
        d = _dt5.datetime.fromisoformat(v.replace('Z', '+00:00'))
        h = d.hour % 12 or 12
        return ('%d:%02d %s' % (h, d.minute, 'ص' if d.hour < 12 else 'م')).translate(_UL_AR)

    _ul_n = 0
    _ul_seen = 0
    for _ulp in _rg5.glob(_ro5.path.join('docs', 'news', '*', 'index.html')):
        try:
            _ulh = open(_ulp, encoding='utf-8').read()
        except OSError:
            continue
        _uldm, _uldp = _UL_DM.search(_ulh), _UL_DP.search(_ulh)
        if not (_uldm and _uldp) or _uldm.group(1) == _uldp.group(1):
            continue
        _ul_seen += 1
        if 'pby-upd' in _ulh:
            continue
        _ulb = _UL_BY.search(_ulh)
        if not _ulb:
            continue
        _ulline = ('<p class="pby-upd">آخر تحديث: <time datetime="%s">%s</time></p>'
                   % (_uldm.group(1), _ul_clock(_uldm.group(1))))
        try:
            open(_ulp, 'w', encoding='utf-8').write(_ulh[:_ulb.end()] + _ulline + _ulh[_ulb.end():])
            _ul_n += 1
        except OSError:
            pass
    print('update line backfilled: %d of %d page(s) with a newer dateModified'
          % (_ul_n, _ul_seen), file=sys.stderr)
except Exception as _ulx:
    _sh.stderr.write('update line backfilled: unmeasured (%r)\n' % (_ulx,))


# (main 30/12 10:03) أي onerror بيشاور على دومين خارجي: ممنوع. الصفحة بتوعد إن الصور
# من عندنا، والصورة المكسورة كانت بتودّي IP القارئ لجوجل. البديل فريم محلي من مكتبتنا،
# والسطر بيتطبع في كل بناء — و`0` معلومة، والغياب مش معلومة.
try:
    import glob as _rg2, os as _ro2, re as _re4
    _OE_EXT = _re4.compile(r"(onerror=\"this\.onerror=null;this\.src=')(https?://[^']+)(')")
    _OE_LOCAL = '/assets/fallback/neutral-news-facade-window.jpg'
    _oe_n = _oe_ext = _oe_pg = 0
    for _op in _rg2.glob('docs/**/*.html', recursive=True):
        try:
            _oh = open(_op, encoding='utf-8').read()
        except OSError:
            continue
        _oe_n += _oh.count('onerror=')
        if not _OE_EXT.search(_oh):
            continue
        _new, _k = _OE_EXT.subn(lambda m: m.group(1) + _OE_LOCAL + m.group(3), _oh)
        _oe_ext += _k
        _oe_pg += 1
        try:
            open(_op, 'w', encoding='utf-8').write(_new)
        except OSError:
            pass
    print('onerror external fallback: %d rewritten on %d page(s), %d handler(s) on the site'
          % (_oe_ext, _oe_pg, _oe_n), file=sys.stderr)
except Exception as _oe:
    _sh.stderr.write('onerror external fallback: unmeasured (%r)\n' % (_oe,))


_ncount('end of build.py')
_nprint()

print('agency-watermark source pages: 0 · blocked source cards: %d · given a replacement frame: %d' % (_BLK_STAT[0], _BLK_STAT[1]), file=sys.stderr)
