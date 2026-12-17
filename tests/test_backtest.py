"""Hand-checkable tests: every expected value below is worked out by hand
in the comment next to it, on tiny made-up data.

Run from the project root:  python -m pytest tests/ -q
"""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_loader import load_prices
from metrics import compute_metrics
from strategy import run_strategy


def write_csv(tmp_path, rows):
    path = tmp_path / "prices.csv"
    header = "symbol,date,open,high,low,close,volume\n"
    path.write_text(header + "\n".join(rows) + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------- cleaning

def test_mixed_date_formats_are_parsed_by_rule_not_guessed(tmp_path):
    # 06-09-2024 must be 6 Sep (DD-MM-YYYY); 06/09/2024 must be 9 Jun
    # (MM/DD/YYYY). If pandas guessed, one of these would flip.
    path = write_csv(tmp_path, [
        "AAA,06-09-2024,10,11,9,10,100",
        "AAA,06/09/2024,10,11,9,10,100",
        "AAA,2024-01-15,10,11,9,10,100",
    ])
    df = load_prices(path)
    assert df["date"].dt.strftime("%Y-%m-%d").tolist() == [
        "2024-01-15", "2024-06-09", "2024-09-06",
    ]  # also proves rows come back sorted by date


def test_duplicates_keep_most_complete_copy(tmp_path):
    path = write_csv(tmp_path, [
        "AAA,2024-01-02,10,11,9,10,",        # copy missing volume
        "AAA,2024-01-02,10,11,9,10,500",     # complete copy wins
        "AAA,2024-01-03,10,11,9,10,600",
        "AAA,2024-01-03,10,11,9,10,600",     # exact duplicate
    ])
    df = load_prices(path)
    assert len(df) == 2
    assert float(df.iloc[0]["volume"]) == 500
    assert df.attrs["cleaning_report"]["duplicate_rows_removed"] == 2


def test_impossible_and_missing_prices_are_dropped(tmp_path):
    path = write_csv(tmp_path, [
        "AAA,2024-01-02,10,11,9,10,100",     # good
        "AAA,2024-01-03,10,11,9,,100",       # missing close
        "AAA,2024-01-04,10,11,9,0,100",      # zero close
        "AAA,2024-01-05,10,11,9,-100,100",   # negative close
        "AAA,2024-01-08,10,11,9,50,100",     # spike: close above high
        "AAA,2024-01-09,10,11,9,10,",        # missing volume: kept
        'AAA,2024-01-10,10,11,9,10,"1,234"',  # comma volume: kept, numeric
    ])
    df = load_prices(path)
    assert df["date"].dt.strftime("%Y-%m-%d").tolist() == [
        "2024-01-02", "2024-01-09", "2024-01-10",
    ]
    assert float(df.iloc[2]["volume"]) == 1234
    report = df.attrs["cleaning_report"]
    assert report["rows_dropped_invalid_ohlc"] == 4
    assert report["rows_with_missing_volume_kept"] == 1


# ---------------------------------------------------------------- strategy

def make_prices(closes, opens=None):
    opens = opens or closes
    dates = pd.bdate_range("2024-01-01", periods=len(closes))
    return pd.DataFrame({
        "symbol": "AAA",
        "date": dates,
        "open": [float(o) for o in opens],
        "high": [max(o, c) + 1 for o, c in zip(opens, closes)],
        "low": [min(o, c) - 1 for o, c in zip(opens, closes)],
        "close": [float(c) for c in closes],
        "volume": 100.0,
    })


# Closes: flat 10, jump to 20, back to 10. With fast=2, slow=3:
#   day 5 close: fast=(10+20)/2=15 > slow=(10+10+20)/3=13.33 -> cross up,
#                so the buy executes at day 6 open.
#   day 8 close: fast=(20+10)/2=15 < slow=(20+20+10)/3=16.67 -> cross down,
#                so the sell executes at day 9 open.
CLOSES = [10, 10, 10, 10, 20, 20, 20, 10, 10, 10]
OPENS = [10, 10, 10, 10, 10, 21, 20, 20, 9, 10]  # day6 open 21, day9 open 9


def test_crossover_executes_next_day_open_not_signal_close():
    trades, _ = run_strategy(
        make_prices(CLOSES, OPENS), fast_window=2, slow_window=3,
        starting_capital=2100, cost_rate=0,
    )
    assert len(trades) == 1
    trade = trades.iloc[0]
    # Entry is day 6 at its open (21), NOT day 5 at its close (20):
    # that one-day gap is the no-look-ahead rule.
    assert trade["entry_price"] == 21
    assert trade["exit_price"] == 9
    # 2100 / 21 = 100 shares; pnl = 100 * (9 - 21) = -1200.
    assert trade["shares"] == pytest.approx(100)
    assert trade["pnl"] == pytest.approx(-1200)
    assert trade["return_pct"] == pytest.approx(-1200 / 2100 * 100)


def test_costs_are_charged_on_both_sides():
    trades, _ = run_strategy(
        make_prices(CLOSES, OPENS), fast_window=2, slow_window=3,
        starting_capital=2100, cost_rate=0.001,
    )
    trade = trades.iloc[0]
    # shares = 2100 / (21 * 1.001); proceeds = shares * 9 * 0.999.
    expected_shares = 2100 / (21 * 1.001)
    expected_pnl = expected_shares * 9 * 0.999 - 2100
    assert trade["shares"] == pytest.approx(expected_shares)
    assert trade["pnl"] == pytest.approx(expected_pnl)
    assert trade["pnl"] < -1200  # costs make the loss worse, never better


def test_flat_prices_produce_zero_trades():
    trades, equity = run_strategy(
        make_prices([10] * 12), fast_window=2, slow_window=3,
        starting_capital=1000, cost_rate=0.001,
    )
    assert trades.empty
    assert list(trades.columns) == [
        "symbol", "entry_date", "entry_price", "exit_date",
        "exit_price", "shares", "pnl", "return_pct",
    ]
    assert equity["equity"].iloc[-1] == 1000  # cash untouched


def test_open_position_is_closed_at_final_close():
    # Cross up on day 5, never crosses down: force-sold at last close (20).
    trades, equity = run_strategy(
        make_prices([10, 10, 10, 10, 20, 20, 20], [10, 10, 10, 10, 10, 20, 20]),
        fast_window=2, slow_window=3, starting_capital=2000, cost_rate=0,
    )
    assert len(trades) == 1
    assert trades.iloc[0]["exit_price"] == 20
    assert equity["equity"].iloc[-1] == pytest.approx(2000)


def test_invalid_parameters_raise():
    prices = make_prices(CLOSES)
    with pytest.raises(ValueError):
        run_strategy(prices, fast_window=50, slow_window=20)
    with pytest.raises(ValueError):
        run_strategy(prices, fast_window=2, slow_window=3, starting_capital=-1)
    with pytest.raises(ValueError):
        run_strategy(prices, fast_window=2, slow_window=3, cost_rate=1.5)


# ----------------------------------------------------------------- metrics

def make_equity(values, closes=None):
    dates = pd.bdate_range("2024-01-01", periods=len(values))
    return pd.DataFrame({
        "date": dates, "symbol": "AAA",
        "close": closes or values, "equity": [float(v) for v in values],
    })


def make_trades(pnls):
    return pd.DataFrame({
        "symbol": ["AAA"] * len(pnls),
        "pnl": [float(p) for p in pnls],
        "return_pct": [float(p) / 10 for p in pnls],  # 1000 capital per trade
    })


def test_drawdown_and_sharpe_by_hand():
    # Equity 100 -> 110 -> 99 -> 132.
    # Worst fall: 110 to 99 = -10%, peak day 2, trough day 3.
    # Daily returns: +10%, -10%, +33.33%. Excess over 4%/252, mean/std
    # (sample) * sqrt(252) = 8.121 (worked out independently).
    metrics = compute_metrics(
        make_trades([]), make_equity([100, 110, 99, 132]),
        starting_capital=100, cost_rate=0,
    )["AAA"]
    assert metrics["total_return_pct"] == pytest.approx(32.0)
    assert metrics["max_drawdown_pct"] == pytest.approx(-10.0)
    assert metrics["max_drawdown_peak_date"] == "2024-01-02"
    assert metrics["max_drawdown_trough_date"] == "2024-01-03"
    assert metrics["sharpe_ratio"] == pytest.approx(8.121, abs=0.001)


def test_profit_factor_with_no_losses_is_none_not_a_crash():
    metrics = compute_metrics(
        make_trades([50, 30]), make_equity([100, 180]),
        starting_capital=100, cost_rate=0,
    )["AAA"]
    assert metrics["win_rate_pct"] == 100.0
    assert metrics["profit_factor"] is None  # infinite: reported as n/a
    assert metrics["avg_loss_pct"] is None


def test_zero_trades_metrics_are_safe():
    metrics = compute_metrics(
        make_trades([]), make_equity([100, 100, 100]),
        starting_capital=100, cost_rate=0,
    )["AAA"]
    assert metrics["num_trades"] == 0
    assert metrics["win_rate_pct"] is None
    assert metrics["profit_factor"] is None
    assert metrics["total_return_pct"] == 0.0


def test_buy_and_hold_pays_same_costs():
    # Close 100 -> 110, capital 1000, cost 0.1% both sides:
    # shares = 1000/(100*1.001); final = shares*110*0.999.
    metrics = compute_metrics(
        make_trades([]), make_equity([1000, 1000], closes=[100, 110]),
        starting_capital=1000, cost_rate=0.001,
    )["AAA"]
    expected = (1000 / (100 * 1.001) * 110 * 0.999 / 1000 - 1) * 100
    assert metrics["buy_and_hold_return_pct"] == pytest.approx(expected)
    assert metrics["buy_and_hold_price_return_pct"] == pytest.approx(10.0)
