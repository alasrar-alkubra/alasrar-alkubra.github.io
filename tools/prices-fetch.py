#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تحديث شريط الأسعار اليومي (main 23/12 17:32).

رِجلان، كل واحدة موسومة بمصدرها:
- الذهب والفضة: xaus.com (بلا مفتاح، استخدام تجاري مسموح، وفيه updated_at وstale).
- الدولار: البنك المركزي المصري (Average Market Rate) — الرقم الرسمي المنشور.
أي رِجل ما لها مصدر حديث تُشال، ولو مفيش رِجل حديثة الملف ما بيتكتبش والبناء بيخفي الشريط.
"""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'content', 'prices-build.json')
UA = {'User-Agent': 'alasrar-prices/1.0 (+https://alasrar-alkubra.github.io)'}
MAX_AGE_H = 24.0


def get(url, timeout=25):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode('utf-8', 'replace')


def hours_old(ts):
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?', str(ts or ''))
    if not m:
        return None
    try:
        then = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)),
                        int(m.group(4) or 0), int(m.group(5) or 0), tzinfo=timezone.utc)
    except Exception:
        return None
    return (datetime.now(timezone.utc) - then).total_seconds() / 3600.0


def metals():
    """الذهب والفضة من xaus — بنداء واحد."""
    d = json.loads(get('https://xaus.com/api/v1/spot'))
    as_of = str(d.get('updated_at') or '').strip()
    stale = bool(d.get('stale')) or bool(d.get('fx_stale'))
    out = {}
    xau = d.get('xau') or {}
    if xau.get('price'):
        out['xau'] = {'value': float(xau['price']), 'as_of': as_of, 'source': 'xaus',
                      'source_url': 'https://xaus.com/api/v1/spot', 'stale': stale}
    if d.get('silver_usd_oz'):
        out['xag'] = {'value': float(d['silver_usd_oz']), 'as_of': as_of, 'source': 'xaus',
                      'source_url': 'https://xaus.com/api/v1/spot', 'stale': stale}
    return out


def market_dollar():
    """الدولار من مصدر JSON مجاني (open.er-api.com) — سعر السوق، بتاريخ تحديث صريح."""
    d = json.loads(get('https://open.er-api.com/v6/latest/USD'))
    if str(d.get('result') or '') != 'success':
        return None
    egp = (d.get('rates') or {}).get('EGP')
    if not egp:
        return None
    ts = str(d.get('time_last_update_utc') or '').strip()
    try:
        as_of = datetime.strptime(ts, '%a, %d %b %Y %H:%M:%S %z').astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    except Exception:
        as_of = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    return {'value': round(float(egp), 4), 'as_of': as_of, 'source': 'er-api',
            'source_url': 'https://open.er-api.com/v6/latest/USD', 'label': 'الدولار (سوق)'}


def cbe_dollar(): 
    """الدولار من صفحة البنك المركزي: «Average Market Rate in EGP <date>» + صف US Dollar."""
    url = 'https://www.cbe.org.eg/en/economic-research/statistics/exchange-rates'
    html = get(url)
    txt = re.sub(r'<[^>]+>', ' ', html)
    txt = re.sub(r'\s+', ' ', txt)
    m = re.search(r'Average Market Rate in EGP\s+(\d{1,2}\s+\w+\s+\d{4})', txt)
    day = m.group(1) if m else ''
    row = re.search(r'US Dollar\s+([0-9]+(?:\.[0-9]+)?)\s+([0-9]+(?:\.[0-9]+)?)', txt)
    if not row:
        return None
    try:
        when = datetime.strptime(day, '%d %b %Y').replace(tzinfo=timezone.utc) if day else None
    except Exception:
        when = None
    as_of = when.strftime('%Y-%m-%dT00:00:00Z') if when else ''
    # متوسط الشراء والبيع
    value = (float(row.group(1)) + float(row.group(2))) / 2.0
    return {'value': round(value, 4), 'as_of': as_of, 'source': 'cbe', 'source_url': url,
            'buy': float(row.group(1)), 'sell': float(row.group(2))}


def main():
    legs = {}
    notes = []
    try:
        legs.update(metals())
        notes.append('metals: ok')
    except Exception as exc:
        notes.append('metals: FAILED %r' % (exc,))
    try:
        egp = market_dollar()
        if egp:
            legs['egp'] = egp
            notes.append('er-api: ok %s' % egp['value'])
        else:
            notes.append('er-api: no EGP rate')
    except Exception as exc:
        notes.append('er-api: FAILED %r' % (exc,))
    if 'egp' not in legs:
        try:
            egp = cbe_dollar()
            if egp:
                legs['egp'] = egp
                notes.append('cbe: ok %s' % egp['value'])
        except Exception as exc:
            notes.append('cbe: FAILED %r' % (exc,))
    fresh = {}
    for k, v in legs.items():
        age = hours_old(v.get('as_of'))
        if v.get('stale') or age is None or age > MAX_AGE_H:
            notes.append('%s: dropped (age=%s stale=%s)' % (k, age, v.get('stale')))
            continue
        fresh[k] = v
    if not fresh:
        notes.append('no fresh leg -> strip will be hidden')
        print('\n'.join(notes))
        return 0
    doc = {'ts': max(v['as_of'] for v in fresh.values()),
           'as_of': max(v['as_of'] for v in fresh.values())[:10],
           'generated_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
           'legs': fresh}
    for k in ('egp', 'xau', 'xag'):
        if k in fresh:
            doc[k] = fresh[k]['value']
    with open(OUT, 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    notes.append('wrote %s: %s' % (OUT, ', '.join(sorted(fresh))))
    print('\n'.join(notes))
    return 0


if __name__ == '__main__':
    sys.exit(main())
