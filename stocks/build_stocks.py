#!/usr/bin/env python3
"""
Platino Stocks data builder.

Downloads ~2 years of daily prices from Yahoo Finance (free, delayed about 15 minutes)
for the FTSE 100, Hang Seng, Dow Jones 30, BIST 30 and DAX 40, then writes
docs/stocks/data.json for the app:

  - each index's level and moves
  - every stock's price, moves (1 day, 1 week, 1 month, 3 months), distance from its
    52-week high, and its trend (50- and 200-day averages)
  - biggest risers and fallers per market
  - the weekly screen (see below) and how it's doing this week
  - a backtest of the screen rules on the last ~18 months

Weekly screen rules (a list to research, not buy advice):
  price above its 200-day average, 50-day average above the 200-day average,
  and up over the last 3 months. The 5 stocks per market with the biggest 3-month
  rise are listed. The list is fixed on the first run each week (Monday) with that
  day's prices, then tracked against the market's own stocks on average.

  python stocks/build_stocks.py
  python stocks/build_stocks.py --prices some.csv   # testing with saved prices
"""
import argparse
import json
import math
import os
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from universe import MARKETS  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "stocks", "data.json")
SCREEN = os.path.join(ROOT, "docs", "stocks", "screen.json")
RECENT = os.path.join(ROOT, "docs", "stocks", "recent.json")
UK = ZoneInfo("Europe/London")
KEEP_DAYS = 10
PICKS = 5
D1W, D1M, D3M, D1Y = 5, 21, 63, 252


def download(symbols):
    import yfinance as yf
    df = yf.download(symbols, period="2y", interval="1d", auto_adjust=True, group_by="column",
                     threads=True, progress=False)
    close = df["Close"] if isinstance(df.columns, pd.MultiIndex) else df[["Close"]].rename(columns={"Close": symbols[0]})
    return close.sort_index()


def load_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def fill_recent(close, recent, now):
    """Yahoo sometimes drops the newest day for a while after a market closes. Put back
    prices we already had, so the app never goes back to an older day. Only fills holes
    in the last KEEP_DAYS, and skips prices far from their neighbour (e.g. after a split)."""
    cutoff = (now - timedelta(days=KEEP_DAYS)).date().isoformat()
    filled = 0
    for sym, days in recent.items():
        if sym not in close.columns or close[sym].dropna().empty:
            continue
        for day, price in sorted(days.items()):
            ts = pd.Timestamp(day)
            if day < cutoff or (ts in close.index and pd.notna(close.at[ts, sym])):
                continue
            before = close[sym].dropna().loc[:ts]
            if before.empty or not 0.65 < price / float(before.iloc[-1]) < 1.55:
                continue
            close.loc[ts, sym] = price
            close = close.sort_index()
            filled += 1
    return close, filled


def save_recent(close, recent, now, path):
    """Remember the last KEEP_DAYS of prices for next time."""
    cutoff = (now - timedelta(days=KEEP_DAYS)).date().isoformat()
    out = {s: {d: p for d, p in days.items() if d >= cutoff} for s, days in recent.items() if s in close.columns}
    for sym in close.columns:
        for ts, p in close[sym].dropna().iloc[-KEEP_DAYS:].items():
            if ts.date().isoformat() >= cutoff:
                out.setdefault(sym, {})[ts.date().isoformat()] = round(float(p), 10)
    with open(path, "w") as f:
        json.dump(out, f, separators=(",", ":"), sort_keys=True)


def pct(a, b):
    return None if a is None or b is None or not b or math.isnan(a) or math.isnan(b) else round((a / b - 1) * 100, 2)


def stats(s):
    """Numbers for one price series (NaNs dropped)."""
    s = s.dropna()
    if len(s) < 2:
        return None
    last = float(s.iloc[-1])
    back = lambda n: float(s.iloc[-1 - n]) if len(s) > n else None  # noqa: E731
    ma50 = float(s.iloc[-50:].mean()) if len(s) >= 50 else None
    ma200 = float(s.iloc[-200:].mean()) if len(s) >= 200 else None
    year = s.iloc[-D1Y:]
    hi, lo = float(year.max()), float(year.min())
    return {
        "price": round(last, 4), "date": s.index[-1].date().isoformat(),
        "d1": pct(last, back(1)), "w1": pct(last, back(D1W)), "m1": pct(last, back(D1M)), "m3": pct(last, back(D3M)),
        "y1": pct(last, back(D1Y)) if len(s) > D1Y else None,
        "from_high": pct(last, hi), "high52": round(hi, 4), "low52": round(lo, 4),
        "ma50": round(ma50, 4) if ma50 else None, "ma200": round(ma200, 4) if ma200 else None,
        "above200": bool(ma200 and last > ma200), "trend_up": bool(ma50 and ma200 and ma50 > ma200),
        "spark": [round(float(x), 3) for x in s.iloc[-60::2].tolist()],
    }


def passes(st):
    return bool(st and st["above200"] and st["trend_up"] and st["m3"] is not None and st["m3"] > 0)


def screen_now(market_stocks):
    ok = [x for x in market_stocks if passes(x)]
    return sorted(ok, key=lambda x: -x["m3"])[:PICKS]


def backtest(close, members, weeks=78):
    """Every Monday: rank by the rules using the previous close, hold for the week.
    Compared with the market's own stocks on average (equal weight)."""
    px = close[members].dropna(how="all")
    if len(px) < 260:
        return None
    ma50, ma200 = px.rolling(50).mean(), px.rolling(200).mean()
    m3 = px / px.shift(D3M) - 1
    mondays = [d for d in px.index if d.weekday() == 0]
    rows = []
    for d in mondays[-weeks - 1:-1]:
        i = px.index.get_loc(d)
        if i < 201 or i + D1W >= len(px):
            continue
        t = i - 1                                    # decide on the Friday close
        ok = (px.iloc[t] > ma200.iloc[t]) & (ma50.iloc[t] > ma200.iloc[t]) & (m3.iloc[t] > 0)
        cand = m3.iloc[t][ok].dropna().sort_values(ascending=False).head(PICKS).index
        fwd = px.iloc[min(t + D1W, len(px) - 1)] / px.iloc[t] - 1
        allr = fwd.dropna()
        if len(cand) == 0 or allr.empty:
            continue
        rows.append((float(fwd[cand].dropna().mean()), float(allr.mean())))
    if not rows:
        return None
    a = np.array(rows)
    return {
        "weeks": len(a),
        "screen_avg_week_pct": round(a[:, 0].mean() * 100, 2),
        "market_avg_week_pct": round(a[:, 1].mean() * 100, 2),
        "beat_market_pct": round(float((a[:, 0] > a[:, 1]).mean() * 100), 1),
        "screen_total_pct": round((np.prod(1 + a[:, 0]) - 1) * 100, 1),
        "market_total_pct": round((np.prod(1 + a[:, 1]) - 1) * 100, 1),
        "worst_week_pct": round(a[:, 0].min() * 100, 1),
    }


def update_screen(markets_out, now, path=SCREEN):
    week = (now - timedelta(days=now.weekday())).date().isoformat()
    try:
        with open(path) as f:
            saved = json.load(f)
    except (OSError, ValueError):
        saved = None
    if not saved or saved.get("week_start") != week:
        saved = {"week_start": week, "created_at": now.isoformat(timespec="minutes"), "markets": {}}
        for code, m in markets_out.items():
            picks = screen_now(m["stocks"])
            saved["markets"][code] = {
                "index_entry": m["index"]["price"] if m.get("index") else None,
                "avg_entry": {x["ticker"]: x["price"] for x in m["stocks"]},
                "picks": [{"ticker": x["ticker"], "name": x["name"], "entry": x["price"], "m3": x["m3"],
                           "from_high": x["from_high"]} for x in picks],
            }
    # progress this week
    for code, s in saved["markets"].items():
        now_px = {x["ticker"]: x["price"] for x in markets_out[code]["stocks"]}
        for p in s["picks"]:
            p["now"] = now_px.get(p["ticker"])
            p["since_pct"] = pct(p["now"], p["entry"])
        moves = [pct(now_px[t], e) for t, e in s["avg_entry"].items() if t in now_px and e]
        moves = [x for x in moves if x is not None]
        s["market_avg_since_pct"] = round(float(np.mean(moves)), 2) if moves else None
        picks = [p["since_pct"] for p in s["picks"] if p["since_pct"] is not None]
        s["screen_avg_since_pct"] = round(float(np.mean(picks)), 2) if picks else None
        idx = markets_out[code].get("index")
        s["index_since_pct"] = pct(idx["price"], s["index_entry"]) if idx and s.get("index_entry") else None
    saved["updated_at"] = now.isoformat(timespec="minutes")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(saved, f, indent=1)
    out = {k: v for k, v in saved.items()}
    out["markets"] = {k: {kk: vv for kk, vv in v.items() if kk != "avg_entry"} for k, v in saved["markets"].items()}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prices", help="CSV of closes (date index, one column per Yahoo symbol) instead of downloading")
    ap.add_argument("--now", help="pretend it's this UK time (testing)")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--screen", default=SCREEN)
    ap.add_argument("--recent", default=RECENT)
    args = ap.parse_args()
    now = datetime.fromisoformat(args.now).replace(tzinfo=UK) if args.now else datetime.now(UK)

    symbols = [m["index_symbol"] for m in MARKETS.values()] + [y for m in MARKETS.values() for _, _, y in m["stocks"]]
    errors = []
    if args.prices:
        close = pd.read_csv(args.prices, index_col=0, parse_dates=True)
    else:
        try:
            close = download(symbols)
        except Exception as e:
            close, errors = pd.DataFrame(), [f"download failed: {e}"]
    if close.dropna(how="all").empty:
        sys.exit("No prices downloaded: keeping the last saved data.")
    recent = load_json(args.recent)
    close, filled = fill_recent(close, recent, now)
    save_recent(close, recent, now, args.recent)
    old_ok = (now - timedelta(days=KEEP_DAYS)).date().isoformat()
    saved = {x["symbol"]: x for m in load_json(args.out).get("markets", {}).values() for x in m["stocks"]
             if x["date"] >= old_ok}

    markets_out = {}
    for code, m in MARKETS.items():
        stocks = []
        for tick, name, sym in m["stocks"]:
            st = stats(close[sym]) if sym in close.columns else None
            if not st and sym in saved:              # Yahoo skipped it this time: keep the last one
                stocks.append(saved[sym])
                continue
            if not st:
                errors.append(f"no prices for {sym}")
                continue
            st.update(ticker=tick, symbol=sym, name=name, passes=passes(st))
            stocks.append(st)
        idx = stats(close[m["index_symbol"]]) if m["index_symbol"] in close.columns else None
        movers = sorted([x for x in stocks if x["d1"] is not None], key=lambda x: -x["d1"])
        members = [s for _, _, s in m["stocks"] if s in close.columns]
        markets_out[code] = {
            "city": m["city"], "index_name": m["index"], "currency": m["currency"], "index": idx,
            "stocks": sorted(stocks, key=lambda x: x["name"].lower()),
            "risers": [x["ticker"] for x in movers[:5]], "fallers": [x["ticker"] for x in movers[::-1][:5]],
            "up": sum(1 for x in stocks if (x["d1"] or 0) > 0), "down": sum(1 for x in stocks if (x["d1"] or 0) < 0),
            "backtest": backtest(close, members) if members else None,
        }

    screen = update_screen(markets_out, now, args.screen) if any(m["stocks"] for m in markets_out.values()) else None
    data = {"generated_at": datetime.now(UK).isoformat(timespec="seconds"), "markets": markets_out,
            "screen": screen, "errors": errors[:40]}
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(data, f, separators=(",", ":"))
    n = sum(len(m["stocks"]) for m in markets_out.values())
    print(f"{n} stocks, {filled} gaps filled, {len(errors)} problems -> {args.out}")


if __name__ == "__main__":
    main()
