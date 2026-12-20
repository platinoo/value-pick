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
from datetime import date, datetime, timezone

import pandas as pd

import football_value_bets as fvb

BOOK_NAMES = {
    "B365": "Bet365", "BW": "Bet&Win", "IW": "Interwetten", "WH": "William Hill",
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


def build(fixtures, edge, use_max, today):
    fixtures = fixtures[fixtures["Date"] >= pd.Timestamp(today) - pd.Timedelta(days=1)]
    picks = []
    for _, r in fixtures.iterrows():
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
            })
    picks.sort(key=lambda p: (p["date"], p["time"] or "", -p["edge_pct"]))
    matches = []
    for _, r in fixtures.iterrows():
        markets, refs = [], set()
        for group in fvb.SHARP_GROUPS:
            ref, fair = fvb.sharp_source(r, group)
            if not fair:
                continue
            refs.add(ref)
            for mkt, p in fair.items():
                o, book = fvb.best_soft_price(r, mkt, use_max)
                markets.append({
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
            "vs": ", ".join(sorted(refs)) or None, "markets": markets,
        })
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
    ap.add_argument("--out", default=OUT_PATH)
    args = ap.parse_args()

    today = date.fromisoformat(args.today) if args.today else date.today()
    if args.fixtures:
        with open(args.fixtures, "rb") as f:
            fixtures = fvb.clean(fvb._read_csv_bytes(f.read()))
        fixtures = fixtures[fixtures["Div"].isin(fvb.LEAGUES)] if not fixtures.empty else fixtures
    else:
        fixtures = fvb.load_fixtures(args.offline)
    downloaded = not (fvb.DOWNLOAD_ERRORS and fixtures.empty)
    picks, checked, by_league, matches = (build(fixtures, args.edge, args.use_max, today) if not fixtures.empty
                                          else ([], 0, {name: 0 for name in fvb.LEAGUES.values()}, []))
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
    }
    if fvb.DOWNLOAD_ERRORS:
        data["errors"] = fvb.DOWNLOAD_ERRORS
        for e in fvb.DOWNLOAD_ERRORS:
            print(f"::warning::download failed: {e}")
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(data, f, indent=1)
    print(f"{len(picks)} picks from {checked} fixtures -> {args.out}")


if __name__ == "__main__":
    main()
