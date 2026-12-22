"""
Weekly coupons (Monday to Sunday, UK time). Three coupons are built each week:

  safe  - 6 legs: result or over/under 2.5, fair chance 55%+, odds 1.25-3.00
  big   - 12 legs: result or over/under 2.5, fair chance 57%+, odds 1.20-2.50
  over  - 5 legs: over 2.5 goals only, fair chance 52%+, odds 1.40-2.50

How legs are chosen
- Only matches this week that haven't kicked off.
- "Fair" is the sharp price (Pinnacle / Betfair Exchange) with its margin removed,
  or the bookmakers' average when there's no reliable sharp price.
- A coupon has to be placed with one bookmaker, so for each bookmaker the best leg
  per match is picked at that bookmaker's price (closest to fair, small bonus for a
  higher chance), the top N matches are taken, and the bookmaker whose coupon is
  worth the most (chance x odds) wins.

Each coupon is locked once it has all its legs. If any leg loses, the coupon is moved to
this week's "lost" list and a new coupon of the same kind is built straight away from the
matches that haven't kicked off yet (still Monday to Sunday).
Results come from ESPN's public scoreboard as soon as a match ends, with
football-data.co.uk's results files as a backup.
"""
import json
import os
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

import football_value_bets as fvb
import odds_api
import predict

UK = ZoneInfo("Europe/London")
PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "acca.json")

COUPONS = [
    {"id": "safe", "legs": 6, "markets": ("H", "D", "A", "O2.5", "U2.5"), "min_chance": 0.55, "odds": (1.25, 3.00)},
    {"id": "big", "legs": 12, "markets": ("H", "D", "A", "O2.5", "U2.5"), "min_chance": 0.57, "odds": (1.20, 2.50)},
    {"id": "over", "legs": 5, "markets": ("O2.5",), "min_chance": 0.52, "odds": (1.40, 2.50)},
]


def week_bounds(now):
    start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return start, start + timedelta(days=7)


def kickoff(row):
    d = pd.Timestamp(row["Date"]).to_pydatetime()
    t = row.get("Time")
    if isinstance(t, str) and ":" in t:
        h, m = t.split(":")[:2]
        d = d.replace(hour=int(h), minute=int(m))
    else:
        d = d.replace(hour=23, minute=59)
    return d.replace(tzinfo=UK)


def _fair(row, group):
    ref, fair = fvb.sharp_source(row, group)
    if fair:
        return fair, ref
    fair, n = predict.consensus_fair(row, group, fvb.SOFT_BOOKS)
    return (fair, "bookmaker average") if fair and n >= 3 else (None, None)


def all_options(fixtures, now, book_names, use_books):
    """Every (match, market) this week with its fair chance and each bookmaker's price."""
    start, end = week_bounds(now)
    out = []
    for _, r in fixtures.iterrows():
        ko = kickoff(r)
        if not (start <= ko < end) or ko <= now:
            continue
        use_books(r)
        for group in fvb.SHARP_GROUPS:
            fair, ref = _fair(r, group)
            if not fair:
                continue
            for mkt, p in fair.items():
                prices = {}
                for b in fvb.SOFT_BOOKS:
                    o = fvb._num(r, b + fvb.SOFT_SUFFIX[mkt])
                    if o:
                        name = book_names.get(b, b)
                        prices[name] = max(prices.get(name, 0), o)
                if prices:
                    out.append({
                        "match": (r["Div"], r["HomeTeam"], r["AwayTeam"]),
                        "date": ko.date().isoformat(), "time": ko.strftime("%H:%M"), "kickoff": ko.isoformat(),
                        "div": r["Div"], "league": fvb.LEAGUES.get(r["Div"], r["Div"]),
                        "home": r["HomeTeam"], "away": r["AwayTeam"], "market": mkt, "bet": fvb.LABEL[mkt],
                        "chance": round(p * 100, 1), "fair_odds": round(1 / p, 2), "p": p,
                        "prices": {k: round(v, 2) for k, v in prices.items()}, "based_on": ref,
                    })
    return out


def build(spec, options, exclude=()):
    lo, hi = spec["odds"]
    books = {b for o in options for b in o["prices"]}
    best = None
    for book in sorted(books):
        per_match = {}
        for o in options:
            if o["market"] not in spec["markets"] or o["p"] < spec["min_chance"] or o["match"] in exclude:
                continue
            price = o["prices"].get(book)
            if not price or not (lo <= price <= hi):
                continue
            score = (o["p"] * price - 1) * 100 + (o["p"] * 100 - 55) * 0.2
            if o["match"] not in per_match or score > per_match[o["match"]][0]:
                per_match[o["match"]] = (score, o, price)
        picks = sorted(per_match.values(), key=lambda x: -x[0])[: spec["legs"]]
        if not picks:
            continue
        chance, total = 1.0, 1.0
        for _, o, price in picks:
            chance *= o["p"]
            total *= price
        key = (len(picks), chance * total)   # full coupons first, then the best value
        if best is None or key > best[0]:
            best = (key, book, picks)
    if not best:
        return {"legs": [], "bookmaker": None}
    _, book, picks = best
    legs = []
    for _, o, price in picks:
        leg = {k: v for k, v in o.items() if k not in ("match", "p")}
        leg["best_odds"] = max(o["prices"].values())
        leg["best_book"] = max(o["prices"], key=o["prices"].get)
        leg["edge_pct"] = round((o["p"] * price - 1) * 100, 1)
        legs.append(leg)
    return {"legs": legs, "bookmaker": book}


def summarise(c, n_legs):
    legs, book = c["legs"], c.get("bookmaker")
    chance, total = 1.0, 1.0
    for l in legs:
        chance *= l["chance"] / 100
        total *= l["prices"][book] if book and book in l["prices"] else l["best_odds"]
    c["total_odds"] = round(total, 2)
    c["chance_pct"] = round(chance * 100, 2)
    c["edge_pct"] = round((chance * total - 1) * 100, 1)
    res = [l.get("result") for l in legs]
    if "lost" in res:
        c["status"] = "lost"
    elif len(legs) < n_legs:
        c["status"] = "building"
    elif all(r == "won" for r in res):
        c["status"] = "won"
    else:
        c["status"] = "open"
    return c


ESPN = {"E0": "eng.1", "E1": "eng.2", "SP1": "esp.1", "I1": "ita.1", "D1": "ger.1", "F1": "fra.1",
        "N1": "ned.1", "P1": "por.1", "SC0": "sco.1", "T1": "tur.1",
        "SWZ": "sui.1", "NOR": "nor.1"}


def _espn_day(div, day, cache):
    """Finished ESPN scoreboard results for one league and UK date: list of (home, away, hg, ag)."""
    key = ("espn", div, day)
    if key in cache:
        return cache[key]
    out = []
    slug = ESPN.get(div)
    if slug:
        url = (f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard"
               f"?dates={day.replace('-', '')}")
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}),
                                        timeout=15) as r:
                js = json.load(r)
            for ev in js.get("events", []):
                comp = (ev.get("competitions") or [{}])[0]
                st = ((ev.get("status") or comp.get("status") or {}).get("type") or {})
                if st.get("state") != "post" or not st.get("completed", True):
                    continue
                if (st.get("name") or "") in ("STATUS_POSTPONED", "STATUS_CANCELED", "STATUS_ABANDONED"):
                    continue
                h = next((x for x in comp.get("competitors", []) if x.get("homeAway") == "home"), None)
                a = next((x for x in comp.get("competitors", []) if x.get("homeAway") == "away"), None)
                if h and a:
                    out.append((h["team"]["displayName"], a["team"]["displayName"], int(h["score"]), int(a["score"])))
        except Exception:
            pass
    cache[key] = out
    return out


def _grade(l, hg, ag):
    won = {"H": hg > ag, "D": hg == ag, "A": hg < ag, "O2.5": hg + ag > 2, "U2.5": hg + ag < 3}[l["market"]]
    l["score"] = f"{hg}-{ag}"
    l["result"] = "won" if won else "lost"


def settle(c, now, offline, cache):
    season = fvb.current_season_code(now.date())
    for l in c["legs"]:
        if l.get("result") or datetime.fromisoformat(l["kickoff"]) + timedelta(minutes=110) > now:
            continue
        leg_row = {"Div": l["div"], "Date": pd.Timestamp(l["date"]), "HomeTeam": l["home"], "AwayTeam": l["away"]}
        if not offline:
            for h, a, hg, ag in _espn_day(l["div"], l["date"], cache):
                if odds_api.same_match(leg_row, {"Div": l["div"], "Date": pd.Timestamp(l["date"]),
                                                 "HomeTeam": h, "AwayTeam": a}):
                    _grade(l, hg, ag)
                    break
            if l.get("result"):
                continue
        if l["div"] not in fvb.FD_LEAGUES:
            continue
        if l["div"] not in cache:
            try:
                cache[l["div"]] = fvb.load_season(l["div"], season, offline)
            except Exception:
                cache[l["div"]] = pd.DataFrame()
        df = cache[l["div"]]
        if df is None or df.empty:
            continue
        for _, r in df.iterrows():
            if odds_api.same_match(leg_row, {"Div": l["div"], "Date": r["Date"],
                                             "HomeTeam": r["HomeTeam"], "AwayTeam": r["AwayTeam"]}):
                _grade(l, int(r["FTHG"]), int(r["FTAG"]))
                break
    return c


def _load(path):
    try:
        with open(path) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    if data and "legs" in data and "coupons" not in data:      # old single-acca file
        old = {k: data[k] for k in ("legs", "bookmaker", "created_at") if k in data}
        old["id"] = "safe"
        data = {"week_start": data.get("week_start"), "week_end": data.get("week_end"), "coupons": [old]}
    return data


def _fill(c, spec, options, now):
    """Top up a part-built coupon: keep legs that have started, refill the rest at the same bookmaker."""
    started = [l for l in c["legs"] if datetime.fromisoformat(l["kickoff"]) <= now]
    if not started or not c.get("bookmaker"):
        return dict(build(spec, options), id=spec["id"], created_at=now.isoformat(timespec="minutes"),
                    attempt=c.get("attempt", 1))
    book = c["bookmaker"]
    done = {(l["div"], l["home"], l["away"]) for l in started}
    opts = [o for o in options if book in o["prices"]]
    extra = build(dict(spec, legs=spec["legs"] - len(started)), opts, exclude=done)
    if extra["bookmaker"] != book:   # only accept legs priced at the coupon's own bookmaker
        only = [dict(o, prices={book: o["prices"][book]}) for o in opts]
        extra = build(dict(spec, legs=spec["legs"] - len(started)), only, exclude=done)
        full = {(o["div"], o["home"], o["away"], o["market"]): o["prices"] for o in opts}
        for l in extra["legs"]:
            l["prices"] = full[(l["div"], l["home"], l["away"], l["market"])]
    return {"id": spec["id"], "legs": started + extra["legs"], "bookmaker": book, "created_at": c.get("created_at"),
            "attempt": c.get("attempt", 1)}


def update(fixtures, book_names, use_books, now=None, offline=False, path=PATH):
    now = now or datetime.now(UK)
    start, _ = week_bounds(now)
    week = start.date().isoformat()
    data = _load(path)
    if not data or data.get("week_start") != week:
        data = {"week_start": week, "coupons": [], "lost": []}
    data.setdefault("lost", [])
    data["week_end"] = (start + timedelta(days=6)).date().isoformat()
    saved = {c["id"]: c for c in data.get("coupons", [])}

    options, cache, coupons = None, {}, []
    for spec in COUPONS:
        c = saved.get(spec["id"])
        if not c or len(c.get("legs", [])) < spec["legs"]:
            if options is None:
                options = all_options(fixtures, now, book_names, use_books)
            c = _fill(c, spec, options, now) if c else dict(build(spec, options), id=spec["id"],
                                                            created_at=now.isoformat(timespec="minutes"))
        c["legs"].sort(key=lambda l: l["kickoff"])
        c = summarise(settle(c, now, offline, cache), spec["legs"])
        if c["status"] == "lost":
            # keep the lost coupon for the record and start a fresh one from matches not yet started
            c["lost_at"] = now.isoformat(timespec="minutes")
            c.setdefault("attempt", 1)
            data["lost"].append(c)
            if options is None:
                options = all_options(fixtures, now, book_names, use_books)
            c = dict(build(spec, options), id=spec["id"], created_at=now.isoformat(timespec="minutes"),
                     attempt=c["attempt"] + 1)
            c = summarise(c, spec["legs"])
        coupons.append(c)
    data["coupons"] = coupons
    data["updated_at"] = now.isoformat(timespec="minutes")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=1)
    return data
