"""Turns Network Rail's timetable (JSON SCHEDULE, all companies) into small files Platino Trains can open quickly.

build.py SCHEDULE.gz PAGE.html OUT
  OUT/meta.json      first day, number of days, day patterns, companies, extra place names
  OUT/st/KGX.json    every train calling at a station: number, arrival, departure, platform, day pattern, company, last stop
  OUT/tr/12.json     the stops of trains 12*SHARD onwards
Times are minutes after midnight on the day the train sets off, so 1450 is 00:10 the next day.
"""
import collections, datetime as dt, gzip, json, os, re, sys

DAYS, SHARD = 86, 400
TRAIN, BUS = {'P', '1'}, {'B', '5'}
HIDDEN = {'OL', 'OU', 'XU', 'EE', 'EL', 'ES'}   # Underground, unadvertised and empty trains

# Extra platforms that Network Rail lists as separate places with their own number.
EXTRA = dict(x.split(':') for x in '''STPXBOX:STP STPANCI:STP PADTLL:PAD FRNDXR:ZFD LIVSTLL:LST WCHAPXR:ZLW ABWDXR:ABW WLSDJHL:WIJ WLSDNJL:WIJ
HIGHBYA:HHY HIGHBYE:HHY RDNG4AB:RDG RICHNLL:RMD ALERTN:LPY EBSFLTI:EBD GLGCLL:GLC STFORDI:SFA LVRPLSL:LIV GLGQLL:GLQ BUSHYDC:BSH
TMWTHHL:TAM WORCPHL:WOP LCHTTVH:LTV RTFDLL:RET GLNRTHS:GLT'''.split())
LOST = collections.Counter()   # timing points passengers use that we could not place


def mins(s):
    return int(s[:2]) * 60 + int(s[2:4]) if s and s[:4].strip().isdigit() else None


def days(start, end, runs, base):
    """Bit i is set when the schedule runs on base+i."""
    a, b, m = dt.date.fromisoformat(start[:10]), dt.date.fromisoformat(end[:10]), 0
    for i in range(max(0, (a - base).days), min(DAYS, (b - base).days + 1)):
        if runs[(base + dt.timedelta(i)).weekday()] == '1':
            m |= 1 << i
    return m


def stations(tiplocs, names):
    """Timing point -> station code. Extra platforms often have a made-up code but share the station's 4-digit number."""
    by = collections.defaultdict(set)
    for t in tiplocs:
        if t.get('crs_code') in names and t.get('nalco'):
            by[t['nalco'][:4]].add(t['crs_code'])
    out = {}
    for t in tiplocs:
        if EXTRA.get(t['tiploc_code']) in names:
            out[t['tiploc_code']] = EXTRA[t['tiploc_code']]
            continue
        c, d = t.get('crs_code'), (t.get('tps_description') or '') + ' '
        if c in names:
            out[t['tiploc_code']] = c
        elif t.get('nalco') and len(by[t['nalco'][:4]]) == 1 and 'BUS' not in d:
            out[t['tiploc_code']] = next(iter(by[t['nalco'][:4]]))
    return out


def calls(locs, place):
    """[station, arrival, departure, platform] where passengers can use the train, times counting on past midnight."""
    out, last = [], 0
    for l in locs:
        a, d = mins(l.get('public_arrival')), mins(l.get('public_departure'))
        c = place.get(l['tiploc_code'])
        if a is None and d is None:
            continue
        if not c:
            LOST[l['tiploc_code']] += 1
            continue
        t = []
        for x in (a, d):
            if x is not None:
                while x < last - 720:
                    x += 1440
                last = max(last, x)
            t.append(x)
        if out and out[-1][0] == c:
            out[-1][2] = t[1] if t[1] is not None else out[-1][2]
        else:
            out.append([c, t[0], t[1], (l.get('platform') or '').strip()])
    return out


def build(lines, names, base):
    tiplocs, by, place = [], collections.defaultdict(list), None
    for line in lines:
        if line.startswith('{"TiplocV1"'):
            tiplocs.append(json.loads(line)['TiplocV1'])
        elif line.startswith('{"JsonScheduleV1"'):
            if place is None:
                place = stations(tiplocs, names)
            s = json.loads(line)['JsonScheduleV1']
            m = days(s['schedule_start_date'], s['schedule_end_date'], s['schedule_days_runs'], base)
            if not m:
                continue
            stp, seg = s['CIF_stp_indicator'], s.get('schedule_segment') or {}
            kind = s.get('train_status')
            show = stp != 'C' and kind in TRAIN | BUS and seg.get('CIF_train_category') not in HIDDEN
            cs = calls(seg.get('schedule_location') or [], place) if show else []
            by[s['CIF_train_uid']].append((stp, m, s.get('atoc_code') or '', kind in BUS, cs))
    info = {t['tiploc_code']: (t.get('crs_code'), t.get('nalco'), t.get('tps_description')) for t in tiplocs}
    print('unplaced', [(k, n, *info.get(k, ())) for k, n in LOST.most_common(25)])
    trains = {}
    for uid, ss in by.items():
        taken = 0
        for stp, m, co, bus, cs in sorted(ss, key=lambda x: x[0]):   # C cancels, then N and O replace P
            run, taken = m & ~taken, taken | m
            if run and len(cs) > 1 and co not in ('LT', 'ZZ'):
                k = (uid, co, bus, json.dumps(cs))
                trains[k] = trains.get(k, 0) | run
    return sorted(((json.loads(k[3]), k[1], k[2], m) for k, m in trains.items()), key=lambda t: (t[0][0][0], t[0][0][2] or 0, t[1]))


def save(trains, base, made, out):
    os.makedirs(out + '/st', exist_ok=True); os.makedirs(out + '/tr', exist_ok=True)
    masks, cos, st = {}, {}, collections.defaultdict(list)
    dump = lambda p, x: open(f'{out}/{p}.json', 'w').write(json.dumps(x, separators=(',', ':')))
    for i, (cs, co, bus, m) in enumerate(trains):
        k, c = masks.setdefault(m, len(masks)), cos.setdefault(co + ('*' if bus else ''), len(cos))
        for code, a, d, pf in cs:
            st[code].append([i, a, d, pf, k, c, cs[-1][0]])
    for code, rows in st.items():
        dump('st/' + code, rows)
    for n in range(0, len(trains), SHARD):
        dump(f'tr/{n // SHARD}', [[c[:3] for c in t[0]] for t in trains[n:n + SHARD]])
    dump('meta', {'base': base.isoformat(), 'days': DAYS, 'made': made, 'shard': SHARD, 'cos': list(cos), 'masks': [format(m, 'x') for m in masks]})
    return st


def main(src, page, out):
    names = dict(x.split('|')[::-1] for x in re.search(r'const STN=`(.*?)`', open(page).read(), re.S).group(1).split(';'))
    assert set(EXTRA.values()) <= set(names), set(EXTRA.values()) - set(names)
    base = dt.date.today() - dt.timedelta(1)
    with gzip.open(src, 'rt') as f:
        made = json.loads(f.readline())['JsonTimetableV1']['timestamp']
        trains = build(f, names, base)
    st = save(trains, base, made, out)
    per = [sum(t[3] >> i & 1 for t in trains) for i in range(DAYS)]
    print('trains', len(trains), 'stations', len(st), 'per day', per)
    print('no trains at', sorted(n for c, n in names.items() if c not in st))
    if max(per[:14]) < 15000 or len(st) < 2400:
        sys.exit('Too few trains: keeping the last timetable')


if __name__ == '__main__':
    main(*sys.argv[1:])
