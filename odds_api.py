"""
Extra fixtures and odds from The Odds API (the-odds-api.com), so matches show up
days before football-data.co.uk posts them.

The free plan has 500 credits a month and each league costs 2 credits per update
(match result + over/under), so with 12 leagues this calls the API every 40 hours. The last
result is saved in docs/odds_api.json and reused in between. That file is kept in the private
cache of the GitHub job, never in the public repo: their terms do not allow passing raw data on.

Needs the ODDS_API_KEY environment variable (a GitHub Actions secret). Without it,
this does nothing and the app just uses football-data.co.uk.
"""
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from zoneinfo import ZoneInfo

SPORT_KEYS = {
    "E0": "soccer_epl",
    "SP1": "soccer_spain_la_liga",
    "I1": "soccer_italy_serie_a",
    "D1": "soccer_germany_bundesliga",
    "F1": "soccer_france_ligue_one",
    "SC0": "soccer_spl",
    "T1": "soccer_turkey_super_league",
    "E1": "soccer_efl_champ",
    "N1": "soccer_netherlands_eredivisie",
    "P1": "soccer_portugal_primeira_liga",
    "SWZ": "soccer_switzerland_superleague",
    "NOR": "soccer_norway_eliteserien",
}
SHARP_KEY = "betfair_ex_uk"
EXCHANGES = {"betfair_ex_uk", "betfair_ex_eu", "matchbook", "smarkets"}
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "odds_api.json")
# 12 leagues x 2 credits = 24 per update; every 40 hours (about 18 calls) keeps it under 500 a month
MIN_HOURS_BETWEEN_CALLS = 40
KEEP_CREDITS = 25
UK = ZoneInfo("Europe/London")


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "platino-pick"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r), r.headers.get("x-requests-remaining")


def _fetch(key, divs):
    events, errors, left = [], [], None
    for div in divs:
        sport = SPORT_KEYS[div]
        q = urllib.parse.urlencode({"apiKey": key, "regions": "uk", "markets": "h2h,totals",
                                    "oddsFormat": "decimal"})
        try:
            got, left = _get(f"https://api.the-odds-api.com/v4/sports/{sport}/odds?{q}")
            for ev in got:
                ev["div"] = div
            events.extend(got)
        except Exception as e:
            # never save the key in error messages
            errors.append(f"{sport}: {str(e).replace(key, '***')}")
    return events, errors, left


def _save(data):
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE, "w") as f:
        json.dump(data, f)


def refresh(force=False):
    """Call the API if the saved copy is old enough and a key is set. Returns the saved data.
    Leagues added since the last call are fetched straight away on their own."""
    data = load()
    key = os.environ.get("ODDS_API_KEY", "").strip()
    if not key:
        return data
    left = int(float(data["credits_left"])) if data and data.get("credits_left") is not None else None
    if left is not None and left < KEEP_CREDITS and not force:
        return data
    due = force or not data or (datetime.now(timezone.utc) - datetime.fromisoformat(data["fetched_at"])
                                >= timedelta(hours=MIN_HOURS_BETWEEN_CALLS))
    if due:
        events, errors, left = _fetch(key, list(SPORT_KEYS))
        data = {"fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "credits_left": left, "errors": errors, "leagues": list(SPORT_KEYS), "events": events}
        _save(data)
        return data
    have = set(data.get("leagues") or {ev["div"] for ev in data.get("events", [])})
    missing = [d for d in SPORT_KEYS if d not in have]
    if missing:
        events, errors, left = _fetch(key, missing)
        data["events"] = [ev for ev in data["events"] if ev["div"] not in missing] + events
        data["errors"] = data.get("errors", []) + errors
        data["leagues"] = sorted(have | set(missing))
        if left is not None:
            data["credits_left"] = left
        _save(data)
    return data


def load():
    try:
        with open(CACHE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _odds(bm, market, name, point=None):
    for m in bm.get("markets", []):
        if m["key"] != market:
            continue
        for o in m["outcomes"]:
            if o["name"] == name and (point is None or o.get("point") == point):
                return float(o["price"])
    return None


def to_rows(data, book_names):
    """Turn saved events into rows shaped like football-data fixture rows, so the same
    sharp_bets() code can analyse them."""
    rows = []
    for ev in (data or {}).get("events", []):
        books = {b["key"]: b for b in ev.get("bookmakers", [])}
        kick = datetime.fromisoformat(ev["commence_time"].replace("Z", "+00:00")).astimezone(UK)
        row = {"Div": ev["div"], "Date": kick.replace(tzinfo=None), "Time": kick.strftime("%H:%M"),
               "HomeTeam": ev["home_team"], "AwayTeam": ev["away_team"], "_source": "The Odds API"}
        cols = []
        for key, bm in books.items():
            prefix = "BFE" if key == SHARP_KEY else None
            if prefix is None:
                if key in EXCHANGES:
                    continue
                prefix = "OA_" + key
                book_names[prefix] = re.sub(r"\s*\((UK|EU)\)$", "", bm.get("title", key))
                cols.append(prefix)
            row[prefix + "H"] = _odds(bm, "h2h", ev["home_team"])
            row[prefix + "D"] = _odds(bm, "h2h", "Draw")
            row[prefix + "A"] = _odds(bm, "h2h", ev["away_team"])
            row[prefix + ">2.5"] = _odds(bm, "totals", "Over", 2.5)
            row[prefix + "<2.5"] = _odds(bm, "totals", "Under", 2.5)
        row["_books"] = cols
        rows.append(row)
    return rows


def _norm(name):
    name = name.lower()
    name = re.sub(r"\b(fc|cf|afc|sc|ac|as|ss|ssc|sv|vfb|vfl|tsg|rc|rcd|cd|ud|sd|ca|fk|sk|1\.)\b", " ", name)
    return re.sub(r"[^a-z0-9]+", " ", name).strip()


def _similar(a, b):
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return 0.0
    if a in b or b in a:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def same_match(row, fd_row):
    """True if an Odds API row and a football-data fixture are the same game."""
    if row["Div"] != fd_row["Div"]:
        return False
    if abs((row["Date"].date() - fd_row["Date"].date()).days) > 1:
        return False
    h, a = _similar(row["HomeTeam"], fd_row["HomeTeam"]), _similar(row["AwayTeam"], fd_row["AwayTeam"])
    return (h + a) / 2 >= 0.6 and min(h, a) >= 0.45
