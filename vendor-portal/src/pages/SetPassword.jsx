import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import api, { errorText } from "../api";
import AuthShell from "../components/AuthShell";
import PasswordField from "../components/PasswordField";

const MIN_PASSWORD_LEN = 8; // same rule as the server

// opened from the e-mailed link: the vendor chooses their own password
export default function SetPassword() {
  const { uid, token } = useParams();
  const navigate = useNavigate();
  const [info, setInfo] = useState(null); // null = checking the link
  const [pw, setPw] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get(`/vendor/auth/setup-password/${encodeURIComponent(uid)}/${encodeURIComponent(token)}/`)
      .then((r) => setInfo(r.data))
      .catch((err) => { setError(errorText(err)); setInfo({ valid: false, failed: true }); });
  }, [uid, token]);

  const submit = async (e) => {
    e.preventDefault();
    if (pw.length < MIN_PASSWORD_LEN) { setError(`Password must be at least ${MIN_PASSWORD_LEN} characters.`); return; }
    if (pw !== confirm) { setError("Passwords do not match."); return; }
    setError(""); setBusy(true);
    try {
      const r = await api.post("/vendor/auth/setup-password/", { uid, token, password: pw, confirm_password: confirm });
      navigate("/login", { replace: true, state: { notice: `Password saved. Sign in with User ID ${r.data.user_id}.` } });
    } catch (err) { setError(errorText(err)); setBusy(false); }
  };

  const subtitle = info?.valid ? `${info.vendor_name} · User ID ${info.username}` : "";

  return (
    <AuthShell title="Set your password" subtitle={subtitle}>
      {error && <div className="alert error" role="alert">{error}</div>}
      {info === null && <p className="muted">Checking your link…</p>}
      {info && !info.valid && !info.failed && (
        <div className="alert error" role="alert">This link has expired or was already used. Use “Forgot password” or ask Cinta Print to send a new link.</div>
      )}
      {info?.valid && (
        <form onSubmit={submit} className="auth-form">
          <PasswordField id="new-password" label="New password" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="new-password" placeholder="At least 6 characters" autoFocus />
          <PasswordField id="confirm-password" label="Confirm password" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" placeholder="Re-enter the password" />
          <button className="primary big" disabled={busy || !pw || !confirm}>{busy ? "Saving…" : "Set password"}</button>
        </form>
      )}
      <p className="auth-back"><Link to="/login">Back to sign in</Link></p>
    </AuthShell>
  );
}
