import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api, { errorText } from "../api";
import Icon from "../components/Icon";
import { FilterBar, Kpi } from "../components/ReportFilters";
import { compactMoney, downloadReport, filterParams, filterQuery, filtersFromParams, fmtDay, money } from "../lib/reports";
import "./reports.css";
import "./reportsHome.css";

// Reports landing page: business performance of SHOP ORDERS and VENDOR WORK.
// Data: GET /api/reports/home/?date_from=&date_to=&source=&shop=&vendor=   (backend: star_admin/reports_home_api.py)
// The page title "Reports" is already in the top bar, so it is not repeated here.

// the order pipeline, in order (the backend puts every order in exactly one stage)
const STAGES = [
  ["received", "Unassigned"],
  ["assigned", "Assigned"],
  ["in_production", "In Production"],
  ["ready", "Ready for Delivery"],
  ["completed", "Completed"],
];
const STAGE_PILL = { received: "amber", assigned: "blue", in_production: "blue", ready: "teal", completed: "green" };

const SERIES = {
  revenue: { label: "Revenue", color: "#c49b2c" },
  collected: { label: "Collected", color: "#16a34a" },
};

// round the top of the y axis up to a "nice" number so the grid lines are readable
function niceMax(max) {
  if (max <= 0) return 100;
  const exp = 10 ** Math.floor(Math.log10(max));
  const f = max / exp;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * exp;
}

function TrendChart({ points }) {
  const [hover, setHover] = useState(null);
  const W = 640, H = 270, L = 56, R = 18, T = 16, B = 34;
  const keys = ["revenue", "collected"];
  const n = points.length;
  const yMax = niceMax(Math.max(0, ...points.flatMap((p) => keys.map((k) => p[k]))));
  const x = (i) => (n === 1 ? (L + W - R) / 2 : L + (i * (W - L - R)) / (n - 1));
  const y = (v) => T + (1 - v / yMax) * (H - T - B);
  const line = (k) => points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(p[k]).toFixed(1)}`).join(" ");
  const empty = points.every((p) => p.revenue === 0 && p.collected === 0);
  const step = Math.max(1, Math.ceil(n / 7));

  const onMove = (e) => {
    const box = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * W;
    const i = n === 1 ? 0 : Math.round(((px - L) / (W - L - R)) * (n - 1));
    setHover(Math.min(Math.max(i, 0), n - 1));
  };

  return (
    <div className="rp-chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Revenue and collections over the selected period"
        onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
        {[0, 1, 2, 3, 4].map((t) => {
          const v = (yMax / 4) * t;
          return (
            <g key={t}>
              <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} className="rp-grid" />
              <text x={L - 8} y={y(v) + 4} textAnchor="end" className="rp-axis">{compactMoney(v)}</text>
            </g>
          );
        })}
        {points.map((p, i) => i % step === 0 && (
          <text key={p.date} x={x(i)} y={H - 10} textAnchor="middle" className="rp-axis">{p.label}</text>
        ))}
        {n > 1 && <path d={`${line("revenue")} L${x(n - 1)} ${y(0)} L${x(0)} ${y(0)} Z`} fill={SERIES.revenue.color} opacity="0.12" />}
        {keys.map((k) => (
          <g key={k}>
            {n > 1 && <path d={line(k)} fill="none" stroke={SERIES[k].color} strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />}
            {points.map((p, i) => (n <= 31 || i === hover) && (
              <circle key={p.date} cx={x(i)} cy={y(p[k])} r={i === hover ? 5 : 3} className="rh-dot" stroke={SERIES[k].color} strokeWidth="2" />
            ))}
          </g>
        ))}
        {hover != null && <line x1={x(hover)} x2={x(hover)} y1={T} y2={H - B} className="rp-guide" />}
        {empty && <text x={W / 2} y={H / 2} textAnchor="middle" className="rp-empty-text">No orders in this period</text>}
      </svg>
      {hover != null && (
        <div className="rp-tip" style={{ left: `${(x(hover) / W) * 100}%` }}>
          <b>{points[hover].label}</b>
          {keys.map((k) => (
            <span key={k}><i style={{ background: SERIES[k].color }} />{SERIES[k].label}: {money(points[hover][k])}</span>
          ))}
          <span>{points[hover].orders} {points[hover].orders === 1 ? "order" : "orders"}</span>
        </div>
      )}
    </div>
  );
}

export default function Reports() {
  const [sp, setSp] = useSearchParams();
  const applied = filtersFromParams(sp);
  const params = filterParams(applied);
  const reqKey = JSON.stringify(params);
  const [res, setRes] = useState({ key: "", data: null, error: "" });

  useEffect(() => {
    let live = true;
    api.get("/reports/home/", { params: JSON.parse(reqKey) })
      .then((r) => { if (live) setRes({ key: reqKey, data: r.data, error: "" }); })
      .catch((e) => { if (live) setRes((old) => ({ ...old, key: reqKey, error: errorText(e) })); });
    return () => { live = false; };
  }, [reqKey]);
  const { data, error } = res;
  const stale = res.key !== reqKey; // a newer filter is still loading - keep showing the old numbers, dimmed

  const apply = useCallback((d) => {
    setSp({ date_from: d.from, date_to: d.to, ...(d.source && { source: d.source }), ...(d.shop && { shop: d.shop }), ...(d.vendor && { vendor: d.vendor }) });
  }, [setSp]);

  // the filters you picked here travel with you into the reports below
  const query = filterQuery(applied);
  const period = `date_from=${applied.from}&date_to=${applied.to}`;
  const CATEGORIES = [
    { title: "Shop Orders", blurb: "Received, assigned, completed & delivered", icon: "store", tone: "blue", to: `/shop-orders?${period}&hide_cancelled=1` },
    { title: "Vendor Performance", blurb: "Jobs assigned, completed, delayed & amount paid", icon: "truck", tone: "gold", to: `/reports/analysis/vendors?${query}` },
    { title: "Shop Performance", blurb: "Shop-wise orders, revenue & payments", icon: "users", tone: "purple", to: `/reports/analysis/shops?${query}` },
    { title: "Financial Report", blurb: "Revenue, collections, vendor costs & profit", icon: "trend", tone: "green", to: `/reports/pnl?${period}` },
    { title: "Work Analysis", blurb: "Product quantity, sales & profitability", icon: "chart", tone: "teal", to: `/reports/analysis/work?${query}` },
    { title: "Activity Report", blurb: "Order updates, assignments & users", icon: "history", tone: "slate", to: "/settings?tab=activity" },
  ];

  const s = data?.summary;
  const dist = data?.distribution;
  const maxStage = dist ? Math.max(1, ...STAGES.map(([k]) => dist[k])) : 1;
  const totalStage = dist ? STAGES.reduce((sum, [k]) => sum + dist[k], 0) : 0;

  return (
    <div className="rh">
      <p className="muted rh-sub">Business Performance &amp; Operations Analysis</p>

      {error && <div className="error">{error}</div>}
      {!data && !error && <p className="muted">Loading…</p>}

      {data && (
        <>
          <FilterBar key={JSON.stringify(applied)} applied={applied} options={data.options} onApply={apply} />

          <div className={stale ? "rp-loading" : ""}>
            <div className="rh-kpis">
              <Kpi label="Total Revenue" value={money(s.revenue)} hint="Orders placed in this period" icon="trend" tone="gold" />
              <Kpi label="Total Orders" value={s.orders} hint={`From ${s.shops} ${s.shops === 1 ? "shop" : "shops"}`} icon="cart" tone="blue" />
              <Kpi label="Collections" value={money(s.collections)} hint={`Outstanding ${money(s.outstanding)}`} icon="card" tone="green" />
              <Kpi label="Gross Profit" value={money(s.gross_profit)} hint={`Collections − vendor cost ${money(s.vendor_cost)} − order expenses ${money(s.order_expenses)}`} icon="chart" tone={s.gross_profit < 0 ? "red" : "purple"} />
            </div>

            <h2 className="rp-h2">Report Categories</h2>
            <div className="rp-cards">
              {CATEGORIES.map((c) => {
                const body = (
                  <>
                    <span className="rp-card-icon"><Icon name={c.icon} size={22} /></span>
                    <div>
                      <b>{c.title}</b>
                      <p>{c.blurb}</p>
                      <span className="rp-link">View Report →</span>
                    </div>
                  </>
                );
                return <Link key={c.title} to={c.to} className={`card rp-card ${c.tone}`}>{body}</Link>;
              })}
            </div>

            <h2 className="rp-h2">Order Status Analysis</h2>
            <div className="rp-grid2 rh-analysis">
              <section className="card rp-panel">
                <div className="rp-panel-head"><h3>Order Distribution</h3><span className="muted">{totalStage} {totalStage === 1 ? "order" : "orders"}</span></div>
                <ul className="rh-dist">
                  {STAGES.map(([key, label]) => (
                    <li key={key}>
                      <div className="rh-dist-top"><span>{label}</span><b>{dist[key]}</b></div>
                      <div className="rh-track"><div className={`rh-fill ${key}`} style={{ width: `${(dist[key] / maxStage) * 100}%` }} /></div>
                    </li>
                  ))}
                </ul>
                {dist.cancelled > 0 && <p className="muted rh-note">+ {dist.cancelled} cancelled {dist.cancelled === 1 ? "order" : "orders"} (not counted above)</p>}
              </section>

              <section className="card rp-panel">
                <div className="rp-panel-head"><h3>Revenue Trend</h3></div>
                <TrendChart points={data.trend.points} />
                <div className="rp-legend">
                  {Object.entries(SERIES).map(([k, v]) => <span key={k}><i style={{ background: v.color }} />{v.label}</span>)}
                  <span className="muted">{data.trend.mode === "month" ? "Per month" : "Per day"}</span>
                </div>
              </section>
            </div>

            <h2 className="rp-h2">Recent Order Report</h2>
            <section className="card rh-recent">
              <div className="rh-table-wrap">
                <table>
                  <thead>
                    <tr><th>Order ID</th><th>Shop Name</th><th className="rh-r">Amount</th><th className="rh-r">Collected</th><th className="rh-r">Balance</th><th>Status</th></tr>
                  </thead>
                  <tbody>
                    {data.recent.length === 0 && <tr><td colSpan="6" className="muted">No orders match these filters</td></tr>}
                    {data.recent.map((o) => (
                      <tr key={o.id}>
                        <td><Link to={`/shop-orders/${o.id}`} className="rh-id">{o.order_no}</Link><span className="rh-sub2">{fmtDay(o.date)}</span></td>
                        <td><strong>{o.shop_name}</strong><span className="rh-sub2">{o.work || "—"}</span></td>
                        <td className="rh-r">{money(o.amount)}</td>
                        <td className="rh-r">{money(o.collected)}</td>
                        <td className={`rh-r ${o.balance > 0 ? "bad" : ""}`}>{money(o.balance)}</td>
                        <td><span className={`pill ${STAGE_PILL[o.stage] || ""}`}>{o.status_label}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="rh-recent-foot">
                <div>
                  <Link to={`/shop-orders?${period}&hide_cancelled=1`} className="rp-link">View Full Report →</Link>
                  <span className="muted rh-note2">Latest {data.recent.length} of {data.recent_total} · exports include all {data.recent_total}</span>
                </div>
                <div className="rh-export">
                  <button type="button" className="bh-btn-ico" disabled={data.recent_total === 0} onClick={() => downloadReport("home", "xlsx", params)}><Icon name="download" size={16} />Export Excel</button>
                  <button type="button" className="bh-btn-ico" disabled={data.recent_total === 0} onClick={() => downloadReport("home", "pdf", params)}><Icon name="download" size={16} />Export PDF</button>
                </div>
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  );
}