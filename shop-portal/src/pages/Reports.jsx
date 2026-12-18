import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api, { errorText } from "../api";
import Icon from "../components/Icon";
import "./reports.css";

const money = (v) => `₹${Number(v || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const showDate = (s) => (s ? new Date(`${s}T00:00:00`).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "-");
const MODES = { cash: "Cash", upi: "UPI", bank: "Bank" };
const STATUS = { paid: "Paid", partial: "Partial", due: "Unpaid", pending: "Pending", progress: "In progress", completed: "Completed", delivered: "Delivered", cancelled: "Cancelled" };
const PERIODS = [["today", "Today"], ["7d", "Last 7 days"], ["month", "This month"], ["last_month", "Last month"], ["all", "All time"], ["custom", "Custom"]];

function periodDates(period, from, to) {
  const now = new Date();
  const y = now.getFullYear(), m = now.getMonth(), d = now.getDate();
  if (period === "today") return { start: iso(now), end: iso(now) };
  if (period === "7d") return { start: iso(new Date(y, m, d - 6)), end: iso(now) };
  if (period === "month") return { start: iso(new Date(y, m, 1)), end: iso(now) };
  if (period === "last_month") return { start: iso(new Date(y, m - 1, 1)), end: iso(new Date(y, m, 0)) };
  if (period === "custom") return { start: from, end: to };
  return {};
}

const TABS = {
  sales: { label: "Sales", columns: [["date", "Date", showDate], ["bill_no", "Bill no"], ["customer", "Customer"], ["amount", "Amount", money], ["discount", "Discount", money], ["received", "Received", money], ["due", "Due", money], ["status", "Status", (v) => STATUS[v] || v]] },
  collections: { label: "Collections", columns: [["date", "Date", showDate], ["customer", "Customer"], ["reference", "Bill / receipt"], ["type", "Type"], ["mode", "Mode", (v) => MODES[v] || v], ["amount", "Amount", money]] },
  dues: { label: "Customer dues", columns: [["customer", "Customer"], ["phone", "Phone"], ["last_bill", "Last bill", showDate], ["due", "Due", money]] },
  orders: { label: "Manual orders", columns: [["date", "Date", showDate], ["work", "Work"], ["customer", "Customer"], ["delivery", "Delivery", showDate], ["status", "Status", (v) => STATUS[v] || v], ["total", "Total", money], ["advance", "Advance", money]] },
};
const NUMERIC = new Set(["amount", "discount", "received", "due", "total", "advance"]);

function downloadCsv(name, columns, rows) {
  const cell = (v) => {
    let s = String(v ?? "");
    if (/^[=+\-@]/.test(s)) s = `'${s}`; // stop spreadsheet formulas
    return `"${s.replace(/"/g, '""')}"`;
  };
  const lines = [columns.map((c) => cell(c[1])), ...rows.map((r) => columns.map(([key, , fmt]) => cell(NUMERIC.has(key) || !fmt ? r[key] : fmt(r[key]))))];
  const url = URL.createObjectURL(new Blob(["\ufeff" + lines.map((l) => l.join(",")).join("\r\n")], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

// one bar pair per day; long ranges are grouped by month
function chartPoints(daily) {
  const byMonth = daily.length > 31;
  const groups = new Map();
  daily.forEach((r) => {
    const key = byMonth ? r.date.slice(0, 7) : r.date;
    const g = groups.get(key) || { key, sales: 0, collected: 0 };
    g.sales += r.sales;
    g.collected += r.collected;
    groups.set(key, g);
  });
  return [...groups.values()].map((g) => ({
    ...g,
    label: new Date(`${g.key}${byMonth ? "-01" : ""}T00:00:00`).toLocaleDateString("en-IN", byMonth ? { month: "short", year: "2-digit" } : { day: "2-digit", month: "short" }),
  }));
}

function Chart({ daily }) {
  const points = chartPoints(daily);
  if (!points.length) return <p className="rp-empty">No bills or payments in this period.</p>;
  const max = Math.max(...points.map((p) => Math.max(p.sales, p.collected)), 1);
  return (
    <div className="rp-chart">
      {points.map((p) => (
        <div className="rp-col" key={p.key} tabIndex={0} title={`${p.label}\nSales ${money(p.sales)}\nCollected ${money(p.collected)}`} aria-label={`${p.label}: sales ${money(p.sales)}, collected ${money(p.collected)}`}>
          <div className="rp-bars">
            <i className="sales" style={{ height: `${(p.sales / max) * 100}%` }} />
            <i className="collected" style={{ height: `${(p.collected / max) * 100}%` }} />
          </div>
          <span>{p.label}</span>
        </div>
      ))}
    </div>
  );
}

export default function Reports() {
  const [sp, setSp] = useSearchParams(); // ?period=month&tab=sales
  const period = sp.get("period") || "month";
  const tab = TABS[sp.get("tab")] ? sp.get("tab") : "sales";
  const from = sp.get("from") || "";
  const to = sp.get("to") || "";
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");

  const load = useCallback(() => {
    setError("");
    api.get("/shop/reports/", { params: periodDates(period, from, to) })
      .then((r) => setData(r.data))
      .catch((e) => setError(errorText(e)));
  }, [period, from, to]);
  useEffect(() => { load(); }, [load]);

  const patch = (changes) => {
    const next = new URLSearchParams(sp);
    Object.entries(changes).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
    setSp(next, { replace: true });
  };

  const { columns, label } = TABS[tab];
  const q = search.trim().toLowerCase();
  const rows = (data?.[tab] || []).filter((r) => !q || columns.some(([key, , fmt]) => String(fmt ? fmt(r[key]) : r[key]).toLowerCase().includes(q)));
  const s = data?.summary;
  const modeTotal = Object.values(data?.modes || {}).reduce((a, b) => a + b, 0);

  return (
    <div className="rp">
      <header className="rp-head">
        <div>
          <h1>Reports</h1>
          <p>Sales, money received and dues for your shop.</p>
        </div>
        <button type="button" className="rp-btn" onClick={load}><Icon name="refresh" size={16} /> Refresh</button>
      </header>

      <div className="rp-periods">
        {PERIODS.map(([key, text]) => (
          <button type="button" key={key} className={period === key ? "on" : ""} aria-pressed={period === key} onClick={() => patch({ period: key })}>{text}</button>
        ))}
        {period === "custom" && (
          <>
            <label>From <input type="date" value={from} max={to || undefined} onChange={(e) => patch({ from: e.target.value })} /></label>
            <label>To <input type="date" value={to} min={from || undefined} onChange={(e) => patch({ to: e.target.value })} /></label>
          </>
        )}
      </div>

      {error && <div className="rp-error">{error}</div>}
      {!data && !error && <p className="rp-empty">Loading reports…</p>}

      {data && (
        <>
          <div className="rp-stats">
            <div className="rp-stat sales"><span>Sales</span><strong>{money(s.sales)}</strong><small>{s.bills} bill{s.bills === 1 ? "" : "s"}, discount {money(s.discount)}</small></div>
            <div className="rp-stat collected"><span>Money received</span><strong>{money(s.collected)}</strong><small>Bills {money(s.bill_paid)}, old dues {money(s.old_dues)}</small></div>
            <div className="rp-stat due"><span>Outstanding now</span><strong>{money(s.outstanding)}</strong><small>{s.due_customers} customer{s.due_customers === 1 ? "" : "s"} to collect from</small></div>
          </div>

          <div className="rp-grid">
            <section className="rp-panel">
              <div className="rp-panel-head">
                <h2>Sales and money received</h2>
                <div className="rp-legend"><span className="sales">Sales</span><span className="collected">Received</span></div>
              </div>
              <Chart daily={data.daily} />
            </section>
            <section className="rp-panel">
              <h2>Payment mode</h2>
              {Object.entries(MODES).map(([key, text]) => {
                const value = data.modes[key] || 0;
                return (
                  <div className="rp-mode" key={key}>
                    <div><span>{text}</span><b>{money(value)}</b></div>
                    <div className="rp-track"><i style={{ width: `${modeTotal ? (value / modeTotal) * 100 : 0}%` }} /></div>
                  </div>
                );
              })}
            </section>
          </div>

          <section className="rp-panel">
            <div className="rp-tabs">
              {Object.entries(TABS).map(([key, t]) => (
                <button type="button" key={key} className={tab === key ? "on" : ""} aria-pressed={tab === key} onClick={() => { setSearch(""); patch({ tab: key }); }}>{t.label}</button>
              ))}
            </div>
            <div className="rp-tools">
              <input type="search" placeholder={`Search ${label.toLowerCase()}`} value={search} onChange={(e) => setSearch(e.target.value)} />
              <button type="button" className="rp-btn" disabled={!rows.length} onClick={() => downloadCsv(`${tab}-report-${iso(new Date())}.csv`, columns, rows)}><Icon name="download" size={16} /> Export CSV</button>
            </div>
            {tab === "dues" && <p className="rp-note">Current balances. The period filter does not apply here.</p>}
            {tab === "orders" && (
              <p className="rp-note">{Object.entries(data.order_counts).map(([k, v]) => `${STATUS[k] || k}: ${v}`).join("   ") || ""}</p>
            )}
            <div className="rp-table">
              <table>
                <thead><tr>{columns.map(([key, text]) => <th key={key} className={NUMERIC.has(key) ? "num" : ""}>{text}</th>)}</tr></thead>
                <tbody>
                  {!rows.length && <tr><td colSpan={columns.length} className="rp-empty">Nothing to show. Try another period or search.</td></tr>}
                  {rows.map((r, i) => (
                    <tr key={r.id ?? `${r.reference}-${r.type}-${i}`}>
                      {columns.map(([key, , fmt]) => (
                        <td key={key} className={NUMERIC.has(key) ? "num" : ""}>
                          {key === "bill_no" ? <Link to={`/workspace/history/${r.id}`}>{r[key]}</Link>
                            : key === "customer" && tab === "dues" ? <Link to={`/workspace/customers/${r.id}`}>{r[key]}</Link>
                            : fmt ? fmt(r[key]) : r[key] || "-"}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
