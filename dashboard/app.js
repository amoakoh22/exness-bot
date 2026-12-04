const fmtUsd = (v) => (v == null ? "--" : `${v >= 0 ? "+" : "-"}$${Math.abs(v).toFixed(2)}`);
const fmtPct = (v) => (v == null ? "--" : `${(v * 100).toFixed(1)}%`);

const SVG_NS = "http://www.w3.org/2000/svg";

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function svgEl(tag, attrs) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    node.setAttribute(k, String(v));
  }
  return node;
}

function setSigned(node, val, text) {
  node.textContent = text;
  node.classList.remove("pos", "neg");
  if (val > 0) node.classList.add("pos");
  else if (val < 0) node.classList.add("neg");
}

function renderChart(curve) {
  const svg = document.getElementById("pnl-chart");
  svg.replaceChildren();
  const valid = Array.isArray(curve)
    ? curve.filter((p) => p && Number.isFinite(Number(p.v)))
    : [];
  if (valid.length < 2) {
    const txt = svgEl("text", { x: 20, y: 90, fill: "#8b9bb4", "font-size": 12 });
    txt.textContent = "Not enough trades for curve";
    svg.appendChild(txt);
    return;
  }
  const w = 600, h = 180, pad = 16;
  const vals = valid.map((p) => Number(p.v));
  const min = Math.min(0, ...vals), max = Math.max(0.01, ...vals);
  const span = max - min || 1;
  const x = (i) => pad + (i / (valid.length - 1)) * (w - pad * 2);
  const y = (v) => h - pad - ((v - min) / span) * (h - pad * 2);
  const pts = valid.map((p, i) => `${x(i).toFixed(1)},${y(Number(p.v)).toFixed(1)}`).join(" ");
  const zeroY = y(0).toFixed(1);
  const last = vals[vals.length - 1];
  const color = last >= 0 ? "#10b981" : "#ef4444";

  svg.appendChild(svgEl("line", {
    x1: pad, y1: zeroY, x2: w - pad, y2: zeroY,
    stroke: "#263348", "stroke-dasharray": "4 4",
  }));
  svg.appendChild(svgEl("polyline", {
    fill: "none", stroke: color, "stroke-width": "2.2", points: pts,
  }));
  svg.appendChild(svgEl("circle", {
    cx: x(valid.length - 1).toFixed(1), cy: y(last).toFixed(1), r: "3.5", fill: color,
  }));
}

function fillTable(id, rows, cols) {
  const tb = document.querySelector(`#${id} tbody`);
  if (!rows || !rows.length) {
    const tr = document.createElement("tr");
    const td = el("td", "muted", "No data");
    td.colSpan = cols.length;
    tr.appendChild(td);
    tb.replaceChildren(tr);
    return;
  }
  const frag = document.createDocumentFragment();
  for (const r of rows) {
    const tr = document.createElement("tr");
    for (const c of cols) {
      const spec = c(r);
      tr.appendChild(el("td", spec.cls || "", spec.text ?? ""));
    }
    frag.appendChild(tr);
  }
  tb.replaceChildren(frag);
}

async function load() {
  try {
    const res = await fetch(`data/data.json?t=${Date.now()}`, { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const d = await res.json();
    const k = d.kpis || {};
    const a = d.account || {};

    document.getElementById("acct-label").textContent = a.label || "Exness Real";
    document.getElementById("last-run").textContent = `Last run: ${d.last_run_ts || d.generated_at} (${d.last_status || "READY"})`;
    const dot = document.getElementById("status-dot");
    dot.className = "dot " + (d.last_status === "HUMAN_NEEDED" || d.last_status === "HARD_STOP" ? "warn" : "ok");

    setSigned(document.getElementById("k-net"), k.net_pnl, fmtUsd(k.net_pnl));
    document.getElementById("k-wr").textContent = fmtPct(k.win_rate);
    document.getElementById("k-trades").textContent = `${k.trades ?? "--"} (${k.wins ?? 0}/${k.losses ?? 0})`;
    document.getElementById("k-pf").textContent = k.profit_factor ?? "--";
    setSigned(document.getElementById("k-7d"), k.pnl_7d, fmtUsd(k.pnl_7d));
    document.getElementById("k-dd").textContent = k.max_drawdown != null ? `$${k.max_drawdown.toFixed(2)}` : "--";
    document.getElementById("k-slots").textContent = a.slots || "--";
    const st = k.streak || {};
    document.getElementById("k-streak").textContent = st.type ? `${st.n}${st.type[0].toUpperCase()}` : "--";

    document.getElementById("bal-line").textContent = a.balance_visible && a.balance != null
      ? `Bal: $${a.balance.toFixed(2)} | Eq: $${a.equity.toFixed(2)} | Hard stop: $${a.hard_stop}`
      : `Balance hidden (public safe) | Hard stop: $${a.hard_stop}`;

    renderChart(d.curve);

    const dec = d.decision || {};
    document.getElementById("dec-age").textContent = dec.age_min != null ? `${dec.age_min}m ago` : "--";
    document.getElementById("thought-box").textContent = dec.thought || "No recent decide.py output.";

    const sent = dec.sentiment || {};
    const pillNodes = Object.entries(sent).map(([key, val]) =>
      el("span", "pill", `${key}: ${val ?? "n/a"}`)
    );
    document.getElementById("sentiment-pills").replaceChildren(...pillNodes);

    document.getElementById("gate-pill").textContent = a.gate_enabled ? "GATE: ON" : "GATE: OFF";
    const actionNodes = (d.next_actions || []).map((x) => el("li", "", x));
    document.getElementById("actions-list").replaceChildren(...actionNodes);

    document.getElementById("snap-ts").textContent = a.snapshot_ts ? `Snap: ${a.snapshot_ts}` : "";
    const posBox = document.getElementById("positions-box");
    if (a.positions && a.positions.length) {
      posBox.className = "table-wrap";
      const table = document.createElement("table");
      const thead = document.createElement("thead");
      const headRow = document.createElement("tr");
      for (const h of ["SYM", "SIDE", "LOT", "OPEN", "SL", "TP", "P&L"]) {
        headRow.appendChild(el("th", "", h));
      }
      thead.appendChild(headRow);
      const tbody = document.createElement("tbody");
      for (const p of a.positions) {
        const tr = document.createElement("tr");
        for (const val of [p.sym, p.side, p.volume, p.open, p.sl, p.tp]) {
          tr.appendChild(el("td", "", val ?? ""));
        }
        tr.appendChild(el("td", p.profit >= 0 ? "pos" : "neg", fmtUsd(p.profit)));
        tbody.appendChild(tr);
      }
      table.append(thead, tbody);
      posBox.replaceChildren(table);
    } else {
      posBox.className = "empty";
      posBox.textContent = "No open positions";
    }

    document.getElementById("scan-utc").textContent = dec.utc || "";
    fillTable("cand-table", dec.candidates, [
      (r) => ({ text: r.sym }),
      (r) => ({ text: r.play }),
      (r) => ({ text: r.side }),
      (r) => ({ text: r.score }),
      (r) => ({ text: r.decision, cls: r.decision === "TAKE" ? "pos" : "muted" }),
      (r) => ({ text: r.reason || "", cls: "muted" }),
    ]);

    fillTable("play-table", d.by_play, [
      (r) => ({ text: r.name }),
      (r) => ({ text: r.n }),
      (r) => ({ text: fmtPct(r.win_rate) }),
      (r) => ({ text: fmtUsd(r.avg_pnl), cls: r.avg_pnl >= 0 ? "pos" : "neg" }),
      (r) => ({ text: `${r.adj >= 0 ? "+" : ""}${r.adj}` }),
    ]);

    fillTable("sym-table", d.by_sym, [
      (r) => ({ text: r.name }),
      (r) => ({ text: r.n }),
      (r) => ({ text: fmtPct(r.win_rate) }),
      (r) => ({ text: fmtUsd(r.avg_pnl), cls: r.avg_pnl >= 0 ? "pos" : "neg" }),
      (r) => ({ text: `${r.adj >= 0 ? "+" : ""}${r.adj}` }),
    ]);

    fillTable("trades-table", d.recent_trades, [
      (r) => ({ text: r.ts || "", cls: "muted" }),
      (r) => ({ text: r.sym }),
      (r) => ({ text: r.side }),
      (r) => ({ text: r.play }),
      (r) => ({ text: r.open }),
      (r) => ({ text: r.close }),
      (r) => ({ text: fmtUsd(r.pnl), cls: r.pnl >= 0 ? "pos" : "neg" }),
    ]);

    const runsEl = document.getElementById("runs-list");
    if (d.runs && d.runs.length) {
      const runNodes = d.runs.map((r) => {
        const div = el("div", "run-item");
        const b = el("b", "", r.ts);
        const msg = r.events?.length ? r.events.join(" | ") : (r.log || []).slice(-1)[0] || "";
        div.append(b, document.createTextNode(` [${r.status}] ${msg}`));
        return div;
      });
      runsEl.replaceChildren(...runNodes);
    } else {
      runsEl.replaceChildren(el("div", "empty", "No runs recorded yet."));
    }

    document.getElementById("gen-at").textContent = `Generated: ${d.generated_at}`;
    document.getElementById("foot-note").textContent = d.notes || "";
  } catch (err) {
    document.getElementById("thought-box").textContent = `Failed to load data/data.json: ${err}`;
  }
}

document.getElementById("refresh-btn").addEventListener("click", load);
load();
setInterval(load, 60000);
