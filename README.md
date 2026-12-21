# value-pick

Football value-bet finder for 10 leagues: Premier League, Championship, La Liga, Serie A, Bundesliga, Ligue 1, Eredivisie, Primeira Liga, Scottish Premiership and Turkish Super Lig.

It downloads results and bookmaker odds from football-data.co.uk, fits a Poisson goals model per league, and lists bets where the model's probability beats the odds (Home/Draw/Away, Over/Under 2.5, BTTS).

## Setup

```
pip install -r requirements.txt
```

## Usage

```
python football_value_bets.py picks           # suggestions for upcoming fixtures
python football_value_bets.py backtest        # how the rules did this season
python football_value_bets.py sharp           # bookie prices that beat Pinnacle's fair price
python football_value_bets.py sharpbacktest --seasons 2324 2425 2526 2627
```

Options: `--leagues E0 SP1 T1`, `--edge 0.05`, `--offline`, `--season 2627`, `--use-max`, `--all`.

### Sharp reference

`sharp` mode treats a sharp bookmaker's odds (margin removed) as the true probability and flags normal bookmakers offering more. football-data.co.uk dropped Pinnacle's odds from the 2026/27 files, so the script uses Pinnacle when it's there and falls back to the Betfair Exchange price otherwise. Each pick says which one it was compared against.

### Early odds from The Odds API

football-data.co.uk only posts the next round of fixtures. If the `ODDS_API_KEY` secret is set, `odds_api.py` also pulls matches and odds from The Odds API every 30 hours (free plan: 500 credits a month, 20 per update) and adds the ones football-data doesn't have yet. The last response is saved in `docs/odds_api.json`.

### Weekly acca

`acca.py` picks six legs for the week (Monday to Sunday): one result or over/under 2.5 bet per match with at least a 55% fair chance, odds 1.25 to 3.00, priced as close to fair as possible, all at the one bookmaker paying most for the combination. It's fixed once it has six legs and is settled from football-data.co.uk results. Saved in `docs/acca.json`.

## Phone app (Platino Pick)

The `docs/` folder is a small web app that shows the latest sharp picks. It's served by GitHub Pages at https://platinoo.github.io/value-pick/ and can be added to a phone's home screen.

A GitHub Actions job (`.github/workflows/update-picks.yml`) runs `export_picks.py` every 3 hours and saves the picks to `docs/picks.json`. Run it by hand from the Actions tab with "Run workflow".

Downloaded CSVs are cached in `data/` (not committed).

Bookmaker odds include a margin and are hard to beat: backtest and paper-trade before staking real money.

After changing `docs/index.html`, run `./bump_version.sh` so phones reload to the new version automatically.
