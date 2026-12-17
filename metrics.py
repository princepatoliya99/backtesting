"""Performance metrics for a finished backtest.

Definitions:
- Total return / CAGR come from the equity curve. CAGR uses the actual
  calendar length of the period (days / 365.25).
- Sharpe uses daily equity returns, a 4% annual risk-free rate spread
  over 252 trading days, and annualises with sqrt(252).
- Maximum drawdown is the worst peak-to-trough fall in equity, with the
  peak and trough dates.
- Trade statistics use net P&L (after trading costs). return_pct for a
  trade is P&L divided by the cash spent entering it.
- Buy-and-hold invests the same capital at the first close and sells at
  the last close, paying the same cost rate on both sides, so it is
  comparable with the strategy. The raw price return is also reported.
"""

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252


def _symbol_metrics(
    trades: pd.DataFrame,
    equity: pd.DataFrame,
    starting_capital: float,
    cost_rate: float,
    risk_free_rate: float,
) -> dict:
    equity = equity.sort_values("date").reset_index(drop=True)
    start_date = equity["date"].iloc[0]
    end_date = equity["date"].iloc[-1]
    final_equity = float(equity["equity"].iloc[-1])

    total_return_pct = (final_equity / starting_capital - 1) * 100

    years = (end_date - start_date).days / 365.25
    if years > 0 and final_equity > 0:
        cagr_pct = ((final_equity / starting_capital) ** (1 / years) - 1) * 100
    else:
        cagr_pct = 0.0

    daily_returns = equity["equity"].pct_change().dropna()
    excess_returns = daily_returns - risk_free_rate / TRADING_DAYS_PER_YEAR
    if len(excess_returns) > 1 and excess_returns.std(ddof=1) > 0:
        sharpe_ratio = float(
            excess_returns.mean() / excess_returns.std(ddof=1)
            * np.sqrt(TRADING_DAYS_PER_YEAR)
        )
    else:
        sharpe_ratio = 0.0

    running_peak = equity["equity"].cummax()
    drawdown = equity["equity"] / running_peak - 1
    trough_index = int(drawdown.idxmin())
    peak_index = int(equity.loc[:trough_index, "equity"].idxmax())
    max_drawdown_pct = float(drawdown.iloc[trough_index] * 100)

    wins = trades[trades["pnl"] > 0] if not trades.empty else trades
    losses = trades[trades["pnl"] <= 0] if not trades.empty else trades
    gross_profit = float(wins["pnl"].sum()) if not wins.empty else 0.0
    gross_loss = float(losses["pnl"].sum()) if not losses.empty else 0.0

    first_close = float(equity["close"].iloc[0])
    last_close = float(equity["close"].iloc[-1])
    buy_hold_shares = starting_capital / (first_close * (1 + cost_rate))
    buy_hold_final = buy_hold_shares * last_close * (1 - cost_rate)

    return {
        "start_date": start_date.strftime("%Y-%m-%d"),
        "end_date": end_date.strftime("%Y-%m-%d"),
        "starting_capital": float(starting_capital),
        "final_equity": final_equity,
        "total_return_pct": float(total_return_pct),
        "cagr_pct": float(cagr_pct),
        "sharpe_ratio": sharpe_ratio,
        "max_drawdown_pct": max_drawdown_pct,
        "max_drawdown_peak_date": equity["date"].iloc[peak_index].strftime("%Y-%m-%d"),
        "max_drawdown_trough_date": equity["date"].iloc[trough_index].strftime("%Y-%m-%d"),
        "num_trades": int(len(trades)),
        "win_rate_pct": float(len(wins) / len(trades) * 100) if len(trades) else None,
        "avg_win_pct": float(wins["return_pct"].mean()) if not wins.empty else None,
        "avg_loss_pct": float(losses["return_pct"].mean()) if not losses.empty else None,
        "profit_factor": (gross_profit / abs(gross_loss)) if gross_loss < 0 else None,
        "buy_and_hold_return_pct": float((buy_hold_final / starting_capital - 1) * 100),
        "buy_and_hold_price_return_pct": float((last_close / first_close - 1) * 100),
    }


def compute_metrics(
    trades: pd.DataFrame,
    equity_curve: pd.DataFrame,
    starting_capital: float = 100_000.0,
    cost_rate: float = 0.001,
    risk_free_rate: float = 0.04,
) -> dict[str, dict]:
    """Return {symbol: metrics} for every symbol in the equity curve."""
    results: dict[str, dict] = {}
    for symbol, equity in equity_curve.groupby("symbol", sort=True):
        symbol_trades = (
            trades[trades["symbol"] == symbol] if not trades.empty else trades
        )
        results[str(symbol)] = _symbol_metrics(
            symbol_trades, equity, starting_capital, cost_rate, risk_free_rate
        )
    return results


def _fmt(value: float | None, suffix: str = "", decimals: int = 2) -> str:
    if value is None:
        return "n/a"
    return f"{value:,.{decimals}f}{suffix}"


def format_summary(results: dict[str, dict]) -> str:
    """Human-readable per-symbol summary for the terminal."""
    lines = []
    for symbol, m in results.items():
        lines.append(f"\n{symbol}  ({m['start_date']} to {m['end_date']})")
        lines.append(
            f"  Final equity      : USD {_fmt(m['final_equity'])}"
            f"  (from USD {_fmt(m['starting_capital'], decimals=0)})"
        )
        lines.append(f"  Total return      : {_fmt(m['total_return_pct'], '%')}")
        lines.append(f"  CAGR              : {_fmt(m['cagr_pct'], '%')}")
        lines.append(f"  Sharpe ratio      : {_fmt(m['sharpe_ratio'], decimals=3)}")
        lines.append(
            f"  Max drawdown      : {_fmt(m['max_drawdown_pct'], '%')}"
            f"  ({m['max_drawdown_peak_date']} -> {m['max_drawdown_trough_date']})"
        )
        lines.append(f"  Trades            : {m['num_trades']}")
        lines.append(f"  Win rate          : {_fmt(m['win_rate_pct'], '%', 1)}")
        lines.append(f"  Avg win / avg loss: {_fmt(m['avg_win_pct'], '%')} / {_fmt(m['avg_loss_pct'], '%')}")
        lines.append(f"  Profit factor     : {_fmt(m['profit_factor'], decimals=3)}")
        lines.append(
            f"  Buy-and-hold      : {_fmt(m['buy_and_hold_return_pct'], '%')}"
            "  (net of same costs)"
        )
    return "\n".join(lines)


def buy_and_hold_equity(
    equity: pd.DataFrame, starting_capital: float, cost_rate: float
) -> pd.Series:
    """Daily buy-and-hold equity for one symbol's equity curve.

    Buys at the first close (cost applied). The final day also pays the
    exit cost, matching ``buy_and_hold_return_pct`` exactly; earlier days
    are marked to market before any exit cost.
    """
    equity = equity.sort_values("date").reset_index(drop=True)
    shares = starting_capital / (float(equity["close"].iloc[0]) * (1 + cost_rate))
    series = shares * equity["close"]
    series.iloc[-1] = series.iloc[-1] * (1 - cost_rate)
    return series


def drawdown_pct(equity: pd.DataFrame) -> pd.Series:
    """Daily drawdown in percent: equity versus its running peak."""
    equity = equity.sort_values("date").reset_index(drop=True)
    return (equity["equity"] / equity["equity"].cummax() - 1) * 100
