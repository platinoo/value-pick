#!/usr/bin/env python3
"""
Would betting on the app's trends have made money? Walk-forward test, 1 unit flat stakes.

Every match is judged only on games played before that day, with the same rules as the
Trends tab (trends.team_form / find_trends). Odds are football-data.co.uk's pre-match
average and best price. Both-teams-to-score odds aren't in the data, so for that market
only the hit rate is compared with the chance worked out from the match odds.

  python backtest_trends.py --seasons 2122 2223 2324 2425 2526 2627
"""
import argparse
from collections import defaultdict

import numpy as np
import pandas as pd

import football_value_bets as fvb
import predict
import trends

CODE = {"Home win": "H", "Away win": "A", "Over 2.5 goals": "O2.5", "Under 2.5 goals": "U2.5"}
COL = {"H": "H", "D": "D", "A": "A", "O2.5": ">2.5", "U2.5": "<2.5"}
GROUP = {"H": "HDA", "A": "HDA", "O2.5": "OU", "U2.5": "OU"}
MEMBERS = {"HDA": ("H", "D", "A"), "OU": ("O2.5", "U2.5")}


def fair(r, m):
    o = {k: fvb._num(r, "Avg" + COL[k]) for k in MEMBERS[GROUP[m]]}
    if any(v is None for v in o.values()):
        return None
    return (1 / o[m]) / sum(1 / v for v in o.values())


def result(r, bet):
    h, a = r["FTHG"], r["FTAG"]
    return {"Home win": h > a, "Away win": h < a, "Over 2.5 goals": h + a > 2, "Under 2.5 goals": h + a < 3,
            "BTTS yes": h > 0 and a > 0, "BTTS no": not (h > 0 and a > 0)}[bet]


def run(div, season, seen, offline):
    prev = fvb.load_season(div, fvb.previous_season_code(season), offline)
    this = fvb.load_season(div, season, offline)
    if this.empty:
        return
    df = pd.concat([prev, this], ignore_index=True)
    games = {t: trends._games(df, t) for t in set(this["HomeTeam"]) | set(this["AwayTeam"])}
    for r in this.sort_values("Date").to_dict("records"):
        row = pd.Series(r)
        h, a = ([g for g in games[r[k]] if g["date"] < r["Date"]] for k in ("HomeTeam", "AwayTeam"))
        if min(len(h), len(a)) < trends.MIN_GAMES:
            continue
        found = {t["bet"]: t["rate"] for t in trends.find_trends(trends.team_form(h, True), trends.team_form(a, False))}
        base = {"season": season, "div": div}
        value = {v["market"]: v for v in fvb.sharp_bets(row, 0.02)}
        for bet, m in CODE.items():
            p, avg, mx = fair(row, m), fvb._num(row, "Avg" + COL[m]), fvb._num(row, "Max" + COL[m])
            if p is None or avg is None:
                continue
            won = result(r, bet)
            v = value.get(m)
            seen.append({**base, "bet": bet, "rate": found.get(bet), "p": p, "won": won,
                         "avg": avg * won - 1, "max": mx * won - 1 if mx else np.nan,
                         "value": v["odds"] * won - 1 if v else np.nan})
        bt = {b: x for b, x in found.items() if b.startswith("BTTS")}
        if bt:
            pr = predict.predict(row, ["Avg"])
            for bet, rate in bt.items():
                if pr:
                    p = pr["btts"] / 100 if bet == "BTTS yes" else 1 - pr["btts"] / 100
                    seen.append({**base, "bet": bet, "rate": rate, "p": p, "won": result(r, bet),
                                 "avg": np.nan, "max": np.nan, "value": np.nan})


def line(name, d):
    n = len(d)
    if not n:
        return f"{name:26s} none"
    s = f"{name:26s} n {n:6d}  trend {d.rate.mean():5.1f}%  odds said {100 * d.p.mean():5.1f}%  happened {100 * d.won.mean():5.1f}%"
    for c in ("avg", "max"):
        x = d[c].dropna()
        if len(x):
            s += f"  | {c} odds {x.sum():+8.1f}u {100 * x.mean():+5.1f}% (±{196 * x.std() / len(x) ** .5:.1f})"
    return s


def report(d):
    t = d[d.rate.notna()]
    priced = t[t.avg.notna()]
    print("matches x markets:", len(d), "| seasons", sorted(d.season.unique()), "| leagues", sorted(d["div"].unique()))
    print("\nTREND BETS"); print(line("All priced trends", priced))
    for b in sorted(t.bet.unique()): print(line(b, t[t.bet == b]))
    print("\nSAME MARKETS, EVERY MATCH (no trend needed)")
    e = d[d.avg.notna()]
    for b in CODE: print(line(b, e[e.bet == b]))
    print("\nBY TREND STRENGTH")
    for lo, hi in ((70, 75), (75, 80), (80, 85), (85, 101)): print(line(f"{lo}-{min(hi, 100)}%", priced[(priced.rate >= lo) & (priced.rate < hi)]))
    print("\nBY SEASON")
    for s in sorted(d.season.unique()): print(line(s, priced[priced.season == s]))
    print("\nBY LEAGUE")
    for s in sorted(d["div"].unique()): print(line(fvb.LEAGUES[s], priced[priced["div"] == s]))
    print("\nTREND FAR ABOVE THE ODDS (15+ points)")
    print(line("gap 15+", priced[priced.rate - 100 * priced.p >= 15]))
    print("\nVALUE BETS (2%+ over the sharp price), with and without a trend")
    v = d[d.value.notna()]
    for name, x in (("value + trend", v[v.rate.notna()]), ("value, no trend", v[v.rate.isna()]), ("all value", v)):
        if len(x):
            print(f"{name:26s} n {len(x):6d}  {x.value.sum():+8.1f}u {100 * x.value.mean():+5.1f}% (±{196 * x.value.std() / len(x) ** .5:.1f})")
        else:
            print(name, "none")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seasons", nargs="+", default=["2122", "2223", "2324", "2425", "2526", "2627"])
    ap.add_argument("--leagues", nargs="+", default=sorted(fvb.FD_LEAGUES))
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    seen = []
    for s in a.seasons:
        for div in a.leagues:
            run(div, s, seen, a.offline)
    report(pd.DataFrame(seen))
    print("\ndownload errors:", fvb.DOWNLOAD_ERRORS or "none")


if __name__ == "__main__":
    main()
