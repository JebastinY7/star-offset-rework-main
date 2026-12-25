import { useCallback, useEffect, useRef, useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import api, { errorText } from "../api";
import { useAuth } from "../AuthContext";
import { useRealtime } from "../realtime";
import Icon from "./Icon";
import { TOP_NAV, WORKSPACE_NAV, HISTORY_GROUP, ONLINE_NAV, SPECIAL_NAV } from "./navConfig";
import "../sidebarBrand.css";
import "../sidebarGroup.css";
import "../sidebarBadge.css";

const MAX_MB = 2;

export default function Sidebar({ mobileOpen, onClose }) {
  const { shop, uploadLogo } = useAuth();
  const fileRef = useRef(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const pick = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = ""; // allows choosing the same file again
    if (!file) return;
    if (!file.type.startsWith("image/")) { setError("Choose an image file."); return; }
    if (file.size > MAX_MB * 1024 * 1024) { setError(`The logo must be ${MAX_MB} MB or smaller.`); return; }
    setError(""); setBusy(true);
    try { await uploadLogo(file); }
    catch (err) { setError(errorText(err)); }
    finally { setBusy(false); }
  };

  const name = shop?.name || "Shop Portal";

  // Messages badge: conversations with unread customer messages (updates live, re-checked every minute)
  const [unreadChats, setUnreadChats] = useState(0);
  const canMessage = !!shop?.permissions?.messages;
  const loadUnread = useCallback(() => {
    if (!canMessage) return;
    api.get("/shop/messages/unread/").then((r) => setUnreadChats(r.data.count || 0)).catch(() => {});
  }, [canMessage]);
  useEffect(() => { loadUnread(); const t = setInterval(loadUnread, 60000); return () => clearInterval(t); }, [loadUnread]);
  useRealtime((m) => { if (m.type === "messages" || m.type === "resync") loadUnread(); });

  const allowed = (i) => shop?.permissions?.[i.permission];
  const workspace = WORKSPACE_NAV.filter(allowed);
  const historyItems = HISTORY_GROUP.items.filter(allowed);

  // History toggle: opens on its own when the current page is one of its four pages
  const { pathname } = useLocation();
  // opening a chat marks it read on the server: re-count when moving between Messages pages
  useEffect(() => { if (pathname.startsWith("/messages")) { const t = setTimeout(loadUnread, 800); return () => clearTimeout(t); } }, [pathname, loadUnread]);
  const inHistory = historyItems.some((i) => pathname === i.to || (!i.end && pathname.startsWith(i.to + "/")));
  const [historyOpen, setHistoryOpen] = useState(inHistory);
  useEffect(() => { if (inHistory) setHistoryOpen(true); }, [inHistory]);

  const link = (i, sub = false) => (
    <NavLink key={i.to} to={i.to} end={i.end} title={i.label} onClick={onClose}
      className={({ isActive }) => `sb-link${sub ? " sb-sub" : ""}${isActive ? " active" : ""}`}>
      <Icon name={i.icon} size={sub ? 18 : 20} />
      <span className="sb-label">{i.label}</span>
      {i.to === "/messages" && canMessage && unreadChats > 0 && <span className="sb-badge" aria-label={`${unreadChats} unread chats`}>{unreadChats > 99 ? "99+" : unreadChats}</span>}
    </NavLink>
  );

  return (
    <aside className={`sidebar${mobileOpen ? " open" : ""}`}>
      <div className="sb-brand">
        {shop?.logo_url ? (
          <img src={shop.logo_url} alt={`${name} logo`} className="sb-logo" />
        ) : (
          <button type="button" className="sb-logo-add" onClick={() => fileRef.current?.click()} disabled={busy}
            title="Click here to add logo" aria-label="Click here to add logo">
            <Icon name="plus" size={16} />
          </button>
        )}
        <div className="sb-brand-text">
          <strong title={name}>{name}</strong>
          {shop?.logo_url
            ? <span>Shop Portal</span>
            : <button type="button" className="sb-add-link" onClick={() => fileRef.current?.click()} disabled={busy}>
                {busy ? "Uploading…" : "Click here to add logo"}
              </button>}
        </div>
        <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp,image/gif" hidden onChange={pick} />
        <button type="button" className="icon-btn sb-close" onClick={onClose} aria-label="Close menu"><Icon name="close" /></button>
      </div>
      {error && <div className="sb-logo-error" role="alert">{error}</div>}

      <nav className="sb-nav" aria-label="Main">
        <div className="sb-section">
          {TOP_NAV.map((i) => link(i))}
          {workspace.map((i) => link(i))}
          {SPECIAL_NAV.map((i) => link(i))}

          {historyItems.length > 0 && (
            <>
              <button type="button" id="sb-history-btn" aria-expanded={historyOpen} aria-controls="sb-history-list"
                title={HISTORY_GROUP.label} onClick={() => setHistoryOpen((v) => !v)}
                className={`sb-link sb-toggle${inHistory ? " has-active" : ""}${historyOpen ? " open" : ""}`}>
                <Icon name={HISTORY_GROUP.icon} size={20} />
                <span className="sb-label">{HISTORY_GROUP.label}</span>
                <span className="sb-chev"><Icon name="chevron" size={16} /></span>
              </button>
              <div id="sb-history-list" className={`sb-sublist${historyOpen ? " open" : ""}`} role="group" aria-labelledby="sb-history-btn">
                {historyItems.map((i) => link(i, true))}
              </div>
            </>
          )}

          {ONLINE_NAV.map((i) => link(i))}
          {shop?.permissions?.staff && link({ to: "/settings", label: "Settings", icon: "lock" })}
        </div>
      </nav>

      <div className="sb-help">
        <strong>Need help?</strong>
        <span>Contact Cinta Print</span>
        <NavLink to="/contact" onClick={onClose} className="sb-help-btn"><Icon name="phone" size={16} /> Contact Support</NavLink>
      </div>
    </aside>
  );
}