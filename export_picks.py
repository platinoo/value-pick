#!/usr/bin/env python3
"""
Runs the "sharp" mode of football_value_bets.py and writes the picks to
docs/picks.json for the phone app.

  python export_picks.py                 # download fresh data
  python export_picks.py --offline       # use cached files in ./data
  python export_picks.py --fixtures some.csv   # use a local fixtures file (testing)
"""
import argparse
import json
import math
import os
from datetime import date, datetime, timedelta, timezone

import pandas as pd

import football_value_bets as fvb
import odds_api
import predict
import trends
import acca as acca_mod
import football_feed

BOOK_NAMES = {
    "B365": "Bet365", "BW": "bwin", "IW": "Interwetten", "WH": "William Hill",
    "VC": "VC Bet", "1XB": "1xBet", "BV": "BetVictor", "LB": "Ladbrokes",
    "BFD": "Betfred", "PP": "Paddy Power", "SKB": "Sky Bet",
    "Max": "Best available",
}
OUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "picks.json")


def _clean_time(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    s = str(v).strip()
    return s or None


DEFAULT_SOFT = list(fvb.SOFT_BOOKS)


def _use_books(r):
    """football-data rows use the usual bookmaker columns; Odds API rows carry their own list."""
    books = r.get("_books")
    fvb.SOFT_BOOKS = books if isinstance(books, list) else DEFAULT_SOFT


def _source(r):
    s = r.get("_source")
    return s if isinstance(s, str) else "football-data.co.uk"


def build(fixtures, edge, use_max, today):
    fixtures = fixtures[fixtures["Date"] >= pd.Timestamp(today)]
    picks = []
    for _, r in fixtures.iterrows():
        _use_books(r)
        for vb in fvb.sharp_bets(r, edge, use_max):
            picks.append({
                "date": r.Date.date().isoformat(),
                "time": _clean_time(r.get("Time")),
                "league": fvb.LEAGUES.get(r.Div, r.Div),
                "league_code": r.Div,
                "home": r.HomeTeam,
                "away": r.AwayTeam,
                "bet": fvb.LABEL[vb["market"]],
                "bookmaker": BOOK_NAMES.get(vb["book"], vb["book"]),
                "odds": round(float(vb["odds"]), 2),
                "fair_odds": round(1 / vb["fair_p"], 2),
                "edge_pct": round(vb["edge"] * 100, 1),
                "vs": vb["ref"],
                "source": _source(r),
            })
    picks.sort(key=lambda p: (p["date"], p["time"] or "", -p["edge_pct"]))
    matches = []
    for _, r in fixtures.iterrows():
        _use_books(r)
        markets, refs = [], set()
        for group in fvb.SHARP_GROUPS:
            ref, fair = fvb.sharp_source(r, group)
            if not fair:
                continue
            refs.add(ref)
            for mkt, p in fair.items():
                o, book = fvb.best_soft_price(r, mkt, use_max)
                prices = {}
                for b in fvb.SOFT_BOOKS:
                    v = fvb._num(r, b + fvb.SOFT_SUFFIX[mkt])
                    if v:
                        name = BOOK_NAMES.get(b, b)
                        prices[name] = max(prices.get(name, 0), round(v, 2))
                markets.append({
                    "prices": sorted(prices.items(), key=lambda x: -x[1])[:6],
                    "bet": fvb.LABEL[mkt],
                    "fair_odds": round(1 / p, 2),
                    "odds": round(float(o), 2) if o else None,
                    "bookmaker": BOOK_NAMES.get(book, book) if book else None,
                    "edge_pct": round((p * o - 1) * 100, 1) if o else None,
                    "value": bool(o and o <= fvb.SHARP_MAX_ODDS and p * o - 1 >= edge),
                })
        matches.append({
            "date": r.Date.date().isoformat(), "time": _clean_time(r.get("Time")),
            "league": fvb.LEAGUES.get(r.Div, r.Div), "home": r.HomeTeam, "away": r.AwayTeam,
            "vs": ", ".join(sorted(refs)) or None, "markets": markets, "source": _source(r),
            "prediction": predict.predict(r, fvb.SOFT_BOOKS),
        })
    fvb.SOFT_BOOKS = DEFAULT_SOFT
    matches.sort(key=lambda m: (m["date"], m["time"] or ""))
    by_league = {fvb.LEAGUES[d]: int((fixtures["Div"] == d).sum()) for d in fvb.LEAGUES}
    return picks, len(fixtures), by_league, matches


def main():
    ap = argparse.ArgumentParser(description="Export sharp picks for the phone app")
    ap.add_argument("--edge", type=float, default=0.02)
    ap.add_argument("--use-max", action="store_true")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--fixtures", help="local fixtures CSV instead of downloading")
    ap.add_argument("--today", help="pretend today is YYYY-MM-DD (testing)")
    ap.add_argument("--odds-api-file", help="use a saved Odds API JSON instead of calling the API (testing)")
    ap.add_argument("--acca-out", default=acca_mod.PATH)
    ap.add_argument("--now", help="pretend it's this UK time, YYYY-MM-DDTHH:MM (testing)")
    ap.add_argument("--out", default=OUT_PATH)
    args = ap.parse_args()

    today = date.fromisoformat(args.today) if args.today else date.today()
    if args.fixtures:
        with open(args.fixtures, "rb") as f:
            fixtures = fvb.clean(fvb._read_csv_bytes(f.read()))
        fixtures = fixtures[fixtures["Div"].isin(fvb.LEAGUES)] if not fixtures.empty else fixtures
    else:
        fixtures = fvb.load_fixtures(args.offline)
    fd_ok = not (fvb.DOWNLOAD_ERRORS and fixtures.empty)

    # Extra matches from The Odds API (only those football-data doesn't have yet)
    if args.odds_api_file:
        with open(args.odds_api_file) as f:
            oa = json.load(f)
    elif args.fixtures:
        oa = None
    else:
        oa = odds_api.refresh()
    extra = []
    for row in odds_api.to_rows(oa, BOOK_NAMES):
        if row["Date"].date() < today:
            continue
        if any(odds_api.same_match(row, fd) for _, fd in fixtures.iterrows()):
            continue
        extra.append(row)
    if extra:
        fixtures = pd.concat([fixtures, pd.DataFrame(extra)], ignore_index=True)
    downloaded = fd_ok or bool(extra)
    picks, checked, by_league, matches = (build(fixtures, args.edge, args.use_max, today) if not fixtures.empty
                                          else ([], 0, {name: 0 for name in fvb.LEAGUES.values()}, []))
    now = datetime.fromisoformat(args.now).replace(tzinfo=acca_mod.UK) if args.now else None
    try:
        acca = acca_mod.update(fixtures, BOOK_NAMES, _use_books, now=now,
                               offline=bool(args.offline or args.fixtures), path=args.acca_out)
    except Exception as e:
        acca = {"error": str(e)}
    fvb.SOFT_BOOKS = DEFAULT_SOFT
    try:
        unmatched = trends.attach(matches, fvb.current_season_code(today), offline=bool(args.offline or args.fixtures))
    except Exception as e:          # trends are extra: never let them stop the picks
        unmatched = {"error": [str(e)]}
    if unmatched:
        print(f"::warning::trends, not matched: {unmatched}")
    raw_cols = []
    if not args.fixtures:
        try:
            with open(os.path.join(fvb.DATA_DIR, "fixtures.csv"), "rb") as f:
                raw_cols = list(fvb._read_csv_bytes(f.read()).columns)
        except Exception:
            pass

    data = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "ok" if downloaded else "download_failed",
        "min_edge_pct": round(args.edge * 100, 1),
        "fixtures_checked": checked,
        "matches_by_league": by_league,
        "sharp_prices": [n for n, c in (("Pinnacle", "PSH"), ("Betfair Exchange", "BFEH")) if c in raw_cols],
        "picks": picks,
        "matches": matches,
        "trends_unmatched": unmatched,
        "acca": acca,
        "odds_api": ({"fetched_at": oa.get("fetched_at"), "credits_left": oa.get("credits_left"),
                      "events": len(oa.get("events", [])), "added": len(extra),
                      "errors": oa.get("errors", [])} if oa else None),
    }
    if fvb.DOWNLOAD_ERRORS:
        data["errors"] = fvb.DOWNLOAD_ERRORS
        for e in fvb.DOWNLOAD_ERRORS:
            print(f"::warning::download failed: {e}")
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(data, f, indent=1)
    if args.out == OUT_PATH and not args.fixtures:      # the store app's own feed, without any betting data
        try:
            print(f"{football_feed.write(data)} matches -> docs/football/matches.json")
        except Exception as e:
            print(f"::warning::store feed not written: {e}")
    print(f"{len(picks)} picks from {checked} fixtures -> {args.out}")


if __name__ == "__main__":
    main()
