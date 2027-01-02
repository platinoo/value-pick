#!/usr/bin/env python3
"""
Past seasons for the Platino Picks store app: each team's record last season and the last meetings.

Source: openfootball (github.com/openfootball/football.json), public domain (CC0), so a store app may use it.
Only finished seasons are used. This season's file there is months behind, so it must not be shown as form.

  python football_history.py <football.json folder>     # makes football_history.json (once a season)
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "football_history.json")
SEASONS = ["2023-24", "2024-25", "2025-26"]
FILES = {"E0": "en.1", "E1": "en.2", "SP1": "es.1", "I1": "it.1", "D1": "de.1", "F1": "fr.1", "N1": "nl.1", "P1": "pt.1"}
# The Odds API name -> openfootball name, checked by hand where spelling alone is not enough
ALIASES = {
    "Inter Milan": "FC Internazionale Milano", "Hull City": "Hull City AFC", "Athletic Bilbao": "Athletic Club",
    "Atlético Madrid": "Club Atlético de Madrid", "Alavés": "Deportivo Alavés", "Barcelona": "FC Barcelona", "Espanyol": "RCD Espanyol de Barcelona",
    "Celta Vigo": "RC Celta de Vigo", "Real Betis": "Real Betis Balompié", "Rayo Vallecano": "Rayo Vallecano de Madrid",
    "Bayern Munich": "FC Bayern München", "1. FC Köln": "1. FC Köln", "Bayer Leverkusen": "Bayer 04 Leverkusen",
    "Borussia Monchengladbach": "Borussia Mönchengladbach", "FSV Mainz 05": "1. FSV Mainz 05", "Union Berlin": "1. FC Union Berlin",
    "Werder Bremen": "SV Werder Bremen", "Sporting Lisbon": "Sporting Clube de Portugal", "Braga": "Sporting Clube de Braga",
    "Brest": "Stade Brestois 29", "Lyon": "Olympique Lyonnais", "Marseille": "Olympique de Marseille", "Rennes": "Stade Rennais FC 1901",
    "RC Lens": "Racing Club de Lens", "Lille": "Lille OSC", "Nice": "OGC Nice", "Strasbourg": "RC Strasbourg Alsace", "Excelsior": "SBV Excelsior",
    "FC Zwolle": "PEC Zwolle", "NEC Nijmegen": "NEC", "AZ Alkmaar": "AZ", "PSV Eindhoven": "PSV", "FC Twente Enschede": "FC Twente '65", "Ajax": "AFC Ajax",
    "Benfica": "Sport Lisboa e Benfica", "Estoril": "GD Estoril Praia", "Vitória SC": "Vitória SC",
}


def ft(score):
    return score["ft"] if isinstance(score, dict) else score


def build(src):
    out = {}
    for div, name in FILES.items():
        rows = []
        for s in SEASONS:
            games = json.load(open(os.path.join(src, s, name + ".json")))["matches"]
            games = [g for g in games if g["round"].startswith("Matchday")]
            done = [g for g in games if g.get("score")]
            if len(done) < .97 * len(games):
                raise ValueError(f"{s} {name} is not complete: {len(done)} of {len(games)}")
            rows += [[s, g["date"], g["team1"], g["team2"], *ft(g["score"])] for g in done]
        out[div] = rows
    with open(DATA, "w") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    return {k: len(v) for k, v in out.items()}


def record(games, team, season):
    mine = [g for g in games if g[0] == season and team in g[2:4]]
    if len(mine) < 30:
        return None
    side = [(g[4], g[5], True) if g[2] == team else (g[5], g[4], False) for g in mine]
    at = lambda home: [sum(1 for f, a, h in side if h == home and f > a), sum(1 for x in side if x[2] == home)]
    return {"n": len(side), "w": sum(f > a for f, a, _ in side), "d": sum(f == a for f, a, _ in side), "gf": sum(f for f, _, _ in side),
            "ga": sum(a for _, a, _ in side), "ov": sum(f + a > 2 for f, a, _ in side), "bt": sum(f > 0 and a > 0 for f, a, _ in side),
            "hw": at(True), "aw": at(False)}


def attach(matches, div_of):
    """Adds m['past'] where there is something to show. Returns the names it paired, for checking."""
    import trends
    try:
        data = json.load(open(DATA))
    except OSError:
        return {}
    pairs = {}
    for div in dict.fromkeys(div_of(m) for m in matches):
        games = data.get(div, []) + (data["E1"] if div == "E0" else data["E0"] if div == "E1" else [])
        if not games:
            continue
        known = {t for g in games for t in g[2:4]}
        names = sorted({t for m in matches if div_of(m) == div for t in (m["home"], m["away"])})
        # only the names checked by hand count as aliases here, then close spelling
        keep, trends.ALIASES = trends.ALIASES, {k: v for k, v in ALIASES.items() if v in known}
        try:
            found = trends.match_names(names, sorted(known))
        finally:
            trends.ALIASES = keep
        pairs[div] = {n: found.get(n) for n in names}
        last = SEASONS[-1]
        for m in matches:
            if div_of(m) != div:
                continue
            h, a = found.get(m["home"]), found.get(m["away"])
            rh, ra = (record(games, h, last) if h else None), (record(games, a, last) if a else None)
            second = {t for g in data["E1"] if g[0] == last for t in g[2:4]}
            for r, t in ((rh, h), (ra, a)):
                if r and div == "E0" and t in second:
                    r["l"] = "Championship"
            meet = sorted((g for g in games if h and a and {g[2], g[3]} == {h, a}), key=lambda g: g[1], reverse=True)[:4]
            if rh or ra or meet:
                flip = {h: 0, a: 1}
                m["past"] = {"h": rh, "a": ra, "s": last.replace("-", "/"), "m": [[g[1], flip[g[2]], g[4], g[5]] for g in meet]}
    return pairs


if __name__ == "__main__":
    print(build(sys.argv[1]))
