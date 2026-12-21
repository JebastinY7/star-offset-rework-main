import "./BrandLogo.css";

export const SLOGAN = "One vision. Endless possibilities.";

export default function BrandLogo({ big = false }) {
  return (
    <div className={`brand-logo${big ? " big" : ""}`}>
      <img className="brand-full" src="/images/logo.png?v=2" alt="Cinta Print" />
      <img className="brand-mark" src="/images/favicon.png?v=2" alt="Cinta Print" />
      <img className="brand-full-dark" src="/images/logo-dark.png" alt="Cinta Print" />
      <img className="brand-mark-dark" src="/images/mark-dark.png" alt="Cinta Print" />
      <span className="brand-slogan">{SLOGAN}</span>
    </div>
  );
}
