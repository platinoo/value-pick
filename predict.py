"""
Turns a match's odds into a prediction: expected goals for each team, then the
chances of home/draw/away, over/under 2.5 and both teams to score.

Fair chances come from the sharp price (Pinnacle / Betfair Exchange) when it's
reliable, otherwise from the average of the normal bookmakers with their margin
removed. Two goal rates (one per team) are fitted so that a Poisson model matches
those chances as closely as possible.
"""
import math

import numpy as np
from scipy.optimize import minimize

import football_value_bets as fvb

MAX_GOALS = 10
_K = np.arange(MAX_GOALS + 1)
_LOGFACT = np.array([math.lgamma(k + 1) for k in _K])


def _pois(lam):
    return np.exp(_K * math.log(lam) - lam - _LOGFACT)


def outcome_probs(lh, la):
    m = np.outer(_pois(lh), _pois(la))
    m /= m.sum()
    i, j = np.indices(m.shape)
    return {
        "H": float(m[i > j].sum()), "D": float(m[i == j].sum()), "A": float(m[i < j].sum()),
        "O2.5": float(m[i + j > 2].sum()),
        "BTTS": float(m[(i > 0) & (j > 0)].sum()),
        "score": tuple(int(x) for x in np.unravel_index(m.argmax(), m.shape)),
    }


def consensus_fair(row, group, books):
    """Average of normal bookmakers' implied chances for one market group, margin removed."""
    cols = fvb.SHARP_GROUPS[group]
    sums, n = {m: 0.0 for m in cols}, 0
    for b in books:
        odds = {m: fvb._num(row, b + fvb.SOFT_SUFFIX[m]) for m in cols}
        if any(o is None for o in odds.values()):
            continue
        tot = sum(1 / o for o in odds.values())
        for m, o in odds.items():
            sums[m] += (1 / o) / tot
        n += 1
    return ({m: v / n for m, v in sums.items()}, n) if n else (None, 0)


def predict(row, books):
    targets, sources = {}, []
    for group in fvb.SHARP_GROUPS:
        ref, fair = fvb.sharp_source(row, group)
        if not fair:
            fair, n = consensus_fair(row, group, books)
            ref = (f"average of {n} bookmakers" if n > 1 else "1 bookmaker") if fair else None
        if fair:
            targets.update(fair)
            sources.append(ref)
    if "H" not in targets:
        return None

    def loss(x):
        p = outcome_probs(*np.exp(x))
        return sum((p[k] - v) ** 2 for k, v in targets.items() if k in ("H", "D", "A", "O2.5"))

    res = minimize(loss, np.log([1.4, 1.1]), method="Nelder-Mead",
                   options={"xatol": 1e-4, "fatol": 1e-9, "maxiter": 400})
    lh, la = np.exp(res.x)
    p = outcome_probs(lh, la)
    # report the market's own chances where we have them, the model's for the rest
    out = {
        "home_xg": round(float(lh), 2), "away_xg": round(float(la), 2),
        "home": round(100 * targets.get("H", p["H"]), 1),
        "draw": round(100 * targets.get("D", p["D"]), 1),
        "away": round(100 * targets.get("A", p["A"]), 1),
        "over25": round(100 * targets.get("O2.5", p["O2.5"]), 1),
        "btts": round(100 * p["BTTS"], 1),
        "likely_score": f"{p['score'][0]}-{p['score'][1]}",
        "based_on": ", ".join(dict.fromkeys(sources)),
    }
    return out
