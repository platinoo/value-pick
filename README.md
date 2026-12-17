# value-pick

Football value-bet finder for 7 leagues: Premier League, La Liga, Serie A, Bundesliga, Ligue 1, Scottish Premiership and Turkish Super Lig.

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

Downloaded CSVs are cached in `data/` (not committed).

Bookmaker odds include a margin and are hard to beat: backtest and paper-trade before staking real money.
