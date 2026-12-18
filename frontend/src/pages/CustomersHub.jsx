import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api, { errorText } from "../api";
import { useAuth } from "../AuthContext";
import { FEATURES } from "../components/navConfig";
import Icon from "../components/Icon";
import Pagination from "../components/Pagination";
import { fmtDay } from "../lib/reports";
import Customers from "./Customers";
import "./billhistory.css";
import "./customers.css";

// Customers page: one place that lists everyone who will use Cinta Print online.
//   ?tab=shops (default) | customers | vendors
// Shops and Vendors are listed now. Customers will register on the customer website (next phase),
// so that tab shows "Coming soon" until FEATURES.customers is switched on in navConfig.js.

const TABS = [
  ["shops", "Shops", "store"],
  ["customers", "Customers", "users"],
  ["vendors", "Vendors", "truck"],
];
const PAGE_SIZE = 10;

// Shops / Vendors come from the read-only directory API (/api/directory/...), which staff may use too -
// the Settings APIs that create and edit them are admin-only.

const Status = ({ on }) => <span className={`status ${on ? "completed" : "cancelled"}`}>● {on ? "Active" : "Inactive"}</span>;
const Portal = ({ on }) => <span className={`pill ${on ? "green" : ""}`}>{on ? "Enabled" : "Disabled"}</span>;
const Contact = ({ a, b }) => <div className="st-contact"><span>{a}</span><span className="muted">{b}</span></div>;

function StatStrip({ items }) {
  return (
    <div className="dash-stats">
      {items.map(([label, value, icon, tone]) => (
        <div key={label} className={`dash-stat ${tone}`}>
          <span className="dash-stat-icon"><Icon name={icon} size={22} /></span>
          <div><div className="stat-label">{label}</div><div className="stat-value">{value ?? "–"}</div></div>
        </div>
      ))}
    </div>
  );
}

function Filters({ value, onChange, placeholder, children }) {
  return (
    <div className="cust-filters">
      <div className="search-box">
        <Icon name="search" size={17} />
        <input placeholder={placeholder} value={value} onChange={(e) => onChange(e.target.value)} />
      </div>
      {children}
    </div>
  );
}

const StatusSelect = ({ value, onChange }) => (
  <select value={value} onChange={(e) => onChange(e.target.value)} aria-label="Status">
    <option value="">All status</option>
    <option value="active">Active</option>
    <option value="inactive">Inactive</option>
  </select>
);

function ShopsList() {
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [account, setAccount] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const t = setTimeout(() => { setSearch(q.trim()); setPage(1); }, 300);
    return () => clearTimeout(t);
  }, [q]);

  useEffect(() => {
    let stale = false;
    api.get("/directory/shops/", { params: { q: search, status, account, page, page_size: PAGE_SIZE } })
      .then((r) => { if (!stale) { setData(r.data); setError(""); } })
      .catch((e) => { if (!stale) setError(errorText(e)); });
    return () => { stale = true; };
  }, [search, status, account, page]);
  const filtered = Boolean(search || status || account);

  const rows = data?.results || [];
  const count = data?.count || 0;
  const pages = data?.pages || 1;
  const from = count ? (page - 1) * PAGE_SIZE + 1 : 0;
  const to = Math.min(page * PAGE_SIZE, count);

  const st = data?.stats;

  return (
    <>
      <StatStrip items={[
        ["Total Shops", st?.total, "store", "blue"],
        ["Active", st?.active, "check", "green"],
        ["Inactive", st?.inactive, "alert", st?.inactive ? "red" : "green"],
        ["New This Month", st?.new_this_month, "calendar", "purple"],
      ]} />
      <Filters value={q} onChange={setQ} placeholder="Search shop name, owner, mobile, email or User ID">
        <StatusSelect value={status} onChange={(v) => { setStatus(v); setPage(1); }} />
        <select value={account} onChange={(e) => { setAccount(e.target.value); setPage(1); }} aria-label="Portal access">
          <option value="">Portal: all</option>
          <option value="enabled">Portal enabled</option>
          <option value="disabled">Portal disabled</option>
        </select>
      </Filters>
      {error && <div className="error">{error}</div>}
      <div className="card dash-card bills cust-list">
        <div className="table-wrap">
          <table>
            <thead><tr><th>Shop / Business</th><th>Contact</th><th>User ID</th><th>Orders</th><th>Portal</th><th>Status</th></tr></thead>
            <tbody>
              {!data && !error && <tr><td colSpan={6} className="muted">Loading…</td></tr>}
              {data && rows.length === 0 && <tr><td colSpan={6} className="muted">{filtered ? "No shops match your filters" : "No shops yet"}</td></tr>}
              {rows.map((s) => (
                <tr key={s.id}>
                  <td><div className="st-contact"><strong>{s.name}</strong>{s.shop_type_label && <span className="muted">{s.shop_type_label}</span>}</div></td>
                  <td><Contact a={s.owner_name} b={s.phone} /></td>
                  <td><Contact a={s.username} b={s.email} /></td>
                  <td>
                    {s.orders
                      ? <div className="st-contact">
                          <Link to={`/shop-orders?q=${encodeURIComponent(s.phone)}`} className="dash-link" title="Open this shop's orders"><strong>{s.orders}</strong> order{s.orders === 1 ? "" : "s"} →</Link>
                          <span className="muted">Last: {fmtDay(s.last_order)}</span>
                        </div>
                      : <span className="muted">No orders yet</span>}
                  </td>
                  <td><Portal on={s.portal_access} /></td>
                  <td><Status on={s.is_active} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="table-foot">
          <span className="muted">Showing {from}–{to} of {count} shop{count === 1 ? "" : "s"}</span>
          {pages > 1 && <Pagination page={page} pages={pages} onChange={setPage} />}
        </div>
      </div>
    </>
  );
}

function VendorsList({ admin }) {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let stale = false;
    api.get("/directory/vendors/", { params: { status } })
      .then((r) => { if (!stale) { setData(r.data); setError(""); } })
      .catch((e) => { if (!stale) setError(errorText(e)); });
    return () => { stale = true; };
  }, [status]);

  const all = data?.results || null;
  const st = data?.stats;
  const needle = q.trim().toLowerCase();
  const rows = (all || []).filter((v) => !needle
    || [v.name, v.owner_name, v.phone, v.email, v.username].some((x) => String(x || "").toLowerCase().includes(needle)));

  return (
    <>
      <StatStrip items={[
        ["Total Vendors", st?.total, "truck", "blue"],
        ["Active", st?.active, "check", "green"],
        ["Inactive", st?.inactive, "alert", st?.inactive ? "red" : "green"],
        ["Open Jobs", st?.open_jobs, "printer", "purple"],
      ]} />
      <Filters value={q} onChange={setQ} placeholder="Search vendor name, owner, mobile, email or User ID">
        <StatusSelect value={status} onChange={setStatus} />
      </Filters>
      {error && <div className="error">{error}</div>}
      <div className="card dash-card bills cust-list">
        <div className="table-wrap">
          <table>
            <thead><tr><th>Vendor / Business</th><th>Contact</th><th>User ID</th><th>Open Jobs</th><th>Portal</th><th>Status</th></tr></thead>
            <tbody>
              {!all && !error && <tr><td colSpan={6} className="muted">Loading…</td></tr>}
              {all && rows.length === 0 && <tr><td colSpan={6} className="muted">{needle || status ? "No vendors match your filters" : "No vendors yet"}</td></tr>}
              {rows.map((v) => (
                <tr key={v.id}>
                  <td><div className="st-contact"><strong>{v.name}</strong>
                    {(v.works || []).length > 0 && <span className="muted">{v.works.slice(0, 3).join(", ")}{v.works.length > 3 ? ` +${v.works.length - 3} more` : ""}</span>}
                  </div></td>
                  <td><Contact a={v.owner_name} b={v.phone} /></td>
                  <td><Contact a={v.username} b={v.email} /></td>
                  <td>{admin && v.open_jobs > 0 ? <Link to="/vendor-work?tab=jobs" className="dash-link" title="Open vendor jobs">{v.open_jobs} →</Link> : v.open_jobs}</td>
                  <td><Portal on={v.portal_access} /></td>
                  <td><Status on={v.is_active} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="table-foot"><span className="muted">{rows.length} vendor{rows.length === 1 ? "" : "s"}</span></div>
      </div>
    </>
  );
}

function CustomersSoon() {
  return (
    <div className="card" style={{ textAlign: "center", padding: "48px 24px" }}>
      <div style={{ fontSize: 40, marginBottom: 8 }}>🚧</div>
      <h2 style={{ margin: "0 0 6px" }}>Coming soon</h2>
      <p className="muted" style={{ margin: 0 }}>Customers will appear here when they register on the customer website (next phase).</p>
    </div>
  );
}

export default function CustomersHub() {
  const { user } = useAuth();
  const [sp, setSp] = useSearchParams();
  const tab = TABS.some(([k]) => k === sp.get("tab")) ? sp.get("tab") : "shops";

  // the old customer screen keeps its own header and filters, so render it as-is when it is switched back on
  if (tab === "customers" && FEATURES.customers) {
    return (
      <>
        <TabBar tab={tab} setSp={setSp} />
        <Customers />
      </>
    );
  }

  return (
    <div className="dash cust-page">
      <div className="row between wrap">
        <div>
          <h1 style={{ marginBottom: 2 }}>Customers</h1>
          <p className="muted" style={{ margin: 0 }}>Shops, customers and vendors registered with Cinta Print</p>
        </div>
        {user.is_superuser && tab !== "customers" && (
          <Link to={`/settings?tab=${tab}`}><button type="button">Manage in Settings →</button></Link>
        )}
      </div>
      <TabBar tab={tab} setSp={setSp} />
      {tab === "shops" && <ShopsList />}
      {tab === "vendors" && <VendorsList admin={user.is_superuser} />}
      {tab === "customers" && <CustomersSoon />}
    </div>
  );
}

function TabBar({ tab, setSp }) {
  return (
    <div className="row wrap" style={{ gap: 8, margin: "14px 0" }} role="tablist">
      {TABS.map(([key, label, icon]) => (
        <button key={key} type="button" role="tab" aria-selected={tab === key}
          className={tab === key ? "primary" : ""} onClick={() => setSp({ tab: key }, { replace: true })}>
          <Icon name={icon} size={16} /> {label}
        </button>
      ))}
    </div>
  );
}