# value-pick

Football value-bet finder for 12 leagues: Premier League, Championship, La Liga, Serie A, Bundesliga, Ligue 1, Eredivisie, Primeira Liga, Scottish Premiership, Turkish Super Lig, Swiss Super League and Eliteserien (Norway).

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

### Form and trends

`trends.py` works out each team's last 5 results, how often its last 10 league games went over 2.5 goals or had both teams scoring, home/away records, and average goals, corners and cards, from football-data.co.uk results. The Trends tab lists matches where both teams point the same way at least 70% of the time, next to the chance the odds imply. Trends are information only and never change the value bets or coupons. Leagues without results files (Switzerland, Norway) have none. Team names that couldn't be matched are listed in `trends_unmatched` in `docs/picks.json`; add them to `ALIASES`.

Backtest (2021/22 to December 2026, 10 leagues, 3,766 priced trend bets, branch `trend-backtest`): trends said 74%, the odds 61.5%, and 62.4% came in; -4.5% at average odds, -1.6% at the best odds. Trends 15+ points above the odds lost 9.6% at average odds, so the app warns on those.

## Phone app (Platino Picks)

The `docs/` folder is a small web app that shows the latest sharp picks. It's served by GitHub Pages at https://platinoo.github.io/value-pick/ and can be added to a phone's home screen.

A GitHub Actions job (`.github/workflows/update-picks.yml`) runs `export_picks.py` every 3 hours and saves the picks to `docs/picks.json`. Run it by hand from the Actions tab with "Run workflow".

Downloaded CSVs are cached in `data/` (not committed).

Bookmaker odds include a margin and are hard to beat: backtest and paper-trade before staking real money.

After changing `docs/index.html`, run `./bump_version.sh` so phones reload to the new version automatically.

## Platino Stocks

A separate app at https://platinoo.github.io/value-pick/stocks/ for the FTSE 100, Hang Seng, Dow Jones 30, BIST 30 and DAX 40: prices and moves (Yahoo Finance, about 15 minutes delayed), biggest risers and fallers, every stock's trend, and a weekly screen (price above its 200-day average, 50-day above 200-day, up over 3 months; the 5 biggest 3-month risers per market, fixed each Monday). `stocks/build_stocks.py` builds `docs/stocks/data.json`; `.github/workflows/update-stocks.yml` runs it every 2 hours on weekdays. Index members are in `stocks/universe.py` and need updating when the indexes change. Information only, not investment advice.

## Store apps (App Store and Google Play)

`mobile/pick` and `mobile/stocks` are Capacitor projects that bundle the two web apps into native iPhone and Android apps (`com.platinoo.pick`, `com.platinoo.stocks`). The store versions hide bookmaker links, add kick-off reminders, sharing, a watchlist and an 18+ notice (Platino Picks). Store texts are in `mobile/STORE_LISTINGS.md`, the privacy policy is `docs/privacy.html`. `.github/workflows/mobile-build.yml` test-builds both apps for Android and iPhone on every change. Needs Node 24.

    cd mobile/pick && npm install && npm run android   # or: npm run ios

## Arıza Bul

A separate app at https://platinoo.github.io/value-pick/ariza/ that reads car fault codes through an ELM327 OBD2 adapter (Mazda and Infiniti G37 2013, in Turkish). Everything is in `docs/ariza/index.html`. USB adapters work in Chrome/Edge on a computer, Bluetooth LE adapters in Chrome or, on iPhone, the Bluefy browser.
