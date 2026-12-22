#!/usr/bin/env python3
"""
Football value-bet finder for 10 leagues:
  Premier League (E0), La Liga (SP1), Serie A (I1), Bundesliga (D1),
  Ligue 1 (F1), Scottish Premiership (SC0), Turkish Super Lig (T1),
  Championship (E1), Eredivisie (N1), Primeira Liga (P1),
  Swiss Super League (SWZ) and Eliteserien (NOR), odds from The Odds API only

How it works
  1. Downloads results + bookmaker odds from football-data.co.uk
     (this season and last season), plus the upcoming fixtures file.
  2. Fits a Poisson goals model per league: every team gets an attack and a
     defence rating, plus a home advantage. Recent matches count more.
  3. Turns each upcoming match into probabilities for Home/Draw/Away,
     Over/Under 2.5 goals and Both Teams To Score.
  4. Compares them with the bookmaker odds and lists bets where the model's
     probability is clearly higher than the odds imply ("value").

Commands
  python football_value_bets.py picks        # suggestions for upcoming fixtures
  python football_value_bets.py backtest     # how the rules would have done this season
  python football_value_bets.py sharp        # bets where a bookie beats the sharp fair price
                                             # (Pinnacle, or Betfair Exchange when Pinnacle is missing)
  python football_value_bets.py sharpbacktest --seasons 2324 2425 2526 2627
  Options: --leagues E0 SP1 T1   --edge 0.05   --offline   --season 2627   --use-max

Needs: Python 3.9+, pandas, numpy, scipy   (pip install pandas numpy scipy)

Honest warning: bookmaker odds already include a margin and are hard to beat.
Run the backtest and paper-trade before staking real money.
"""
import argparse
import io
import os
import sys
import urllib.request
from datetime import date

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import poisson

LEAGUES = {
    "E0": "Premier League",
    "SP1": "La Liga",
    "I1": "Serie A",
    "D1": "Bundesliga",
    "F1": "Ligue 1",
    "SC0": "Scottish Premiership",
    "T1": "Turkish Super Lig",
    "E1": "Championship",
    "N1": "Eredivisie",
    "P1": "Primeira Liga",
    "SWZ": "Swiss Super League",     # odds from The Odds API only
    "NOR": "Eliteserien",            # odds from The Odds API only
}
# leagues football-data.co.uk has season results files for (the others come from The Odds API)
FD_LEAGUES = {"E0", "SP1", "I1", "D1", "F1", "SC0", "T1", "E1", "N1", "P1"}
BASE = "https://www.football-data.co.uk"
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
HALF_LIFE_DAYS = 180      # a match 180 days old counts half as much
MAX_GOALS = 10
MIN_PROB = 0.20           # ignore long shots the model can't judge well
MAX_ODDS = 6.0


# ---------------------------------------------------------------- data
def current_season_code(today=None):
    today = today or date.today()
    start = today.year if today.month >= 7 else today.year - 1
    return f"{start % 100:02d}{(start + 1) % 100:02d}"


def previous_season_code(code):
    a = int(code[:2]) - 1
    return f"{a % 100:02d}{(a + 1) % 100:02d}"


def _read_csv_bytes(raw):
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return pd.read_csv(io.BytesIO(raw), encoding=enc, on_bad_lines="skip")
        except UnicodeDecodeError:
            continue
    raise ValueError("Could not decode CSV")


DOWNLOAD_ERRORS = []


def fetch(url, filename, offline=False):
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, filename)
    if not offline:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
            with open(path, "wb") as f:
                f.write(raw)
        except Exception as e:
            DOWNLOAD_ERRORS.append(f"{url}: {e}")
            print(f"  ! download failed for {url}: {e}", file=sys.stderr)
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return _read_csv_bytes(f.read())


def clean(df):
    if df is None or df.empty:
        return pd.DataFrame()
    df = df.dropna(subset=["HomeTeam", "AwayTeam"]).copy()
    df["Date"] = pd.to_datetime(df["Date"], dayfirst=True, format="mixed", errors="coerce")
    df = df.dropna(subset=["Date"])
    df["HomeTeam"] = df["HomeTeam"].astype(str).str.strip()
    df["AwayTeam"] = df["AwayTeam"].astype(str).str.strip()
    return df


def load_results(div, season, offline):
    frames = []
    for s in (previous_season_code(season), season):
        df = fetch(f"{BASE}/mmz4281/{s}/{div}.csv", f"{s}_{div}.csv", offline)
        df = clean(df)
        if not df.empty:
            frames.append(df)
    if not frames:
        return pd.DataFrame()
    df = pd.concat(frames, ignore_index=True)
    df = df.dropna(subset=["FTHG", "FTAG"])
    df["FTHG"] = df["FTHG"].astype(int)
    df["FTAG"] = df["FTAG"].astype(int)
    return df.sort_values("Date").reset_index(drop=True)


def load_fixtures(offline):
    df = clean(fetch(f"{BASE}/fixtures.csv", "fixtures.csv", offline))
    if df.empty:
        return df
    return df[df["Div"].isin(LEAGUES)].reset_index(drop=True)


# ---------------------------------------------------------------- model
class PoissonModel:
    def __init__(self, half_life=HALF_LIFE_DAYS, reg=0.05):
        self.half_life = half_life
        self.reg = reg

    def fit(self, df, as_of):
        df = df[df["Date"] < as_of]
        teams = sorted(set(df["HomeTeam"]) | set(df["AwayTeam"]))
        self.teams = {t: i for i, t in enumerate(teams)}
        n = len(teams)
        h = df["HomeTeam"].map(self.teams).to_numpy()
        a = df["AwayTeam"].map(self.teams).to_numpy()
        hg = df["FTHG"].to_numpy(float)
        ag = df["FTAG"].to_numpy(float)
        age = (pd.Timestamp(as_of) - df["Date"]).dt.days.to_numpy(float)
        w = 0.5 ** (age / self.half_life)
        reg = self.reg

        def nll(p):
            mu, home = p[0], p[1]
            att, dfn = p[2:2 + n], p[2 + n:]
            ll_h = mu + home + att[h] - dfn[a]
            ll_a = mu + att[a] - dfn[h]
            lh, la = np.exp(ll_h), np.exp(ll_a)
            f = np.sum(w * (lh - hg * ll_h)) + np.sum(w * (la - ag * ll_a))
            f += reg * (att @ att + dfn @ dfn)
            rh, ra = w * (lh - hg), w * (la - ag)
            g = np.zeros_like(p)
            g[0] = rh.sum() + ra.sum()
            g[1] = rh.sum()
            g_att = np.bincount(h, rh, n) + np.bincount(a, ra, n)
            g_def = -np.bincount(a, rh, n) - np.bincount(h, ra, n)
            g[2:2 + n] = g_att + 2 * reg * att
            g[2 + n:] = g_def + 2 * reg * dfn
            return f, g

        p0 = np.zeros(2 + 2 * n)
        p0[0] = np.log(max(np.average(np.r_[hg, ag], weights=np.r_[w, w]), 0.1))
        res = minimize(nll, p0, jac=True, method="L-BFGS-B")
        self.mu, self.home = res.x[0], res.x[1]
        self.att, self.dfn = res.x[2:2 + n], res.x[2 + n:]
        self.games = pd.concat([df["HomeTeam"], df["AwayTeam"]]).value_counts()
        return self

    def knows(self, team, min_games=5):
        return team in self.teams and self.games.get(team, 0) >= min_games

    def predict(self, home, away):
        i, j = self.teams[home], self.teams[away]
        lh = np.exp(self.mu + self.home + self.att[i] - self.dfn[j])
        la = np.exp(self.mu + self.att[j] - self.dfn[i])
        g = np.arange(MAX_GOALS + 1)
        m = np.outer(poisson.pmf(g, lh), poisson.pmf(g, la))
        m /= m.sum()
        tot = g[:, None] + g[None, :]
        return {
            "xG_home": lh, "xG_away": la,
            "H": np.tril(m, -1).sum(), "D": np.trace(m), "A": np.triu(m, 1).sum(),
            "O2.5": m[tot > 2].sum(), "U2.5": m[tot <= 2].sum(),
            "BTTS_yes": m[1:, 1:].sum(), "BTTS_no": 1 - m[1:, 1:].sum(),
        }


# ---------------------------------------------------------------- odds
MARKET_COLS = {
    # market: (preferred bookmaker column, fallbacks...)
    "H": ["B365H", "AvgH", "BbAvH"],
    "D": ["B365D", "AvgD", "BbAvD"],
    "A": ["B365A", "AvgA", "BbAvA"],
    "O2.5": ["B365>2.5", "Avg>2.5", "BbAv>2.5"],
    "U2.5": ["B365<2.5", "Avg<2.5", "BbAv<2.5"],
}
LABEL = {"H": "Home win", "D": "Draw", "A": "Away win",
         "O2.5": "Over 2.5 goals", "U2.5": "Under 2.5 goals"}


def odds_for(row, market):
    for c in MARKET_COLS[market]:
        v = row.get(c)
        if v is not None and pd.notna(v):
            try:
                v = float(v)
            except ValueError:
                continue
            if v > 1.0:
                return v
    return None


def value_bets(row, probs, edge_min):
    out = []
    for mkt in MARKET_COLS:
        o = odds_for(row, mkt)
        if o is None:
            continue
        p = probs[mkt]
        edge = p * o - 1
        if edge >= edge_min and p >= MIN_PROB and o <= MAX_ODDS:
            kelly = (p * o - 1) / (o - 1)
            out.append({"market": mkt, "odds": o, "model_p": p,
                        "implied_p": 1 / o, "edge": edge,
                        "stake_pct": min(0.25 * kelly, 0.02) * 100})
    return out


# ---------------------------------------------------------------- commands
def cmd_picks(args):
    fixtures = load_fixtures(args.offline)
    if fixtures.empty:
        print("No fixtures file available (download failed and nothing cached).")
        return
    today = pd.Timestamp(date.today())
    fixtures = fixtures[fixtures["Date"] >= today - pd.Timedelta(days=1)]
    rows = []
    for div in args.leagues:
        fx = fixtures[fixtures["Div"] == div]
        if fx.empty:
            continue
        res = load_results(div, args.season, args.offline)
        if len(res) < 50:
            print(f"{LEAGUES[div]}: not enough results to fit a model, skipped.")
            continue
        model = PoissonModel().fit(res, as_of=today + pd.Timedelta(days=1))
        for _, r in fx.iterrows():
            if not (model.knows(r.HomeTeam) and model.knows(r.AwayTeam)):
                continue
            pr = model.predict(r.HomeTeam, r.AwayTeam)
            base = {"league": LEAGUES[div], "date": r.Date.date(),
                    "match": f"{r.HomeTeam} v {r.AwayTeam}",
                    "pH": pr["H"], "pD": pr["D"], "pA": pr["A"],
                    "pO25": pr["O2.5"], "pBTTS": pr["BTTS_yes"],
                    "xG": f"{pr['xG_home']:.2f}-{pr['xG_away']:.2f}"}
            for vb in value_bets(r, pr, args.edge):
                rows.append({**base, **vb})
            if args.all:
                rows.append({**base, "market": "-", "odds": np.nan, "model_p": np.nan,
                             "implied_p": np.nan, "edge": np.nan, "stake_pct": np.nan})
    if not rows:
        print("No value bets found at this edge threshold.")
        return
    out = pd.DataFrame(rows).sort_values(["date", "league", "match"])
    pd.set_option("display.width", 200, "display.max_columns", 30, "display.max_rows", 500)
    show = out.copy()
    show["market"] = show["market"].map(lambda m: LABEL.get(m, m))
    for c in ("model_p", "implied_p", "edge", "pH", "pD", "pA", "pO25", "pBTTS"):
        show[c] = (show[c] * 100).round(1)
    show["stake_pct"] = show["stake_pct"].round(2)
    print(show[["date", "league", "match", "market", "odds", "model_p",
                "implied_p", "edge", "stake_pct", "xG"]].to_string(index=False))
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "picks.csv")
    show.to_csv(path, index=False)
    print(f"\nSaved to {path}")
    print("model_p / implied_p / edge are %. stake_pct = suggested % of bankroll "
          "(quarter-Kelly, capped at 2%).")


def cmd_backtest(args):
    """Walk-forward: refit weekly on data before each week, bet the next week's
    matches at the listed odds, record profit. Only bets this season."""
    print(f"Backtest, season {args.season}, edge >= {args.edge:.0%}, 1 unit flat stakes\n")
    total = []
    for div in args.leagues:
        res = load_results(div, args.season, args.offline)
        if res.empty:
            continue
        start_year = 2000 + int(args.season[:2])
        this = res[res["Date"] >= pd.Timestamp(start_year, 7, 1)]
        if len(this) < 30:
            print(f"{LEAGUES[div]:22s} not enough matches yet")
            continue
        # skip first 4 weeks of season so the model has current data
        first = this["Date"].min() + pd.Timedelta(days=28)
        weeks = pd.date_range(first.normalize(), this["Date"].max() + pd.Timedelta(days=7), freq="7D")
        bets = []
        for wk in weeks:
            batch = this[(this["Date"] >= wk) & (this["Date"] < wk + pd.Timedelta(days=7))]
            if batch.empty:
                continue
            model = PoissonModel().fit(res, as_of=wk)
            for _, r in batch.iterrows():
                if not (model.knows(r.HomeTeam) and model.knows(r.AwayTeam)):
                    continue
                pr = model.predict(r.HomeTeam, r.AwayTeam)
                goals = r.FTHG + r.FTAG
                won = {"H": r.FTHG > r.FTAG, "D": r.FTHG == r.FTAG, "A": r.FTHG < r.FTAG,
                       "O2.5": goals > 2, "U2.5": goals <= 2}
                for vb in value_bets(r, pr, args.edge):
                    pnl = vb["odds"] - 1 if won[vb["market"]] else -1.0
                    bets.append({"league": div, "market": vb["market"], "pnl": pnl})
        b = pd.DataFrame(bets)
        if b.empty:
            print(f"{LEAGUES[div]:22s} no bets")
            continue
        total.append(b)
        print(f"{LEAGUES[div]:22s} bets {len(b):4d}  profit {b.pnl.sum():+7.2f}u  "
              f"ROI {b.pnl.mean():+6.1%}  hit {(b.pnl > 0).mean():.0%}")
    if total:
        allb = pd.concat(total)
        print(f"\n{'ALL':22s} bets {len(allb):4d}  profit {allb.pnl.sum():+7.2f}u  "
              f"ROI {allb.pnl.mean():+6.1%}")
        print("\nBy market:")
        g = allb.groupby("market")["pnl"].agg(["count", "sum", "mean"])
        g.index = g.index.map(LABEL)
        g.columns = ["bets", "profit", "ROI"]
        g["ROI"] = (g["ROI"] * 100).round(1).astype(str) + "%"
        print(g.round(2).to_string())
        print("\nA small sample can look good or bad by luck. Hundreds of bets "
              "with a steady positive ROI are needed before trusting it.")


# ---------------------------------------------------------------- sharp mode
# Uses Pinnacle's odds (with their margin removed) as the "true" probability
# and flags bets where a normal bookmaker offers a better price.
# football-data.co.uk dropped Pinnacle from the 2026/27 files, so when Pinnacle's
# odds are missing the Betfair Exchange price is used as the sharp reference instead.
SHARP_SOURCES = {
    "Pinnacle": {
        "groups": {"1X2": {"H": "PSH", "D": "PSD", "A": "PSA"},
                   "OU": {"O2.5": "P>2.5", "U2.5": "P<2.5"}},
        "close": {"H": "PSCH", "D": "PSCD", "A": "PSCA", "O2.5": "PC>2.5", "U2.5": "PC<2.5"},
    },
    "Betfair Exchange": {
        "groups": {"1X2": {"H": "BFEH", "D": "BFED", "A": "BFEA"},
                   "OU": {"O2.5": "BFE>2.5", "U2.5": "BFE<2.5"}},
        "close": {"H": "BFECH", "D": "BFECD", "A": "BFECA",
                  "O2.5": "BFEC>2.5", "U2.5": "BFEC<2.5"},
    },
}
SHARP_GROUPS = SHARP_SOURCES["Pinnacle"]["groups"]
SHARP_CLOSE = SHARP_SOURCES["Pinnacle"]["close"]
SOFT_BOOKS = ["B365", "BW", "IW", "WH", "VC", "1XB", "BV", "LB", "BFD", "PP", "SKB"]
SOFT_SUFFIX = {"H": "H", "D": "D", "A": "A", "O2.5": ">2.5", "U2.5": "<2.5"}
SHARP_MAX_ODDS = 8.0


def _num(row, col):
    v = row.get(col)
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if v > 1.0 else None


def fair_probs(row, cols):
    """Remove the bookmaker margin from a group of odds (proportional method)."""
    odds = {m: _num(row, c) for m, c in cols.items()}
    if any(o is None for o in odds.values()):
        return None
    inv = {m: 1 / o for m, o in odds.items()}
    s = sum(inv.values())
    return {m: v / s for m, v in inv.items()}


def best_soft_price(row, market, use_max=False):
    best, book = None, None
    for b in SOFT_BOOKS:
        o = _num(row, f"{b}{SOFT_SUFFIX[market]}")
        if o and (best is None or o > best):
            best, book = o, b
    if use_max:
        o = _num(row, f"Max{SOFT_SUFFIX[market]}")
        if o and (best is None or o > best):
            best, book = o, "Max"
    return best, book


# An exchange's back prices add up to about 101% when the market is properly traded.
# Far ahead of kick-off almost nobody has bet yet and the prices are placeholders
# (e.g. 1.12 on a 4.60 outsider), so markets above this are ignored.
MAX_OVERROUND = {"Pinnacle": 1.08, "Betfair Exchange": 1.05}


def overround(row, cols):
    odds = [_num(row, c) for c in cols.values()]
    return None if any(o is None for o in odds) else sum(1 / o for o in odds)


def sharp_source(row, group):
    """First sharp bookmaker (Pinnacle, then Betfair Exchange) with full, sensible odds for this market group."""
    for name, src in SHARP_SOURCES.items():
        cols = src["groups"][group]
        ov = overround(row, cols)
        if ov is None or ov > MAX_OVERROUND[name]:
            continue
        fair = fair_probs(row, cols)
        if fair:
            return name, fair
    return None, None


def sharp_bets(row, edge_min, use_max=False):
    out = []
    for group in SHARP_GROUPS:
        ref, fair = sharp_source(row, group)
        if not fair:
            continue
        for mkt, p in fair.items():
            o, book = best_soft_price(row, mkt, use_max)
            if not o or o > SHARP_MAX_ODDS:
                continue
            edge = p * o - 1
            if edge >= edge_min:
                out.append({"market": mkt, "odds": o, "book": book,
                            "fair_p": p, "edge": edge, "ref": ref})
    return out


def closing_fair(row, market, ref="Pinnacle"):
    src = SHARP_SOURCES[ref]
    group = src["groups"]["1X2"] if market in ("H", "D", "A") else src["groups"]["OU"]
    close_cols = {m: src["close"][m] for m in group}
    fair = fair_probs(row, close_cols)
    return fair[market] if fair else None


def load_season(div, season, offline):
    df = clean(fetch(f"{BASE}/mmz4281/{season}/{div}.csv", f"{season}_{div}.csv", offline))
    if df.empty:
        return df
    df = df.dropna(subset=["FTHG", "FTAG"])
    df["FTHG"] = df["FTHG"].astype(int)
    df["FTAG"] = df["FTAG"].astype(int)
    return df


def cmd_sharp_backtest(args):
    seasons = args.seasons or [previous_season_code(args.season), args.season]
    print(f"Sharp backtest (Pinnacle / Betfair Exchange fair price vs best bookmaker), seasons {', '.join(seasons)}, "
          f"edge >= {args.edge:.0%}, 1 unit flat stakes\n")
    allbets = []
    for div in args.leagues:
        bets = []
        for s in seasons:
            df = load_season(div, s, args.offline)
            for _, r in df.iterrows():
                goals = r.FTHG + r.FTAG
                won = {"H": r.FTHG > r.FTAG, "D": r.FTHG == r.FTAG, "A": r.FTHG < r.FTAG,
                       "O2.5": goals > 2, "U2.5": goals <= 2}
                for vb in sharp_bets(r, args.edge, args.use_max):
                    cp = closing_fair(r, vb["market"], vb["ref"])
                    bets.append({"league": div, "season": s, "market": vb["market"],
                                 "book": vb["book"], "ref": vb["ref"],
                                 "pnl": vb["odds"] - 1 if won[vb["market"]] else -1.0,
                                 "clv": cp * vb["odds"] - 1 if cp else np.nan})
        b = pd.DataFrame(bets)
        if b.empty:
            print(f"{LEAGUES[div]:22s} no bets")
            continue
        allbets.append(b)
        print(f"{LEAGUES[div]:22s} bets {len(b):4d}  profit {b.pnl.sum():+8.2f}u  "
              f"ROI {b.pnl.mean():+6.1%}  CLV {b.clv.mean():+5.1%}")
    if not allbets:
        print("No bets found. Check the data downloaded.")
        return
    a = pd.concat(allbets)
    print(f"\n{'ALL':22s} bets {len(a):4d}  profit {a.pnl.sum():+8.2f}u  "
          f"ROI {a.pnl.mean():+6.1%}  CLV {a.clv.mean():+5.1%}")
    for key, label in (("season", "By season"), ("ref", "By sharp reference"), ("market", "By market"), ("book", "By bookmaker")):
        g = a.groupby(key).agg(bets=("pnl", "size"), profit=("pnl", "sum"),
                               ROI=("pnl", "mean"), CLV=("clv", "mean"))
        if key == "market":
            g.index = g.index.map(LABEL)
        g["ROI"] = (g["ROI"] * 100).round(1).astype(str) + "%"
        g["CLV"] = (g["CLV"] * 100).round(1).astype(str) + "%"
        print(f"\n{label}:")
        print(g.round(2).to_string())
    print("\nCLV = how much better your price was than the sharp book's fair closing price. "
          "A steady positive CLV is the best sign of a real edge, even when profit swings with luck.")


def cmd_sharp_picks(args):
    fixtures = load_fixtures(args.offline)
    if fixtures.empty:
        print("No fixtures file available (download failed and nothing cached).")
        return
    today = pd.Timestamp(date.today())
    fixtures = fixtures[(fixtures["Date"] >= today - pd.Timedelta(days=1))
                        & fixtures["Div"].isin(args.leagues)]
    rows = []
    for _, r in fixtures.iterrows():
        for vb in sharp_bets(r, args.edge, args.use_max):
            rows.append({"date": r.Date.date(), "league": LEAGUES[r.Div],
                         "match": f"{r.HomeTeam} v {r.AwayTeam}",
                         "bet": LABEL[vb["market"]], "bookmaker": vb["book"], "vs": vb["ref"],
                         "odds": vb["odds"], "fair_odds": round(1 / vb["fair_p"], 2),
                         "edge_%": round(vb["edge"] * 100, 1)})
    if not rows:
        print("No bets where a bookmaker beats the sharp fair price right now.")
        return
    out = pd.DataFrame(rows).sort_values(["date", "edge_%"], ascending=[True, False])
    pd.set_option("display.width", 200, "display.max_rows", 500)
    print(out.to_string(index=False))
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sharp_picks.csv")
    out.to_csv(path, index=False)
    print(f"\nSaved to {path}")
    print("These odds were collected when the fixtures file was made; check the price is "
          "still there before betting.")


def main():
    ap = argparse.ArgumentParser(description="Football value-bet finder")
    ap.add_argument("command", choices=["picks", "backtest", "sharp", "sharpbacktest"])
    ap.add_argument("--seasons", nargs="+",
                    help="(sharpbacktest) seasons to test, e.g. 2324 2425 2526 2627")
    ap.add_argument("--use-max", action="store_true",
                    help="(sharp modes) also use the market-best 'Max' price, "
                         "which may include bookmakers you can't use")
    ap.add_argument("--leagues", nargs="+", default=list(LEAGUES), choices=list(LEAGUES))
    ap.add_argument("--edge", type=float, default=0.05,
                    help="minimum edge, e.g. 0.05 = model thinks bet is worth 5%% more than odds")
    ap.add_argument("--season", default=current_season_code(),
                    help="football-data season code, e.g. 2627 for 2026/27")
    ap.add_argument("--offline", action="store_true", help="use cached files in ./data only")
    ap.add_argument("--all", action="store_true", help="(picks) also list matches with no value bet")
    args = ap.parse_args()
    if args.command.startswith("sharp") and "--edge" not in sys.argv:
        args.edge = 0.02
    {"picks": cmd_picks, "backtest": cmd_backtest,
     "sharp": cmd_sharp_picks, "sharpbacktest": cmd_sharp_backtest}[args.command](args)


if __name__ == "__main__":
    main()
