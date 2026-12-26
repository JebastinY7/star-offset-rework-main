import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "../api";
import "../dashboard-cinta.css";
import { useAuth } from "../AuthContext";
import Icon from "../components/Icon";

const money = (n) => "₹" + Number(n || 0).toLocaleString("en-IN");

const ORDER_ROWS = [
  ["pending", "Pending"],
  ["progress", "In Progress"],
  ["completed", "Completed"],
  ["delivered", "Delivered"],
  ["overdue", "Overdue"],
];

const KIND_ICON = { bill: "receipt", quotation: "quote", order: "cart", customer: "user" };

// any one of these opens the Customers pages (same rule as the backend)
const CUSTOMER_MODULES = ["customers", "billing", "manual_orders", "manual_quotations", "membership", "offers"];

function greeting(hour) {
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

// "10:32 AM" for today, "05 Oct, 10:32 AM" for older events
function when(iso) {
  const d = new Date(iso);
  const time = d.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: true });
  return d.toDateString() === new Date().toDateString()
    ? time
    : `${d.toLocaleDateString("en-IN", { day: "2-digit", month: "short" })}, ${time}`;
}

function Stat({ label, value, icon, tone }) {
  return (
    <div className={`dash-stat ${tone}`}>
      <span className="dash-stat-icon"><Icon name={icon} size={22} /></span>
      <div>
        <div className="stat-value">{value}</div>
        <div className="stat-label">{label}</div>
      </div>
    </div>
  );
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

export default function Dashboard() {
  const { shop } = useAuth();
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  const [hour] = useState(() => new Date().getHours());

  useEffect(() => {
    api.get("/shop/workspace-dashboard/").then((r) => setD(r.data)).catch(() => setError("Could not load the dashboard."));
  }, []);

  if (error) return <div className="error">{error}</div>;
  if (!d) return <p className="muted">Loading…</p>;

  const days = (n) => (n === 0 ? "Today" : n === 1 ? "1 day" : `${n} days`);

  // show only the cards for the modules this shop has been given
  const perm = shop?.permissions || {};
  const can = {
    billing: !!perm.billing,
    orders: !!perm.manual_orders,
    quotations: !!perm.manual_quotations,
    membership: !!perm.membership,
    customers: CUSTOMER_MODULES.some((k) => perm[k]),
  };
  const activity = d.activity.filter((a) => can[{ bill: "billing", quotation: "quotations", order: "orders", customer: "customers" }[a.kind]]);
  const hasAnything = Object.values(can).some(Boolean);

  return (
    <div className="dash dash-cinta-shop">
      <div className="dash-top">
        <div className="dash-hello">
          <h1>{greeting(hour)}, {shop.name} 👋</h1>
          <p className="muted">Here's your shop business overview for today.</p>
        </div>
        {(can.billing || can.orders || can.quotations) && <nav className="dash-quick" aria-label="Quick actions">
          {can.billing && <Link to="/workspace/billing/new" className="primary-action"><Icon name="receipt" size={18} />New Bill</Link>}
          {can.orders && <Link to="/workspace/orders/new"><Icon name="print" size={18} />New Order</Link>}
          {can.quotations && <Link to="/workspace/quotations/new"><Icon name="quote" size={18} />New Quotation</Link>}
        </nav>}
      </div>

      {!hasAnything && (
        <Card title="Your shop tools">
          <p className="muted">No shop modules are enabled for this account yet. Contact Cinta Print to switch them on.</p>
        </Card>
      )}

      {can.billing && <div className="dash-stats">
        <Stat label="Today's Sales" value={money(d.today.sales)} icon="trend" tone="gold" />
        <Stat label="Today's Bills" value={d.today.bill_count} icon="receipt" tone="blue" />
        <Stat label="Today's Discount" value={money(d.today.discount)} icon="tag" tone="purple" />
        <Stat label="Outstanding Collected" value={money(d.today.collected)} icon="wallet" tone="green" />
      </div>}

      {can.customers && <Card title="Customers with Due" to="/workspace/customers" tone="due">
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Customer</th><th>Type</th><th>Due Amount</th><th>Last Bill</th><th>Action</th></tr>
            </thead>
            <tbody>
              {d.recent_due_customers.length === 0 && <tr><td colSpan="5" className="muted">No pending dues 🎉</td></tr>}
              {d.recent_due_customers.map((c) => (
                <tr key={c.id}>
                  <td><strong>{c.name}</strong><div className="muted">{c.phone}</div></td>
                  <td><span className="pill">{c.category}</span></td>
                  <td className="bad">{money(c.due_amount)}</td>
                  <td>{c.last_bill_no || "—"}</td>
                  <td>
                    {c.last_bill_id
                      ? <Link to={`/workspace/invoice/${c.last_bill_id}`}><button>View</button></Link>
                      : <span className="muted">—</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>}

      {(can.orders || can.membership) && <div className="dash-grid">
        {can.orders && <Card title="Order Status" to="/workspace/orders" linkText="Open Orders →" tone="orders">
          <ul className="dash-list">
            {ORDER_ROWS.map(([key, label]) => (
              <li key={key}>
                <span className="row"><span className={`dash-dot ${key}`} />{label}</span>
                <strong className={key === "overdue" && d.orders[key] > 0 ? "bad" : ""}>{d.orders[key]}</strong>
              </li>
            ))}
          </ul>
        </Card>}

        {can.membership && <Card title="Membership Expiring Soon" to="/workspace/customers" tone="member">
          <ul className="dash-list">
            {d.expiring_customers.length === 0 && <li className="muted">No memberships expiring in the next 5 days</li>}
            {d.expiring_customers.map((c) => (
              <li key={c.id}>
                <span>{c.name}<span className="muted"> · {c.phone}</span></span>
                <span className={`pill ${c.days_left <= 1 ? "red" : "amber"}`}>{days(c.days_left)}</span>
              </li>
            ))}
          </ul>
        </Card>}
      </div>}

      {(can.billing || can.quotations) && <div className="dash-grid">
        {can.billing && <Card title="Recent Bills" to="/workspace/history" tone="bills">
          <ul className="dash-list">
            {d.recent_bills.length === 0 && <li className="muted">No bills yet</li>}
            {d.recent_bills.map((b) => (
              <li key={b.id}>
                <Link to={`/workspace/invoice/${b.id}`} className="dash-link"><strong>{b.bill_no}</strong> <span>{b.customer}</span></Link>
                <strong>{money(b.final_amount)}</strong>
              </li>
            ))}
          </ul>
        </Card>}

        {can.quotations && <Card title="Recent Quotations" to="/workspace/quotations" tone="quotes">
          <ul className="dash-list">
            {d.recent_quotations.length === 0 && <li className="muted">No quotations yet</li>}
            {d.recent_quotations.map((q) => (
              <li key={q.id}>
                <Link to={`/workspace/quotations/${q.id}/bill`} className="dash-link"><strong>{q.quotation_no}</strong> <span>{q.customer}</span></Link>
                <strong>{money(q.total_amount)}</strong>
              </li>
            ))}
          </ul>
        </Card>}
      </div>}

      {hasAnything && <Card title="Recent Activity" tone="activity">
        <ul className="dash-activity">
          {activity.length === 0 && <li className="muted">Nothing yet</li>}
          {activity.map((a, i) => (
            <li key={i}>
              <span className={`act-icon ${a.kind}`}><Icon name={KIND_ICON[a.kind]} size={15} /></span>
              <span className="grow">{a.text}</span>
              <span className="muted">{when(a.at)}</span>
            </li>
          ))}
        </ul>
      </Card>}
    </div>
  );
}