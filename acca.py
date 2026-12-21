"""
Weekly acca: six legs for this week (Monday to Sunday, UK time).

How the legs are chosen
- Only matches this week that haven't kicked off.
- For each match, the candidate bets are match result and over/under 2.5 with a fair
  chance of 55% or more and odds between 1.25 and 3.00. "Fair" is the sharp price
  (Pinnacle / Betfair Exchange) with its margin removed, or the bookmakers' average
  when there's no reliable sharp price.
- Each candidate is scored on how close the best price is to fair (or above it),
  with a small bonus for a higher chance. The best leg per match is kept and the six
  best matches make the acca.
- The bookmaker is the one that prices all six legs and pays the most for the
  combination, because an acca has to be placed with one bookmaker.

The acca is locked once it has six legs and stays the same all week. Results are
filled in from football-data.co.uk's results files as matches finish.
"""
import json
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

import football_value_bets as fvb
import odds_api
import predict

UK = ZoneInfo("Europe/London")
LEGS = 6
MIN_CHANCE = 0.55
MIN_ODDS, MAX_ODDS = 1.25, 3.00
PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "acca.json")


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


def candidates(fixtures, now, book_names, use_books):
    start, end = week_bounds(now)
    best_per_match = []
    for _, r in fixtures.iterrows():
        ko = kickoff(r)
        if not (start <= ko < end) or ko <= now:
            continue
        use_books(r)
        best = None
        for group in fvb.SHARP_GROUPS:
            fair, ref = _fair(r, group)
            if not fair:
                continue
            for mkt, p in fair.items():
                if p < MIN_CHANCE:
                    continue
                prices = {}
                for b in fvb.SOFT_BOOKS:
                    o = fvb._num(r, b + fvb.SOFT_SUFFIX[mkt])
                    if o:
                        name = book_names.get(b, b)
                        prices[name] = max(prices.get(name, 0), o)
                if not prices:
                    continue
                book, odds = max(prices.items(), key=lambda kv: kv[1])
                if not (MIN_ODDS <= odds <= MAX_ODDS):
                    continue
                edge = p * odds - 1
                score = edge * 100 + (p * 100 - 55) * 0.2
                if best is None or score > best["rank"]:
                    best = {
                        "date": ko.date().isoformat(), "time": ko.strftime("%H:%M"),
                        "kickoff": ko.isoformat(), "div": r["Div"], "league": fvb.LEAGUES.get(r["Div"], r["Div"]),
                        "home": r["HomeTeam"], "away": r["AwayTeam"], "market": mkt, "bet": fvb.LABEL[mkt],
                        "chance": round(p * 100, 1), "fair_odds": round(1 / p, 2),
                        "best_odds": round(odds, 2), "best_book": book, "edge_pct": round(edge * 100, 1),
                        "prices": {k: round(v, 2) for k, v in prices.items()},
                        "based_on": ref, "rank": score,
                    }
        if best:
            best_per_match.append(best)
    best_per_match.sort(key=lambda c: -c["rank"])
    return best_per_match


def choose_bookmaker(legs):
    books = set.intersection(*(set(l["prices"]) for l in legs)) if legs else set()
    if not books:
        return None, None
    totals = {b: 1.0 for b in books}
    for l in legs:
        for b in books:
            totals[b] *= l["prices"][b]
    book = max(totals, key=totals.get)
    return book, totals[book]


def summarise(acca):
    legs = acca["legs"]
    chance = 1.0
    for l in legs:
        chance *= l["chance"] / 100
    book = acca.get("bookmaker")
    if book:
        total = 1.0
        for l in legs:
            total *= l["prices"][book]
    else:
        total = 1.0
        for l in legs:
            total *= l["best_odds"]
    acca["total_odds"] = round(total, 2)
    acca["chance_pct"] = round(chance * 100, 1)
    acca["edge_pct"] = round((chance * total - 1) * 100, 1)
    settled = [l.get("result") for l in legs]
    if "lost" in settled:
        acca["status"] = "lost"
    elif len(legs) == LEGS and all(s == "won" for s in settled):
        acca["status"] = "won"
    elif len(legs) < LEGS:
        acca["status"] = "building"
    else:
        acca["status"] = "open"
    return acca


def settle(acca, now, offline=False):
    season = fvb.current_season_code(now.date())
    cache = {}
    for l in acca["legs"]:
        if l.get("result") or datetime.fromisoformat(l["kickoff"]) + timedelta(hours=2) > now:
            continue
        if l["div"] not in cache:
            try:
                cache[l["div"]] = fvb.load_season(l["div"], season, offline)
            except Exception:
                cache[l["div"]] = pd.DataFrame()
        df = cache[l["div"]]
        if df is None or df.empty:
            continue
        leg_row = {"Div": l["div"], "Date": pd.Timestamp(l["date"]), "HomeTeam": l["home"], "AwayTeam": l["away"]}
        for _, r in df.iterrows():
            if odds_api.same_match(leg_row, {"Div": l["div"], "Date": r["Date"],
                                             "HomeTeam": r["HomeTeam"], "AwayTeam": r["AwayTeam"]}):
                hg, ag = int(r["FTHG"]), int(r["FTAG"])
                won = {"H": hg > ag, "D": hg == ag, "A": hg < ag,
                       "O2.5": hg + ag > 2, "U2.5": hg + ag < 3}[l["market"]]
                l["score"] = f"{hg}-{ag}"
                l["result"] = "won" if won else "lost"
                break
    return acca


def update(fixtures, book_names, use_books, now=None, offline=False, path=PATH):
    now = now or datetime.now(UK)
    start, _ = week_bounds(now)
    week = start.date().isoformat()
    try:
        with open(path) as f:
            acca = json.load(f)
    except (OSError, ValueError):
        acca = None

    if not acca or acca.get("week_start") != week or len(acca.get("legs", [])) < LEGS:
        keep = acca["legs"] if acca and acca.get("week_start") == week else []
        # legs already in a part-built acca stay; fill the rest from the best candidates
        have = {(l["home"], l["away"]) for l in keep}
        cands = [c for c in candidates(fixtures, now, book_names, use_books) if (c["home"], c["away"]) not in have]
        legs = keep + cands[: LEGS - len(keep)]
        book, _ = choose_bookmaker(legs)
        acca = {"week_start": week, "week_end": (start + timedelta(days=6)).date().isoformat(),
                "created_at": now.isoformat(timespec="minutes"), "legs": legs, "bookmaker": book}
        for l in acca["legs"]:
            l.pop("rank", None)
    acca["legs"].sort(key=lambda l: l["kickoff"])
    acca = settle(acca, now, offline)
    acca = summarise(acca)
    acca["updated_at"] = now.isoformat(timespec="minutes")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(acca, f, indent=1)
    return acca
