"""Bonus B3: parameter sweep over fast/slow SMA windows.

The sweep re-runs the exact same strategy and metrics code for every
(fast, slow) pair in a small grid and ranks the pairs by Sharpe ratio.
It is shared by the CLI (``python main.py --sweep``) and the web UI so
both always agree.

Warning: the best pair is chosen on the same data it is judged on, so
it is probably overfitted. Treat it as a sensitivity check, not as
evidence the pair will work on future data.
"""

import pandas as pd

from metrics import compute_metrics
from strategy import run_strategy

SWEEP_FAST_WINDOWS = [5, 10, 15, 20, 25, 30]
SWEEP_SLOW_WINDOWS = [30, 40, 50, 60, 80, 100]


def run_sweep(
    prices: pd.DataFrame,
    capital: float = 100_000.0,
    cost_rate: float = 0.001,
    risk_free_rate: float = 0.04,
) -> pd.DataFrame:
    """Grid-search fast/slow windows; rank by Sharpe ratio per symbol."""
    rows = []
    for symbol, group in prices.groupby("symbol", sort=True):
        for fast in SWEEP_FAST_WINDOWS:
            for slow in SWEEP_SLOW_WINDOWS:
                if fast >= slow:
                    continue
                trades, equity = run_strategy(group, fast, slow, capital, cost_rate)
                metrics = compute_metrics(
                    trades, equity, capital, cost_rate, risk_free_rate
                )[str(symbol)]
                rows.append(
                    {
                        "symbol": symbol,
                        "fast": fast,
                        "slow": slow,
                        "total_return_pct": metrics["total_return_pct"],
                        "sharpe_ratio": metrics["sharpe_ratio"],
                        "max_drawdown_pct": metrics["max_drawdown_pct"],
                        "num_trades": metrics["num_trades"],
                    }
                )
    return pd.DataFrame(rows).sort_values(
        ["symbol", "sharpe_ratio"], ascending=[True, False]
    ).reset_index(drop=True)
