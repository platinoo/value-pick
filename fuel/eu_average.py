#!/usr/bin/env python3
"""Platino Fuel: weekly average pump prices for all 27 EU countries (European Commission, Weekly Oil Bulletin).
Writes <out>/eu-prices.json as {at, day, c: {LV: [petrol95, diesel]}} in cents a litre. Usage: python3 fuel/eu_average.py OUT_FOLDER"""
import datetime as dt, io, json, os, re, sys, time, urllib.request
import openpyxl

URL = 'https://energy.ec.europa.eu/document/download/264c2d0f-f161-4ea3-a777-78faae59bea0_en'
NAMES = dict(austria='AT', belgium='BE', bulgaria='BG', croatia='HR', cyprus='CY', czechia='CZ', czech='CZ', denmark='DK', estonia='EE', finland='FI', france='FR',
             germany='DE', greece='GR', hungary='HU', ireland='IE', italy='IT', latvia='LV', lithuania='LT', luxembourg='LU', malta='MT', netherlands='NL', poland='PL',
             portugal='PT', romania='RO', slovakia='SK', slovenia='SI', spain='ES', sweden='SE')


def number(v):
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(re.sub(r'[,\s\u00a0]', '', str(v)))
    except ValueError:
        return None


def parse(b, name=''):
    rows = [list(r) for r in openpyxl.load_workbook(io.BytesIO(b), data_only=True).worksheets[0].iter_rows(values_only=True)]
    for r in rows[:6]:
        print('eu:', [str(c)[:40] for c in r if c is not None][:7])
    pc = dc = None
    for r in rows[:15]:
        for i, c in enumerate(r):
            c = str(c or '').lower()
            if pc is None and re.search(r'super\s*-?\s*95', c):
                pc = i
            if dc is None and (re.search(r'(gas ?oil auto|automotive gas ?oil)', c) or c.strip().startswith('diesel')):
                dc = i
    out = {}
    for r in rows:
        k = next((NAMES[w] for c in r[:2] for w in re.findall('[a-z]+', str(c or '').lower()) if w in NAMES), None)
        if not k or k in out or pc is None or dc is None:
            continue
        v = [number(r[pc]), number(r[dc])]
        v = [round(x / 10, 1) if x and 700 < x < 4000 else 0 for x in v]        # euros for 1,000 litres to cents for one
        if all(v):
            out[k] = v
    day = next((c.date() for r in rows[:8] for c in r if isinstance(c, dt.datetime)), None)
    if not day:
        t = ' '.join(str(c) for r in rows[:8] for c in r if c) + ' ' + name
        m = re.search(r'(\d{1,2})[/.](\d{1,2})[/.](20\d\d)', t)
        n = re.search(r'(20\d\d)-(\d\d)-(\d\d)', t)
        day = dt.date(int(m[3]), int(m[2]), int(m[1])) if m else dt.date(*map(int, n.groups())) if n else None
    return out, day


def main(out):
    f = os.path.join(out, 'eu-prices.json')
    try:
        if time.time() * 1000 - json.load(open(f))['at'] < 12 * 36e5:
            return print('eu: saved copy is recent')
    except (OSError, ValueError, KeyError):
        pass
    try:
        with urllib.request.urlopen(urllib.request.Request(URL, headers={'User-Agent': 'PlatinoFuel/1.0'}), timeout=60) as r:
            c, day = parse(r.read(), str(r.headers.get('Content-Disposition')) + r.geturl())
        if len(c) < 25 or not day or not 0 <= (dt.date.today() - day).days < 45:
            raise ValueError('%d countries, date %s, missing %s' % (len(c), day, set(NAMES.values()) - set(c)))
        json.dump({'at': int(time.time() * 1000), 'day': str(day), 'c': c}, open(f, 'w'), separators=(',', ':'))
        print('eu: updated', day, len(c), c)
    except Exception as e:
        print('::warning::eu could not be updated, keeping the last copy (%s: %s)' % (type(e).__name__, str(e)[:200]))


if __name__ == '__main__':
    main(sys.argv[1])
