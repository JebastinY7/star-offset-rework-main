import BrandLogo from "./BrandLogo";
import "../login.css";

// sign-in layout: flat light page with a centred white card
export default function AuthShell({ title, subtitle, children }) {
  return (
    <main className="login">
      <div className="login-card">
        <BrandLogo big />
        <div className="login-head">
          <h1>{title}</h1>
          {subtitle && <p className="muted">{subtitle}</p>}
        </div>

        {children}
      </div>
      <p className="login-foot muted">© {new Date().getFullYear()} Cinta Print · Vendor Portal</p>
    </main>
  );
}
