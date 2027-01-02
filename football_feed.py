#!/usr/bin/env python3
"""
Feed for the Platino Picks store app (docs/football/): match predictions only.

Everything comes from The Odds API (its terms allow use in mobile apps) and our own goals
model. football-data.co.uk is NOT used here: it only allows personal and academic use.
Past seasons come from openfootball (public domain). No odds, bookmakers, value bets or coupons ever go into this file.

  python football_feed.py          # docs/odds_api.json -> docs/football/matches.json
"""
import json
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import football_history
import football_value_bets as fvb
import odds_api
import predict

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "football", "matches.json")
UK = ZoneInfo("Europe/London")
WORDS = ("odds", "bookmaker", "edge", "betfair", "pinnacle", "price", "based_on", "football-data")


def convert(oa, now=None):
    now = now or datetime.now(timezone.utc)
    out, before = [], fvb.SOFT_BOOKS
    try:
        for r in odds_api.to_rows(oa, {}):
            if not r.get("Time"):
                continue
            ko = datetime.fromisoformat(f"{r['Date'].date()}T{str(r['Time'])[:5]}").replace(tzinfo=UK).astimezone(timezone.utc)
            if ko < now - timedelta(hours=3):
                continue
            fvb.SOFT_BOOKS = r["_books"]
            p = predict.predict(r, r["_books"])
            if not p:
                continue
            # from the rounded goals, so it always tops the score list the app works out
            score = "%d-%d" % predict.outcome_probs(p["home_xg"], p["away_xg"])["score"]
            out.append({"id": f"{r['Div']}|{r['HomeTeam']}|{r['AwayTeam']}", "ko": ko.strftime("%Y-%m-%dT%H:%MZ"),
                        "league": fvb.LEAGUES.get(r["Div"], r["Div"]), "home": r["HomeTeam"], "away": r["AwayTeam"],
                        "p": {"h": p["home"], "d": p["draw"], "a": p["away"], "over": p["over25"], "both": p["btts"],
                              "score": score, "hg": p["home_xg"], "ag": p["away_xg"]}})
    finally:
        fvb.SOFT_BOOKS = before
    out.sort(key=lambda m: (m["ko"], m["home"]))
    football_history.attach(out, lambda m: m["id"].split("|")[0])
    return {"made": oa["fetched_at"], "matches": out}


def write(path=OUT):
    oa = odds_api.load()
    if not oa or not oa.get("events"):
        return 0        # keep the last good file
    feed = convert(oa)
    text = json.dumps(feed, ensure_ascii=False, separators=(",", ":"))
    bad = [w for w in WORDS if w in text.lower()]
    if bad:
        raise ValueError(f"words that must not be in the store feed: {bad}")
    with open(path, "w") as f:
        f.write(text)
    return len(feed["matches"])


if __name__ == "__main__":
    print(write(), "matches")
