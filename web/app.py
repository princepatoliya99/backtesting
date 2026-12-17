"""FastAPI backend for the optional web interface.

This file contains no backtest logic of its own. It imports the same
``data_loader``, ``strategy``, ``metrics`` and ``sweep`` modules the CLI
uses, so the web numbers and the CLI numbers can never disagree. The
browser only draws what this API returns.

Run from the project root:
    uvicorn web.app:app --reload
Then open http://127.0.0.1:8000
"""

import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from data_loader import load_prices  # noqa: E402
from metrics import buy_and_hold_equity, compute_metrics, drawdown_pct  # noqa: E402
from strategy import run_strategy  # noqa: E402
from sweep import SWEEP_FAST_WINDOWS, SWEEP_SLOW_WINDOWS, run_sweep  # noqa: E402

app = FastAPI(title="SMA Crossover Backtest")

# Load and clean once at startup; every request reuses the clean frame.
PRICES = load_prices(PROJECT_ROOT / "prices.csv")
CLEANING_REPORT = PRICES.attrs["cleaning_report"]


class BacktestRequest(BaseModel):
    symbol: str = "AAPL"
    fast: int = Field(default=20, ge=1)
    slow: int = Field(default=50, ge=2)
    capital: float = Field(default=100_000, gt=0)
    cost: float = Field(default=0.001, ge=0, lt=1)


def _symbol_prices(symbol: str):
    symbol = symbol.upper()
    group = PRICES[PRICES["symbol"] == symbol]
    if group.empty:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown symbol '{symbol}'. Available: {CLEANING_REPORT['symbols']}",
        )
    return symbol, group


@app.get("/api/meta")
def meta() -> dict:
    """Symbols, date range and the data-cleaning report."""
    return {
        "symbols": CLEANING_REPORT["symbols"],
        "start_date": CLEANING_REPORT["start_date"],
        "end_date": CLEANING_REPORT["end_date"],
        "cleaning": CLEANING_REPORT,
    }


@app.post("/api/backtest")
def backtest(request: BacktestRequest) -> dict:
    """Run one backtest and return metrics, chart series and trades."""
    if request.fast >= request.slow:
        raise HTTPException(status_code=422, detail="Fast window must be smaller than slow window.")
    symbol, group = _symbol_prices(request.symbol)

    trades, equity = run_strategy(
        group, request.fast, request.slow, request.capital, request.cost
    )
    metrics = compute_metrics(trades, equity, request.capital, request.cost)[symbol]
    equity = equity.sort_values("date").reset_index(drop=True)
    equity["buy_hold_equity"] = buy_and_hold_equity(equity, request.capital, request.cost)
    equity["drawdown_pct"] = drawdown_pct(equity)

    def clean(value):
        # JSON has no NaN: warm-up SMA values become null (chart gaps).
        return None if value != value else float(value)

    series = [
        {
            "date": row.date.strftime("%Y-%m-%d"),
            "close": float(row.close),
            "fast_sma": clean(row.fast_sma),
            "slow_sma": clean(row.slow_sma),
            "equity": float(row.equity),
            "buy_hold_equity": float(row.buy_hold_equity),
            "drawdown_pct": float(row.drawdown_pct),
        }
        for row in equity.itertuples(index=False)
    ]
    trade_rows = [
        {
            "symbol": row.symbol,
            "entry_date": row.entry_date.strftime("%Y-%m-%d"),
            "entry_price": float(row.entry_price),
            "exit_date": row.exit_date.strftime("%Y-%m-%d"),
            "exit_price": float(row.exit_price),
            "shares": float(row.shares),
            "pnl": float(row.pnl),
            "return_pct": float(row.return_pct),
        }
        for row in trades.itertuples(index=False)
    ]
    return {"symbol": symbol, "metrics": metrics, "series": series, "trades": trade_rows}


@app.get("/api/sweep")
def sweep(symbol: str = "AAPL", capital: float = 100_000, cost: float = 0.001) -> dict:
    """Parameter-sweep grid for one symbol (Sharpe ratio per pair)."""
    if capital <= 0 or not 0 <= cost < 1:
        raise HTTPException(status_code=422, detail="Capital must be positive and cost between 0 and 1.")
    symbol, group = _symbol_prices(symbol)
    results = run_sweep(group, capital, cost)
    return {
        "symbol": symbol,
        "fast_windows": SWEEP_FAST_WINDOWS,
        "slow_windows": SWEEP_SLOW_WINDOWS,
        "rows": results.to_dict(orient="records"),
        "warning": "Best pair is chosen on the same data it is judged on: probably overfitted.",
    }


@app.get("/")
def index() -> FileResponse:
    return FileResponse(Path(__file__).parent / "static" / "index.html")


app.mount(
    "/static",
    StaticFiles(directory=Path(__file__).parent / "static"),
    name="static",
)
