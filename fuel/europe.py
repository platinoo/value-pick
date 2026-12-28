#!/usr/bin/env python3
"""Platino Fuel: collect official open pump prices for France, Spain and Italy.
Writes <out>/<cc>-stations.json and <cc>-prices.json in the same shape as the UK files.
If a country cannot be read or looks incomplete, its last saved copy is kept.
Usage: python3 fuel/europe.py OUT_FOLDER [fr|es|it]"""
import csv, datetime as dt, hashlib, json, math, os, re, sys, time, unicodedata, urllib.request
from zoneinfo import ZoneInfo

FR = ('https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/prix-des-carburants-en-france-flux-instantane-v2/exports/json'
      '?select=id,adresse,cp,ville,geom,horaires,gazole_prix,gazole_maj,sp95_prix,sp95_maj,e10_prix,e10_maj,sp98_prix,sp98_maj')
ES = 'https://geoportalgasolineras.es/resources/files/preciosEESS_es.xls'   # the ministry's own published file, renewed every hour
IT = 'https://www.mimit.gov.it/images/exportCSV/'
STALE = {'fr': 21 * 1440, 'it': 9 * 1440}   # minutes: older prices are not shown (Italian stations must confirm theirs weekly)
DAYS = 'LMXJVSD'


def get(url):
    for n in range(3):
        try:
            r = urllib.request.Request(url, headers={'User-Agent': 'PlatinoFuel/1.0', 'Accept': 'application/json, text/csv, */*'})
            return urllib.request.urlopen(r, timeout=120).read()
        except Exception as e:
            err = e
            time.sleep(8 * (n + 1))
    raise err


def cents(v):
    try:
        v = float(str(v).replace(',', '.'))
    except ValueError:
        return None
    return round(v * 100, 1) if 0.8 <= v <= 3.5 else None


SMALL = {'de', 'del', 'la', 'las', 'los', 'el', 'y', 'e', 'di', 'da', 'dei', 'della', 'delle', 'du', 'des', 'le', 'les', 'et', 'en', 'sur', 'sous', 'aux', 'au', 'a', 'à'}
KEEP = {'BP', 'IP', 'Q8', 'SP', 'SS', 'RN', 'RD', 'ZA', 'ZI', 'ZAC', 'CC', 'N', 'II', 'III', 'IV', 'KM', 'AP', 'GP', 'SNC', 'SRL', 'EG', 'KAI'}


def tidy(s):
    s = re.sub(r'\s+', ' ', str(s or '')).strip(' ,.-')
    if s and (s == s.upper() or s == s.lower()):
        out = []
        for i, w in enumerate(s.split(' ')):
            if w.upper() in KEEP and w == w.upper():
                out.append(w)
            elif i and w.lower() in SMALL:
                out.append(w.lower())
            else:
                out.append(re.sub(r"(^|[-(/.'’])([^\W\d_])", lambda m: m[1] + m[2].upper(), w.lower()))
        s = ' '.join(out)
    return s[:80]


def pack(days):
    return days[0] if all(d == days[0] for d in days) else days


# Opening hours: '24', '0600-2200', '0800-1200,1400-1900', 'x' closed all day, '' not given
def hours_fr(raw):
    try:
        h = json.loads(raw) if isinstance(raw, str) else raw or {}
    except ValueError:
        return ''
    if h.get('@automate-24-24') == '1':
        return '24'
    days = [''] * 7
    for j in h.get('jour') or []:
        i = int(j.get('@id') or 0) - 1
        if not 0 <= i < 7:
            continue
        if j.get('@ferme') == '1':
            days[i] = 'x'
            continue
        hs = j.get('horaire') or []
        hs = hs if isinstance(hs, list) else [hs]
        spans = []
        for x in hs:
            a, b = (str(x.get(k) or '').replace('.', '').replace(':', '') for k in ('@ouverture', '@fermeture'))
            if re.fullmatch(r'\d{4}', a) and re.fullmatch(r'\d{4}', b) and a != b:
                spans.append(a + '-' + b)
        days[i] = ','.join(dict.fromkeys(spans))
        if days[i] in ('0001-2359', '0000-2359', '0000-2400'):
            days[i] = '24'
    return pack(days)


def hours_es(raw):
    days, seen = ['x'] * 7, False
    for part in str(raw or '').upper().split(';'):
        m = re.match(r'\s*([LMXJVSD])(?:\s*-\s*([LMXJVSD]))?\s*:\s*(.+)', part)
        if not m:
            continue
        a, b = DAYS.index(m[1]), DAYS.index(m[2] or m[1])
        if '24H' in m[3].replace(' ', ''):
            v = '24'
        else:
            v = ','.join('%02d%s-%02d%s' % (int(p), q, int(r), s) for p, q, r, s in re.findall(r'(\d{1,2}):(\d\d)\s*-\s*(\d{1,2}):(\d\d)', m[3]) if (int(p), q) != (int(r), s))
        for i in range(a, b + 1) if a <= b else [*range(a, 7), *range(0, b + 1)]:
            days[i] = v
        seen = True
    return pack(days) if seen else ''


def minute(s, tz, fmt=None):
    d = dt.datetime.strptime(s, fmt) if fmt else dt.datetime.fromisoformat(s)
    return int((d if d.tzinfo and not fmt else d.replace(tzinfo=ZoneInfo(tz))).timestamp() // 60)


def france(now):
    s, p = [], {}
    for x in json.loads(get(FR)):
        g = x.get('geom') or {}
        row = []
        for f in ('e10', 'sp95', 'sp98', 'gazole'):
            v = cents(x.get(f + '_prix') or '')
            t = minute(x[f + '_maj'], 'Europe/Paris') if v and x.get(f + '_maj') else 0
            row.append([v, t] if v and now - t < STALE['fr'] else 0)
        if not any(row) or not g.get('lat'):
            continue
        k = 'f%s' % x['id']
        town, adr = tidy(x.get('ville')), tidy(x.get('adresse'))
        s.append([k, adr or town, '', round(g['lat'], 5), round(g['lon'], 5), '', str(x.get('cp') or ''), hours_fr(x.get('horaires')), town])
        p[k] = row
    return s, p, None


def plain(s):
    return re.sub(r'\s+', ' ', ''.join(c for c in unicodedata.normalize('NFD', str(s)) if not unicodedata.combining(c))).strip().lower()


def spain(now):
    import xlrd
    sh = xlrd.open_workbook(file_contents=get(ES)).sheet_by_index(0)
    top = next(i for i in range(min(15, sh.nrows)) if 'longitud' in map(plain, sh.row_values(i)))
    head = [plain(h) for h in sh.row_values(top)]
    d = re.search(r'\d\d/\d\d/\d{4} \d\d?:\d\d', ' '.join(str(v) for i in range(top) for v in sh.row_values(i)))
    print('es: file dated', d and d[0], 'columns', head)
    at = minute(d[0], 'Europe/Madrid', '%d/%m/%Y %H:%M') if d else None
    if at and now - at > 3 * 1440:
        raise ValueError('file is from %s' % d[0])
    s, p = [], {}
    for i in range(top + 1, sh.nrows):
        x = dict(zip(head, sh.row_values(i)))
        if str(x['tipo venta']).strip().upper() != 'P':        # P = open to the public, R = members or companies only
            continue
        try:
            a, b = (float(str(x[c]).replace(',', '.')) for c in ('latitud', 'longitud'))
        except ValueError:
            continue
        row = [[v, 0] if v else 0 for v in (cents(x['precio ' + f] or '') for f in ('gasolina 95 e5', 'gasolina 98 e5', 'gasoleo a', 'gasoleo premium'))]
        if not any(row) or not (27 < a < 44.5 and -19 < b < 5):
            continue
        adr, pc = tidy(x['direccion']), str(x['codigo postal']).split('.')[0]
        k = 'e' + hashlib.md5(('%.4f %.4f %s' % (a, b, plain(adr))).encode()).hexdigest()[:11]
        s.append([k, tidy(x['rotulo']) or adr, '', round(a, 5), round(b, 5), adr, pc.zfill(5) if pc else '', hours_es(str(x['horario'])), tidy(x['municipio'])])
        p[k] = row
    return s, p, at


PLUS_D = re.compile(r'blue diesel|supreme|hi-?q|speciale|premium|excellium|dieselmax|power|e-diesel|s-diesel|plus|oro|magic', re.I)
SKIP = re.compile(r'hvo|artico|alpino|igelo|gelo|metano|gpl|gnl|gnc|agricol', re.I)


def rows(name):
    t = get(IT + name).decode('utf-8', 'replace').lstrip('\ufeff').splitlines()
    i = next(n for n, l in enumerate(t[:5]) if l.lower().startswith('idimpianto'))
    sep = '|' if '|' in t[i] else ';'
    head = [h.strip().lower() for h in t[i].split(sep)]
    return [dict(zip(head, r)) for r in csv.reader(t[i + 1:], delimiter=sep, quoting=csv.QUOTE_NONE) if len(r) == len(head)]


def slot(f):
    if SKIP.search(f):
        return None
    if re.search(r'gasolio|diesel', f, re.I):
        return 3 if PLUS_D.search(f) else 2
    if re.fullmatch(r'\s*benzina\s*', f, re.I):
        return 0
    return 1 if re.search(r'benzina|super|perform|ottani|power|r100|f101', f, re.I) else None


def italy(now):
    best = {}
    for x in rows('prezzo_alle_8.csv'):
        n, v = slot(x['desccarburante']), cents(x['prezzo'])
        if n is None or not v:
            continue
        t = minute(x['dtcomu'].strip(), 'Europe/Rome', '%d/%m/%Y %H:%M:%S')
        if now - t > STALE['it']:
            continue
        r = best.setdefault(x['idimpianto'].strip(), {})
        key = (0 if x['isself'].strip() == '1' else 1, v, t)      # the self-service price when there is one
        if n not in r or key < r[n]:
            r[n] = key
    s, p = [], {}
    for x in rows('anagrafica_impianti_attivi.csv'):
        r = best.get(x['idimpianto'].strip())
        try:
            a, b = float(x['latitudine']), float(x['longitudine'])
        except ValueError:
            continue
        if not r or not (35 < a < 47.3 and 6.4 < b < 18.7):
            continue
        k, brand = 'i' + x['idimpianto'].strip(), tidy(x['bandiera'])
        name = tidy(x['nome impianto']) if re.match(r'pompe bianche', brand, re.I) or not brand else brand
        adr = re.match(r'(.*?)\s*(\d{5})?$', tidy(x['indirizzo']))         # the postcode sits at the end of the street
        s.append([k, name or brand, '', round(a, 5), round(b, 5), adr[1], adr[2] or '', '', tidy(x['comune'])])
        p[k] = [[r[n][1], r[n][2]] if n in r else 0 for n in range(4)]
    return s, p, None


def sane(s, p):
    """Leave out prices far from everyone else's: usually a typing mistake, and they would always look like the best buy."""
    mid, out = [], 0
    low = .7 if s and s[0][0][0] == 'e' else .9     # Spain: cheap chains and the low-tax Canary Islands really are far below the middle
    for i in range(4):
        a = sorted(r[i][0] for r in p.values() if r[i])
        mid.append(a[len(a) // 2] if a else 0)
    for r in p.values():
        for i in range(4):
            if r[i] and not mid[i] * low <= r[i][0] <= mid[i] * 1.4:
                r[i], out = 0, out + 1
    ids = {x[0] for x in s}
    p = {k: r for k, r in p.items() if any(r) and k in ids}
    print('left out %d unlikely prices' % out)
    return [x for x in s if x[0] in p], p


def placed(s):
    """Leave out stations whose map position is far from the rest of their own town (more than 15 km, and 5 times the usual distance)."""
    towns, bad = {}, set()
    for x in s:
        towns.setdefault((x[8], '' if x[0][0] == 'i' else x[6][:2]), []).append(x)
    for a in towns.values():
        if len(a) < 3:
            continue
        la, lo = (sorted(x[i] for x in a)[len(a) // 2] for i in (3, 4))
        d = [math.hypot(x[3] - la, (x[4] - lo) * math.cos(math.radians(la))) * 111 for x in a]
        far = max(15, 5 * sorted(d)[len(d) // 2])
        bad |= {x[0] for x, y in zip(a, d) if y > far}
    print('left out %d wrongly placed stations' % len(bad))
    return [x for x in s if x[0] not in bad]


def main(out, only=None):
    now, ok = int(time.time() // 60), 0
    for cc, fn, least in (('fr', france, 7000), ('es', spain, 9000), ('it', italy, 14000)):
        if only and cc != only:
            continue
        try:
            s, p, at = fn(now)
            s, p = sane(placed(s), p)
            if len(s) < least:
                raise ValueError('only %d stations' % len(s))
            for name, d in (('stations', {'at': now * 60000, 's': s}), ('prices', {'at': (at or now) * 60000, 'p': p})):
                f = os.path.join(out, '%s-%s.json' % (cc, name))
                with open(f + '.new', 'w') as h:
                    json.dump(d, h, ensure_ascii=False, separators=(',', ':'))
                os.replace(f + '.new', f)
            n = [sum(1 for r in p.values() if r[i]) for i in range(4)]
            m = [sorted(r[i][0] for r in p.values() if r[i])[n[i] // 2] if n[i] else None for i in range(4)]
            print('%s: %d stations, per fuel %s, middle price %s, sample %s' % (cc, len(s), n, m, s[len(s) // 2]))
            ok += 1
        except Exception as e:
            print('::warning::%s could not be updated, keeping the last copy (%s: %s)' % (cc, type(e).__name__, str(e)[:150]))
    return ok


if __name__ == '__main__':
    main(*sys.argv[1:3])
