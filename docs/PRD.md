# PRD: SMA Crossover Backtesting Tool

## Problem
The CTO wants to know whether a simple moving-average crossover would
have made money on 3 US stocks over ~3 years, using a messy broker
CSV that was never cleaned — and wants to re-run it later with
different parameters.

## User
- Primary: the CTO, re-running tests with different fast/slow windows,
  capital and cost, and reading a clear per-stock report.
- Secondary: the intern maintaining it, who must explain every line.

## Goals
- One command runs load -> clean -> strategy -> metrics -> report.
- Cleaning decisions are explicit, counted and documented.
- No look-ahead bias: signal at close, execution next open.
- Results comparable against buy-and-hold, net of the same costs.
- Optional web UI for exploring parameters without touching code.

## Non-goals
- Live trading, order placement, or investment advice.
- Short selling, leverage, multiple positions per stock.
- Live data fetching (bonus B1) and a second strategy (bonus B2) —
  B3 parameter sweep was chosen instead.
- Modelling slippage, dividends, splits or taxes (not in the data).

## Features
- Data loader: 3 date formats, dedupe, impossible-price removal,
  audit report attached to the clean frame.
- Strategy: long-only SMA crossover, all-in fractional shares,
  configurable windows/capital/cost, per-symbol independence.
- Metrics: total return, CAGR, Sharpe, max drawdown with dates,
  trades, win rate, avg win/loss, profit factor, buy-and-hold.
- Outputs: trades.csv, equity_curve.csv, equity_curve.png,
  report.json, printed summary.
- Bonus: `--sweep` parameter grid ranked by Sharpe, with an
  overfitting warning.
- Web UI (optional): FastAPI + charts, same Python logic as CLI.

## Success criteria
- `python main.py --fast 20 --slow 50 --capital 100000 --cost 0.001 --output output`
  runs from a fresh venv and writes all four output files.
- Hand-made tests pass (`python -m pytest tests/ -q`).
- Every number in the README comes from an actual run.
- Bad input (fast >= slow, negative capital, missing file) fails
  with a clear message, not a traceback.
