import axios from "axios";

const csrfToken = () => document.cookie.split("; ").find((c) => c.startsWith("csrftoken="))?.split("=")[1];
const api = axios.create({ baseURL: "/api", withCredentials: true });

// Main ERP screens keep their original endpoint names. This adapter routes those
// calls to the authenticated, shop-private workspace API instead of ERP endpoints.
function workspacePath(url = "") {
  const u = String(url).replace(/^\//, "");
  if (u.startsWith("customers/live-search/")) return u.replace("customers/live-search/", "shop/workspace-api/customers/live-search/");
  if (u.startsWith("customers/summary/")) return u.replace("customers/summary/", "shop/workspace-api/customers/summary/");
  if (u.startsWith("customers/") && /\/profile\/$/.test(u)) return u.replace("customers/", "shop/workspace-api/customers/");
  if (u.startsWith("customers/")) return u.replace("customers/", "shop/workspace-api/customers/");
  if (u.startsWith("bills/")) return u.replace("bills/", "shop/workspace-api/bills/");
  if (u.startsWith("orders/")) return u.replace("orders/", "shop/workspace-api/orders/");
  if (u.startsWith("quotations/")) return u.replace("quotations/", "shop/workspace-api/quotations/");
  if (u.startsWith("billing/")) return u.replace("billing/", "shop/workspace-api/billing/");
  if (u.startsWith("membership-settings/")) return u.replace("membership-settings/", "shop/workspace-api/membership-settings/");
  if (u.startsWith("memberships/")) return u.replace("memberships/", "shop/workspace-api/memberships/");
  if (u.startsWith("offers/")) return u.replace("offers/", "shop/workspace-api/offers/");
  return url;
}

api.interceptors.request.use((cfg) => {
  const t = csrfToken();
  if (t) cfg.headers["X-CSRFToken"] = t;
  if (typeof cfg.url === "string") cfg.url = workspacePath(cfg.url);
  return cfg;
});

export default api;
export function errorText(err) {
  const d = err?.response?.data;
  if (!d) return "Network error. Is the Django server running?";
  if (typeof d === "string") return `Server error (${err.response.status}). Please try again later.`;
  if (d.error) return d.error;
  if (d.detail) return d.detail;
  return Object.entries(d).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(" ") : v}`).join(" | ");
}
