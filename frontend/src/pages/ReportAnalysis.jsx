import { useEffect, useMemo, useState } from "react";
import { Link, Navigate, useParams, useSearchParams } from "react-router-dom";
import api, { errorText } from "../api";
import Icon from "../components/Icon";
import { FilterBar, Kpi } from "../components/ReportFilters";
import { downloadReport, filterParams, filterQuery, filtersFromParams, fmtDay, money } from "../lib/reports";
import "./billhistory.css";
import "./orders.css";
import "./reports.css";
import "./reportsHome.css";
import "./reportAnalysis.css";

// Reports > Shop Performance / Vendor Performance / Work Analysis (opened from the cards on the Reports page).
// Data: GET /api/reports/analysis/<kind>/?date_from=&date_to=&source=&shop=&vendor=  (backend: star_admin/reports_analysis_api.py)
// Same filters and same rules as the Reports page, so the totals here match its cards.

const pct = (v) => (v == null ? "—" : `${v}%`);
const num = (v) => Number(v || 0).toLocaleString("en-IN");
const rs = (v) => money(Math.round(Number(v || 0))); // split amounts are shares of an order, so whole rupees are enough

// Everything that differs between the three reports lives here:
//   kpis     (summary) => [label, value, hint, icon, tone]
//   columns  [head, cell(row, query), { num, sort(row) }]      first column is also what the search box looks at
const CONFIG = {
  shops: {
    title: "Shop Performance",
    blurb: "Shop-wise orders, revenue, collections and profit for orders placed in the period.",
    search: "Search shop or phone",
    empty: "No shop orders match these filters",
    note: "Revenue = final order price (estimate until a final price is set). Collected = orders whose payment is confirmed. Gross profit = collected − vendor cost − order expenses (delivery / other, added on the Financial Report page). Cancelled orders are left out.",
    kpis: (s) => [
      ["Active Shops", s.shops, s.top ? `Top: ${s.top.name}` : "No orders in this period", "users", "purple"],
      ["Total Orders", s.orders, "Placed in this period", "cart", "blue"],
      ["Revenue", money(s.revenue), `Outstanding ${money(s.outstanding)}`, "trend", "gold"],
      ["Gross Profit", money(s.gross_profit), `Collected ${money(s.collected)} − vendor ${money(s.vendor_cost)} − expenses ${money(s.order_expenses)}`, "chart", s.gross_profit < 0 ? "red" : "green"],
    ],
    columns: [
      ["Shop", (r, q) => (
        <>
          <Link className="rh-id" to={`/shop-orders?q=${encodeURIComponent(r.name)}&${q.period}&hide_cancelled=1`}>{r.name}</Link>
          <span className="rh-sub2">{r.phone}</span>
        </>
      ), { sort: (r) => r.name.toLowerCase() }],
      ["Orders", (r) => r.orders, { num: true, sort: (r) => r.orders }],
      ["Completed", (r) => r.completed, { num: true, sort: (r) => r.completed }],
      ["Revenue", (r) => <b>{money(r.revenue)}</b>, { num: true, sort: (r) => r.revenue }],
      ["Collected", (r) => money(r.collected), { num: true, sort: (r) => r.collected }],
      ["Outstanding", (r) => <span className={r.outstanding > 0 ? "bad" : ""}>{money(r.outstanding)}</span>, { num: true, sort: (r) => r.outstanding }],
      ["Vendor Cost", (r) => money(r.vendor_cost), { num: true, sort: (r) => r.vendor_cost }],
      ["Order Expenses", (r) => money(r.order_expenses), { num: true, sort: (r) => r.order_expenses }],
      ["Gross Profit", (r) => <b className={r.gross_profit < 0 ? "bad" : ""}>{money(r.gross_profit)}</b>, { num: true, sort: (r) => r.gross_profit }],
      ["Last Order", (r) => <span className="nowrap">{fmtDay(r.last_order)}</span>, { sort: (r) => r.last_order }],
    ],
    text: (r) => `${r.name} ${r.phone}`,
  },
  vendors: {
    title: "Vendor Performance",
    blurb: "Jobs given to each vendor, how many are done, delayed or rejected, and what was paid.",
    search: "Search vendor or phone",
    empty: "No vendor work matches these filters",
    note: "Counts the work given to vendors on orders placed in the period (price requests that were never assigned are not counted). Delayed = still being worked on and past its due date today.",
    kpis: (s) => [
      ["Active Vendors", s.vendors, s.top ? `Busiest: ${s.top.name}` : "No work given out in this period", "truck", "gold"],
      ["Jobs Assigned", s.jobs, `${s.active} still in progress`, "file", "blue"],
      ["Completed", s.completed, `Completion rate ${pct(s.completion_rate)}`, "check", "green"],
      ["Delayed", s.delayed, `${s.rejected} rejected by vendors`, "alert", s.delayed > 0 ? "red" : "purple"],
    ],
    columns: [
      ["Vendor", (r) => (
        <>
          <Link className="rh-id" to="/vendor-work?tab=jobs">{r.name}</Link>
          <span className="rh-sub2">{r.phone}</span>
        </>
      ), { sort: (r) => r.name.toLowerCase() }],
      ["Jobs", (r) => r.jobs, { num: true, sort: (r) => r.jobs }],
      ["Completed", (r) => r.completed, { num: true, sort: (r) => r.completed }],
      ["In Progress", (r) => r.active, { num: true, sort: (r) => r.active }],
      ["Delayed", (r) => <span className={r.delayed > 0 ? "bad" : ""}>{r.delayed}</span>, { num: true, sort: (r) => r.delayed }],
      ["Rejected", (r) => r.rejected, { num: true, sort: (r) => r.rejected }],
      ["Completion", (r) => pct(r.completion_rate), { num: true, sort: (r) => r.completion_rate ?? -1 }],
      ["Paid to Vendor", (r) => <b>{money(r.paid)}</b>, { num: true, sort: (r) => r.paid }],
      ["Avg per Job", (r) => money(r.average), { num: true, sort: (r) => r.average }],
      ["Last Job", (r) => <span className="nowrap">{fmtDay(r.last_job)}</span>, { sort: (r) => r.last_job }],
    ],
    text: (r) => `${r.name} ${r.phone}`,
  },
  work: {
    title: "Work Analysis",
    blurb: "Quantity, sales and profitability of each product / service ordered in the period.",
    search: "Search work",
    empty: "No work matches these filters",
    note: "Each order is split over its lines in proportion to the line estimates (equally when there are none), and a vendor job's price over the lines it covers, so sales and cost add up to the totals on the Reports page. Profit = sales − vendor cost (before delivery and other order expenses).",
    kpis: (s) => [
      ["Work Types", s.works, s.top_sales ? `Top seller: ${s.top_sales.name}` : "No orders in this period", "tag", "teal"],
      ["Total Quantity", num(s.qty), "Units ordered", "cart", "blue"],
      ["Sales", rs(s.sales), `Vendor cost ${rs(s.cost)}`, "trend", "gold"],
      ["Profit", rs(s.profit), s.margin == null ? "—" : `${s.margin}% margin${s.top_profit ? ` · Best: ${s.top_profit.name}` : ""}`, "chart", s.profit < 0 ? "red" : "green"],
    ],
    columns: [
      ["Work", (r, q) => (
        <>
          <b>{r.name}</b>
          <div className="ra-bar"><span style={{ width: `${q.max ? Math.max(0, (r.sales / q.max) * 100) : 0}%` }} /></div>
        </>
      ), { sort: (r) => r.name.toLowerCase() }],
      ["Quantity", (r) => num(r.qty), { num: true, sort: (r) => r.qty }],
      ["Orders", (r) => r.orders, { num: true, sort: (r) => r.orders }],
      ["Sales", (r) => <b>{rs(r.sales)}</b>, { num: true, sort: (r) => r.sales }],
      ["Vendor Cost", (r) => rs(r.cost), { num: true, sort: (r) => r.cost }],
      ["Profit", (r) => <b className={r.profit < 0 ? "bad" : ""}>{rs(r.profit)}</b>, { num: true, sort: (r) => r.profit }],
      ["Margin", (r) => pct(r.margin), { num: true, sort: (r) => r.margin ?? -Infinity }],
    ],
    text: (r) => r.name,
  },
};

function Analysis({ kind }) {
  const cfg = CONFIG[kind];
  const [sp, setSp] = useSearchParams();
  const applied = filtersFromParams(sp);
  const params = filterParams(applied);
  const reqKey = JSON.stringify(params);
  const [res, setRes] = useState({ key: "", data: null, error: "" });
  const [tick, setTick] = useState(0);
  const [q, setQ] = useState("");
  const [sort, setSort] = useState({ col: null, dir: "desc" });

  useEffect(() => {
    let live = true;
    api.get(`/reports/analysis/${kind}/`, { params: JSON.parse(reqKey) })
      .then((r) => { if (live) setRes({ key: `${reqKey}|${tick}`, data: r.data, error: "" }); })
      .catch((e) => { if (live) setRes((old) => ({ ...old, key: `${reqKey}|${tick}`, error: errorText(e) })); });
    return () => { live = false; };
  }, [kind, reqKey, tick]);
  const { data, error } = res;
  const stale = res.key !== `${reqKey}|${tick}`; // a newer filter is still loading - keep showing the old numbers, dimmed

  const apply = (d) => {
    setSp({ date_from: d.from, date_to: d.to, ...(d.source && { source: d.source }), ...(d.shop && { shop: d.shop }), ...(d.vendor && { vendor: d.vendor }) });
  };

  const rows = useMemo(() => {
    let list = data?.results || [];
    const needle = q.trim().toLowerCase();
    if (needle) list = list.filter((r) => cfg.text(r).toLowerCase().includes(needle));
    if (sort.col != null) {
      const get = cfg.columns[sort.col][2]?.sort;
      if (get) {
        const dir = sort.dir === "asc" ? 1 : -1;
        list = [...list].sort((a, b) => {
          const x = get(a), y = get(b);
          return (x < y ? -1 : x > y ? 1 : 0) * dir;
        });
      }
    }
    return list;
  }, [data, q, sort, cfg]);

  const total = data?.results.length || 0;
  const maxSales = Math.max(0, ...(data?.results || []).map((r) => r.sales || 0));
  const ctx = { period: `date_from=${applied.from}&date_to=${applied.to}`, max: maxSales };
  const clickSort = (i) => setSort((s) => (s.col === i ? { col: i, dir: s.dir === "desc" ? "asc" : "desc" } : { col: i, dir: i === 0 ? "asc" : "desc" }));

  return (
    <div className="rh">
      <div className="od-head">
        <div>
          <Link className="bd-back" to={`/reports?${filterQuery(applied)}`}><Icon name="back" size={16} />Reports</Link>
          <h1 className="rp-title">{cfg.title}</h1>
          <p className="muted">{cfg.blurb}</p>
        </div>
        <div className="row">
          <button type="button" className="bh-btn-ico" disabled={total === 0} onClick={() => downloadReport(`analysis/${kind}`, "xlsx", params)}><Icon name="sheet" size={16} />Excel</button>
          <button type="button" className="bh-btn-ico" disabled={total === 0} onClick={() => downloadReport(`analysis/${kind}`, "pdf", params)}><Icon name="download" size={16} />PDF</button>
          <button type="button" className="bh-btn-ico" onClick={() => setTick((t) => t + 1)}><Icon name="refresh" size={16} />Refresh</button>
        </div>
      </div>

      {error && <div className="error">{error}</div>}
      {!data && !error && <p className="muted">Loading…</p>}

      {data && (
        <>
          <FilterBar key={JSON.stringify(applied)} applied={applied} options={data.options} onApply={apply} />
          <p className="rp-note"><Icon name="info" size={15} />{cfg.note}</p>

          <div className={stale ? "rp-loading" : ""}>
            <div className="rh-kpis">
              {cfg.kpis(data.summary).map(([label, value, hint, icon, tone]) => (
                <Kpi key={label} label={label} value={value} hint={hint} icon={icon} tone={tone} />
              ))}
            </div>

            <section className="card rh-recent ra-table">
              <div className="ra-head">
                <h3>{cfg.title}<span className="muted">{rows.length === total ? `${total} ${total === 1 ? "record" : "records"}` : `${rows.length} of ${total}`}</span></h3>
                <div className="search-box ra-search">
                  <Icon name="search" size={16} />
                  <input placeholder={cfg.search} value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search" />
                </div>
              </div>
              <div className="rh-table-wrap">
                <table>
                  <thead>
                    <tr>
                      {cfg.columns.map(([head, , opt], i) => (
                        <th key={head} className={opt?.num ? "rh-r" : ""} aria-sort={sort.col === i ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}>
                          {opt?.sort
                            ? <button type="button" className="ra-sort" onClick={() => clickSort(i)}>{head}<span aria-hidden="true">{sort.col === i ? (sort.dir === "asc" ? " ▲" : " ▼") : ""}</span></button>
                            : head}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.length === 0 && <tr><td colSpan={cfg.columns.length} className="muted">{total === 0 ? cfg.empty : "Nothing matches your search"}</td></tr>}
                    {rows.map((r) => (
                      <tr key={r.id ?? r.name}>
                        {cfg.columns.map(([head, cell, opt]) => <td key={head} className={opt?.num ? "rh-r" : ""}>{cell(r, ctx)}</td>)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  );
}

export default function ReportAnalysis() {
  const { kind } = useParams();
  if (!CONFIG[kind]) return <Navigate to="/reports" replace />;
  return <Analysis key={kind} kind={kind} />; // fresh search / sort for every report
}
