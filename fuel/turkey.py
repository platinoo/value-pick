#!/usr/bin/env python3
"""Platino Fuel: Turkey. Downloads the energy regulator's public daily report of the prices each fuel company
declares for each city (EPDK, Akaryakit Bayi Fiyati Raporu) and writes <out>/tr-prices.json.
Usage: python3 fuel/turkey.py OUT_FOLDER"""
import datetime as dt, io, json, os, re, statistics, sys, time, zipfile
from zoneinfo import ZoneInfo

URL = 'https://bildirim.epdk.gov.tr/bildirim-portal/faces/pages/tarife/petrol/illereGorePetrolAkaryakitFiyatSorgula.xhtml'
FUELS = {'Kurşunsuz Benzin 95 Oktan': 0, 'Kurşunsuz Benzin 98 Oktan': 1, 'Motorin': 2}
KEEP = {'BP', 'TP', 'GO', 'M', 'K', 'S', 'IPG', 'PO'}


def low(s):
    return s.replace('I', 'ı').replace('İ', 'i').lower()


def tidy(s):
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


def report(day):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        g = b.new_page(locale='tr-TR', accept_downloads=True)
        g.set_default_timeout(150000)
        g.goto(URL)
        boxes = g.locator('input.hasDatepicker')
        for i in range(2):
            boxes.nth(i).click()
            boxes.nth(i).press_sequentially(day)
            boxes.nth(i).press('Tab')
        g.get_by_role('button', name='Sorgula').click()
        g.wait_for_function("()=>{const m=document.body.innerText.match(/Toplam Kayıt Sayısı: (\\d+)/);return m&&+m[1]>1000}")
        print('tr:', re.search(r'Toplam Kayıt Sayısı: \d+', g.inner_text('body'))[0])
        with g.expect_download() as d:
            g.get_by_role('button', name='Raporu İndir').click()
        data = open(d.value.path(), 'rb').read()
        print('tr: report', d.value.suggested_filename, len(data), data[:4])
        b.close()
    return data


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
        c.setdefault(city, {}).setdefault(brand, [0, 0, 0])[FUELS[str(r[hit]).strip()]] = round(v, 2)
    for i in range(3):                                      # leave out entries that are clearly typing mistakes
        a = [x[i] for m in c.values() for x in m.values() if x[i]]
        if a:
            mid = statistics.median(a)
            for m in c.values():
                for x in m.values():
                    if x[i] and not mid * .75 < x[i] < mid * 1.3:
                        x[i] = 0
    return {k: sorted([b, *x] for b, x in m.items() if any(x)) for k, m in sorted(c.items())}


def main(out):
    day = dt.datetime.now(ZoneInfo('Europe/Istanbul'))
    f = os.path.join(out, 'tr-prices.json')
    try:
        old = json.load(open(f))
        if old.get('day') == day.strftime('%Y-%m-%d') and time.time() * 1000 - old['at'] < 5 * 36e5:
            return print('tr: saved copy is recent')
    except (OSError, ValueError):
        pass
    try:
        rows = table(report(day.strftime('%d.%m.%Y')))
        print('tr: first rows', rows[:4])
        c = build(rows)
        if len(c) < 75 or sum(map(len, c.values())) < 500:
            raise ValueError('only %d cities' % len(c))
        json.dump({'at': int(time.time() * 1000), 'day': day.strftime('%Y-%m-%d'), 'c': c}, open(f, 'w'), ensure_ascii=False, separators=(',', ':'))
        print('tr: updated,', len(c), 'cities', sum(map(len, c.values())), 'prices; İzmir:', c.get('İZMİR', [])[:6])
    except Exception as e:
        print('::warning::tr could not be updated, keeping the last copy (%s: %s)' % (type(e).__name__, str(e)[:200].replace('\n', ' ')))


if __name__ == '__main__':
    main(sys.argv[1])
