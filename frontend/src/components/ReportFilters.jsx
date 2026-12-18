import { useState } from "react";
import Icon from "./Icon";
import { PRESETS, SOURCES, detectPreset, presetRange } from "../lib/reports";

// Filter bar shared by the Reports landing page and its Shop / Vendor / Work analysis pages.
// (the URL helpers for the same filters are in lib/reports.js)

// Period + Order Source + Shop + Vendor, applied together with the Apply button.
// The parent gives it key={applied filters}, so it starts fresh whenever they change.
export function FilterBar({ applied, options, onApply }) {
  const [d, setD] = useState({ ...applied, preset: detectPreset(applied.from, applied.to) });
  const set = (k) => (e) => setD((x) => ({ ...x, [k]: e.target.value }));
  const pickPreset = (e) => {
    const key = e.target.value;
    setD((x) => ({ ...x, preset: key, ...(key === "custom" ? {} : presetRange(key)) }));
  };
  const editDate = (k) => (e) => setD((x) => ({ ...x, [k]: e.target.value, preset: "custom" }));

  const invalid = !d.from || !d.to || d.from > d.to;
  const changed = ["from", "to", "source", "shop", "vendor"].some((k) => d[k] !== applied[k]);
  const isDefault = detectPreset(applied.from, applied.to) === "month" && !applied.source && !applied.shop && !applied.vendor;

  return (
    <div className="card rh-filters">
      <label>Period
        <select value={d.preset} onChange={pickPreset} aria-label="Period">
          {PRESETS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </label>
      {d.preset === "custom" && (
        <>
          <label>From
            <input type="date" value={d.from} max={d.to || undefined} onChange={editDate("from")} />
          </label>
          <label>To
            <input type="date" value={d.to} min={d.from || undefined} onChange={editDate("to")} />
          </label>
        </>
      )}
      <label>Order Source
        <select value={d.source} onChange={set("source")}>
          {SOURCES.map(([v, label, off]) => <option key={v} value={v} disabled={off}>{label}</option>)}
        </select>
      </label>
      <label>Shop
        <select value={d.shop} onChange={set("shop")}>
          <option value="">All Shops</option>
          {options.shops.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
      </label>
      <label>Vendor
        <select value={d.vendor} onChange={set("vendor")}>
          <option value="">All Vendors</option>
          {options.vendors.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
        </select>
      </label>
      <div className="rh-filter-btns">
        <button type="button" className="primary" disabled={invalid || !changed} onClick={() => onApply(d)}>Apply</button>
        <button type="button" disabled={isDefault && !changed} onClick={() => onApply({ ...presetRange("month"), source: "", shop: "", vendor: "" })}>Reset</button>
      </div>
      {d.from && d.to && d.from > d.to && <div className="error rh-filter-err">“From” date must be on or before the “To” date.</div>}
    </div>
  );
}

export function Kpi({ label, value, hint, icon, tone }) {
  return (
    <div className={`dash-stat rh-kpi ${tone}`}>
      <span className="dash-stat-icon"><Icon name={icon} size={22} /></span>
      <div>
        <div className="stat-label">{label}</div>
        <div className="stat-value">{value}</div>
        <div className="rh-hint">{hint}</div>
      </div>
    </div>
  );
}
