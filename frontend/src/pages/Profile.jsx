import { useEffect, useState } from "react";
import api, { errorText } from "../api";
import { useAuth } from "../AuthContext";
import Icon from "../components/Icon";
import "./settings.css"; // shared panel / form / password-rule styles
import "./profile.css";

const MIN_PASSWORD_LEN = 6; // same rule as the server
const ROLE_LABEL = { admin: "Admin", manager: "Manager", staff: "Staff" };

// one banner per card; success clears itself
function useFlash() {
  const [flash, setFlash] = useState(null);
  useEffect(() => {
    if (!flash || flash.type === "error") return;
    const t = setTimeout(() => setFlash(null), 4000);
    return () => clearTimeout(t);
  }, [flash]);
  return [
    flash,
    (text) => setFlash({ type: "success", text }),
    (err) => setFlash({ type: "error", text: typeof err === "string" ? err : errorText(err) }),
    () => setFlash(null),
  ];
}
const Flash = ({ flash }) => (flash ? <div className={flash.type === "error" ? "error" : "success"}>{flash.text}</div> : null);

function PasswordInput({ label, value, onChange, ...rest }) {
  const [show, setShow] = useState(false);
  return (
    <label>
      <span className="lbl">{label}</span>
      <div className="pw-field">
        <input type={show ? "text" : "password"} value={value} onChange={onChange} {...rest} />
        <button type="button" className="pw-eye" onClick={() => setShow(!show)}>{show ? "Hide" : "Show"}</button>
      </div>
    </label>
  );
}

function Panel({ title, subtitle, children }) {
  return (
    <section className="card st-panel">
      <div className="st-panel-head"><div><h2>{title}</h2>{subtitle && <p className="muted">{subtitle}</p>}</div></div>
      <div className="st-body">{children}</div>
    </section>
  );
}

function Details() {
  const { updateUser } = useAuth();
  const [saved, setSaved] = useState(null); // last values from the server
  const [f, setF] = useState({ name: "", email: "", phone: "" });
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [flash, ok, bad, clear] = useFlash();

  useEffect(() => {
    api.get("/profile/")
      .then((r) => { const p = r.data.profile; setSaved(p); setF({ name: p.name, email: p.email, phone: p.phone }); })
      .catch(bad)
      .finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const set = (k) => (e) => { clear(); setF({ ...f, [k]: e.target.value }); };
  const changed = saved && (f.name !== saved.name || f.email !== saved.email || f.phone !== saved.phone);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      const r = await api.patch("/profile/", { name: f.name, email: f.email, phone: f.phone });
      const p = r.data.profile;
      setSaved(p);
      setF({ name: p.name, email: p.email, phone: p.phone });
      updateUser({ name: p.name, email: p.email, phone: p.phone }); // topbar shows the new name at once
      ok("Profile updated successfully");
    } catch (err) { bad(err); } finally { setBusy(false); }
  };

  if (loading) return <Panel title="My Details"><p className="muted">Loading…</p></Panel>;
  if (!saved) return <Panel title="My Details"><Flash flash={flash} /></Panel>;

  return (
    <Panel title="My Details" subtitle="Update your name, email and mobile number.">
      <Flash flash={flash} />
      <form className="st-form" onSubmit={submit}>
        <div className="st-grid2">
          <label>
            <span className="lbl">User ID</span>
            <input value={saved.username} disabled readOnly />
          </label>
          <label>
            <span className="lbl">Role</span>
            <input value={ROLE_LABEL[saved.role] || saved.role} disabled readOnly />
          </label>
        </div>
        <label>
          <span className="lbl">Name</span>
          <input value={f.name} onChange={set("name")} maxLength={100} placeholder="Your full name" autoComplete="name" />
        </label>
        <div className="st-grid2">
          <label>
            <span className="lbl">Email <span className="req">*</span></span>
            <input type="email" value={f.email} onChange={set("email")} placeholder="you@example.com" autoComplete="email" required />
          </label>
          <label>
            <span className="lbl">Mobile</span>
            <input type="tel" inputMode="numeric" value={f.phone} onChange={set("phone")} placeholder="10-digit mobile number" autoComplete="tel" />
          </label>
        </div>
        <p className="st-hint">Your User ID is used to sign in and cannot be changed here. The password reset link is sent to your email.</p>
        <div className="st-actions">
          <button className="primary" disabled={!changed || busy}>{busy ? "Saving…" : "Save Changes"}</button>
        </div>
      </form>
    </Panel>
  );
}

function Password() {
  const blank = { current_password: "", new_password: "", confirm_password: "" };
  const [f, setF] = useState(blank);
  const [busy, setBusy] = useState(false);
  const [flash, ok, bad, clear] = useFlash();
  const set = (k) => (e) => { clear(); setF({ ...f, [k]: e.target.value }); };

  const rules = [
    { text: `At least ${MIN_PASSWORD_LEN} characters`, state: !f.new_password ? "" : f.new_password.length >= MIN_PASSWORD_LEN ? "ok" : "bad" },
    { text: "New password and confirmation match", state: !f.confirm_password ? "" : f.new_password === f.confirm_password ? "ok" : "bad" },
    { text: "Different from the current password", state: !f.new_password || !f.current_password ? "" : f.new_password !== f.current_password ? "ok" : "bad" },
  ];
  const valid = f.current_password && rules.every((r) => r.state === "ok");

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post("/profile/password/", f);
      setF(blank);
      ok("Password updated successfully");
    } catch (err) { bad(err); } finally { setBusy(false); }
  };

  return (
    <Panel title="Change Password" subtitle="Choose a new password for your account.">
      <Flash flash={flash} />
      <form className="st-form" onSubmit={submit}>
        <PasswordInput label="Current Password" value={f.current_password} onChange={set("current_password")} autoComplete="current-password" required />
        <PasswordInput label="New Password" value={f.new_password} onChange={set("new_password")} autoComplete="new-password" required />
        <PasswordInput label="Confirm New Password" value={f.confirm_password} onChange={set("confirm_password")} autoComplete="new-password" required />
        <ul className="st-req" aria-label="Password requirements">
          {rules.map((r) => (
            <li key={r.text} className={r.state}>
              <span className="tick">{r.state === "ok" ? <Icon name="check" size={12} /> : r.state === "bad" ? <Icon name="close" size={12} /> : null}</span>
              {r.text}
            </li>
          ))}
        </ul>
        <div className="st-actions">
          <button className="primary" disabled={!valid || busy}>{busy ? "Updating…" : "Update Password"}</button>
        </div>
      </form>
    </Panel>
  );
}

export default function Profile() {
  const { user } = useAuth();
  const display = user.name || user.username;
  return (
    <div className="profile-page">
      <div className="pf-hero card">
        <span className="avatar pf-avatar">{(display || "?").charAt(0).toUpperCase()}</span>
        <div>
          <h1>{display}</h1>
          <p className="muted">{ROLE_LABEL[user.role] || user.role} · {user.username}</p>
        </div>
      </div>
      <Details />
      <Password />
    </div>
  );
}
