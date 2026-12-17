# SMA Crossover Backtest

- Backtests a moving-average crossover on AAPL, GOOGL and MSFT.
- Cleans the raw broker CSV, runs the strategy per stock, writes a
  trade log, equity curve, chart and metrics report.

## The question

> We trade US stocks. Would a simple moving-average crossover
> (20-day fast SMA, 50-day slow SMA) have made money on these
> 3 stocks over the last 3 years — and can I re-run it later with
> different parameters (fast/slow SMA periods, starting capital,
> and so on)?

- Short answer: mostly no — only MSFT made money (+7.78%).
- Yes, re-runnable: every parameter is a command-line flag.

## Setup

- Python 3.10 or newer.
- Install the libraries:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## How to run

```bash
python main.py --fast 20 --slow 50 --capital 100000 --cost 0.001 --output output
```

- `--fast` / `--slow`: SMA windows in trading days (fast < slow).
- `--capital`: starting capital per stock, in USD.
- `--cost`: cost per buy or sell (`0.001` = 0.1%).
- `--input`: raw CSV path (default `prices.csv`).
- Bonus sweep: `python main.py --sweep`
- Tests: `python -m pytest tests/ -q`
- Web UI (optional): `uvicorn web.app:app --reload`, then open
  http://127.0.0.1:8000
- Bad input (fast >= slow, negative capital, missing file) stops
  with a clear error.

## Project structure

```text
backtest_princepatoliya/
├── README.md
├── requirements.txt
├── main.py            # one-command pipeline + chart
├── data_loader.py     # raw CSV -> clean DataFrame + audit
├── strategy.py        # SMA crossover: trade log + equity curve
├── metrics.py         # performance metrics + terminal summary
├── sweep.py           # bonus B3 parameter sweep
├── prices.csv         # input dataset as supplied
├── output/            # trades.csv, equity_curve.csv/.png,
│                      # report.json, sweep_results.csv
├── tests/             # hand-checkable pytest tests
├── docs/              # audit, PRD, SRS, diagrams, plan, prep
└── web/               # optional FastAPI dashboard
```

## Data cleaning decisions

The raw CSV had 2,271 shuffled rows with three date formats
(YYYY-MM-DD, DD-MM-YYYY, MM/DD/YYYY), 45 duplicate symbol-date rows,
84 volumes stored as text with commas, 28 missing closes, 55 missing
volumes and 26 impossible closes (zero, -100, or far outside the
day's low-high range). I parsed each date format explicitly, removed
duplicates keeping the most complete copy, stripped volume commas,
and dropped the 54 rows with missing or impossible prices instead of
inventing replacements, keeping rows that were missing only volume.
That left 2,172 clean rows (AAPL 725, GOOGL 728, MSFT 719),
2023-01-03 to 2025-11-17, sorted by symbol and date — full audit in
`docs/AUDIT.md`.

## Strategy rules and assumptions

- Buy when fast SMA crosses above slow SMA; sell and hold cash when
  it crosses below. Long only, no leverage, no short selling.
- No look-ahead: signal at day t's close, trade at day t+1's open.
- All cash invested per buy, fractional shares, 0.1% cost each side
  inside P&L.
- Each stock: own USD 100,000, run independently.
- No signal during SMA warm-up (full windows only).
- Open position on the last day: sold at last close, cost applied
  (did not happen in the default run).
- Buy-and-hold: first close to last close, same costs both sides.

## Results summary

| Symbol | Final equity | Return | CAGR | Sharpe | Max drawdown | Trades | Win rate | Profit factor | Buy-and-hold |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| AAPL | $76,329 | -23.67% | -8.98% | -0.727 | -28.82% | 6 | 16.7% | 0.279 | -30.42% |
| GOOGL | $98,832 | -1.17% | -0.41% | -0.082 | -31.73% | 8 | 62.5% | 0.948 | +13.91% |
| MSFT | $107,781 | +7.78% | +2.64% | 0.006 | -23.10% | 6 | 33.3% | 1.563 | -26.46% |

The strategy made money only on MSFT; it lost less than
buy-and-hold on AAPL by sitting in cash during parts of the fall,
but missed GOOGL's rise and finished slightly down. I would not
trade it for real: across the three accounts it lost about 5.7%
with Sharpe ratios at or below zero and 23-32% drawdowns. Three
stocks, one ~2.9-year period and 6-8 trades each is far too small
a sample to prove an edge, and slippage, dividends, splits and
taxes are ignored.

## Bonus: parameter sweep (B3)

- `python main.py --sweep` grids fast 5-30 x slow 30-100, ranked
  by Sharpe, into `output/sweep_results.csv`.
- Best in-sample: AAPL 30/50, GOOGL 15/30, MSFT 15/50.
- Warning: best pair on past data is probably overfitted.

## With more time

All main tasks and bonus B3 are done; with more time I would add
walk-forward out-of-sample testing, slippage modelling and a wider
stock universe (bonuses B1 live data and B2 second strategy were
not attempted).

## Web interface (optional)

- Gradient dashboard: stock tabs, live sliders, presets,
  all-stocks comparison, charts with buy/sell markers, metric
  cards, sortable trades, CSV/JSON download, cleaning report,
  clickable sweep heatmap, dark/light theme.
- FastAPI backend imports the same core modules; JavaScript only
  draws. The CLI works without this folder.
- Free deploy: Render/Railway/Fly.io, build
  `pip install -r requirements.txt`, start
  `uvicorn web.app:app --host 0.0.0.0 --port $PORT`.
