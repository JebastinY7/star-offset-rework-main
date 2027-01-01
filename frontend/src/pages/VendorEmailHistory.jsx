import { useEffect, useState } from "react";
import api, { errorText } from "../api";
import Icon from "../components/Icon";
import Pagination from "../components/Pagination";
import "./vendorEmailHistory.css";

const TYPE_OPTIONS = [
  ["", "All email types"], ["work_order", "Work order"],
  ["price_request", "Price request"], ["counter_offer", "Counter offer"],
];
const STATUS_TABS = [["", "All"], ["sent", "Sent"], ["failed", "Failed"], ["sending", "Sending"]];
const NO_FILTERS = { q: "", type: "", status: "", vendor: "", date_from: "", date_to: "" };

const shortDate = (v) => v ? new Date(v).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "—";
const shortTime = (v) => v ? new Date(v).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" }) : "";

export default function VendorEmailHistory() {
  const [filters, setFilters] = useState(NO_FILTERS);
  const [search, setSearch] = useState("");   // what is typed; filters.q follows after a short pause
  const [page, setPage] = useState(1);
  const [reload, setReload] = useState(0);
  const [data, setData] = useState({ key: null, rows: [], count: 0, pages: 1, vendors: [], error: "" });
  const [open, setOpen] = useState(null);

  const key = JSON.stringify([filters, page, reload]);
  const busy = data.key !== key;
  const first = data.key === null;
  const filtered = search !== "" || Object.values(filters).some(Boolean);

  useEffect(() => {
    if (search === filters.q) return undefined;
    const timer = setTimeout(() => { setFilters((f) => ({ ...f, q: search })); setPage(1); setOpen(null); }, 300);
    return () => clearTimeout(timer);
  }, [search, filters.q]);

  useEffect(() => {
    const ctrl = new AbortController();
    // the API matches jobs by number only, so "JOB-0012" is sent as "12"
    const job = filters.q.trim().match(/^job-?0*(\d+)$/i);
    api.get("/admin/vendor-email-logs/", { params: { ...filters, q: job ? job[1] : filters.q, page }, signal: ctrl.signal })
      .then(({ data: d }) => {
        if (!ctrl.signal.aborted) setData({ key, rows: d.results || [], count: d.count || 0, pages: d.pages || 1, vendors: d.vendors || [], error: "" });
      })
      .catch((err) => {
        if (!ctrl.signal.aborted) setData((old) => ({ ...old, key, rows: [], count: 0, pages: 1, error: errorText(err) }));
      });
    return () => ctrl.abort();
  }, [key, filters, page]);

  const change = (name) => (e) => { setFilters((f) => ({ ...f, [name]: e.target.value })); setPage(1); setOpen(null); };
  const goTo = (p) => { setPage(p); setOpen(null); };
  const clear = () => { setSearch(""); setFilters(NO_FILTERS); setPage(1); setOpen(null); };

  return (
    <div className="veh-page">
      <header className="veh-head">
        <p>Work orders, price requests and counter offers sent to vendors.</p>
        <button type="button" className="veh-btn" onClick={() => setReload((n) => n + 1)} disabled={busy}>
          <Icon name="refresh" size={15} /> Refresh
        </button>
      </header>

      <section className="veh-filters" aria-label="Filters">
        <div className="veh-row">
          <label className="veh-field veh-search">
            <Icon name="search" size={16} />
            <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search vendor, email, subject or job number" aria-label="Search emails" />
          </label>
          <select className="veh-field" value={filters.type} onChange={change("type")} aria-label="Email type">
            {TYPE_OPTIONS.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
          </select>
          <select className="veh-field" value={filters.vendor} onChange={change("vendor")} aria-label="Vendor">
            <option value="">All vendors</option>
            {data.vendors.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
          </select>
        </div>
        <div className="veh-row veh-row-2">
          <div className="veh-tabs" role="group" aria-label="Status">
            {STATUS_TABS.map(([v, label]) => (
              <button key={v} type="button" aria-pressed={filters.status === v} onClick={() => change("status")({ target: { value: v } })}>{label}</button>
            ))}
          </div>
          <div className="veh-dates">
            <label className="veh-field"><span>From</span><input type="date" value={filters.date_from} max={filters.date_to || undefined} onChange={change("date_from")} /></label>
            <label className="veh-field"><span>To</span><input type="date" value={filters.date_to} min={filters.date_from || undefined} onChange={change("date_to")} /></label>
            {filtered && <button type="button" className="veh-btn" onClick={clear}><Icon name="close" size={14} /> Clear</button>}
          </div>
        </div>
      </section>

      <section className="veh-card" aria-busy={busy}>
        <div className={`veh-progress${busy ? " on" : ""}`} />
        {first ? (
          <div role="status" aria-label="Loading email history">
            {[0, 1, 2, 3, 4].map((i) => <div key={i} className="veh-skeleton"><i /><i /><i /></div>)}
          </div>
        ) : data.error ? (
          <div className="veh-empty" role="alert">
            <span className="bad-icon"><Icon name="alert" size={22} /></span>
            <b>Could not load email history</b>
            <p>{data.error}</p>
            <button type="button" className="veh-btn" onClick={() => setReload((n) => n + 1)}>Try again</button>
          </div>
        ) : data.rows.length === 0 ? (
          <div className="veh-empty">
            <span><Icon name="mail" size={22} /></span>
            <b>{filtered ? "No emails match these filters" : "No vendor emails yet"}</b>
            <p>{filtered ? "Change or clear the filters to see more." : "Emails you send to vendors will appear here."}</p>
            {filtered && <button type="button" className="veh-btn" onClick={clear}>Clear filters</button>}
          </div>
        ) : (
          <div className={busy ? "veh-list stale" : "veh-list"}>
            <div className="veh-grid veh-cols" aria-hidden="true">
              <span>Vendor</span><span>Subject</span><span>Related job</span><span>Date</span><span>Status</span><span />
            </div>
            {data.rows.map((row) => <EmailRow key={row.id} row={row} isOpen={open === row.id} onToggle={() => setOpen(open === row.id ? null : row.id)} />)}
          </div>
        )}
        {!first && !data.error && data.count > 0 && (
          <footer className="veh-foot">
            <span>{data.count.toLocaleString("en-IN")} {data.count === 1 ? "email" : "emails"}{filtered ? " found" : ""}</span>
            {data.pages > 1 && <Pagination page={page} pages={data.pages} onChange={goTo} maxVisible={3} />}
          </footer>
        )}
      </section>
    </div>
  );
}

function EmailRow({ row, isOpen, onToggle }) {
  const [copied, setCopied] = useState(false);
  const when = row.sent_at || row.created_at;

  const copy = () => navigator.clipboard?.writeText(row.body).then(() => {
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }).catch(() => {});

  return (
    <article className={isOpen ? "veh-item open" : "veh-item"}>
      <button type="button" className="veh-grid veh-summary" onClick={onToggle} aria-expanded={isOpen}>
        <span className="veh-vendor">
          <i className="veh-avatar" aria-hidden="true">{(row.vendor_name || "?").trim().charAt(0).toUpperCase()}</i>
          <span><b>{row.vendor_name}</b><small>{row.recipient}</small></span>
        </span>
        <span className="veh-subject"><b>{row.subject}</b><small>{row.type_label}</small></span>
        <span className="veh-job">{row.job_no ? <><b>{row.job_no}</b><small>{row.order_no}</small></> : <small>—</small>}</span>
        <span className="veh-when"><b>{shortDate(when)}</b><small>{shortTime(when)}</small></span>
        <span className="veh-state"><em className={`veh-status ${row.status}`}>{row.status_label}</em></span>
        <span className="veh-chevron"><Icon name="chevron" size={16} /></span>
      </button>

      {isOpen && (
        <div className="veh-detail">
          <dl>
            <div><dt>To</dt><dd>{row.recipient}</dd></div>
            <div><dt>From</dt><dd>{row.sender || "—"}</dd></div>
          </dl>
          {row.error && <div className="veh-delivery-error"><b>Delivery error</b><p>{row.error}</p></div>}
          <div className="veh-letter">
            <header>
              <b>{row.subject}</b>
              {row.body && <button type="button" className="veh-btn" onClick={copy}>{copied ? "Copied" : "Copy message"}</button>}
            </header>
            <div>{row.body || "No message body stored."}</div>
          </div>
        </div>
      )}
    </article>
  );
}