#!/usr/bin/env python3
"""
Feed for the Platino Picks store app (docs/football/): match predictions and form only.
No odds, bookmakers, value bets or coupons ever go into this file.

  python football_feed.py          # docs/picks.json -> docs/football/matches.json
"""
import json
import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "docs", "picks.json")
OUT = os.path.join(HERE, "docs", "football", "matches.json")
UK = ZoneInfo("Europe/London")
FORM = True     # recent results from football-data.co.uk; set to False to leave them out
WORDS = ("odds", "bookmaker", "edge", "betfair", "pinnacle", "fair", "price", "based_on")


def _side(f):
    return {"last": f["last5"], "over": f["over25"], "both": f["btts"], "wins": f["venue_wins"],
            "scored": f["scored"], "conceded": f["conceded"]}


def convert(data):
    out = []
    for m in data.get("matches", []):
        p = m.get("prediction")
        if not p or not m.get("time"):
            continue
        ko = datetime.fromisoformat(f"{m['date']}T{m['time'][:5]}").replace(tzinfo=UK).astimezone(timezone.utc)
        row = {"id": f"{m['date']}|{m['home']}|{m['away']}", "ko": ko.strftime("%Y-%m-%dT%H:%MZ"),
               "league": m["league"], "home": m["home"], "away": m["away"],
               "p": {"h": p["home"], "d": p["draw"], "a": p["away"], "over": p["over25"], "both": p["btts"],
                     "score": p["likely_score"], "hg": p["home_xg"], "ag": p["away_xg"]}}
        t = m.get("trends")
        if FORM and t:
            row["form"] = {"h": _side(t["home"]), "a": _side(t["away"]), "upto": t["upto"], "met": t["meetings"]}
        out.append(row)
    return {"made": data["generated_at"], "matches": out}


def write(data, path=OUT):
    if data.get("status") != "ok":
        return 0        # keep the last good file
    feed = convert(data)
    text = json.dumps(feed, ensure_ascii=False, separators=(",", ":"))
    low = text.lower()
    bad = [w for w in WORDS if w in low]
    if bad:
        raise ValueError(f"betting words in the store feed: {bad}")
    with open(path, "w") as f:
        f.write(text)
    return len(feed["matches"])


if __name__ == "__main__":
    with open(SRC) as f:
        print(write(json.load(f)), "matches")
