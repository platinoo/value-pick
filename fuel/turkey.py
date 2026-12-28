#!/usr/bin/env python3
"""Platino Fuel: Turkey. Downloads the energy regulator's public daily report of the prices each fuel company
declares for each city (EPDK, Akaryakit Bayi Fiyati Raporu) and writes <out>/tr-prices.json.
Usage: python3 fuel/turkey.py OUT_FOLDER"""
import datetime as dt, io, json, os, re, statistics, sys, time, zipfile
from zoneinfo import ZoneInfo

URL = 'https://bildirim.epdk.gov.tr/bildirim-portal/faces/pages/tarife/petrol/illereGorePetrolAkaryakitFiyatSorgula.xhtml'
FUELS = {'Kurşunsuz Benzin 95 Oktan': 0, 'Kurşunsuz Benzin 98 Oktan': 1, 'Motorin': 2}
KEEP = {'BP', 'TP', 'GO', 'M', 'K', 'S', 'IPG'}
NAMES = {'PO': 'Petrol Ofisi', 'TOTALENERGIES': 'TotalEnergies', 'T': ''}


def low(s):
    return s.replace('I', 'ı').replace('İ', 'i').lower()


def tidy(s):
    if s.strip() in NAMES:
        return NAMES[s.strip()]
    if not re.search('[ŞĞÜÖÇİ]', s):
        s = s.replace('I', 'İ')                            # foreign names such as LUKOIL
    s = re.sub(r'OIL\b', 'OİL', s)
    out = []
    for w in re.sub(r'\s+', ' ', s).strip().split(' '):
        x = w if w in KEEP else low(w)
        out.append(x if w in KEEP else ('İ' if x[:1] == 'i' else x[:1].upper()) + x[1:])
    return ' '.join(out)


def table(b):
    """Rows of text from the report, whichever spreadsheet format it comes in."""
    if b[:2] == b'PK':
        import openpyxl
        return [[('' if c is None else c) for c in r] for r in openpyxl.load_workbook(io.BytesIO(b), read_only=True).worksheets[0].iter_rows(values_only=True)]
    if b[:4] == b'\xd0\xcf\x11\xe0':
        import xlrd
        sh = xlrd.open_workbook(file_contents=b).sheet_by_index(0)
        return [sh.row_values(i) for i in range(sh.nrows)]
    raise ValueError('unknown report format %r' % b[:12])


def report(days):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        g = b.new_page(locale='tr-TR', accept_downloads=True)
        g.set_default_timeout(150000)
        g.goto(URL)
        for day in days:                                    # just after midnight the new day is still empty
            boxes = g.locator('input.hasDatepicker')
            for i in range(2):
                boxes.nth(i).click()
                boxes.nth(i).fill('')
                boxes.nth(i).press_sequentially(day.strftime('%d.%m.%Y'))
                boxes.nth(i).press('Tab')
            g.wait_for_timeout(1500)
            with g.expect_response(lambda r: r.request.method == 'POST'):
                g.get_by_role('button', name='Sorgula').click()
            g.wait_for_timeout(1500)
            m = re.search(r'Toplam Kayıt Sayısı: (\d+)', g.inner_text('body'))
            print('tr:', day, boxes.nth(0).input_value(), m and m[0])
            if m and int(m[1]) > 5000:
                break
        else:
            raise ValueError('no report yet')
        with g.expect_download() as d:
            g.get_by_role('button', name='Raporu İndir').click()
        data = open(d.value.path(), 'rb').read()
        print('tr: report', d.value.suggested_filename, len(data), data[:4])
        b.close()
    return data, day


def build(rows):
    c = {}
    for r in rows:
        r = [x for x in r if x != '']
        hit = next((i for i, x in enumerate(r) if str(x).strip() in FUELS), None)
        if hit is None or hit < 2 or hit + 1 >= len(r):
            continue
        try:
            v = float(str(r[hit + 1]).replace(',', '.'))
        except ValueError:
            continue
        city, brand = str(r[hit - 2]).strip(), tidy(str(r[hit - 1]))
        if not brand:
            continue
        c.setdefault(city, {}).setdefault(brand, [0, 0, 0])[FUELS[str(r[hit]).strip()]] = round(v, 2)
    for m in c.values():        # companies in one city sit within about 1%; far below or above is an old or mistyped entry
        for i in range(3):
            a = [x[i] for x in m.values() if x[i]]
            mid = statistics.median(a) if a else 0
            for x in m.values():
                if x[i] and not mid * .95 <= x[i] <= mid * 1.08:
                    x[i] = 0
    return {k: sorted([b, *x] for b, x in m.items() if any(x)) for k, m in sorted(c.items())}


def main(out):
    today = dt.datetime.now(ZoneInfo('Europe/Istanbul')).date()
    f = os.path.join(out, 'tr-prices.json')
    try:
        old = json.load(open(f))
        if old['v'] != 2:
            raise ValueError
        if time.time() * 1000 - old['at'] < (5 if old['day'] == str(today) else 1) * 36e5:
            return print('tr: saved copy is recent')
    except (OSError, ValueError, KeyError):
        pass
    try:
        data, day = report([today - dt.timedelta(days=n) for n in range(7)])
        rows = table(data)
        print('tr: first rows', rows[:4])
        c = build(rows)
        if len(c) < 75 or sum(map(len, c.values())) < 500:
            raise ValueError('only %d cities' % len(c))
        json.dump({'v': 2, 'at': int(time.time() * 1000), 'day': str(day), 'c': c}, open(f, 'w'), ensure_ascii=False, separators=(',', ':'))
        print('tr: updated,', len(c), 'cities', sum(map(len, c.values())), 'prices; İzmir:', c.get('İZMİR', [])[:6])
    except Exception as e:
        print('::warning::tr could not be updated, keeping the last copy (%s: %s)' % (type(e).__name__, str(e)[:200].replace('\n', ' ')))


if __name__ == '__main__':
    main(sys.argv[1])
