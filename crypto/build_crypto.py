#!/usr/bin/env python3
"""
Platino Crypto data builder: the crypto version of stocks/build_stocks.py, using the same
sums with crypto's 7-day week. Writes docs/crypto/data.json.

Weekly screen (a list to research, not buy advice): price above its 200-day average, 50-day
average above the 200-day, and up over 3 months. Up to 5 coins, fixed on Monday (UK time).

  python crypto/build_crypto.py
  python crypto/build_crypto.py --prices some.csv   # testing with saved prices
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "stocks")]
import build_stocks as B  # noqa: E402
from coins import GROUPS  # noqa: E402

B.D1W, B.D1M, B.D3M, B.D1Y = 7, 30, 91, 365        # crypto trades every day
DIR = os.path.join(ROOT, "docs", "crypto")


def precise(st, series):
    """Coins can cost fractions of a cent: keep 8 significant digits instead of 4 decimals."""
    s = series.dropna()
    sig = lambda v: None if v is None else float(f"{v:.8g}")  # noqa: E731
    year = s.iloc[-B.D1Y:]
    st.update(price=sig(float(s.iloc[-1])), high52=sig(float(year.max())), low52=sig(float(year.min())),
              ma50=sig(float(s.iloc[-50:].mean())) if len(s) >= 50 else None,
              ma200=sig(float(s.iloc[-200:].mean())) if len(s) >= 200 else None,
              spark=[sig(float(x)) for x in s.iloc[-60::2]])
    return st


def average(coins):
    out = {}
    for k in ("d1", "w1", "m1", "m3", "y1"):
        v = [c[k] for c in coins if c[k] is not None]
        out[k] = round(sum(v) / len(v), 2) if v else None
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prices")
    ap.add_argument("--now")
    ap.add_argument("--dir", default=DIR)
    a = ap.parse_args()
    now = datetime.fromisoformat(a.now).replace(tzinfo=B.UK) if a.now else datetime.now(B.UK)
    path = lambda f: os.path.join(a.dir, f)  # noqa: E731
    os.makedirs(a.dir, exist_ok=True)

    symbols = [y for g in GROUPS.values() for _, _, y in g]
    close = pd.read_csv(a.prices, index_col=0, parse_dates=True) if a.prices else B.download(symbols)
    if close.dropna(how="all").empty:
        sys.exit("No prices downloaded: keeping the last saved data.")
    recent = B.load_json(path("recent.json"))
    close, filled = B.fill_recent(close, recent, now)
    B.save_recent(close, recent, now, path("recent.json"))
    old_ok = (now - timedelta(days=B.KEEP_DAYS)).date().isoformat()
    saved = {c["symbol"]: c for c in B.load_json(path("data.json")).get("coins", []) if c["date"] >= old_ok}

    coins, errors = [], []
    for group, members in GROUPS.items():
        for tick, name, sym in members:
            st = B.stats(close[sym]) if sym in close.columns else None
            if st:
                precise(st, close[sym])
                st.update(ticker=tick, name=name, symbol=sym, group=group, passes=B.passes(st))
                coins.append(st)
            elif sym in saved:
                coins.append(saved[sym])
            else:
                errors.append(f"no prices for {sym}")
    if not any(c["symbol"] == "BTC-USD" for c in coins):
        sys.exit("No Bitcoin price: keeping the last saved data.")
    btc = next(c for c in coins if c["symbol"] == "BTC-USD")

    markets = {"ALL": {"index": btc, "stocks": coins}}
    screen = B.update_screen(markets, now, path("screen.json"))
    members = [c["symbol"] for c in coins if c["symbol"] in close.columns]
    data = {"generated_at": datetime.now(B.UK).isoformat(timespec="seconds"),
            "coins": sorted(coins, key=lambda c: c["name"].lower()),
            "averages": {"ALL": average(coins), **{g: average([c for c in coins if c["group"] == g]) for g in GROUPS}},
            "screen": {"week_start": screen["week_start"], **screen["markets"]["ALL"]},
            "backtest": B.backtest(close, members), "errors": errors}
    with open(path("data.json"), "w") as f:
        json.dump(data, f, separators=(",", ":"))
    print(f"{len(coins)} coins, {filled} gaps filled, {len(errors)} problems {errors}")


if __name__ == "__main__":
    main()
