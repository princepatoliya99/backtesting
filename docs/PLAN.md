# Phase 4: Implementation plan (from the diagrams)

| # | Task | File / function | Inputs | Outputs | IDs | Tested by |
|---|---|---|---|---|---|---|
| 1 | Audit raw CSV | data_loader._audit_raw | raw rows | issue counts | R2 | report.json counts vs manual audit |
| 2 | Parse 3 date formats | data_loader._parse_dates | date text | datetime column | R1, R2 | test_mixed_date_formats... |
| 3 | Dedupe + drop impossible rows | data_loader.load_prices | raw CSV path | clean DataFrame + report | R1, R2 | test_duplicates..., test_impossible... |
| 4 | Validate parameters | strategy._validate, main.parse_args | fast/slow/capital/cost | error or ok | R4, R8 | test_invalid_parameters_raise; CLI bad-input runs |
| 5 | SMA + crossover state machine | strategy._run_single_symbol | one symbol's rows | trades, equity rows | R3-R5 | test_crossover..., test_costs..., test_flat..., test_open_position... |
| 6 | Run all symbols | strategy.run_strategy | clean DataFrame | trade log, equity curve | R3-R5 | default run: 20 trades total |
| 7 | Metrics + formulas | metrics.compute_metrics | trades, equity | per-symbol dict | R6 | test_drawdown_and_sharpe..., profit factor, zero trades, buy-and-hold |
| 8 | Terminal summary | metrics.format_summary | metrics dict | text | R6, R8 | default run output |
| 9 | CLI pipeline + files + chart | main.main, plot_equity | CLI args | output/ 4 files | R7-R9 | fresh-venv run; header check |
| 10 | Parameter sweep | sweep.run_sweep | clean DataFrame | ranked grid | R12 | --sweep run; /api/sweep |
| 11 | README + docs | README.md, docs/* | run results | documentation | R10, R13, R16 | read-through; numbers traced to report.json |
| 12 | Web API | web/app.py | JSON params | JSON results | R15 | live server + curl (meta/backtest/sweep/422) |
| 13 | Web frontend | web/static/* | API JSON | charts/table/heatmap | R15 | browser load; API contract above |
| 14 | Package zip | backtest_princepatoliya.zip | project folder | submission zip | R11 | unzip -l; unzip to temp and re-run |
