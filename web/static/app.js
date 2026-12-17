// Frontend only: every number comes from the FastAPI backend, which
// imports the same Python modules as the CLI. No strategy or metric
// logic is re-implemented here — this file only sends parameters and
// draws what the API returns.
"use strict";

const $ = (id) => document.getElementById(id);
const SYMBOL_STYLE = {
  AAPL: { color: "#38bdf8", grad: "linear-gradient(90deg,#0284c7,#22d3ee)" },
  GOOGL: { color: "#fbbf24", grad: "linear-gradient(90deg,#d97706,#f472b6)" },
  MSFT: { color: "#34d399", grad: "linear-gradient(90deg,#059669,#22d3ee)" },
};

let symbols = [];
let selected = "AAPL";
let charts = {};
let current = null;          // last /api/backtest payload for selected stock
let comparison = {};         // symbol -> payload, same settings
let cleaning = null;
let sortKey = "entry_date";
let sortAsc = true;
let tradeFilter = "all";
let runSeq = 0;              // ignore stale responses when sliders move fast
let debounce = null;

const fmt = (value, digits = 2, suffix = "") =>
  value === null || value === undefined
    ? "n/a"
    : Number(value).toLocaleString("en-US", {
        minimumFractionDigits: digits, maximumFractionDigits: digits,
      }) + suffix;
const money = (v) => "$" + fmt(v, 0);
const signed = (v, d = 2, s = "%") =>
  v === null || v === undefined ? "n/a" : (v >= 0 ? "+" : "") + fmt(v, d, s);
const cls = (v) => (v === null || v === undefined ? "" : v >= 0 ? "pos" : "neg");

function toast(text) {
  const el = $("toast");
  el.textContent = text;
  el.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { el.hidden = true; }, 2600);
}
function setStatus(t) { $("status").textContent = t; }
function setError(t) {
  $("error").hidden = !t;
  $("error").textContent = t || "";
}

/* ---------------- controls ---------------- */

function params() {
  return {
    fast: Number($("fast").value),
    slow: Number($("slow").value),
    capital: Number($("capital").value),
    cost: Number($("cost").value),
  };
}

function paintRange(input) {
  const pct = ((input.value - input.min) / (input.max - input.min)) * 100;
  input.style.setProperty("--fill", pct + "%");
}

function syncOutputs() {
  const p = params();
  $("fastOut").textContent = p.fast + " days";
  $("slowOut").textContent = p.slow + " days";
  $("capitalOut").textContent = money(p.capital);
  $("costOut").textContent = fmt(p.cost * 100, 2, "%");
  ["fastRange", "slowRange", "capitalRange", "costRange"].forEach((id) => paintRange($(id)));
  document.querySelectorAll("[data-preset]").forEach((b) =>
    b.classList.toggle("active", b.dataset.preset === p.fast + "," + p.slow));

  const problem =
    !(p.fast >= 1) ? "Fast window must be at least 1 day." :
    !(p.slow > p.fast) ? "Slow window must be bigger than fast window." :
    !(p.capital > 0) ? "Capital must be positive." :
    !(p.cost >= 0 && p.cost < 1) ? "Cost must be between 0 and 1 (0.001 = 0.1%)." : "";
  $("validation").hidden = !problem;
  $("validation").textContent = problem;
  $("run").disabled = Boolean(problem);
  return !problem;
}

function setParam(name, value, rerun = true) {
  $(name).value = value;
  const range = $(name + "Range");
  if (range) range.value = value;
  if (syncOutputs() && rerun) scheduleRun();
}

function scheduleRun() {
  clearTimeout(debounce);
  debounce = setTimeout(() => runBacktest(), 280);
}

function bindControls() {
  [["fastRange", "fast"], ["slowRange", "slow"],
   ["capitalRange", "capital"], ["costRange", "cost"]].forEach(([range, num]) => {
    $(range).addEventListener("input", (e) => setParam(num, e.target.value));
    $(num).addEventListener("input", (e) => {
      const r = $(range);
      r.value = Math.min(Number(r.max), Math.max(Number(r.min), Number(e.target.value) || 0));
      if (syncOutputs()) scheduleRun();
    });
  });
  document.querySelectorAll("[data-preset]").forEach((b) =>
    b.addEventListener("click", () => {
      const [fast, slow] = b.dataset.preset.split(",").map(Number);
      setParam("fast", fast, false);
      setParam("slow", slow, false);
      if (syncOutputs()) runBacktest();
      toast("Preset " + fast + " / " + slow + " applied");
    }));
  $("run").addEventListener("click", () => runBacktest());
  document.querySelectorAll("[data-filter]").forEach((b) =>
    b.addEventListener("click", () => {
      tradeFilter = b.dataset.filter;
      document.querySelectorAll("[data-filter]").forEach((x) =>
        x.classList.toggle("active", x === b));
      renderTrades();
    }));
  document.querySelectorAll("[data-sort]").forEach((b) =>
    b.addEventListener("click", () => {
      if (sortKey === b.dataset.sort) sortAsc = !sortAsc;
      else { sortKey = b.dataset.sort; sortAsc = true; }
      renderTrades();
    }));
  $("downloadCsv").addEventListener("click", downloadCsv);
  $("downloadJson").addEventListener("click", downloadJson);
  $("runSweep").addEventListener("click", () => runSweep(true));
  $("themeToggle").addEventListener("click", () => {
    document.body.classList.toggle("light");
    localStorage.setItem("backtest-theme",
      document.body.classList.contains("light") ? "light" : "dark");
    if (current) renderCharts(current);
  });
  if (localStorage.getItem("backtest-theme") === "light") {
    document.body.classList.add("light");
  }
}

/* ---------------- stock tabs + comparison ---------------- */

function renderStockTabs() {
  $("stockTabs").innerHTML = symbols.map((s) => {
    const m = comparison[s]?.metrics;
    const style = SYMBOL_STYLE[s] || {};
    return `<button type="button" role="tab" aria-selected="${s === selected}"
      class="stockTab ${s === selected ? "active" : ""}" data-symbol="${s}"
      style="--tab-grad:${style.grad || ""}">
      <span class="sym">${s}</span>
      <span class="ret ${m ? cls(m.total_return_pct) : ""}">${m ? signed(m.total_return_pct) : "—"}</span>
      <span class="sub">${m ? m.num_trades + " trades · Sharpe " + fmt(m.sharpe_ratio, 2) : "loading…"}</span>
    </button>`;
  }).join("");
  document.querySelectorAll(".stockTab").forEach((b) =>
    b.addEventListener("click", () => selectSymbol(b.dataset.symbol)));
}

function sparkline(series, color) {
  const values = series.map((r) => r.equity);
  const min = Math.min(...values), max = Math.max(...values);
  const span = max - min || 1;
  const step = Math.max(1, Math.floor(values.length / 90));
  const pts = [];
  for (let i = 0; i < values.length; i += step) {
    pts.push((i / (values.length - 1)) * 100 + "," +
             (40 - ((values[i] - min) / span) * 36));
  }
  return `<svg class="spark" viewBox="0 0 100 44" preserveAspectRatio="none" aria-hidden="true">
    <polyline points="${pts.join(" ")}" fill="none" stroke="${color}"
      stroke-width="1.8" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>`;
}

function renderCompare() {
  $("compare").innerHTML = symbols.map((s) => {
    const data = comparison[s];
    if (!data) return `<div class="compareCard skeleton"></div>`;
    const m = data.metrics;
    const color = (SYMBOL_STYLE[s] || {}).color || "#a78bfa";
    return `<button type="button" class="compareCard ${s === selected ? "active" : ""}"
        data-symbol="${s}" aria-label="Inspect ${s}">
      <span class="sym" style="color:${color}">${s}</span>
      <div class="big ${cls(m.total_return_pct)}">${signed(m.total_return_pct)}</div>
      <div class="row"><span>Final equity</span><b>${money(m.final_equity)}</b></div>
      <div class="row"><span>Buy-and-hold</span><b class="${cls(m.buy_and_hold_return_pct)}">${signed(m.buy_and_hold_return_pct)}</b></div>
      <div class="row"><span>Max drawdown</span><b class="neg">${fmt(m.max_drawdown_pct, 1, "%")}</b></div>
      <div class="row"><span>Trades · win rate</span><b>${m.num_trades} · ${fmt(m.win_rate_pct, 0, "%")}</b></div>
      ${sparkline(data.series, color)}
    </button>`;
  }).join("");
  document.querySelectorAll(".compareCard[data-symbol]").forEach((b) =>
    b.addEventListener("click", () => selectSymbol(b.dataset.symbol)));
}

function selectSymbol(symbol) {
  if (symbol === selected && current) return;
  selected = symbol;
  current = comparison[symbol] || null;
  renderStockTabs();
  renderCompare();
  if (current) renderAll(current);
  runSweep(false);
}

/* ---------------- metrics ---------------- */

function animateValue(el, target, render) {
  const start = performance.now(), dur = 550;
  const tick = (now) => {
    const t = Math.min(1, (now - start) / dur);
    el.textContent = render(target * (1 - Math.pow(1 - t, 3)));
    if (t < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

function renderMetrics(data) {
  const m = data.metrics;
  $("metricsTitle").textContent = data.symbol + " performance";
  const beat = m.total_return_pct - m.buy_and_hold_return_pct;
  $("verdict").innerHTML =
    (m.total_return_pct >= 0 ? "Made money" : "Lost money") +
    " · " + (beat >= 0 ? "beat" : "trailed") + " buy-and-hold by " +
    `<span class="${cls(beat)}">${signed(beat, 1, " pts")}</span>`;

  const cards = [
    ["Final equity", money(m.final_equity), "from " + money(m.starting_capital), m.total_return_pct, "rgba(34,211,238,.28)"],
    ["Total return", null, "CAGR " + signed(m.cagr_pct), m.total_return_pct, "rgba(167,139,250,.30)"],
    ["Sharpe ratio", fmt(m.sharpe_ratio, 3), "risk-free 4%, 252 days", m.sharpe_ratio, "rgba(244,114,182,.26)"],
    ["Max drawdown", fmt(m.max_drawdown_pct, 2, "%"),
      m.max_drawdown_peak_date + " → " + m.max_drawdown_trough_date, m.max_drawdown_pct, "rgba(251,113,133,.28)"],
    ["Trades", String(m.num_trades), "win rate " + fmt(m.win_rate_pct, 1, "%"), null, "rgba(251,191,36,.24)"],
    ["Avg win / loss", signed(m.avg_win_pct, 1) + " / " + signed(m.avg_loss_pct, 1),
      "per trade, net of costs", null, "rgba(52,211,153,.26)"],
    ["Profit factor", fmt(m.profit_factor, 3),
      m.profit_factor === null ? "no losing trades" : "gross profit ÷ gross loss", null, "rgba(96,165,250,.28)"],
    ["Buy-and-hold", null, "same capital, same costs", m.buy_and_hold_return_pct, "rgba(148,163,255,.30)"],
  ];
  $("metrics").innerHTML = cards.map(([name, value, sub, sign, glow], i) => `
    <div class="card" style="--glow:${glow};animation-delay:${i * 45}ms">
      <div class="name">${name}</div>
      <div class="value ${cls(sign)}" data-card="${i}">${value ?? ""}</div>
      <div class="sub">${sub}</div>
    </div>`).join("");
  animateValue(document.querySelector('[data-card="1"]'),
    m.total_return_pct, (v) => signed(v));
  animateValue(document.querySelector('[data-card="7"]'),
    m.buy_and_hold_return_pct, (v) => signed(v));
  $("ddNote").textContent =
    "worst " + fmt(m.max_drawdown_pct, 1, "%") + " · " +
    m.max_drawdown_peak_date + " → " + m.max_drawdown_trough_date;
}

/* ---------------- charts ---------------- */

function chartColors() {
  const light = document.body.classList.contains("light");
  return {
    tick: light ? "#5b657f" : "#97a3c4",
    grid: light ? "rgba(80,90,180,.12)" : "rgba(148,163,255,.10)",
    legend: light ? "#141b33" : "#eef1ff",
  };
}

function gradient(ctx, area, stops) {
  const g = ctx.createLinearGradient(0, area.top, 0, area.bottom);
  stops.forEach(([at, color]) => g.addColorStop(at, color));
  return g;
}

function makeChart(id, datasets, yTitle, tooltipExtra) {
  if (charts[id]) charts[id].destroy();
  const c = chartColors();
  charts[id] = new Chart($(id), {
    type: "line",
    data: { datasets },
    options: {
      responsive: true, maintainAspectRatio: false, animation: { duration: 450 },
      interaction: { mode: "index", intersect: false },
      scales: {
        x: { type: "category", ticks: { color: c.tick, maxTicksLimit: 8, maxRotation: 0 },
             grid: { color: c.grid } },
        y: { title: { display: true, text: yTitle, color: c.tick },
             ticks: { color: c.tick }, grid: { color: c.grid } },
      },
      plugins: {
        legend: { labels: { color: c.legend, boxWidth: 12, usePointStyle: true } },
        tooltip: {
          backgroundColor: "rgba(13,18,36,.94)", titleColor: "#fff",
          bodyColor: "#dbe2ff", borderColor: "rgba(167,139,250,.5)", borderWidth: 1,
          padding: 11, cornerRadius: 10,
          callbacks: tooltipExtra || {},
        },
      },
    },
  });
  return charts[id];
}

function renderCharts(data) {
  const labels = data.series.map((r) => r.date);
  const line = (key) => data.series.map((r) => r[key]);
  const color = (SYMBOL_STYLE[data.symbol] || {}).color || "#38bdf8";

  const price = makeChart("priceChart", [
    { label: "Close", data: line("close"), borderColor: color, pointRadius: 0,
      borderWidth: 1.7, tension: .15, spanGaps: true,
      fill: true,
      backgroundColor: (ctx) => ctx.chart.chartArea
        ? gradient(ctx.chart.ctx, ctx.chart.chartArea,
            [[0, color + "3d"], [1, color + "00"]]) : "transparent" },
    { label: "Fast SMA", data: line("fast_sma"), borderColor: "#fbbf24",
      pointRadius: 0, borderWidth: 1.3, spanGaps: false },
    { label: "Slow SMA", data: line("slow_sma"), borderColor: "#a78bfa",
      pointRadius: 0, borderWidth: 1.3, spanGaps: false },
    { label: "Buy", type: "scatter",
      data: data.trades.map((t) => ({ x: t.entry_date, y: t.entry_price, trade: t })),
      backgroundColor: "#34d399", borderColor: "#064e3b",
      pointStyle: "triangle", radius: 8, hoverRadius: 10 },
    { label: "Sell", type: "scatter",
      data: data.trades.map((t) => ({ x: t.exit_date, y: t.exit_price, trade: t })),
      backgroundColor: "#fb7185", borderColor: "#881337",
      pointStyle: "rectRot", radius: 7, hoverRadius: 9 },
  ], "Price (USD)", {
    label: (item) => {
      const t = item.raw?.trade;
      if (t) {
        return item.dataset.label === "Buy"
          ? " Buy " + fmt(t.shares, 1) + " shares @ $" + fmt(t.entry_price)
          : " Sell @ $" + fmt(t.exit_price) + " · P&L " + signed(t.pnl, 0, "") +
            " (" + signed(t.return_pct, 1) + ")";
      }
      return " " + item.dataset.label + ": $" + fmt(item.parsed.y);
    },
  });
  price.data.labels = labels; price.update();

  const equity = makeChart("equityChart", [
    { label: "Strategy", data: line("equity"), borderColor: "#22d3ee",
      pointRadius: 0, borderWidth: 2, tension: .15, fill: true,
      backgroundColor: (ctx) => ctx.chart.chartArea
        ? gradient(ctx.chart.ctx, ctx.chart.chartArea,
            [[0, "rgba(34,211,238,.38)"], [.6, "rgba(124,58,237,.16)"], [1, "rgba(219,39,119,0)"]])
        : "transparent" },
    { label: "Buy-and-hold", data: line("buy_hold_equity"), borderColor: "#94a3b8",
      borderDash: [6, 5], pointRadius: 0, borderWidth: 1.4, tension: .15 },
  ], "Equity (USD)", {
    label: (item) => " " + item.dataset.label + ": " + money(item.parsed.y),
  });
  equity.data.labels = labels; equity.update();

  const dd = makeChart("drawdownChart", [
    { label: "Drawdown %", data: line("drawdown_pct"), borderColor: "#fb7185",
      pointRadius: 0, borderWidth: 1.5, tension: .15, fill: true,
      backgroundColor: (ctx) => ctx.chart.chartArea
        ? gradient(ctx.chart.ctx, ctx.chart.chartArea,
            [[0, "rgba(251,113,133,0)"], [1, "rgba(225,29,72,.42)"]])
        : "transparent" },
  ], "%", {
    label: (item) => " Drawdown: " + fmt(item.parsed.y, 2, "%"),
  });
  dd.data.labels = labels; dd.update();
}

/* ---------------- trades ---------------- */

function visibleTrades() {
  if (!current) return [];
  return current.trades
    .filter((t) => tradeFilter === "all" ||
      (tradeFilter === "win" ? t.pnl > 0 : t.pnl <= 0))
    .sort((a, b) => {
      const x = a[sortKey], y = b[sortKey];
      return (x < y ? -1 : x > y ? 1 : 0) * (sortAsc ? 1 : -1);
    });
}

function renderTrades() {
  const rows = visibleTrades();
  $("emptyTrades").hidden = rows.length > 0;
  const maxAbs = Math.max(1, ...(current?.trades.map((t) => Math.abs(t.return_pct)) || [1]));
  document.querySelector("#tradesTable tbody").innerHTML = rows.map((t) => `
    <tr>
      <td class="mono">${t.entry_date}</td>
      <td class="mono">$${fmt(t.entry_price)}</td>
      <td class="mono">${t.exit_date}</td>
      <td class="mono">$${fmt(t.exit_price)}</td>
      <td class="mono">${fmt(t.shares, 2)}</td>
      <td class="mono ${cls(t.pnl)}">${t.pnl >= 0 ? "+" : "−"}$${fmt(Math.abs(t.pnl))}</td>
      <td><div class="retCell">
        <span class="retBar"><i class="${t.pnl > 0 ? "win" : "loss"}"
          style="width:${Math.max(4, Math.abs(t.return_pct) / maxAbs * 100)}%"></i></span>
        <span class="mono ${cls(t.return_pct)}">${signed(t.return_pct)}</span>
      </div></td>
    </tr>`).join("");
}

function saveBlob(text, name, type) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type }));
  link.download = name;
  link.click();
  URL.revokeObjectURL(link.href);
  toast(name + " downloaded");
}

function downloadCsv() {
  if (!current) return;
  const header = "symbol,entry_date,entry_price,exit_date,exit_price,shares,pnl,return_pct";
  const lines = current.trades.map((t) =>
    [t.symbol, t.entry_date, t.entry_price, t.exit_date, t.exit_price,
     t.shares, t.pnl, t.return_pct].join(","));
  saveBlob([header, ...lines].join("\n"), "trades.csv", "text/csv");
}

function downloadJson() {
  if (!current) return;
  saveBlob(JSON.stringify({
    parameters: { symbol: selected, ...params() },
    metrics: current.metrics, trades: current.trades, cleaning,
  }, null, 2), "report.json", "application/json");
}

/* ---------------- cleaning ---------------- */

function renderCleaning(c) {
  cleaning = c;
  const keptPct = (c.clean_rows / c.raw_rows) * 100;
  const dupPct = (c.duplicate_rows_removed / c.raw_rows) * 100;
  const badPct = (c.rows_dropped_invalid_ohlc / c.raw_rows) * 100;
  $("cleaning").innerHTML = `
    <div class="cleanStats">
      <div class="cleanStat"><div class="n">${fmt(c.raw_rows, 0)}</div><div class="l">raw rows</div></div>
      <div class="cleanStat"><div class="n pos">${fmt(c.clean_rows, 0)}</div><div class="l">clean rows kept</div></div>
      <div class="cleanStat"><div class="n">${c.duplicate_rows_removed}</div><div class="l">duplicates removed</div></div>
      <div class="cleanStat"><div class="n neg">${c.rows_dropped_invalid_ohlc}</div><div class="l">bad-price rows dropped</div></div>
    </div>
    <div class="flowBar" role="img" aria-label="${fmt(keptPct, 1)} percent of rows kept">
      <i style="width:${keptPct}%;background:linear-gradient(90deg,#0891b2,#7c3aed)"></i>
      <i style="width:${dupPct}%;background:#fbbf24"></i>
      <i style="width:${badPct}%;background:#fb7185"></i>
    </div>
    <div class="flowLegend">
      <span><i class="dot" style="background:#7c3aed"></i><b>${fmt(keptPct, 1, "%")}</b> kept</span>
      <span><i class="dot" style="background:#fbbf24"></i>duplicates</span>
      <span><i class="dot" style="background:#fb7185"></i>missing / impossible prices</span>
    </div>
    <ul>
      <li>Date formats parsed explicitly: ${Object.entries(c.date_format_counts)
        .map(([k, v]) => `<b>${k}</b> ${fmt(v, 0)}`).join(" · ")}</li>
      <li>Missing close <b>${c.missing_close_rows}</b> · zero close <b>${c.zero_close_rows}</b> ·
          negative close <b>${c.negative_close_rows}</b> ·
          close outside low–high <b>${c.close_outside_low_high_rows}</b></li>
      <li>Conflicting duplicate prices: <b>${c.conflicting_duplicate_groups}</b> ·
          volumes with commas fixed: <b>${c.volume_with_commas_rows}</b> ·
          missing volume kept: <b>${c.rows_with_missing_volume_kept}</b> ·
          weekend rows: <b>${c.weekend_rows}</b></li>
      <li>Clean rows per stock: ${Object.entries(c.clean_rows_per_symbol)
        .map(([k, v]) => `<b>${k}</b> ${v}`).join(" · ")}</li>
    </ul>`;
}

/* ---------------- sweep ---------------- */

async function runSweep(announce) {
  const p = params();
  try {
    const qs = new URLSearchParams({ symbol: selected, capital: p.capital, cost: p.cost });
    const response = await fetch("/api/sweep?" + qs);
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Sweep failed.");

    const byPair = {};
    let best = null;
    for (const row of data.rows) {
      byPair[row.fast + "/" + row.slow] = row;
      if (!best || row.sharpe_ratio > best.sharpe_ratio) best = row;
    }
    let html = '<table class="heat"><thead><tr><th>fast \\ slow</th>' +
      data.slow_windows.map((s) => `<th>${s}</th>`).join("") + "</tr></thead><tbody>";
    for (const fast of data.fast_windows) {
      html += `<tr><th>${fast}</th>`;
      for (const slow of data.slow_windows) {
        const row = byPair[fast + "/" + slow];
        if (!row) { html += "<td>–</td>"; continue; }
        const t = Math.max(-1, Math.min(1, row.sharpe_ratio));
        const bg = t >= 0
          ? `background:linear-gradient(145deg,rgba(5,150,105,${.25 + t * .6}),rgba(34,211,238,${.18 + t * .45}))`
          : `background:linear-gradient(145deg,rgba(225,29,72,${.22 - t * .55}),rgba(251,191,36,${.14 - t * .3}))`;
        const classes = [row === best ? "best" : "",
          fast === p.fast && slow === p.slow ? "current" : ""].join(" ");
        html += `<td class="${classes}" style="${bg}" tabindex="0" role="button"
          data-fast="${fast}" data-slow="${slow}"
          aria-label="Try fast ${fast} slow ${slow}, Sharpe ${fmt(row.sharpe_ratio, 2)}"
          title="fast ${fast} / slow ${slow} · return ${signed(row.total_return_pct)} · ${row.num_trades} trades — click to apply">
          ${fmt(row.sharpe_ratio, 2)}${row === best ? " ★" : ""}</td>`;
      }
      html += "</tr>";
    }
    $("heatmap").innerHTML = html + "</tbody></table>";
    $("sweepNote").innerHTML = best
      ? `Best in-sample for <b>${selected}</b>: fast <b>${best.fast}</b> / slow <b>${best.slow}</b>,
         Sharpe <b>${fmt(best.sharpe_ratio, 3)}</b>, return <b>${signed(best.total_return_pct)}</b>.
         ${data.warning}`
      : "";
    document.querySelectorAll(".heat td[data-fast]").forEach((cell) => {
      const apply = () => {
        setParam("fast", Number(cell.dataset.fast), false);
        setParam("slow", Number(cell.dataset.slow), false);
        if (syncOutputs()) runBacktest();
        toast("Applied fast " + cell.dataset.fast + " / slow " + cell.dataset.slow);
        window.scrollTo({ top: 0, behavior: "smooth" });
      };
      cell.addEventListener("click", apply);
      cell.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); apply(); }
      });
    });
    if (announce) toast("Sweep updated for " + selected);
  } catch (error) {
    setError(error.message);
  }
}

/* ---------------- main run ---------------- */

function renderAll(data) {
  renderMetrics(data);
  renderCharts(data);
  renderTrades();
}

async function fetchBacktest(symbol, p) {
  const response = await fetch("/api/backtest", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ symbol, ...p }),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || "Backtest failed.");
  return data;
}

async function runBacktest() {
  if (!syncOutputs()) return;
  const seq = ++runSeq;
  const p = params();
  setError("");
  setStatus("Running " + p.fast + "/" + p.slow + " crossover on " +
            symbols.join(", ") + "…");
  $("run").disabled = true;
  try {
    const results = await Promise.all(symbols.map((s) => fetchBacktest(s, p)));
    if (seq !== runSeq) return;  // a newer slider position already won
    comparison = Object.fromEntries(results.map((r) => [r.symbol, r]));
    current = comparison[selected];
    renderStockTabs();
    renderCompare();
    renderAll(current);
    const m = current.metrics;
    setStatus(selected + ": " + m.num_trades + " trades, " +
      signed(m.total_return_pct) + " vs buy-and-hold " +
      signed(m.buy_and_hold_return_pct) + " · " +
      m.start_date + " to " + m.end_date + ".");
    runSweep(false);
  } catch (error) {
    if (seq === runSeq) { setError(error.message); setStatus(""); }
  } finally {
    if (seq === runSeq) $("run").disabled = false;
  }
}

async function init() {
  bindControls();
  syncOutputs();
  $("compare").innerHTML = '<div class="compareCard skeleton"></div>'.repeat(3);
  try {
    const response = await fetch("/api/meta");
    if (!response.ok) throw new Error("API returned " + response.status);
    const meta = await response.json();
    symbols = meta.symbols;
    selected = symbols[0];
    $("rangeBadge").textContent = meta.start_date + " → " + meta.end_date +
      " · " + symbols.join(" · ");
    renderStockTabs();
    renderCleaning(meta.cleaning);
    await runBacktest();
  } catch (error) {
    setError("Could not reach the API. Is the server running? " + error.message);
    setStatus("");
  }
}

init();
