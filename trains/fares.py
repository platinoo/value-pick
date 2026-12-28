"""Turns National Rail's fares file (RSPS5045, from the Rail Data Marketplace) into small price files for Platino Trains.

fares.py RAW_FOLDER TIMETABLE_FOLDER OUT
  RAW_FOLDER        the unzipped fares file (RJFAFnnn*.txt)
  TIMETABLE_FOLDER  the files made by build.py (branch train-data)
  OUT/fr/KGX.json   {"LDS": {"GR": [prices], "*": [prices]}}: standard class adult prices in pence, for direct trains from KGX,
                    by train company ("*" when every company on the route has the same prices). See KINDS for the order; 0 = none.
Only tickets whose route allows that company's direct trains are used. Unknown route conditions are left out.
"""
import collections, datetime as dt, glob, json, os, re, sys

KINDS = ['anytime single', 'off-peak single', 'super off-peak single', 'anytime return', 'off-peak return', 'super off-peak return',
         '70-minute flex single', 'advance today', 'advance later']
# Ordinary tickets anyone can buy, by code. Railcard-only, smartcard-only, group and regional special versions share the same names, so names are not enough.
CODES = {'SOS': 0, 'SDS': 0, 'GTS': 0, 'SVS': 1, 'CDS': 1, 'SVH': 1, 'G2S': 1, 'SSS': 2, 'SOA': 2, 'OPS': 2, 'CBB': 2, 'SOK': 2, 'SWS': 2,
         'SOR': 3, 'SDR': 3, 'GTR': 3, 'SHR': 3, 'SVR': 4, 'CDR': 4, 'G2R': 4, 'SSR': 5, 'SOB': 5, 'OPR': 5, 'CBA': 5, 'SOL': 5, 'SRR': 5}
NAMES = {'70MIN FLEX S': 6, 'ADVANCE': 8, 'LUMOFIXED': 8}
OPS = {'GR': r'LNER', 'VT': r'AVANTI|\bAWC', 'LF': r'LUMO ?ST|LUMO FIRST|LUMO FIR', 'HT': r'HULL? ?TR|HULLTR|\bHT\b|HULL&|HULTR', 'GC': r'GRAND C|\bGC\b',
       'SR': r'SCOTR|\bSR\b', 'SW': r'\bSWR|S\.? ?W\.? RAILWAY|SW\. ', 'AW': r'\bTFW', 'NT': r'(?<!GREAT )(?<!GRT )(NORTHERN|NRTHN?)|\bNT\b', 'TP': r'\bTPE|TRANSPENN',
       'XC': r'\bXC|CROSSC', 'EM': r'\bEMR', 'GW': r'\bGWR', 'SN': r'SOUTHERN|\bSN\b', 'GX': r'GATWICK EX|\bGX\b', 'SE': r'SOUTHEAST|SOUTHE$|\bSE\b',
       'TL': r'THAMESL|TLINK|\bTL\b', 'GN': r'(GREAT|GRT) N|\bGN\b', 'LE': r'GRT ?ANG|GREATER ANG|\bGA\b', 'LM': r'\bLNR|\bWMR|\bLM\b|\bWMT|\bLNWR', 'CH': r'CHILT|CHLTRN|\bCH\b',
       'CC': r'\bC2C', 'LO': r'OVERGR|LONOVER', 'ME': r'MERSEYR|MRAIL', 'HX': r'HEATHROW EX|\bHX\b', 'CS': r'SLEEPER', 'XR': r'ELIZABETH'}
OPEN = re.compile(r'^(ANY ?PERM(ITTED)?|\.|PLUS HIGH SPEED|\+HS|VALID ON SOUTHEASTERN|AP|ANY)?[ .]*$')


def read(raw, kind):
    with open(glob.glob(f'{raw}/RJFAF*{kind}.txt')[0], encoding='latin1') as f:
        for l in f:
            if l[0] == 'R':
                yield l.rstrip('\r\n')


def load(raw, day):
    ok = lambda end, start: start[4:] + start[2:4] + start[:2] <= day <= end[4:] + end[2:4] + end[:2]
    nlc, group = collections.defaultdict(set), collections.defaultdict(set)
    for l in read(raw, 'LOC'):
        if l[1] == 'L' and ok(l[9:17], l[17:25]) and l[56:59].strip():
            nlc[l[56:59]].add(l[36:40])
            if l[69:73].strip():
                group[l[36:40]].add(l[69:73])
        elif l[1] == 'M' and l[9:17][4:] + l[9:17][2:4] + l[9:17][:2] >= day:
            group[l[19:23]].add(l[4:8])
    cluster = collections.defaultdict(set)
    for l in read(raw, 'FSC'):
        if ok(l[9:17], l[17:25]):
            cluster[l[5:9]].add(l[1:5])
    codes = {}
    for crs, ns in nlc.items():
        lv = dict.fromkeys(ns, 0)
        for n in ns:
            for g in group[n]:
                lv.setdefault(g, 1)
        for n in list(lv):
            for c in cluster[n]:
                lv.setdefault(c, 2)
        codes[crs] = lv
    kind = {}
    for l in read(raw, 'TTY'):
        k = CODES.get(l[1:4], NAMES.get(l[28:43].strip().upper()) if l[44] == 'S' else None)
        if k is not None and l[43] == '2' and ok(l[4:12], l[12:20]):
            kind[l[1:4]] = k
    ahead = collections.defaultdict(int)   # tickets that must be bought at least a day before
    with open(glob.glob(f'{raw}/RJFAF*TAP.txt')[0], encoding='latin1') as f:
        for l in f:
            m = re.match(r'(.{3})(.{2}).{3}(\d{8})(\d{8})(\d)(\d{8})(\d{4})', l)
            if m and ok(m[3], m[4]) and int(m[6]) > 0:
                ahead[m[1]] = max(ahead[m[1]], int(m[6]))
    route = {}
    inc, exc = collections.defaultdict(set), collections.defaultdict(set)
    for l in read(raw, 'RTE'):
        r = l[2:7]
        if l[1] == 'R' and ok(l[7:15], l[15:23]):
            route[r] = (l[31:47].strip(), re.sub(r'\s+', ' ', ' '.join(x.strip() for x in (l[47:82], l[82:117], l[117:152]))).strip())
        elif l[1] == 'L' and len(l) >= 26:
            (inc if l[25] == 'I' else exc)[r].add(l[22:25])
    return codes, kind, ahead, route, inc, exc, ok


def rule(text, inc, exc):
    """What a ticket's route asks for: (companies allowed, companies not allowed, places the train must / must not call at, not on High Speed 1). None = not understood."""
    s = (text[0] + ' ' + text[1]).upper().replace('SPEED SERVICES', 'HS')
    s = re.sub(r'\(\d+\)', '', s)
    hs = bool(re.search(r'NOT (VALID ON )?(HS|SOUTHEASTERN HIGH)', s)) and '+HS' not in s
    if hs or 'PLUS HIGH SPEED' in s or '+HS' in s:
        return (None, frozenset(), frozenset(inc), frozenset(exc), hs)
    if re.search(r'BUS|RAILAIR|HOVER|WIGHTL|ITX|UPGRADE|FERRY|STD PREM|TUBE|EVENT|\bPAX\b', s):
        return None
    no = re.search(r'NOT (VALID (ON|BY) |VIA )?(.*)', s)
    bad = {o for o, p in OPS.items() if no and re.search(p, no[3])}
    good = {o for o, p in OPS.items() if re.search(p, re.sub(r'NOT .*', '', s))} if not re.search(r'\bVIA\b(?!.*ONLY)', s) or re.search(r'ONLY|CONN|&', s) else set()
    if 'LUMO' in s and 'LF' not in good and not bad:
        good.add('LD')
    if not good and not bad and not inc and not exc and not OPEN.match(text[0].upper()) and 'LONDON' not in s:
        return None
    if 'VIA LONDON' in s and 'NOT' not in s and not inc:
        return None
    return (frozenset(good) or None, frozenset(bad), frozenset(inc), frozenset(exc), False)


def journeys(tt):
    """{(from, to): {company: ({sets of stations the trains call at on the way}, any on High Speed 1)}}"""
    meta = json.load(open(tt + '/meta.json'))
    co = {}
    for p in glob.glob(tt + '/st/*.json'):
        for r in json.load(open(p)):
            co[r[0]] = meta['cos'][r[5]]
    out = collections.defaultdict(dict)
    for p in glob.glob(tt + '/tr/*.json'):
        n = int(os.path.basename(p)[:-5]) * meta['shard']
        for i, cs in enumerate(json.load(open(p))):
            c = co.get(n + i, '*')
            if '*' in c:
                continue   # buses
            hs = c == 'SE' and any(x[0] in ('SFA', 'EBD') for x in cs)
            for a, x in enumerate(cs):
                if x[2] is None:
                    continue
                for b in range(a + 1, len(cs)):
                    if cs[b][1] is None or cs[b][0] == x[0]:
                        continue
                    on = frozenset(y[0] for y in cs[a:b + 1])
                    e = out[x[0], cs[b][0]].setdefault(c, [set(), False])
                    e[0].add(on); e[1] |= hs
    return out


def passes(place, runs):
    """True when every train goes through this place: it calls there, or only calls at stations that trains calling there also use."""
    via = [r for r in runs if place in r]
    if not via:
        return False
    line = frozenset().union(*via)
    return all(place in r or r <= line for r in runs)


def build(raw, tt, day):
    codes, kind, ahead, route, inc, exc, ok = load(raw, day)
    rules = {r: rule(t, inc[r], exc[r]) for r, t in route.items()}
    pairs = journeys(tt)
    want = set()
    for a, b in pairs:
        want.update((x, y) for x in codes.get(a, ()) for y in codes.get(b, ()))
    flows, used = collections.defaultdict(list), {}
    skipped = collections.Counter()
    for l in read(raw, 'FFL'):
        if l[1] != 'F':
            f = used.get(l[2:9])
            if f is not None:
                k = kind.get(l[9:12])
                if k is not None and 0 < int(l[12:20]) < 90000:
                    f.append((l[9:12], k, int(l[12:20])))
            continue
        o, d, r, both = l[2:6], l[6:10], l[10:15], l[19] == 'R'
        if l[15:18] != '000' or not ok(l[20:28], l[28:36]):
            continue
        if not ((o, d) in want or both and (d, o) in want):
            continue
        if rules.get(r) is None:
            skipped[route.get(r, (r,))[0]] += 1
            continue
        t = used[l[42:49]] = []
        flows[o, d].append((r, t))
        if both:
            flows[d, o].append((r, t))
    for l in read(raw, 'NFO'):
        o, d, r = l[1:5], l[5:9], l[9:14]
        k = kind.get(l[17:20])
        if l[14:17].strip() or k is None or (o, d) not in want or rules.get(r) is None or not ok(l[21:29], l[29:37]) or not l[46:54].strip().isdigit():
            continue
        p = int(l[46:54])
        flows[o, d].append((r, [(l[17:20], k, p if l[45] != 'Y' and p < 90000 else None)], -1))
    out, none = collections.defaultdict(dict), collections.Counter()
    for (a, b), cos in pairs.items():
        best = {}   # (route, ticket) -> (how exact the place codes are, price, kind)
        for x, i in codes.get(a, {}).items():
            for y, j in codes.get(b, {}).items():
                for e in flows.get((x, y), ()):
                    lvl = i + j + (e[2] / 2 if len(e) > 2 else 0)
                    for t, k, p in e[1]:
                        q = best.get((e[0], t))
                        if not q or lvl < q[0] or lvl == q[0] and p and (not q[1] or p < q[1]):
                            best[e[0], t] = (lvl, p, k)
        got = {}
        for c, (runs, hs) in cos.items():
            some, thru = frozenset().union(*runs), {}
            v = [0] * len(KINDS)
            for (r, t), (_, p, k) in best.items():
                good, bad, inn, ex, nohs = rules[r]
                if not p or good and c not in good or c in bad or ex & some or nohs and hs or not all(thru[x] if x in thru else thru.setdefault(x, passes(x, runs)) for x in inn):
                    continue
                for z in ((7, 8) if k == 8 and not ahead[t] else (k,)):
                    if not v[z] or p < v[z]:
                        v[z] = p
            if any(v):
                while not v[-1]:
                    v.pop()
                got[c] = v
            else:
                none[c] += 1
        if got:
            out[a][b] = {'*': next(iter(got.values()))} if len(got) == len(cos) and len({tuple(v) for v in got.values()}) == 1 else got
    print('direct pairs', len(pairs), 'with prices', sum(len(v) for v in out.values()), 'no price by company', none.most_common(12))
    print('routes left out', skipped.most_common(60))
    return out


if __name__ == '__main__':
    raw, tt, dst = sys.argv[1:4]
    day = (sys.argv[4:] or [dt.date.today().strftime('%Y%m%d')])[0]
    out = build(raw, tt, day)
    if len(out) < 2300:
        sys.exit('Too few prices: keeping the last ones')
    os.makedirs(dst + '/fr', exist_ok=True)
    for a, v in out.items():
        with open(f'{dst}/fr/{a}.json', 'w') as f:
            json.dump(v, f, separators=(',', ':'), sort_keys=True)
    made = re.search(r'Generated:\s+(\d\d)/(\d\d)/(\d{4})', open(glob.glob(raw + '/RJFAF*DAT.txt')[0]).read())
    json.dump({'made': f'{made[3]}-{made[2]}-{made[1]}'}, open(dst + '/fr/meta.json', 'w'))
