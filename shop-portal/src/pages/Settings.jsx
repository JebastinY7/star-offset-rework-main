import { useCallback, useEffect, useRef, useState } from "react";
import api, { errorText } from "../api";
import { useAuth } from "../AuthContext";
import Icon from "../components/Icon";
import TablePager from "../components/TablePager";
import "../datatable.css";
import "../settingsPage.css";

const PAGES = [
  ["customers", "Customers", "Customer list and details"],
  ["billing", "Billing", "Make bills and view bill history"],
  ["manual_orders", "Orders", "Create and update manual orders"],
  ["manual_quotations", "Quotations", "Prepare and print quotations"],
  ["membership", "Membership", "Customer membership records"],
  ["offers", "Offers", "Create and manage offers"],
  ["reports", "Reports", "Sales and business reports"],
  ["messages", "Messages", "Chat with customers"],
];
const EMPTY = { name: "", phone: "", username: "", password: "", is_active: true, permissions: [] };
const initials = (name) => name.trim().split(/\s+/).slice(0, 2).map((w) => w[0]).join("").toUpperCase();

// native modal: traps focus, closes on Esc, returns focus to the button that opened it
function Modal({ className, label, onClose, children }) {
  const ref = useRef(null);
  useEffect(() => { ref.current.showModal(); }, []);
  return <dialog ref={ref} className={className} aria-label={label} onClose={onClose}>{children}</dialog>;
}

function StaffForm({ initial, pages, onClose, onSaved }) {
  const [form, setForm] = useState(initial);
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const editing = Boolean(initial.id);
  const set = (key, value) => setForm((f) => ({ ...f, [key]: value }));
  const toggle = (k) => set("permissions", form.permissions.includes(k) ? form.permissions.filter((x) => x !== k) : [...form.permissions, k]);
  const all = pages.length > 0 && pages.every(([k]) => form.permissions.includes(k));

  const save = async (e) => {
    e.preventDefault();
    setBusy(true); setError("");
    try {
      await (editing ? api.patch(`/shop/staff/${form.id}/`, form) : api.post("/shop/staff/", form));
      onSaved(editing ? `Saved changes for ${form.name}.` : `Added ${form.name}.`);
    } catch (err) { setError(errorText(err)); setBusy(false); }
  };

  return (
    <Modal className="st-drawer" label={editing ? "Edit staff" : "Add staff"} onClose={onClose}>
      <form onSubmit={save}>
        <header>
          <h2>{editing ? "Edit staff" : "Add staff"}</h2>
          <button type="button" className="st-iconbtn" aria-label="Close" onClick={onClose}><Icon name="close" size={18} /></button>
        </header>
        <div className="st-body">
          {error && <div className="st-note bad" role="alert">{error}</div>}
          <label className="st-field">Name
            <input value={form.name} onChange={(e) => set("name", e.target.value)} maxLength={100} required />
          </label>
          <label className="st-field">Mobile number (optional)
            <input value={form.phone} onChange={(e) => set("phone", e.target.value.replace(/\D/g, ""))} inputMode="numeric" maxLength={10} />
          </label>
          <label className="st-field">User ID
            <input value={form.username} onChange={(e) => set("username", e.target.value.replace(/\s/g, ""))} required disabled={editing} autoComplete="off" />
          </label>
          <div className="st-field">
            <label htmlFor="st-pass">{editing ? "New password (leave blank to keep)" : "Password"}</label>
            <div className="st-pass">
              <input id="st-pass" type={show ? "text" : "password"} value={form.password} onChange={(e) => set("password", e.target.value)} required={!editing} autoComplete="new-password" />
              <button type="button" className="st-btn" aria-pressed={show} onClick={() => setShow(!show)}>{show ? "Hide" : "Show"}</button>
            </div>
          </div>

          <fieldset>
            <legend>Pages this person can open</legend>
            {pages.length > 1 && (
              <button type="button" className="st-link" onClick={() => set("permissions", all ? [] : pages.map(([k]) => k))}>{all ? "Clear all" : "Select all"}</button>
            )}
            <div className="st-perms">
              {pages.map(([k, label, hint]) => (
                <label key={k} className="st-perm">
                  <input type="checkbox" checked={form.permissions.includes(k)} onChange={() => toggle(k)} />
                  <span><b>{label}</b><small>{hint}</small></span>
                </label>
              ))}
            </div>
          </fieldset>

          <label className="st-switch">
            <span><b>Allow sign in</b><small>Turn off to block this login without deleting it.</small></span>
            <input type="checkbox" role="switch" checked={form.is_active} onChange={(e) => set("is_active", e.target.checked)} />
          </label>
        </div>
        <footer>
          <button type="button" className="st-btn" onClick={onClose}>Cancel</button>
          <button type="submit" className="st-btn primary" disabled={busy}>{busy ? "Saving…" : editing ? "Save changes" : "Add staff"}</button>
        </footer>
      </form>
    </Modal>
  );
}

function Staff() {
  const { shop } = useAuth();
  const pages = PAGES.filter(([k]) => shop.permissions[k]);
  const [rows, setRows] = useState(null);
  const [form, setForm] = useState(null);
  const [doomed, setDoomed] = useState(null);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("all");
  const [note, setNote] = useState(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => api.get("/shop/staff/").then((r) => setRows(r.data.results))
    .catch((e) => setNote({ bad: true, text: errorText(e) })), []);
  useEffect(() => { load(); }, [load]);

  const run = async (request, done) => {
    setBusy(true); setNote(null);
    try { await request(); await load(); setNote({ text: done }); }
    catch (e) { setNote({ bad: true, text: errorText(e) }); }
    finally { setBusy(false); setDoomed(null); }
  };

  const counts = { all: rows?.length || 0, active: rows?.filter((m) => m.is_active).length || 0 };
  counts.blocked = counts.all - counts.active;
  const needle = q.trim().toLowerCase();
  const shown = rows?.filter((m) => (status === "all" || m.is_active === (status === "active"))
    && `${m.name} ${m.username} ${m.phone}`.toLowerCase().includes(needle));

  return (
    <section className="st-panel">
      <div className="st-toolbar">
        <label className="st-field grow">Search
          <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name, User ID or mobile" />
        </label>
        <div className="st-seg" role="group" aria-label="Status">
          {[["all", "All"], ["active", "Active"], ["blocked", "Blocked"]].map(([k, label]) => (
            <button type="button" key={k} aria-pressed={status === k} onClick={() => setStatus(k)}>{label} <span>{counts[k]}</span></button>
          ))}
        </div>
        <button type="button" className="st-btn primary" onClick={() => { setNote(null); setForm(EMPTY); }}>Add staff</button>
      </div>

      {note && <div className={`st-note ${note.bad ? "bad" : "good"}`} role={note.bad ? "alert" : "status"}>{note.text}</div>}

      {shown?.length > 0 && (
        <div className="st-scroll">
          <table className="st-table">
            <thead><tr><th>Staff member</th><th>Mobile</th><th>Can open</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              {shown.map((m) => {
                const access = pages.filter(([k]) => m.permissions.includes(k));
                return (
                  <tr key={m.id}>
                    <td data-label="Staff member">
                      <div className="st-who"><i aria-hidden="true">{initials(m.name)}</i><span><b>{m.name}</b><small>{m.username}</small></span></div>
                    </td>
                    <td data-label="Mobile">{m.phone || <span className="st-muted">Not added</span>}</td>
                    <td data-label="Can open">
                      <div className="st-chips">
                        {access.length ? access.map(([k, l]) => <span key={k}>{l}</span>) : <span>Online ordering only</span>}
                      </div>
                    </td>
                    <td data-label="Status"><span className={`st-pill ${m.is_active ? "good" : "bad"}`}>{m.is_active ? "Active" : "Blocked"}</span></td>
                    <td data-label="Actions">
                      <div className="st-rowacts">
                        <button type="button" className="st-btn" onClick={() => { setNote(null); setForm({ ...m, password: "" }); }}>Edit</button>
                        <button type="button" className="st-btn" disabled={busy}
                          onClick={() => run(() => api.patch(`/shop/staff/${m.id}/`, { is_active: !m.is_active }), `${m.is_active ? "Blocked" : "Unblocked"} ${m.name}.`)}>
                          {m.is_active ? "Block" : "Unblock"}
                        </button>
                        <button type="button" className="st-btn danger" onClick={() => setDoomed(m)}>Delete</button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {!rows && !note && <p className="st-empty">Loading staff…</p>}
      {rows?.length === 0 && <p className="st-empty"><b>No staff yet</b>Add staff to give each person their own login.</p>}
      {rows?.length > 0 && shown.length === 0 && <p className="st-empty"><b>No matching staff</b>Change the search or status filter.</p>}

      {form && <StaffForm initial={form} pages={pages} onClose={() => setForm(null)}
        onSaved={(text) => { setForm(null); setNote({ text }); load(); }} />}
      {doomed && (
        <Modal className="st-confirm" label="Delete staff login" onClose={() => setDoomed(null)}>
          <h2>Delete {doomed.name}’s login?</h2>
          <p>They will no longer be able to sign in. This cannot be undone.</p>
          <div className="st-rowacts">
            <button type="button" className="st-btn" onClick={() => setDoomed(null)}>Cancel</button>
            <button type="button" className="st-btn danger solid" disabled={busy}
              onClick={() => run(() => api.delete(`/shop/staff/${doomed.id}/`), `Deleted ${doomed.name}.`)}>Delete login</button>
          </div>
        </Modal>
      )}
    </section>
  );
}

const ymd = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const daysAgo = (n) => { const d = new Date(); d.setDate(d.getDate() - n); return ymd(d); };
const RANGES = [["All time", null], ["Today", 0], ["Last 7 days", 6], ["Last 30 days", 29]];
const tone = (a) => (a.startsWith("Failed") || a.startsWith("Deleted") ? "bad" : a.startsWith("Created") ? "good" : a.startsWith("Updated") ? "warn" : "info");
const csvCell = (v) => {
  const s = String(v ?? "");
  return `"${(/^[=+\-@]/.test(s) ? `'${s}` : s).replaceAll('"', '""')}"`; // stops spreadsheet formulas
};
const NO_FILTERS = { q: "", date_from: "", date_to: "", role: "", kind: "" };

function Audit() {
  const [filters, setFilters] = useState({ ...NO_FILTERS, page: 1, page_size: 20 });
  const [search, setSearch] = useState("");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [exporting, setExporting] = useState(false);
  const change = useCallback((patch) => setFilters((f) => ({ ...f, page: 1, ...patch })), []);

  useEffect(() => {
    if (search === filters.q) return undefined;
    const t = setTimeout(() => change({ q: search }), 350);
    return () => clearTimeout(t);
  }, [search, filters.q, change]);

  useEffect(() => {
    let stale = false;
    api.get("/shop/audit/", { params: filters })
      .then((r) => { if (!stale) { setData(r.data); setError(""); } })
      .catch((e) => { if (!stale) setError(errorText(e)); });
    return () => { stale = true; };
  }, [filters]);

  const exportCsv = async () => {
    setExporting(true); setError("");
    try {
      const all = [];
      for (let page = 1, pages = 1; page <= pages; page += 1) {
        const { data: d } = await api.get("/shop/audit/", { params: { ...filters, page, page_size: 500 } });
        pages = d.pages;
        all.push(...d.results);
      }
      const lines = [["Date and time", "User", "Role", "Action", "IP address"],
        ...all.map((r) => [new Date(r.created_at).toLocaleString("en-IN"), r.username, r.role, r.action, r.ip_address])];
      const url = URL.createObjectURL(new Blob(["\ufeff" + lines.map((l) => l.map(csvCell).join(",")).join("\r\n")], { type: "text/csv" }));
      Object.assign(document.createElement("a"), { href: url, download: `audit-log-${ymd(new Date())}.csv` }).click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) { setError(errorText(e)); }
    finally { setExporting(false); }
  };

  const filtered = Object.keys(NO_FILTERS).some((k) => filters[k]);
  const range = (n) => (n === null ? { date_from: "", date_to: "" } : { date_from: daysAgo(n), date_to: daysAgo(0) });

  return (
    <section className="st-panel">
      <div className="st-toolbar">
        <div className="st-seg" role="group" aria-label="Date range">
          {RANGES.map(([label, n]) => (
            <button type="button" key={label} onClick={() => change(range(n))}
              aria-pressed={filters.date_from === range(n).date_from && filters.date_to === range(n).date_to}>{label}</button>
          ))}
        </div>
        <span className="grow" />
        <button type="button" className="st-btn" disabled={exporting || !data?.results.length} onClick={exportCsv}>
          <Icon name="download" size={16} /> {exporting ? "Preparing…" : "Download CSV"}
        </button>
      </div>
      <div className="st-filters">
        <label className="st-field">Search
          <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="User or action" />
        </label>
        <label className="st-field">Activity
          <select value={filters.kind} onChange={(e) => change({ kind: e.target.value })}>
            <option value="">All activity</option><option value="signin">Sign in and out</option><option value="failed">Failed sign-in</option>
            <option value="created">Created</option><option value="updated">Updated</option><option value="deleted">Deleted</option>
          </select>
        </label>
        <label className="st-field">Role
          <select value={filters.role} onChange={(e) => change({ role: e.target.value })}>
            <option value="">Everyone</option><option value="owner">Owner</option><option value="staff">Staff</option>
          </select>
        </label>
        <label className="st-field">From
          <input type="date" value={filters.date_from} max={filters.date_to || undefined} onChange={(e) => change({ date_from: e.target.value })} />
        </label>
        <label className="st-field">To
          <input type="date" value={filters.date_to} min={filters.date_from || undefined} onChange={(e) => change({ date_to: e.target.value })} />
        </label>
      </div>
      {filtered && <button type="button" className="st-link" onClick={() => { setSearch(""); change(NO_FILTERS); }}>Clear filters</button>}
      {error && <div className="st-note bad" role="alert">{error}</div>}

      {data?.results.length > 0 && (
        <div className="st-scroll">
          <table className="st-table">
            <thead><tr><th>Date and time</th><th>User</th><th>Role</th><th>Action</th><th>IP address</th></tr></thead>
            <tbody>
              {data.results.map((r) => {
                const at = new Date(r.created_at);
                return (
                  <tr key={r.id}>
                    <td data-label="Date and time"><span><b>{at.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" })}</b><small>{at.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}</small></span></td>
                    <td data-label="User">{r.username}</td>
                    <td data-label="Role"><span className="st-pill">{r.role === "owner" ? "Owner" : "Staff"}</span></td>
                    <td data-label="Action"><span className={`st-act ${tone(r.action)}`}>{r.action}</span></td>
                    <td data-label="IP address">{r.ip_address || <span className="st-muted">Not recorded</span>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {!data && !error && <p className="st-empty">Loading activity…</p>}
      {data?.results.length === 0 && (
        <p className="st-empty">
          <b>{filtered ? "No matching activity" : "No activity yet"}</b>
          {filtered ? "Change or clear the filters." : "Sign-ins and changes made in this portal will appear here."}
        </p>
      )}
      {data?.results.length > 0 && (
        <TablePager page={data.page} pages={data.pages} total={data.total} count={data.results.length} size={filters.page_size}
          onPage={(page) => change({ page })} onSize={(page_size) => change({ page_size })} />
      )}
    </section>
  );
}

const TABS = [["staff", "Staff management", "user", Staff], ["audit", "Audit log", "history", Audit]];

export default function Settings() {
  const [tab, setTab] = useState("staff");
  const View = TABS.find(([k]) => k === tab)[3];
  return (
    <div className="st">
      <div className="page-head">
        <div>
          <h1>Settings</h1>
          <p className="st-muted">Manage staff logins and see who did what.</p>
        </div>
      </div>
      <nav className="st-tabs" aria-label="Settings sections">
        {TABS.map(([k, label, icon]) => (
          <button type="button" key={k} aria-current={tab === k ? "page" : undefined} onClick={() => setTab(k)}>
            <Icon name={icon} size={17} /> {label}
          </button>
        ))}
      </nav>
      <View />
    </div>
  );
}