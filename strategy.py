"""SMA crossover strategy.

Rules:
- Buy (all available cash, fractional shares, long only) when the fast
  SMA crosses above the slow SMA.
- Sell everything and hold cash when the fast SMA crosses below the
  slow SMA.
- A crossover is only known after that day's close, so orders execute
  at the *next* trading day's open. This avoids using a price that was
  not yet known when the signal formed.
- A cost (default 0.1%) is charged on every buy and every sell.
- Each symbol is run independently with its own starting capital.
- If a position is still open on the last day it is sold at the last
  close (cost applied) so the trade log and final equity are complete.
"""

import pandas as pd

TRADE_COLUMNS = [
    "symbol",
    "entry_date",
    "entry_price",
    "exit_date",
    "exit_price",
    "shares",
    "pnl",
    "return_pct",
]

EQUITY_COLUMNS = [
    "date",
    "symbol",
    "close",
    "fast_sma",
    "slow_sma",
    "cash",
    "shares",
    "equity",
    "in_position",
]


def _validate(fast_window: int, slow_window: int, capital: float, cost_rate: float) -> None:
    if fast_window < 1 or slow_window < 1:
        raise ValueError("SMA windows must be positive.")
    if fast_window >= slow_window:
        raise ValueError("Fast window must be smaller than slow window.")
    if capital <= 0:
        raise ValueError("Starting capital must be positive.")
    if not 0 <= cost_rate < 1:
        raise ValueError("Cost rate must be between 0 and 1 (e.g. 0.001 for 0.1%).")


def _run_single_symbol(
    symbol: str,
    data: pd.DataFrame,
    fast_window: int,
    slow_window: int,
    starting_capital: float,
    cost_rate: float,
) -> tuple[list[dict], list[dict]]:
    data = data.sort_values("date").reset_index(drop=True).copy()
    data["fast_sma"] = data["close"].rolling(fast_window).mean()
    data["slow_sma"] = data["close"].rolling(slow_window).mean()

    cash = float(starting_capital)
    shares = 0.0
    entry: dict | None = None  # entry_date, entry_price, cash_spent
    pending_order: str | None = None  # "buy" / "sell" for next open
    trades: list[dict] = []
    equity_rows: list[dict] = []

    rows = list(data.itertuples(index=False))
    for i, row in enumerate(rows):
        # 1) Execute yesterday's signal at today's open.
        if pending_order == "buy" and shares == 0:
            entry = {
                "entry_date": row.date,
                "entry_price": float(row.open),
                "cash_spent": cash,
            }
            shares = cash / (row.open * (1 + cost_rate))
            cash = 0.0
        elif pending_order == "sell" and shares > 0 and entry is not None:
            proceeds = shares * row.open * (1 - cost_rate)
            pnl = proceeds - entry["cash_spent"]
            trades.append(
                {
                    "symbol": symbol,
                    "entry_date": entry["entry_date"],
                    "entry_price": entry["entry_price"],
                    "exit_date": row.date,
                    "exit_price": float(row.open),
                    "shares": shares,
                    "pnl": pnl,
                    "return_pct": pnl / entry["cash_spent"] * 100,
                }
            )
            cash = proceeds
            shares = 0.0
            entry = None
        pending_order = None

        # 2) Check for a crossover at today's close; it trades tomorrow.
        if i > 0:
            prev = rows[i - 1]
            values = (prev.fast_sma, prev.slow_sma, row.fast_sma, row.slow_sma)
            if all(pd.notna(v) for v in values):
                crossed_up = prev.fast_sma <= prev.slow_sma and row.fast_sma > row.slow_sma
                crossed_down = prev.fast_sma >= prev.slow_sma and row.fast_sma < row.slow_sma
                if crossed_up and shares == 0:
                    pending_order = "buy"
                elif crossed_down and shares > 0:
                    pending_order = "sell"

        # 3) Mark the portfolio to today's close.
        equity_rows.append(
            {
                "date": row.date,
                "symbol": symbol,
                "close": float(row.close),
                "fast_sma": row.fast_sma,
                "slow_sma": row.slow_sma,
                "cash": cash,
                "shares": shares,
                "equity": cash + shares * row.close,
                "in_position": shares > 0,
            }
        )

    # Force-close any open position at the final close (cost applied).
    if shares > 0 and entry is not None and rows:
        last = rows[-1]
        proceeds = shares * last.close * (1 - cost_rate)
        pnl = proceeds - entry["cash_spent"]
        trades.append(
            {
                "symbol": symbol,
                "entry_date": entry["entry_date"],
                "entry_price": entry["entry_price"],
                "exit_date": last.date,
                "exit_price": float(last.close),
                "shares": shares,
                "pnl": pnl,
                "return_pct": pnl / entry["cash_spent"] * 100,
            }
        )
        equity_rows[-1].update(
            {"cash": proceeds, "shares": 0.0, "equity": proceeds, "in_position": False}
        )

    return trades, equity_rows


def run_strategy(
    prices: pd.DataFrame,
    fast_window: int = 20,
    slow_window: int = 50,
    starting_capital: float = 100_000.0,
    cost_rate: float = 0.001,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run the SMA crossover independently for every symbol in *prices*.

    Returns (trade_log, equity_curve) as DataFrames.
    """
    _validate(fast_window, slow_window, starting_capital, cost_rate)

    all_trades: list[dict] = []
    all_equity: list[dict] = []
    for symbol, group in prices.groupby("symbol", sort=True):
        trades, equity = _run_single_symbol(
            str(symbol), group, fast_window, slow_window, starting_capital, cost_rate
        )
        all_trades.extend(trades)
        all_equity.extend(equity)

    trade_log = pd.DataFrame(all_trades, columns=TRADE_COLUMNS)
    if not trade_log.empty:
        trade_log = trade_log.sort_values(["symbol", "entry_date"]).reset_index(drop=True)

    equity_curve = pd.DataFrame(all_equity, columns=EQUITY_COLUMNS)
    if not equity_curve.empty:
        equity_curve = equity_curve.sort_values(["symbol", "date"]).reset_index(drop=True)

    return trade_log, equity_curve
