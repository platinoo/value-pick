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
    return picks, len(fixtures)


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
        if fixtures.empty and not fvb.DOWNLOAD_ERRORS:
            fvb.DOWNLOAD_ERRORS.append("fixtures.csv downloaded but had no matches for these leagues")
            try:
                raw = open(os.path.join(fvb.DATA_DIR, "fixtures.csv"), "rb").read()
                df = fvb._read_csv_bytes(raw)
                info = f"{len(raw)} bytes, {len(df)} rows, columns {list(df.columns)[:8]}"
                if "Div" in df.columns:
                    info += f", divisions {df['Div'].value_counts().to_dict()}"
                if "Date" in df.columns and len(df):
                    info += f", dates {df['Date'].iloc[0]} .. {df['Date'].iloc[-1]}"
                fvb.DOWNLOAD_ERRORS.append(info)
                fvb.DOWNLOAD_ERRORS.append("start: " + raw[:150].decode("latin-1"))
            except Exception as e:
                fvb.DOWNLOAD_ERRORS.append(f"could not inspect fixtures.csv: {e}")

    ok = not fixtures.empty
    picks, checked = build(fixtures, args.edge, args.use_max, today) if ok else ([], 0)

    data = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "ok" if ok else "no_fixtures",
        "min_edge_pct": round(args.edge * 100, 1),
        "fixtures_checked": checked,
        "picks": picks,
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
