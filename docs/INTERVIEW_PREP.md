# Interview prep: explain every file, then 15 likely questions

## File by file, in simple language

**data_loader.py** — turns the messy CSV into a clean table.
Reads everything as text first so nothing is silently converted.
Parses the three date formats one by one with explicit formats.
Counts every problem (audit) before dropping anything. Removes
duplicate days keeping the fullest copy. Drops rows with missing or
impossible prices instead of inventing prices. Keeps rows missing
only volume. Sorts by stock and date, attaches the cleaning report.

**strategy.py** — the trading rule, one stock at a time.
Computes fast/slow SMAs of the close. Walks day by day: first execute
yesterday's queued order at today's open, then check today's close
for a crossover and queue tomorrow's order, then mark equity to
today's close. Buy = all cash into fractional shares, cost included.
Sell = everything back to cash, trade logged. Open position at the
end is sold at the final close. Returns trade log + equity curve.

**metrics.py** — turns trades + equity into the report numbers.
Total return and CAGR from final equity; Sharpe from daily equity
returns minus 4%/252; max drawdown from equity vs its running peak,
with peak/trough dates; win rate, average win/loss and profit factor
from net trade P&L; buy-and-hold with the same costs. Also formats
the terminal summary and provides the web chart series helpers.

**sweep.py** — bonus B3. Loops fast/slow pairs, re-runs the same
strategy + metrics, ranks by Sharpe. Shared by CLI and web.

**main.py** — the one command. Parses arguments, validates them,
calls loader -> strategy -> metrics, writes the four output files,
draws the equity/drawdown PNG, prints the summary, runs the sweep
if asked. No trading logic of its own.

**web/app.py + web/static/** — optional UI. FastAPI loads the clean
data once, exposes /api/meta, /api/backtest, /api/sweep, and imports
the same core modules. The HTML/CSS/JS only sends parameters and
draws what the API returns (Chart.js); no logic in JavaScript.

**tests/test_backtest.py** — 12 tests on tiny hand-made data where
the answer is worked out by hand in comments: date rules, dedupe,
bad-price drops, next-open execution, costs, zero trades, drawdown,
Sharpe, profit factor with no losses, buy-and-hold costs.

## 15 likely questions (short model answers)

1. **Why trade at next day's open, not the signal day's close?**
   The crossover is only known after that close prints. Trading at
   the same close is look-ahead bias — using information from the
   future. Next open is the first price actually available.
2. **How do you know dash dates are DD-MM-YYYY?**
   From the data: first part reaches 31, second never exceeds 12.
   Slash dates are the reverse. I parse each format explicitly
   instead of letting pandas guess ambiguous rows.
3. **Why drop bad rows instead of forward-filling?**
   Filling invents a price and can create or hide a crossover.
   Dropping is honest; the cost is small gaps, which I disclose.
4. **Why keep rows with missing volume?**
   The strategy never uses volume, so dropping them would lose real
   price days for no benefit.
5. **Duplicate days with different values — what then?**
   In this file there were none with conflicting prices; copies
   differed only in volume. Code keeps the most complete copy, so a
   conflict would keep the fuller record, and the audit counts it.
6. **Fractional shares — realistic?**
   It's an assumption, stated in the README. The brief says use all
   cash; fractional shares do that exactly. Whole shares would
   leave idle cash and rounding noise.
7. **How does cost enter P&L?**
   Buy: shares = cash / (price x 1.001). Sell: proceeds = shares x
   price x 0.999. So P&L and return % are net of both 0.1% costs.
8. **What happens in the SMA warm-up?**
   Nothing: no signal until both SMAs have full windows and a
   previous day to compare. The account sits in cash.
9. **Position still open at the end?**
   Sold at the final close with cost, so final equity is real cash
   and the trade log is complete. Didn't happen in the default run.
10. **Sharpe formula and why cash days count?**
    Daily equity returns minus 4%/252, mean over sample std, times
    sqrt(252). Cash days are part of the portfolio's real experience,
    so they stay in; excluding them would flatter the strategy.
11. **Profit factor when there are no losses?**
    It's infinite, so I report null / n/a instead of crashing or
    printing a fake number. Same for win rate with zero trades.
12. **Why did it lose on GOOGL but buy-and-hold gained?**
    SMA crossover is a trend follower: it enters late, exits late,
    and gets whipsawed in sideways moves. GOOGL rose overall but
    chopped enough that entries/exits gave back the gains.
13. **Is the best sweep pair the one to trade?**
    No — it was selected on the same data it's judged on, so it's
    probably overfitted. I'd validate on out-of-sample /
    walk-forward data before trusting any pair.
14. **What does the backtest ignore?**
    Slippage, dividends, splits, taxes, borrow/liquidity limits,
    and the gaps from dropped rows. Also only 3 stocks, one period,
    6-8 trades each — too small to prove an edge.
15. **How do CLI and web stay consistent?**
    Both import the same data_loader/strategy/metrics/sweep modules.
    JavaScript only renders API results; there is one implementation
    of every rule, so the numbers cannot diverge.

## Numbers to know cold
- 2,271 raw -> 2,172 clean rows; 45 duplicates, 54 bad-price rows.
- AAPL -23.67% (B&H -30.42%), GOOGL -1.17% (B&H +13.91%),
  MSFT +7.78% (B&H -26.46%). 6/8/6 trades.
- Verdict: only MSFT made money; Sharpe <= ~0; would not trade it.
