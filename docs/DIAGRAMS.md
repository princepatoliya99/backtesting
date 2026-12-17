# Diagrams

No ER diagram: there is no database; data flows CSV -> DataFrame -> files/API.

## 1. Use case
```mermaid
flowchart LR
  CTO((CTO)) --> A[Run backtest with parameters]
  CTO --> B[Read report and charts]
  CTO --> C[Run parameter sweep]
  CTO --> D[Explore in web UI]
  A --> E[Clean messy CSV]
  A --> F[Compute metrics vs buy-and-hold]
```
The CTO is the only actor; every use case ends in numbers they can act on.
Cleaning and metrics are included steps, not separate user actions.

## 2. Activity: full pipeline
```mermaid
flowchart TD
  S[Start: python main.py] --> V{Valid parameters and file?}
  V -- no --> E[Clear error, exit]
  V -- yes --> L[Load and clean prices.csv]
  L --> R[Run strategy per symbol]
  R --> M[Compute metrics]
  M --> W[Write trades/equity/chart/report]
  W --> P[Print summary]
  P --> Q{Sweep flag?}
  Q -- yes --> G[Grid search, warn overfitting]
  Q -- no --> End[End]
  G --> End
```
One command runs the whole chain; bad input stops before any file is written.
The sweep is an optional extra pass over the same clean data.

## 3. Activity: buy/sell logic (per symbol, per day)
```mermaid
flowchart TD
  A[Next trading day] --> B{Pending order?}
  B -- buy --> C[Buy all-in at today's open, pay cost]
  B -- sell --> D[Sell all at today's open, pay cost, log trade]
  B -- none --> E[No trade]
  C --> F[Compute SMAs at today's close]
  D --> F
  E --> F
  F --> G{Crossover today?}
  G -- cross up and flat --> H[Queue buy for tomorrow open]
  G -- cross down and holding --> I[Queue sell for tomorrow open]
  G -- neither --> J[Hold current state]
  H --> K[Mark equity to close]
  I --> K
  J --> K
```
Execution happens first, at the open, using yesterday's signal.
Today's close only creates tomorrow's order — that gap kills look-ahead bias.

## 4. DFD level 0 (context)
```mermaid
flowchart LR
  User[CTO] -->|parameters| System((Backtesting tool))
  CSV[(prices.csv)] -->|messy prices| System
  System -->|summary, trades, equity, chart, report| User
```
The whole tool is one process between the user and the raw file.
Everything messy stays inside; only clean results come out.

## 5. DFD level 1
```mermaid
flowchart LR
  CSV[(prices.csv)] --> P1[1. Load and clean]
  P1 -->|clean DataFrame + audit| P2[2. Strategy]
  P2 -->|trade log + equity curve| P3[3. Metrics]
  P3 -->|metrics| P4[4. Report]
  P2 --> P4
  P4 --> Out[(output/ files + terminal)]
  P1 --> P5[5. Sweep]
  P5 --> Out
```
Each stage has one job and hands a simple structure to the next.
The sweep reuses stages 2-3 instead of duplicating logic.

## 6. DFD level 2: cleaning
```mermaid
flowchart TD
  A[Raw text rows] --> B[Parse 3 date formats explicitly]
  B --> C[Numbers: strip commas, coerce errors to NaN]
  C --> D[Audit counts]
  D --> E[Drop unparseable symbol/date]
  E --> F[Dedupe symbol-date, keep most complete]
  F --> G[Drop missing/impossible OHLC]
  G --> H[Keep missing volume as NaN]
  H --> I[Sort by symbol, date]
  I --> J[Clean DataFrame + cleaning report]
```
Order matters: audit before dropping, dedupe before judging prices.
Nothing is filled or invented; bad rows are removed and counted.

## 7. Sequence: CLI run
```mermaid
sequenceDiagram
  actor CTO
  participant Main as main.py
  participant Loader as data_loader
  participant Strat as strategy
  participant Met as metrics
  CTO->>Main: python main.py --fast 20 --slow 50 ...
  Main->>Loader: load_prices(prices.csv)
  Loader-->>Main: clean DataFrame + audit
  Main->>Strat: run_strategy(prices, params)
  Strat-->>Main: trades, equity curve
  Main->>Met: compute_metrics(trades, equity)
  Met-->>Main: per-symbol metrics
  Main-->>CTO: printed summary + output files
```
main.py only orchestrates; each module does one job.
The CTO sees one command and one summary.

## 8. Sequence: web run
```mermaid
sequenceDiagram
  actor User
  participant Browser as Browser (JS)
  participant API as FastAPI web/app.py
  participant Core as data_loader/strategy/metrics
  User->>Browser: set stock/windows, click Run
  Browser->>API: POST /api/backtest (JSON)
  API->>Core: run_strategy + compute_metrics
  Core-->>API: trades, equity, metrics
  API-->>Browser: JSON series + trades + metrics
  Browser-->>User: charts, cards, table
```
JavaScript never computes strategy or metrics; it only draws.
That is why web and CLI numbers always match.

## 9. Class / module diagram
```mermaid
classDiagram
  class data_loader {
    +load_prices(path) DataFrame
    -_parse_dates(series)
    -_audit_raw(df) dict
  }
  class strategy {
    +run_strategy(prices, fast, slow, capital, cost)
    -_run_single_symbol(...)
    -_validate(...)
  }
  class metrics {
    +compute_metrics(trades, equity) dict
    +format_summary(results) str
    +buy_and_hold_equity(...)
    +drawdown_pct(...)
  }
  class sweep {
    +run_sweep(prices, capital, cost) DataFrame
  }
  class main {
    +parse_args()
    +plot_equity(...)
    +main()
  }
  class web_app {
    +GET /api/meta
    +POST /api/backtest
    +GET /api/sweep
  }
  main --> data_loader
  main --> strategy
  main --> metrics
  main --> sweep
  sweep --> strategy
  sweep --> metrics
  web_app --> data_loader
  web_app --> strategy
  web_app --> metrics
  web_app --> sweep
```
Plain functions, no class hierarchy to explain in the follow-up call.
Dependencies point one way: entry points depend on core, never reverse.

## 10. State diagram (position)
```mermaid
stateDiagram-v2
  [*] --> Flat
  Flat --> BuyPending: cross up at close
  BuyPending --> Holding: next open, buy all-in
  Holding --> SellPending: cross down at close
  SellPending --> Flat: next open, sell all
  Holding --> Flat: final day, sell at close
```
Only two real states, flat or holding; pending states last one night.
The pending step is exactly where look-ahead bias is prevented.

## 11. Deployment
```mermaid
flowchart LR
  subgraph LaptopOrServer
    CLI[python main.py] --> Files[(output/)]
    Uvicorn[uvicorn web.app:app] --> API[FastAPI]
    API --> Core[Core modules + prices.csv]
    CLI --> Core
  end
  Browser[Browser] -->|HTTP| Uvicorn
```
CLI and web share the core modules and the same prices.csv.
Deploy the web part anywhere Python runs (see README); CLI needs no server.
