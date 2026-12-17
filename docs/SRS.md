# SRS: SMA Crossover Backtesting Tool

## Functional requirements
- FR1 Load `prices.csv` (columns symbol, date, open, high, low, close,
  volume) as text first, then parse explicitly.
- FR2 Parse dates in exactly three formats: `%Y-%m-%d`, `%d-%m-%Y`,
  `%m/%d/%Y`. Unparseable rows are dropped and counted.
- FR3 Remove duplicate (symbol, date) rows, keeping the most complete.
- FR4 Drop rows with missing/non-positive OHLC, high < low, or
  open/close outside [low, high]. Keep missing-volume rows.
- FR5 Sort by symbol and date; attach a cleaning/audit report.
- FR6 Per symbol: fast/slow SMA of close (full windows only). Cross up
  (prev fast <= prev slow, now fast > slow) while flat -> buy signal.
  Cross down while holding -> sell signal.
- FR7 Signals execute at the next trading day's open (no look-ahead).
- FR8 Buy invests all cash: shares = cash / (open x (1 + cost)).
  Sell: proceeds = shares x open x (1 - cost). Long only.
- FR9 Open position on the final day is sold at the final close.
- FR10 Compute all metrics below per symbol; print and save them.
- FR11 `--sweep` runs the grid fast [5,10,15,20,25,30] x slow
  [30,40,50,60,80,100] (fast < slow), ranks by Sharpe, warns about
  overfitting.
- FR12 Web API reuses FR1-FR11 code; the browser only renders.

## Non-functional requirements
- Python 3.10+; dependencies pinned by lower bounds in requirements.txt.
- Deterministic: same input + parameters -> same output.
- Simple readable code over clever code (follow-up call, R13).
- CLI works without the web folder; web works without CLI outputs.
- Full run (incl. sweep) completes in seconds on a laptop.

## Inputs
- CLI: `--input` (default prices.csv), `--output` (default output),
  `--fast` 20, `--slow` 50, `--capital` 100000 per symbol,
  `--cost`/`--cost-rate` 0.001, `--risk-free-rate` 0.04, `--sweep`.
- Web: same parameters as JSON to `POST /api/backtest`.

## Outputs
- Terminal summary per symbol.
- `output/trades.csv` — exact columns R7.
- `output/equity_curve.csv` — date, symbol, close, fast_sma,
  slow_sma, cash, shares, equity, in_position.
- `output/equity_curve.png` — equity + drawdown chart.
- `output/report.json` — parameters, assumptions, cleaning report,
  metrics. `output/sweep_results.csv` only with `--sweep`.

## Validation and error handling
- fast >= slow, non-positive windows/capital, cost outside [0, 1):
  clear error, exit code 2 (argparse) / HTTP 422 (web).
- Missing input file: clear message naming the path and the fix.
- Missing columns or zero usable rows after cleaning: ValueError
  with the reason, surfaced as a clean CLI error.
- Unknown web symbol: HTTP 404 listing available symbols.
- Zero trades / no losses: win rate, avg loss, profit factor are
  `null` in JSON and `n/a` on screen — never a crash or fake 0.

## Metric formulas (exact)
- Total return % = (final_equity / capital - 1) x 100.
- CAGR % = ((final_equity / capital) ^ (1 / years) - 1) x 100,
  years = (end_date - start_date).days / 365.25.
- Daily return r_t = equity_t / equity_{t-1} - 1.
  Sharpe = mean(r - 0.04/252) / sample_std(r - 0.04/252) x sqrt(252).
- Drawdown_t = equity_t / max(equity_0..t) - 1. Max drawdown is the
  minimum; peak date is the highest equity before that trough.
- Win rate % = trades with pnl > 0 / total trades x 100.
- Avg win/loss % = mean return_pct of winning / losing trades,
  return_pct = pnl / cash_spent_on_entry x 100 (net of costs).
- Profit factor = gross profit / |gross loss| (null if no losses).
- Buy-and-hold: shares = capital / (first_close x (1+cost));
  final = shares x last_close x (1-cost); return as total return.

## Traceability
| Brief ID | Implemented in | Tested by |
|---|---|---|
| R1, R2 | data_loader.load_prices, _audit_raw | test_mixed_date_formats..., test_duplicates..., test_impossible... |
| R3, R4, R5 | strategy.run_strategy, _run_single_symbol | test_crossover_executes_next_day_open..., test_costs..., test_flat_prices..., test_open_position... |
| R6 | metrics.compute_metrics, format_summary | test_drawdown_and_sharpe_by_hand, test_profit_factor..., test_zero_trades..., test_buy_and_hold... |
| R7, R8, R9 | main.main, plot_equity | fresh-venv run; trades.csv header check |
| R10 | README.md | manual read |
| R11 | zip layout | unzip -l check |
| R12 | sweep.run_sweep, main --sweep | CLI sweep run, /api/sweep |
| R13 | docs/INTERVIEW_PREP.md | mock Q&A |
| R14 | tests/test_backtest.py | pytest (12 tests) |
| R15 | web/app.py, web/static/* | live server + curl checks |
| R16 | docs/*.md | manual read |
