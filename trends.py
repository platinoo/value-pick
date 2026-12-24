"""
Form and trends for each match, from football-data.co.uk league results
(this season and last season): last 5 results, how often each team's last 10
games went over 2.5 goals or had both teams scoring, home/away win records,
average goals, corners and cards, and the last meetings.

These are for information. A trend is not a value bet: bookmakers see the same
results and normally price them in, so the app always shows a trend next to the
chance implied by the odds. Nothing here changes which value bets are picked.

Leagues without results files (Switzerland, Norway) simply get no trends.
"""
import re
import unicodedata
from difflib import SequenceMatcher

import pandas as pd

import football_value_bets as fvb

LAST = 10          # games used for hit rates
MIN_GAMES = 5      # fewer than this and no rate is shown
TREND_MIN = 70     # combined hit rate (%) needed to be listed as a trend

# Odds API name -> football-data.co.uk name, where they differ too much to match by spelling
ALIASES = {
    "Manchester City": "Man City", "Manchester United": "Man United", "Nottingham Forest": "Nott'm Forest",
    "Wolverhampton Wanderers": "Wolves", "Queens Park Rangers": "QPR", "West Bromwich Albion": "West Brom",
    "Sheffield Wednesday": "Sheffield Weds", "Heart of Midlothian": "Hearts",
    "Inter Milan": "Inter", "AC Milan": "Milan", "AS Roma": "Roma", "Hellas Verona": "Verona",
    "Athletic Bilbao": "Ath Bilbao", "Atlético Madrid": "Ath Madrid", "Espanyol": "Espanol",
    "Rayo Vallecano": "Vallecano", "Real Betis": "Betis", "Real Sociedad": "Sociedad", "Celta Vigo": "Celta",
    "Real Racing Club de Santander": "Santander", "Deportivo La Coruña": "La Coruna",
    "Paris Saint Germain": "Paris SG", "Saint Etienne": "St Etienne",
    "Sporting Lisbon": "Sp Lisbon", "Braga": "Sp Braga", "CF Estrela": "Estrela", "FC Porto": "Porto",
    "NEC Nijmegen": "Nijmegen", "Fortuna Sittard": "For Sittard", "ADO Den Haag": "Den Haag",
    "FC Twente Enschede": "Twente",
    "1. FC Köln": "FC Koln", "Borussia Monchengladbach": "M'gladbach", "Eintracht Frankfurt": "Ein Frankfurt",
    "Borussia Dortmund": "Dortmund", "Bayer Leverkusen": "Leverkusen", "FSV Mainz 05": "Mainz",
    "Hamburger SV": "Hamburg", "FC St. Pauli": "St Pauli",
    "Amed SK": "Amedspor", "Erzurum BB": "Erzurumspor", "Basaksehir": "Buyuksehyr", "Goztepe": "Goztep", "Gazişehir Gaziantep": "Gaziantep",
    "Torku Konyaspor": "Konyaspor", "Çaykur Rizespor": "Rizespor",
}


def _norm(name):
    s = unicodedata.normalize("NFD", str(name).replace("ı", "i").replace("İ", "I"))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"[^a-z0-9]+", " ", s.replace("f.c.", "fc"))
    s = re.sub(r"\b(fc|cf|afc|sc|ac|as|ss|ssc|sv|vfb|vfl|tsg|rc|cd|ud|sd|ca|cs|sk|jk|bc|fk|1)\b", " ", s)
    return " ".join(s.split())


def match_names(names, known):
    """Pair each fixture team with a results team. Each results team is used once, so
    'Manchester City' can never end up with United's numbers. Unsure = left out."""
    out, free = {}, set(known)

    def take(n, k):
        out[n] = k
        free.discard(k)

    for n in names:
        if n in free:
            take(n, n)
    for n in names:
        if n not in out and ALIASES.get(n) in free:
            take(n, ALIASES[n])
    by_norm = {_norm(k): k for k in free}
    for n in names:
        k = by_norm.get(_norm(n))
        if n not in out and k in free:
            take(n, k)
    pairs = []
    for n in names:
        if n in out:
            continue
        a = _norm(n)
        for k in free:
            b = _norm(k)
            if not a or not b:
                continue
            whole = set(b.split()) <= set(a.split()) or set(a.split()) <= set(b.split())
            pairs.append((1.0 if whole else SequenceMatcher(None, a, b).ratio(), n, k))
    for score, n, k in sorted(pairs, reverse=True):
        if score >= 0.8 and n not in out and k in free:
            take(n, k)
    return out


def _games(df, team):
    """A team's games, newest first, seen from its own side."""
    rows = []
    for r in df[(df["HomeTeam"] == team) | (df["AwayTeam"] == team)].to_dict("records"):
        home = r["HomeTeam"] == team
        us, them = ("H", "A") if home else ("A", "H")

        def num(col):
            v = pd.to_numeric(r.get(col), errors="coerce")
            return None if pd.isna(v) else float(v)

        yellow, red = num(us + "Y"), num(us + "R")
        rows.append({
            "date": r["Date"], "home": home, "opp": r["AwayTeam"] if home else r["HomeTeam"],
            "gf": int(r["FT" + us + "G"]), "ga": int(r["FT" + them + "G"]), "corners": num(us + "C"),
            "cards": None if yellow is None else yellow + (red or 0),
        })
    rows.sort(key=lambda g: g["date"], reverse=True)
    return rows


def _hits(games, test):
    games = games[:LAST]
    return [sum(1 for g in games if test(g)), len(games)] if len(games) >= MIN_GAMES else None


def _avg(games, key):
    v = [g[key] for g in games[:LAST] if g[key] is not None]
    return round(sum(v) / len(v), 1) if len(v) >= MIN_GAMES else None


def over(g):
    return g["gf"] + g["ga"] > 2


def btts(g):
    return g["gf"] > 0 and g["ga"] > 0


def won(g):
    return g["gf"] > g["ga"]


def lost(g):
    return g["gf"] < g["ga"]


def team_form(games, home):
    venue = [g for g in games if g["home"] == home]
    return {
        # newest first: result, score from this team's side, opponent, home or away
        "last5": [["W" if won(g) else "L" if lost(g) else "D", f"{g['gf']}-{g['ga']}", g["opp"],
                   "H" if g["home"] else "A"] for g in games[:5]],
        "over25": _hits(games, over), "btts": _hits(games, btts),
        "venue_wins": _hits(venue, won), "venue_losses": _hits(venue, lost),
        "scored": _avg(games, "gf"), "conceded": _avg(games, "ga"),
        "corners": _avg(games, "corners"), "cards": _avg(games, "cards"),
    }


def find_trends(h, a):
    """Bets where both teams' records point the same way at least TREND_MIN % of the time."""
    out = []

    def add(bet, x, y, flip=False):
        if not x or not y:
            return
        if flip:
            x, y = [x[1] - x[0], x[1]], [y[1] - y[0], y[1]]
        rate = 100 * (x[0] + y[0]) / (x[1] + y[1])
        # both teams have to show it, so one extreme team can't carry the other
        if rate >= TREND_MIN and min(x[0] / x[1], y[0] / y[1]) >= 0.6:
            out.append({"bet": bet, "home": x, "away": y, "rate": round(rate)})

    add("Over 2.5 goals", h["over25"], a["over25"])
    add("Under 2.5 goals", h["over25"], a["over25"], True)
    add("BTTS yes", h["btts"], a["btts"])
    add("BTTS no", h["btts"], a["btts"], True)
    add("Home win", h["venue_wins"], a["venue_losses"])
    add("Away win", h["venue_losses"], a["venue_wins"])
    return sorted(out, key=lambda t: -t["rate"])


def attach(matches, season, offline=False):
    """Adds m['trends'] to every match it can. Returns the teams it couldn't match, per league."""
    divs = {name: d for d, name in fvb.LEAGUES.items() if d in fvb.FD_LEAGUES}
    unmatched = {}
    for league in dict.fromkeys(m["league"] for m in matches):
        div = divs.get(league)
        if not div:
            continue
        df = fvb.load_results(div, season, offline)
        if df.empty:
            continue
        mine = [m for m in matches if m["league"] == league]
        names = sorted({t for m in mine for t in (m["home"], m["away"])})
        # match against this season's teams first; last season only until this one has started
        start = pd.Timestamp(2000 + int(season[:2]), 7, 1)
        now = df[df["Date"] >= start]
        base = now if len(now) >= 20 else df
        found = match_names(names, sorted(set(base["HomeTeam"]) | set(base["AwayTeam"])))
        missing = [n for n in names if n not in found]
        if missing:
            left = set(base["HomeTeam"]) | set(base["AwayTeam"])
            unmatched[league] = {"teams": missing, "results_names_left": sorted(left - set(found.values()))}
        games = {t: _games(df, t) for t in set(found.values())}
        upto = df["Date"].max().date().isoformat()
        for m in mine:
            th, ta = found.get(m["home"]), found.get(m["away"])
            if not th or not ta or min(len(games[th]), len(games[ta])) < MIN_GAMES:
                continue
            h, a = team_form(games[th], True), team_form(games[ta], False)
            meets = [g for g in games[th] if g["opp"] == ta][:3]
            m["trends"] = {
                "home": h, "away": a, "list": find_trends(h, a), "upto": upto,
                # home side first, as each meeting was played
                "meetings": [[g["date"].date().isoformat(), th if g["home"] else ta,
                              f"{g['gf']}-{g['ga']}" if g["home"] else f"{g['ga']}-{g['gf']}",
                              ta if g["home"] else th] for g in meets],
            }
    return unmatched
