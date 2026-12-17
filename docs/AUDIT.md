# Phase 1: Brief requirements and data audit

## Requirements from the brief (source of truth)

| ID | Requirement |
|---|---|
| R1 | `data_loader.py`: function reads raw CSV, returns clean pandas DataFrame |
| R2 | Find and handle the data-quality issues; document cleaning decisions |
| R3 | `strategy.py`: SMA crossover — buy when fast SMA crosses above slow SMA, sell and hold cash when it crosses below; long only, no short selling, no leverage |
| R4 | Defaults: fast 20, slow 50 (configurable), USD 100,000 per stock (configurable), 0.1% cost on every buy and sell, all available cash invested, each of the 3 stocks run independently |
| R5 | Strategy returns a trade log and an equity curve |
| R6 | `metrics.py`: total return %, CAGR, Sharpe (risk-free 4%, 252 days/year), max drawdown % with date range, number of trades, win rate %, average win vs average loss %, profit factor, buy-and-hold return — per stock, printed and saved |
| R7 | `trades.csv` columns exactly: symbol, entry_date, entry_price, exit_date, exit_price, shares, pnl, return_pct |
| R8 | `main.py`: full pipeline (load, clean, strategy, metrics, report) in one configurable command; outputs go to the `--output` folder |
| R9 | Output files: trades.csv, equity_curve.csv, equity_curve.png, report.json |
| R10 | README with 5 sections: Setup, How to run, Project structure, Data cleaning decisions, Results summary |
| R11 | Single zip `backtest_[yourname].zip` with the stated structure, including the original prices.csv |
| R12 | Bonus B3 (chosen): `--sweep` grid over fast/slow values, report best combination |
| R13 | Be ready to explain every line in a 30-minute follow-up call |
| R14 | (Added) pytest tests on hand-made data + fresh-venv run |
| R15 | (Added) Optional web UI in `web/`, reusing the same Python modules |
| R16 | (Added) PRD, SRS, diagrams, plan, interview prep in `docs/` |

No conflict was found between the working prompt and the brief. Two
prompt choices the brief leaves open are documented as assumptions
below (execution timing and fractional shares).

## prices.csv audit (2,271 raw rows, AAPL/GOOGL/MSFT)

Every count below was produced by code (`data_loader._audit_raw`,
printed in `output/report.json` under `data_cleaning`).

| Issue | Count | Fix | Reason | Effect on results |
|---|---|---|---|---|
| Mixed date formats | YYYY-MM-DD 2,062; DD-MM-YYYY 59; MM/DD/YYYY 150 | Parse each format explicitly; never let pandas guess | Verified, not assumed: dash dates have first part up to 31 and second part never above 12 (so DD-MM-YYYY); slash dates are the reverse (MM/DD/YYYY). Guessing would silently swap day/month on ambiguous rows | Wrong dates would scramble SMA order and invent or delete crossovers |
| Unsorted rows | 1,124 adjacent same-symbol rows go backwards in time (file is shuffled) | Sort by symbol, then date | SMAs and crossovers are time-ordered concepts | Unsorted input makes every SMA meaningless |
| Duplicate symbol-date rows | 45 extra copies in 45 groups; 44 identical after parsing, 1 differing only by missing volume; **0 groups with conflicting OHLC** | Keep one copy per (symbol, date), the most complete | A duplicated day would be counted twice in every SMA window | Removes double-counted days; no price information lost (no conflicts) |
| Missing close | 28 rows | Drop the row | Close drives the SMA; inventing one (e.g. forward-fill) fabricates a signal | Leaves a gap; SMA is over available trading rows, stated in README |
| Missing volume | 55 raw rows; 51 kept after dedupe/drops | Keep row, volume = NaN | Strategy never uses volume | None on results; data preserved for future use |
| Zero close | 5 rows | Drop | A real listed stock does not close at 0; it is a broker glitch | Prevents fake -100% returns and false crossovers |
| Negative close (-100) | 6 rows | Drop | Impossible price, clearly a sentinel/error value | Same as above |
| Spiked close outside low-high range | 26 rows total outside range (the 11 zero/negative above + 15 closes ~5x the day's range, e.g. AAPL 820.25 with high 166.83) | Drop any row with open/close outside [low, high] | Close cannot exceed the day's high; these are corrupted values | Prevents one bad row creating a huge fake gain/loss |
| Volume as text with commas | 84 rows, e.g. `"1,798,228"` | Strip commas, convert to numeric | Otherwise volume loads as text | None on strategy; column becomes usable |
| Weekend dates | 0 rows | No action; check kept in audit | US stocks do not trade Sat/Sun; a weekend row would signal a date-parse error | Confirms the date-format rule above is right |
| Gaps in trading days | Weekdays absent per symbol (before cleaning): AAPL 8, GOOGL 6, MSFT 10 | Do not fill | Without an exchange calendar, holidays cannot be separated from missing data; filling invents prices | SMA windows span slightly more calendar time around gaps; disclosed, not hidden |

Result: **2,271 raw -> 2,172 clean rows** (AAPL 725, GOOGL 728,
MSFT 719), 2023-01-03 to 2025-11-17. Removed: 45 duplicates +
54 rows with missing/impossible prices. Note the brief says "about
3 years"; the data actually spans 2.87 years.

## Assumptions (brief is silent, so these are stated choices)

1. **No look-ahead:** a crossover is known only after day t's close, so
   the trade executes at day t+1's open. Reason: trading at day t's
   close would use a price not known when the signal formed.
2. **Fractional shares:** all cash is invested exactly. Reason: brief
   says "use all your available cash"; whole shares would leave idle
   cash and add rounding noise. Real brokers may not allow this.
3. **Open position on the last day:** sold at the last close, cost
   applied, so final equity and the trade log are complete. (Did not
   occur in the default run: all three stocks ended in cash.)
4. **SMA warm-up:** no signal until both SMAs exist (first possible
   signal after `slow` closes, plus one day to compare). No partial
   windows.
5. **Cost in P&L:** buy shares = cash / (price x 1.001); sell proceeds
   = shares x price x 0.999. P&L and return % are net of both costs.
6. **Buy-and-hold:** same capital, buys at first close, sells at last
   close, pays the same cost both sides — comparable with the
   strategy. Raw price return is also reported in report.json.
7. **CAGR** uses actual calendar length (days / 365.25). **Sharpe**
   uses daily equity returns minus 4%/252, sample std, x sqrt(252);
   cash days count (equity flat), which is the honest portfolio view.
8. **Dropped rows are not replaced** (no forward-fill). Dividends,
   splits, slippage and taxes are ignored — none are in the data.
