# SMA Crossover Backtest

A small backtesting tool for AAPL, GOOGL and MSFT. It cleans the raw
broker CSV, runs a 20/50-day simple moving average (SMA) crossover
strategy independently on each stock, and writes a trade log, equity
curve, chart and metrics report.

## The question

> We trade US stocks. Would a simple moving-average crossover
> (20-day fast SMA, 50-day slow SMA) have made money on these
> 3 stocks over the last 3 years — and can I re-run it later with
> different parameters (fast/slow SMA periods, starting capital,
> and so on)?

Short answer: mostly no. It made money only on MSFT (+7.78%), lost
less than buy-and-hold on AAPL (-23.67% vs -30.42%), and missed
GOOGL's rise (-1.17% vs +13.91% buy-and-hold). Full numbers and
reasoning are in the Results summary below, and every parameter is
configurable from the one command in How to run.

## Setup

- Python 3.10 or newer.
- Install the libraries:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## How to run

One command (defaults shown explicitly):

```bash
python main.py --fast 20 --slow 50 --capital 100000 --cost 0.001 --output output
```

- `--fast` / `--slow`: SMA windows in trading days (fast must be smaller).
- `--capital`: starting capital **per stock**, in USD.
- `--cost`: cost per buy or sell as a fraction (`0.001` = 0.1%).
  `--cost-rate` is accepted as an alias.
- `--input`: raw CSV path (default `prices.csv`).
- `--risk-free-rate`: annual rate for Sharpe (default `0.04`).
- Bonus parameter sweep (B3): `python main.py --sweep`
- Tests: `python -m pytest tests/ -q`
- Optional web UI: `uvicorn web.app:app --reload`, then open
  http://127.0.0.1:8000 (details under "Web interface" below).

Outputs are written to the `--output` folder and a summary is printed.
Bad input (fast >= slow, negative capital, missing file) stops with a
clear error message.

## Project structure

```text
backtest_princepatoliya/
├── README.md
├── requirements.txt
├── main.py            # CLI + full pipeline + chart
├── data_loader.py     # load_prices(): raw CSV -> clean DataFrame + audit
├── strategy.py        # run_strategy(): trade log + equity curve
├── metrics.py         # compute_metrics() + terminal summary
├── sweep.py           # bonus B3 parameter sweep (CLI + web share it)
├── prices.csv         # input dataset as supplied
├── output/
│   ├── trades.csv
│   ├── equity_curve.csv
│   ├── equity_curve.png
│   ├── report.json
│   └── sweep_results.csv   # only with --sweep
├── tests/test_backtest.py  # hand-checkable pytest tests
├── docs/              # AUDIT, PRD, SRS, DIAGRAMS, PLAN, INTERVIEW_PREP
└── web/               # optional FastAPI UI (CLI works without it)
    ├── app.py
    └── static/        # index.html, styles.css, app.js
```

## Data cleaning decisions

The raw file had 2,271 shuffled rows with three date formats
(`YYYY-MM-DD` 2,062, `DD-MM-YYYY` 59, `MM/DD/YYYY` 150 — verified from
the values, not guessed), 45 duplicate symbol-date rows (none with
conflicting prices), thousand separators in 84 volumes, 28 missing
closes, 55 missing volumes, and 26 impossible closes (5 zero, 6 at
-100, 15 spiked far outside the day's low-high range). I parsed each
date format explicitly, removed duplicates keeping the most complete
copy, stripped volume separators, and dropped the 54 rows whose
prices were missing or impossible rather than inventing replacement
prices; rows missing only volume were kept because the strategy does
not use volume. That left 2,172 clean rows (AAPL 725, GOOGL 728,
MSFT 719) from 2023-01-03 to 2025-11-17, sorted by symbol and date.
Full audit table: `docs/AUDIT.md`.

## Strategy rules and assumptions

- Buy when the fast SMA crosses above the slow SMA; sell and hold
  cash when it crosses below. Long only, no leverage, no shorting.
- **No look-ahead bias:** a crossover is known only after day t's
  close, so the order executes at **day t+1's open**.
- Each buy invests all available cash for that stock, using
  **fractional shares**, so no cash sits idle from share rounding.
- Cost is 0.1% on every buy and every sell (0.2% round trip), inside
  the P&L: shares = cash / (price x 1.001), proceeds =
  shares x price x 0.999.
- Each stock starts with its own USD 100,000 and runs independently.
- **Warm-up:** no signal until both SMAs exist (full windows only).
- If a position is open on the last day, it is sold at the last close
  (cost applied). This did not happen in the default run.
- **Buy-and-hold** buys at the first close and sells at the last
  close, paying the same cost both sides, for a fair comparison.
- Sharpe: daily equity returns minus 4%/252, annualised with
  sqrt(252). CAGR uses the actual calendar length of the period.
- Dropped bad rows are not replaced; dividends, splits, slippage and
  taxes are ignored (not in the data).

## Results summary

Default settings (20/50 SMA, USD 100,000 per stock, 0.1% cost):

| Symbol | Final equity (USD) | Total return | CAGR | Sharpe | Max drawdown | Trades | Win rate | Profit factor | Buy-and-hold |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| AAPL | 76,329.49 | -23.67% | -8.98% | -0.727 | -28.82% (2024-06-19 to 2025-07-28) | 6 | 16.7% | 0.279 | -30.42% |
| GOOGL | 98,831.68 | -1.17% | -0.41% | -0.082 | -31.73% (2023-05-19 to 2023-12-06) | 8 | 62.5% | 0.948 | +13.91% |
| MSFT | 107,781.24 | +7.78% | +2.64% | 0.006 | -23.10% (2024-12-11 to 2025-06-06) | 6 | 33.3% | 1.563 | -26.46% |

Honestly: the strategy only made money on MSFT. It lost less than
buy-and-hold on AAPL because it sat in cash during parts of the fall,
but it missed most of GOOGL's rise and finished slightly down there.
Across the three USD 100,000 accounts it turned USD 300,000 into
about USD 282,942 (-5.7%), with Sharpe ratios at or below zero and
drawdowns of 23-32%, so I would not trade it for real as-is. Three
stocks over one ~2.9-year period, with only 6-8 trades each, is far
too small a sample to prove anything: one or two trades flip the
conclusion, the period is a single market regime, and the backtest
ignores slippage, dividends, splits, taxes and the gaps left by
dropped bad rows.

### One trade traced by hand (GOOGL, first trade)

- 2023-04-03 close: fast SMA 95.30 <= slow SMA 95.49 (no signal).
- 2023-04-04 close: fast SMA 95.53 > slow SMA 95.38 -> cross up.
- Buy next open, 2023-04-05 at 94.50:
  shares = 100,000 / (94.50 x 1.001) = 1,057.14.
- 2023-06-16 close: fast SMA 101.02 < slow SMA 101.07 -> cross down.
- Sell next open, 2023-06-19 at 96.15:
  proceeds = 1,057.14 x 96.15 x 0.999 = USD 101,542.74.
- P&L = 101,542.74 - 100,000 = **+USD 1,542.74 (+1.54%)**, matching
  `output/trades.csv`.

## Bonus: parameter sweep (B3)

`python main.py --sweep` runs fast windows 5-30 against slow windows
30-100 (fast < slow) and writes `output/sweep_results.csv`, ranked by
Sharpe per stock. Best in-sample pairs: AAPL 30/50 (+8.26%, Sharpe
0.007), GOOGL 15/30 (+44.32%, Sharpe 0.515), MSFT 15/50 (+8.87%,
Sharpe 0.026). **Warning:** the best pair on past data is probably
overfitted — it was chosen on the same data it is judged on. I would
only trust a pair that also works on data it was not selected on
(walk-forward / out-of-sample testing), which is the first thing I
would add with more time, along with slippage modelling and a wider
stock universe.

## With more time

All main tasks and bonus B3 are done; with more time I would add walk-forward out-of-sample testing, slippage modelling and a wider stock universe (bonuses B1 live data and B2 second strategy were not attempted).

## Web interface (optional)

```bash
uvicorn web.app:app --reload
# open http://127.0.0.1:8000
```

- Gradient dark dashboard (light theme toggle): stock tabs,
  fast/slow/capital/cost sliders with live re-run, window presets
  (10/30, 20/50, 15/50, 50/200), and an all-stocks comparison strip
  with sparklines — click any card to inspect that stock.
- Animated metric cards with a plain-English verdict, price chart
  with both SMAs and buy/sell markers, equity vs buy-and-hold,
  drawdown chart, sortable/filterable trade table with return bars,
  trades.csv + report.json downloads, visual data-cleaning report,
  and a clickable sweep heatmap (click a cell to apply that pair).
- Loading skeletons, empty and error states, mobile layout,
  keyboard access (labels, focus outlines, Enter/Space on heatmap
  cells), reduced-motion support.
- The FastAPI backend imports the same `data_loader`, `strategy`,
  `metrics` and `sweep` modules; JavaScript only draws. The CLI
  works completely without this folder.
- Free deployment: push the folder to GitHub, create a free web
  service on Render/Railway/Fly.io with build command
  `pip install -r requirements.txt` and start command
  `uvicorn web.app:app --host 0.0.0.0 --port $PORT`.
