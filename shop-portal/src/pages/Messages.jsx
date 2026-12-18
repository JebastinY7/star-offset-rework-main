import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import api, { errorText } from "../api";
import { useAuth } from "../AuthContext";
import { useRealtime } from "../realtime";
import WaIcon from "../components/Waicons";
import { avatarColor, fmtListTime, initials, previewText, rangeDates } from "../lib/whatsapp";
import ShopMessageChat from "./ShopMessageChat";
import "./shopMessages.css";

// Shop Portal > Messages.
//   /messages          WhatsApp inbox: one row per customer phone (search, filter, date range, 25 per page)
//   /messages/:phone   the chat itself (ShopMessageChat.jsx)
// Customer messages arrive through the WhatsApp webhook (/webhook/); the inbox refreshes when one arrives
// (live socket) and every 15 seconds as a fallback.

const PAGE_SIZE = 25; // matches InboxPagination.page_size on the server

const FILTERS = [
  ["all", "All Chats"],
  ["unread", "Unread"],
  ["needs_reply", "Needs Reply"],
  ["replied", "Replied"],
];
const RANGES = [
  ["all", "Any date"],
  ["today", "Today"],
  ["yesterday", "Yesterday"],
  ["7d", "Last 7 days"],
  ["30d", "Last 30 days"],
  ["custom", "Custom range"],
];

// 10-digit Indian numbers get the 91 country code, same as the server
const toPhone = (v) => { const n = String(v || "").replace(/\D/g, ""); return n.length === 10 ? `91${n}` : n; };

function Avatar({ name, phone, className = "" }) {
  const letters = initials(name);
  return (
    <span className={`wx-avatar ${className}${letters ? "" : " none"}`} style={{ background: avatarColor(phone) }}>
      {letters || <WaIcon name="user" size={20} />}
    </span>
  );
}

function pageNumbers(page, pages) {
  if (pages <= 7) return Array.from({ length: pages }, (_, i) => i + 1);
  const keep = [...new Set([1, pages, page - 1, page, page + 1])].filter((n) => n >= 1 && n <= pages).sort((a, b) => a - b);
  const out = [];
  keep.forEach((n, i) => {
    if (i && n - keep[i - 1] > 1) out.push(`gap${i}`);
    out.push(n);
  });
  return out;
}

function Pager({ page, pages, onChange }) {
  const go = (p) => () => onChange(Math.min(Math.max(p, 1), pages));
  return (
    <nav className="wx-pager" aria-label="Pagination">
      <button type="button" onClick={go(page - 1)} disabled={page <= 1} aria-label="Previous page">‹</button>
      {pageNumbers(page, pages).map((n) => typeof n === "string"
        ? <span key={n} className="gap">…</span>
        : <button key={n} type="button" className={n === page ? "on" : ""} onClick={go(n)} aria-current={n === page ? "page" : undefined}>{n}</button>)}
      <button type="button" onClick={go(page + 1)} disabled={page >= pages} aria-label="Next page">›</button>
    </nav>
  );
}

// "New chat": start a conversation with a customer who has not written yet (a template message is needed first).
function NewChat({ onClose, chatUrl }) {
  const nav = useNavigate();
  const [contacts, setContacts] = useState([]);
  const [loaded, setLoaded] = useState(false);
  const [q, setQ] = useState("");
  const [number, setNumber] = useState("");

  useEffect(() => {
    api.get("/shop/messages/contacts/").then((r) => setContacts(r.data.results || [])).catch(() => {}).finally(() => setLoaded(true));
  }, []);

  const shown = contacts.filter((c) => `${c.name} ${c.phone}`.toLowerCase().includes(q.trim().toLowerCase()) && toPhone(c.phone).length >= 10);
  const typed = toPhone(number);
  const open = (e) => { e.preventDefault(); if (typed.length >= 10) nav(chatUrl(typed)); };

  return (
    <div className="card wx-card wx-new">
      <div className="wx-new-head">
        <h3>Start a new chat</h3>
        <button type="button" onClick={onClose}>Close</button>
      </div>
      <p>Customers can only be messaged freely for 24 hours after they write to you. To start a chat yourself, send an approved template first.</p>
      <form className="wx-new-row" onSubmit={open}>
        <input type="tel" inputMode="numeric" placeholder="Customer mobile number" value={number} onChange={(e) => setNumber(e.target.value)} />
        <button type="submit" className="primary" disabled={typed.length < 10}><WaIcon name="chat" size={16} /> Open chat</button>
      </form>
      <div className="search-box" style={{ marginBottom: 10 }}>
        <WaIcon name="search" size={16} />
        <input placeholder="Or search your customers" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <div className="wx-new-list">
        {!loaded && <div className="wx-side-empty">Loading customers…</div>}
        {loaded && shown.length === 0 && <div className="wx-side-empty">{contacts.length ? "No customer matches" : "No customers saved yet"}</div>}
        {shown.map((c) => (
          <Link key={c.id} to={chatUrl(toPhone(c.phone))} className="wx-item">
            <Avatar name={c.name} phone={c.phone} />
            <div className="wx-item-main">
              <div className="wx-item-name">{c.name || "Customer"}</div>
              <div className="wx-item-prev">{c.phone}</div>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}

function Inbox() {
  const nav = useNavigate();
  const { shop } = useAuth();
  const [sp] = useSearchParams();
  const [rows, setRows] = useState([]);
  const [count, setCount] = useState(0);
  const [stats, setStats] = useState({ conversations: 0, unread: 0, needs_reply: 0 });
  const [configured, setConfigured] = useState(true);
  const [loaded, setLoaded] = useState(false);
  const [err, setErr] = useState("");
  const [showNew, setShowNew] = useState(false);

  // the chat screen sends us back here with these in the URL
  const [page, setPage] = useState(Number(sp.get("page")) || 1);
  const [q, setQ] = useState(sp.get("q") || "");
  const [flt, setFlt] = useState(sp.get("filter") || "all");
  const [range, setRange] = useState(sp.get("range") || "all");
  const [from, setFrom] = useState(sp.get("from") || "");
  const [to, setTo] = useState(sp.get("to") || "");

  const load = useCallback(() => {
    const d = rangeDates(range, from, to);
    const params = { page, page_size: PAGE_SIZE, filter: flt };
    if (q.trim()) params.q = q.trim();
    if (d.from) params.from = d.from;
    if (d.to) params.to = d.to;

    api.get("/shop/messages/inbox/", { params })
      .then((r) => {
        setRows(r.data.results);
        setCount(r.data.count);
        if (r.data.stats) setStats(r.data.stats);
        setConfigured(r.data.configured !== false);
        setErr("");
        setLoaded(true);
      })
      .catch((e) => {
        if (e?.response?.status === 404 && page > 1) setPage(page - 1); // the last page emptied out
        else { setErr(errorText(e)); setLoaded(true); }
      });
  }, [page, q, flt, range, from, to]);

  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [load]);
  useEffect(() => { const t = setInterval(load, 15000); return () => clearInterval(t); }, [load]);
  // a customer wrote (or the socket reconnected): re-read at once
  useRealtime((m) => { if (m.type === "messages" || m.type === "resync") load(); });

  const pages = Math.max(1, Math.ceil(count / PAGE_SIZE));
  const filtered = !!q.trim() || flt !== "all" || range !== "all";

  // so the chat can bring us back to this exact view
  const back = useMemo(() => new URLSearchParams(
    Object.entries({ page: page > 1 ? page : "", q: q.trim(), filter: flt !== "all" ? flt : "",
      range: range !== "all" ? range : "", from: range === "custom" ? from : "", to: range === "custom" ? to : "" })
      .filter(([, v]) => v)
  ).toString(), [page, q, flt, range, from, to]);
  const chatUrl = (phone) => `/messages/${phone}${back ? `?${back}` : ""}`;

  const setFilter = (v) => { setFlt(v); setPage(1); };
  const clearAll = () => { setQ(""); setFlt("all"); setRange("all"); setFrom(""); setTo(""); setPage(1); };

  const first = count ? (page - 1) * PAGE_SIZE + 1 : 0;
  const last = Math.min(page * PAGE_SIZE, count);

  const cards = [
    { key: "all", cls: "all", icon: "chat", n: stats.conversations, label: "Conversations" },
    { key: "unread", cls: "unread", icon: "inbox", n: stats.unread, label: "Unread" },
    { key: "needs_reply", cls: "reply", icon: "reply", n: stats.needs_reply, label: "Needs Reply" },
  ];

  return (
    <div className="wx-root">
      <div className="wx-head">
        <div>
          <h1>Messages</h1>
          <p className="muted">Manage customer conversations and WhatsApp communication{shop?.name ? ` for ${shop.name}` : ""}.</p>
        </div>
        <div className="wx-head-actions">
          <button type="button" className="wx-btn-ico" onClick={load}><WaIcon name="refresh" size={16} /> Refresh</button>
          <button type="button" className="wx-btn-ico primary" onClick={() => setShowNew((v) => !v)}><WaIcon name="plus" size={16} /> New chat</button>
        </div>
      </div>

      {!configured && (
        <div className="wx-notice"><WaIcon name="alert" size={18} />
          <span>WhatsApp is not connected on the server yet, so you cannot send messages. Please contact Cinta Print support.</span>
        </div>
      )}

      {showNew && <NewChat onClose={() => setShowNew(false)} chatUrl={chatUrl} />}

      <div className="wx-stats">
        {cards.map((c) => (
          <button key={c.key} type="button" className={`wx-stat ${c.cls}${flt === c.key ? " on" : ""}`} onClick={() => setFilter(c.key)}>
            <span className="wx-stat-ico"><WaIcon name={c.icon} size={20} /></span>
            <div><b>{c.n}</b><span>{c.label}</span></div>
          </button>
        ))}
      </div>

      <div className="wx-filters">
        <div className="search-box">
          <WaIcon name="search" size={16} />
          <input placeholder="Search name / phone / message" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        </div>
        <select value={flt} onChange={(e) => setFilter(e.target.value)} aria-label="Filter conversations">
          {FILTERS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <select value={range} onChange={(e) => { setRange(e.target.value); setPage(1); }} aria-label="Date range">
          {RANGES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <button type="button" disabled={!filtered} onClick={clearAll}>Clear</button>
      </div>

      {range === "custom" && (
        <div className="wx-custom">
          <input type="date" value={from} max={to || undefined} onChange={(e) => { setFrom(e.target.value); setPage(1); }} />
          <span>to</span>
          <input type="date" value={to} min={from || undefined} onChange={(e) => { setTo(e.target.value); setPage(1); }} />
        </div>
      )}

      {err && <div className="wx-error">{err}</div>}

      <div className="card wx-card">
        <div className="wx-card-head">
          <h3>Conversations <span className="muted">{count} {filtered ? "found" : "total"}</span></h3>
        </div>

        <div className="wx-table-wrap">
          <table className="wx-table">
            <thead>
              <tr>
                <th>Customer</th>
                <th className="wx-col-phone">Phone</th>
                <th>Last message</th>
                <th>Time</th>
                <th>Status</th>
                <th className="wx-act wx-col-act">Action</th>
              </tr>
            </thead>
            <tbody>
              {!loaded && <tr><td colSpan={6} className="wx-empty-row">Loading…</td></tr>}
              {loaded && rows.length === 0 && (
                <tr><td colSpan={6} className="wx-empty-row">
                  {filtered ? "No conversations match these filters" : "No WhatsApp conversations yet. When a customer messages your WhatsApp number it appears here."}
                </td></tr>
              )}
              {rows.map((c) => (
                <tr key={c.phone} className={c.unread ? "unread" : ""} onClick={() => nav(chatUrl(c.phone))}>
                  <td>
                    <div className="wx-who">
                      <Avatar name={c.customer_name} phone={c.phone} />
                      <div style={{ minWidth: 0 }}>
                        <strong className={c.customer_name ? "" : "wx-unknown"}>{c.customer_name || "Unknown"}</strong>
                        <span className="wx-sub-mobile">{c.phone}</span>
                      </div>
                    </div>
                  </td>
                  <td className="wx-col-phone">{c.phone}</td>
                  <td><div className="wx-last"><span>{previewText(c.last_message)}</span></div></td>
                  <td className="wx-time">{fmtListTime(c.last_message.created_at)}</td>
                  <td>
                    {c.unread > 0
                      ? <span className="wx-pill new">{c.unread} new</span>
                      : c.needs_reply
                        ? <span className="wx-pill reply">Needs reply</span>
                        : <span className="wx-pill">Replied</span>}
                  </td>
                  <td className="wx-act wx-col-act">
                    <Link className="wx-open-link" to={chatUrl(c.phone)} onClick={(e) => e.stopPropagation()}>
                      <button type="button" className="wx-open"><WaIcon name="chat" size={15} /> Open</button>
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="wx-foot">
          <span className="muted">{count ? `Showing ${first}–${last} of ${count}` : "Nothing to show"}</span>
          {pages > 1 && <Pager page={page} pages={pages} onChange={setPage} />}
        </div>
      </div>
    </div>
  );
}

// route: /messages/:phone?
export default function Messages() {
  const { phone } = useParams();
  return phone ? <ShopMessageChat /> : <Inbox />;
}
