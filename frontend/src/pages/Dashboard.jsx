import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "../api";
import { useAuth } from "../AuthContext";
import Icon from "../components/Icon";
import { makePoller, useRealtime } from "../realtime";
import { fmtDay, iso, money, presetRange } from "../lib/reports";
import "./dashboard.css";

// Cinta Print dashboard: orders come in from partner SHOPS, the work is given to VENDORS.
// (Direct customers will become a second order source later - see the "Order Sources" card.)
// Data: GET /api/dashboard/overview/?date_from=&date_to=   (backend: star_admin/dashboard_api.py)

const PERIODS = [
  ["today", "Today"],
  ["week", "This Week"],
  ["month", "This Month"],
  ["custom", "Custom Date"],
];

// pipeline stages, in order (the backend puts every order in exactly one of them)
const STAGES = [
  ["received", "Received", "Not given to a vendor yet"],
  ["assigned", "Assigned", "With a vendor, not started"],
  ["in_production", "In Production", "Vendor is printing"],
  ["ready", "Ready", "Waiting for delivery / pickup"],
  ["completed", "Completed", "Delivered"],
];

const KIND_ICON = { order: "cart", vendor: "truck", done: "check", payment: "card" };

// Every card opens the Shop Orders list already filtered to exactly what its number counts
const ordersLink = (params) => `/shop-orders?${new URLSearchParams(params).toString()}`;

function greeting(hour) {
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

function rangeFor(key) {
  if (key !== "week") return presetRange(key); // today | month
  const now = new Date();
  const sinceMonday = (now.getDay() + 6) % 7;
  return { from: iso(new Date(now.getFullYear(), now.getMonth(), now.getDate() - sinceMonday)), to: iso(now) };
}

function when(isoText) {
  const d = new Date(isoText);
  const time = d.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: true });
  return d.toDateString() === new Date().toDateString()
    ? time
    : `${d.toLocaleDateString("en-IN", { day: "2-digit", month: "short" })}, ${time}`;
}

function periodText(from, to) {
  return from === to ? fmtDay(from) : `${fmtDay(from)} – ${fmtDay(to)}`;
}

// how an order is shown in the "Recent Incoming Orders" table
function orderBadge(o) {
  switch (o.stage) {
    case "completed": return ["Completed", "green"];
    case "ready": return ["Ready", "teal"];
    case "in_production": return ["In Production", "blue"];
    case "assigned": return [o.assign_state === "partial" ? "Partly Assigned" : "Assigned", "blue"];
    case "received": return ["Unassigned", "amber"];
    default: return [o.status_label, ""]; // cancelled
  }
}

function Stat({ label, value, hint, icon, tone, to }) {
  const body = (
    <div className={`dash-stat dx-stat ${tone}`}>
      <span className="dash-stat-icon"><Icon name={icon} size={22} /></span>
      <div>
        <div className="stat-label">{label}</div>
        <div className="stat-value">{value}</div>
        <div className="dx-hint">{hint}</div>
      </div>
    </div>
  );
  return to ? <Link to={to} className="dx-statlink">{body}</Link> : body;
}

function Card({ title, to, linkText = "View All →", tone, children }) {
  return (
    <section className={`card dash-card ${tone || ""}`}>
      <div className="dash-card-head">
        <h3>{title}</h3>
        {to && <Link to={to}>{linkText}</Link>}
      </div>
      {children}
    </section>
  );
}

function PeriodBar({ preset, range, onPreset, onApplyCustom }) {
  const [draft, setDraft] = useState(range);
  const invalid = !draft.from || !draft.to || draft.from > draft.to;
  const changed = draft.from !== range.from || draft.to !== range.to;
  return (
    <div className="dx-period">
      <div className="dx-seg" role="tablist" aria-label="Period">
        {PERIODS.map(([key, label]) => (
          <button
            key={key} type="button" role="tab" aria-selected={preset === key}
            className={preset === key ? "on" : ""}
            onClick={() => { if (key === "custom") setDraft(range); onPreset(key); }}
          >
            {key === "custom" && <Icon name="calendar" size={14} />} {label}
          </button>
        ))}
      </div>
      {preset === "custom" && (
        <div className="dx-custom">
          <label>From
            <input type="date" value={draft.from} max={draft.to || undefined} onChange={(e) => setDraft((d) => ({ ...d, from: e.target.value }))} />
          </label>
          <label>To
            <input type="date" value={draft.to} min={draft.from || undefined} onChange={(e) => setDraft((d) => ({ ...d, to: e.target.value }))} />
          </label>
          <button type="button" className="primary" disabled={invalid || !changed} onClick={() => onApplyCustom(draft)}>Apply</button>
        </div>
      )}
    </div>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const [hour] = useState(() => new Date().getHours());
  const [preset, setPreset] = useState("month");
  const [range, setRange] = useState(() => rangeFor("month"));
  const [res, setRes] = useState(null); // { key, data } of the last answer - old data stays on screen while a new period loads
  const [error, setError] = useState("");
  const [failedKey, setFailedKey] = useState(null); // period whose request failed - so the page stops showing "loading"
  const [tick, setTick] = useState(0); // bumped to re-read the same period (live events, timer)
  const key = `${range.from}|${range.to}`;

  useEffect(() => {
    let live = true;
    api.get("/dashboard/overview/", { params: { date_from: range.from, date_to: range.to } })
      .then((r) => { if (live) { setRes({ key, data: r.data }); setError(""); setFailedKey(null); } })
      .catch(() => { if (live) { setError("Could not load the dashboard."); setFailedKey(key); } });
    return () => { live = false; };
  }, [key, range.from, range.to, tick]);

  // Keep the numbers fresh: the server pushes new notifications / price enquiries over the WebSocket; the timer is
  // only a safety net (it polls every ~2 min while the socket is up, every 20 s while it is down).
  const refresh = useCallback(() => setTick((t) => t + 1), []);
  useEffect(() => makePoller(refresh), [refresh]);
  useRealtime((m) => {
    if (m.type === "notification" || m.type === "price_enquiry" || m.type === "resync") refresh();
  });

  const d = res?.data;
  const loading = res?.key !== key && failedKey !== key;

  const pickPreset = (k) => {
    setPreset(k);
    if (k !== "custom") setRange(rangeFor(k)); // custom waits for the Apply button
  };

  if (error && !d) return <div className="error">{error}</div>;
  if (!d) return <p className="muted">Loading…</p>;

  const { stats, pipeline, sources, vendors, urgent, finance, actions } = d;
  const label = periodText(d.period.from, d.period.to);
  const maxStage = Math.max(1, ...STAGES.map(([k]) => pipeline[k]));
  // Vendor Work, Reports and Shop Payments are admin-only screens, so staff get no links into them
  const admin = d.is_admin;
  const inPeriod = { date_from: d.period.from, date_to: d.period.to };
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  // things waiting for a person (price enquiries are an admin-only screen, so staff don't get that row)
  const actionRows = [
    { key: "new", label: "New orders to review", count: actions.new_orders, to: ordersLink({ status: "submitted" }), icon: "cart" },
    { key: "pay", label: "Awaiting payment", count: actions.awaiting_payment, to: ordersLink({ status: "awaiting_payment" }), icon: "card" },
    ...(admin && actions.price_enquiries != null
      ? [{ key: "enq", label: "Price enquiries to answer", count: actions.price_enquiries, to: "/price-enquiries", icon: "tag" }]
      : []),
  ];
  const actionTotal = actionRows.reduce((n, a) => n + a.count, 0);

  return (
    <div className={`dash dx${loading ? " dx-loading" : ""}`}>
      <div className="dash-hello">
        <h1>{greeting(hour)}</h1>
        <p className="muted">Welcome back, {user.username}! Here's your business overview.</p>
      </div>

      <div className="dx-bar">
        <PeriodBar preset={preset} range={range} onPreset={pickPreset} onApplyCustom={setRange} />
        <span className="muted dx-bar-note">Orders placed: <strong>{label}</strong> · Unassigned, In Production, Delayed and Ready are always live</span>
      </div>
      {error && <div className="error">{error} Showing the last data that loaded.</div>}

      <div className="dash-stats">
        <Stat label="Total Orders" value={stats.total_orders} hint={label} icon="cart" tone="blue" to={ordersLink({ ...inPeriod, hide_cancelled: 1 })} />
        <Stat label="Unassigned" value={stats.unassigned} icon="alert"
          tone={stats.unassigned ? "red" : "green"} to={ordersLink({ open: 1, assign: "none" })}
          hint={stats.partly_assigned ? `Need a vendor · +${stats.partly_assigned} partly assigned` : "Need a vendor"} />
        <Stat label="In Production" value={stats.in_production} hint="With vendors" icon="printer" tone="purple" to={ordersLink({ status: "in_production" })} />
        <Stat label="Completed" value={stats.completed} hint={label} icon="check" tone="green" to={ordersLink({ ...inPeriod, status: "completed" })} />
      </div>

      <div className="dash-stats">
        <Stat label="Delayed Orders" value={stats.delayed} hint="Past delivery date" icon="calendar" tone={stats.delayed ? "red" : "green"} to={ordersLink({ delayed: 1 })} />
        <Stat label="Ready for Delivery" value={stats.ready} hint="Waiting for pickup" icon="truck" tone="teal" to={ordersLink({ status: "ready" })} />
        {admin && <Stat label="Total Revenue" value={money(finance.revenue)} hint={label} icon="trend" tone="gold" to="/reports" />}
        {admin && <Stat label="Outstanding" value={money(finance.outstanding)} hint="Payment not confirmed" icon="card" tone="orange" to="/shop-payments" />}
      </div>

      <Card title="Needs Your Action" tone="due">
        <div className="dx-actions">
          {actionRows.map((a) => (
            <Link key={a.key} to={a.to} className={`dx-action${a.count ? " has" : ""}`}>
              <span className="dx-action-icon"><Icon name={a.icon} size={18} /></span>
              <strong>{a.count}</strong>
              <span className="dx-action-label">{a.label}</span>
            </Link>
          ))}
        </div>
        {actionTotal === 0 && <div className="muted dx-more">All caught up 🎉</div>}
      </Card>

      <div className="dash-grid dx-wide">
        <Card title="Order Pipeline" tone="orders">
          <ul className="dx-pipe">
            {STAGES.map(([key, name, sub]) => (
              <li key={key} title={sub}>
                <div className="dx-pipe-top"><span>{name}</span><strong>{pipeline[key]}</strong></div>
                <div className="dx-track"><div className={`dx-bar-fill ${key}`} style={{ width: `${(pipeline[key] / maxStage) * 100}%` }} /></div>
              </li>
            ))}
          </ul>
        </Card>

        <Card title="Order Sources" tone="member">
          <ul className="dash-list">
            <li>
              <span className="row"><Icon name="store" size={18} /> Partner Shops</span>
              <span className="dx-src"><strong>{sources.shop_orders}</strong><span className="muted"> orders · {plural(sources.shops, "shop")}</span></span>
            </li>
            <li>
              <span className="row"><Icon name="users" size={18} /> Direct Customers</span>
              <span className="pill">Coming soon</span>
            </li>
          </ul>
          <Link to="/shop-orders" className="dx-cta">View Shop Orders →</Link>
        </Card>
      </div>

      <Card title="Recent Incoming Orders" to="/shop-orders" linkText="View All Orders →" tone="bills dx-orders">
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Order ID</th><th>Shop Name</th><th>Work</th><th>Date</th><th className="dx-r">Amount</th><th>Status</th></tr>
            </thead>
            <tbody>
              {d.recent_orders.length === 0 && <tr><td colSpan="6" className="muted">No orders from shops yet</td></tr>}
              {d.recent_orders.map((o) => {
                const [text, tone] = orderBadge(o);
                return (
                  <tr key={o.id}>
                    <td><Link to={`/shop-orders/${o.id}`} className="dx-id">{o.order_no}</Link></td>
                    <td><strong>{o.shop_name}</strong></td>
                    <td className="dx-work">{o.work || "—"}</td>
                    <td>{fmtDay(o.date)}</td>
                    <td className="dx-r">{money(o.amount)}</td>
                    <td><span className={`pill ${tone}`}>{text}</span></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="dash-grid">
        <Card title="Vendor Production" to={admin ? "/vendor-work?tab=jobs" : undefined} linkText="Vendor Work →" tone="quotes">
          <div className="table-wrap">
            <table>
              <thead><tr><th>Vendor</th><th className="dx-r">Active</th><th className="dx-r">Completed</th></tr></thead>
              <tbody>
                {vendors.rows.length === 0 && <tr><td colSpan="3" className="muted">No vendors added yet</td></tr>}
                {vendors.rows.map((v) => (
                  <tr key={v.id}>
                    <td><strong>{v.name}</strong></td>
                    <td className="dx-r">{v.active}</td>
                    <td className="dx-r">{v.completed}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {vendors.quotes_waiting > 0 && (
            <Link to={admin ? "/vendor-work?tab=jobs" : "#"} className="dx-note" onClick={admin ? undefined : (e) => e.preventDefault()}>
              <Icon name="info" size={15} /> {plural(vendors.quotes_waiting, "vendor quote")} waiting for a decision
            </Link>
          )}
          <div className="dx-foot">
            {admin ? <Link to="/customers?tab=vendors">View Vendors →</Link> : <span />}
            <span className="muted">Completed = finished {label}</span>
          </div>
        </Card>

        <Card title="Urgent Orders" to="/shop-orders" linkText="Open Orders →" tone="due">
          <ul className="dash-list dx-urgent">
            {urgent.rows.length === 0 && <li className="muted">Nothing overdue or due today 🎉</li>}
            {urgent.rows.map((r) => (
              <li key={`${r.type}-${r.id}`}>
                {r.type === "order" || admin ? (
                  <Link to={r.type === "order" ? `/shop-orders/${r.id}` : "/vendor-work?tab=jobs"} className="dx-urgent-link">
                    <strong>{r.ref} <span className="dx-party">· {r.party}</span></strong>
                    <span className="muted">{r.work || "—"}</span>
                  </Link>
                ) : (
                  <div className="dx-urgent-link">
                    <strong>{r.ref} <span className="dx-party">· {r.party}</span></strong>
                    <span className="muted">{r.work || "—"}</span>
                  </div>
                )}
                <span className={`pill ${r.days_over > 0 ? "red" : "amber"}`}>
                  {r.days_over > 0 ? `${plural(r.days_over, "day")} overdue` : "Due today"}
                </span>
              </li>
            ))}
          </ul>
          {urgent.count > urgent.rows.length && <div className="muted dx-more">+{urgent.count - urgent.rows.length} more</div>}
        </Card>
      </div>

      <div className="dash-grid">
        {admin && (
          <Card title="Financial Overview" to="/reports" linkText="Reports →" tone="activity">
            <ul className="dash-list dx-fin">
              <li><span>Revenue</span><strong>{money(finance.revenue)}</strong></li>
              <li><span>Collected</span><strong className="ok">{money(finance.collected)}</strong></li>
              <li><span>Outstanding</span><strong className={finance.outstanding > 0 ? "warn" : ""}>{money(finance.outstanding)}</strong></li>
              <li><span>Vendor Cost</span><strong>{money(finance.vendor_cost)}</strong></li>
              <li><span>Order Expenses</span><strong>{money(finance.order_expenses)}</strong></li>
              <li className="dx-total"><span>Gross Profit</span><strong className={finance.gross_profit < 0 ? "bad" : "ok"}>{money(finance.gross_profit)}</strong></li>
            </ul>
            <div className="muted dx-more">Orders placed {label} · profit = collected − vendor cost</div>
          </Card>
        )}

        <Card title="Recent Activities" tone="activity">
          <ul className="dash-activity">
            {d.activity.length === 0 && <li className="muted">Nothing yet</li>}
            {d.activity.map((a, i) => (
              <li key={i}>
                <span className={`act-icon ${a.kind}`}><Icon name={KIND_ICON[a.kind] || "info"} size={15} /></span>
                <span className="grow">{a.text}</span>
                <span className="muted">{when(a.at)}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  );
}