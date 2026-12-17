"""Run the full backtest pipeline with one command.

Examples:
    python main.py
    python main.py --fast 10 --slow 30 --capital 50000
    python main.py --fast 20 --slow 50 --capital 100000 --cost 0.001 --output output

Outputs (in the --output folder):
    trades.csv        one row per completed trade
    equity_curve.csv  daily equity per symbol
    equity_curve.png  equity and drawdown chart
    report.json       parameters, cleaning summary and metrics
    sweep_results.csv only with --sweep (bonus B3)
"""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # write PNGs without needing a display
import matplotlib.pyplot as plt
import pandas as pd

from data_loader import load_prices
from metrics import compute_metrics, format_summary
from strategy import run_strategy
from sweep import run_sweep


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="SMA crossover backtest (long only, per symbol)."
    )
    parser.add_argument("--input", default="prices.csv", help="Raw price CSV.")
    parser.add_argument("--output", default="output", help="Output folder.")
    parser.add_argument("--fast", type=int, default=20, help="Fast SMA window.")
    parser.add_argument("--slow", type=int, default=50, help="Slow SMA window.")
    parser.add_argument(
        "--capital", type=float, default=100_000.0,
        help="Starting capital per symbol (USD).",
    )
    parser.add_argument(
        "--cost", "--cost-rate", dest="cost_rate", type=float, default=0.001,
        help="Trading cost per buy/sell as a fraction (0.001 = 0.1%%).",
    )
    parser.add_argument(
        "--risk-free-rate", type=float, default=0.04,
        help="Annual risk-free rate for the Sharpe ratio (0.04 = 4%%).",
    )
    parser.add_argument(
        "--sweep", action="store_true",
        help="Bonus B3: also grid-search fast/slow windows.",
    )
    args = parser.parse_args()

    if args.fast >= args.slow:
        parser.error("--fast must be smaller than --slow.")
    if args.fast < 1 or args.slow < 1:
        parser.error("SMA windows must be positive.")
    if args.capital <= 0:
        parser.error("--capital must be positive.")
    if not 0 <= args.cost_rate < 1:
        parser.error("--cost must be between 0 and 1 (e.g. 0.001 for 0.1%).")
    return args


def plot_equity(equity_curve: pd.DataFrame, output_path: Path) -> None:
    """Save a two-panel chart: equity (top) and drawdown % (bottom)."""
    fig, (ax_equity, ax_drawdown) = plt.subplots(
        2, 1, figsize=(11, 7), sharex=True,
        gridspec_kw={"height_ratios": [3, 1]},
    )
    for symbol, group in equity_curve.groupby("symbol", sort=True):
        group = group.sort_values("date")
        ax_equity.plot(group["date"], group["equity"], label=symbol, linewidth=1.4)
        drawdown_pct = (group["equity"] / group["equity"].cummax() - 1) * 100
        ax_drawdown.plot(group["date"], drawdown_pct, label=symbol, linewidth=1.1)

    ax_equity.set_title("SMA crossover backtest - equity per symbol")
    ax_equity.set_ylabel("Equity (USD)")
    ax_equity.grid(alpha=0.3)
    ax_equity.legend()

    ax_drawdown.set_ylabel("Drawdown (%)")
    ax_drawdown.set_xlabel("Date")
    ax_drawdown.grid(alpha=0.3)

    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)



def _rounded(value):
    """Round floats for a tidy report.json; leave everything else alone."""
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, dict):
        return {key: _rounded(item) for key, item in value.items()}
    return value


def main() -> None:
    args = parse_args()
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    if not Path(args.input).is_file():
        raise SystemExit(
            f"Error: input file not found: {args.input}. "
            "Run from the project folder or pass --input <path to prices.csv>."
        )
    try:
        prices = load_prices(args.input)
    except (ValueError, KeyError) as error:
        raise SystemExit(f"Error: could not load {args.input}: {error}")
    cleaning = prices.attrs["cleaning_report"]
    print(
        f"Loaded {cleaning['raw_rows']} raw rows -> {cleaning['clean_rows']} clean rows "
        f"({', '.join(cleaning['symbols'])}, "
        f"{cleaning['start_date']} to {cleaning['end_date']})."
    )
    print(
        f"Removed {cleaning['duplicate_rows_removed']} duplicates and "
        f"{cleaning['rows_dropped_invalid_ohlc']} rows with invalid prices."
    )

    trades, equity_curve = run_strategy(
        prices, args.fast, args.slow, args.capital, args.cost_rate
    )
    results = compute_metrics(
        trades, equity_curve, args.capital, args.cost_rate, args.risk_free_rate
    )

    trades_out = trades.copy()
    equity_out = equity_curve.copy()
    for frame, columns in (
        (trades_out, ["entry_date", "exit_date"]),
        (equity_out, ["date"]),
    ):
        for column in columns:
            if column in frame.columns and not frame.empty:
                frame[column] = pd.to_datetime(frame[column]).dt.strftime("%Y-%m-%d")

    trades_out.to_csv(output_dir / "trades.csv", index=False)
    equity_out.to_csv(output_dir / "equity_curve.csv", index=False)
    plot_equity(equity_curve, output_dir / "equity_curve.png")

    report = {
        "parameters": {
            "input": str(args.input),
            "fast_window": args.fast,
            "slow_window": args.slow,
            "starting_capital_per_symbol": args.capital,
            "cost_rate": args.cost_rate,
            "risk_free_rate": args.risk_free_rate,
        },
        "assumptions": [
            "Signal at close, executed at next trading day open.",
            "All-in fractional shares, long only, no leverage.",
            "Open position at the end is sold at the final close.",
            "Buy-and-hold pays the same cost rate on entry and exit.",
        ],
        "data_cleaning": cleaning,
        "results": results,
    }
    with open(output_dir / "report.json", "w", encoding="utf-8") as handle:
        json.dump(_rounded(report), handle, indent=2)

    print(
        f"\nSMA crossover results "
        f"(fast={args.fast}, slow={args.slow}, capital=USD {args.capital:,.0f} "
        f"per symbol, cost={args.cost_rate * 100:.2f}% per trade)"
    )
    print(format_summary(results))
    print(f"\nWrote trades.csv, equity_curve.csv, equity_curve.png, report.json to {output_dir}/")

    if args.sweep:
        sweep = run_sweep(prices, args.capital, args.cost_rate, args.risk_free_rate)
        sweep.to_csv(output_dir / "sweep_results.csv", index=False)
        print("\nParameter sweep - best Sharpe ratio per symbol:")
        for symbol, group in sweep.groupby("symbol", sort=True):
            best = group.iloc[0]
            print(
                f"  {symbol}: fast={int(best['fast'])}, slow={int(best['slow'])}, "
                f"return={best['total_return_pct']:.2f}%, "
                f"Sharpe={best['sharpe_ratio']:.3f}, trades={int(best['num_trades'])}"
            )
        print(
            "Caution: the best in-sample pair is likely overfitted; "
            "it is not evidence it will work out of sample."
        )
        print(f"Wrote sweep_results.csv to {output_dir}/")


if __name__ == "__main__":
    main()
