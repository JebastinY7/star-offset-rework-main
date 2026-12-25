import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useParams, useSearchParams } from "react-router-dom";
import api, { errorText } from "../../workspaceApi";
import { useAuth } from "../../AuthContext";
import "./invoiceBill.css";

const fmtDate = (d) => (d ? d.split("-").reverse().join("-") : "");
const n = (v) => Number(v || 0);
const money = (v) => n(v).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const rupees = (v) => `₹ ${money(v)}`;

// 125050 -> "One Lakh Twenty Five Thousand Fifty" (Indian numbering)
const ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"];
const TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"];
function words(num) {
  if (num < 20) return ONES[num];
  if (num < 100) return `${TENS[Math.floor(num / 10)]} ${ONES[num % 10]}`.trim();
  for (const [size, label] of [[10000000, "Crore"], [100000, "Lakh"], [1000, "Thousand"], [100, "Hundred"]]) {
    if (num >= size) return `${words(Math.floor(num / size))} ${label} ${words(num % size)}`.trim();
  }
  return "";
}
function amountInWords(v) {
  const paise = Math.round(n(v) * 100);
  const r = Math.floor(paise / 100);
  const p = paise % 100;
  return `Rupees ${words(r) || "Zero"}${p ? ` and ${words(p)} Paise` : ""} Only`;
}

export default function Invoice() {
  const { id } = useParams();
  const { shop } = useAuth();
  const [sp] = useSearchParams();
  const location = useLocation();
  const [bill, setBill] = useState(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    api.get(`/bills/${id}/`).then((r) => setBill(r.data)).catch((e) => setErr(errorText(e)));
  }, [id]);

  // "Save & Print" on the billing page opens this page with ?print=1
  const printed = useRef(false);
  useEffect(() => {
    if (bill && sp.get("print") && !printed.current) {
      printed.current = true;
      // let the logo finish loading so it is not missing from the printout
      setTimeout(() => {
        const logo = document.querySelector(".bill-logo");
        Promise.resolve(logo?.decode?.()).catch(() => {}).then(() => window.print());
      }, 400);
    }
  }, [bill, sp]);

  if (err) return <div className="error">{err}</div>;
  if (!bill) return <p>Loading…</p>;
  const b = bill;

  const c = b.customer;
  const status = { paid: "PAID", partial: "PARTLY PAID", due: "DUE" }[b.payment_status] || String(b.payment_status || "").toUpperCase();
  const showMode = b.payment_mode && b.payment_mode !== "credit" && (n(b.paid_amount) > 0 || n(b.old_due_paid) > 0);
  const hasAdjustment = n(b.discount) > 0 || n(b.extra_charge_total) > 0;
  const hasDiscount = b.items.some((i) => n(i.discount) > 0);
  const hasExtra = b.items.some((i) => n(i.extraCharge) > 0);
  const row = (label, value, cls) => <div className={cls}><dt>{label}</dt><dd>{value}</dd></div>;

  return (
    <div className="bill-page">
      <div className="bill-sheet">
        <header className="bill-head">
          <div className="bill-shop">
            {shop?.logo_url ? <img src={shop.logo_url} alt="" className="bill-logo" /> : null}
            <div>
              <h1>{shop?.name || "Your Shop"}</h1>
              {shop?.address && <p className="bill-address">{shop.address}</p>}
              {shop?.phone && <p>Phone: {shop.phone}</p>}
              {shop?.email && <p>Email: {shop.email}</p>}
              {shop?.gst_number && <p><b>GSTIN: {shop.gst_number}</b></p>}
            </div>
          </div>
          <div className="bill-meta">
            <h2>INVOICE / CASH BILL</h2>
            <dl>
              <dt>Bill No</dt><dd>{b.bill_no}</dd>
              <dt>Date</dt><dd>{fmtDate(b.bill_date)}</dd>
              {showMode && <><dt>Payment</dt><dd>{{ cash: "Cash", upi: "UPI", bank: "Bank" }[b.payment_mode] || b.payment_mode}</dd></>}
            </dl>
          </div>
        </header>

        <section className="bill-party">
          <div>
            <p className="bill-muted">Billed to</p>
            <b>{c.name}</b>
            {c.address && <p className="bill-address">{c.address}</p>}
            {c.phone && <p>Phone: {c.phone}</p>}
          </div>
          <span className={`bill-status ${b.payment_status}`}>{status}</span>
        </section>

        <div className="bill-scroll">
          <table className="bill-items">
            <thead>
              <tr>
                <th className="sno">S.No</th><th>Service</th><th className="num">Qty</th><th className="num">Price (₹)</th>
                {hasDiscount && <th className="num">Discount (₹)</th>}
                {hasExtra && <th className="num">Extra (₹)</th>}
                <th className="num">Total (₹)</th>
              </tr>
            </thead>
            <tbody>
              {b.items.map((i, idx) => (
                <tr key={i.id ?? idx}>
                  <td className="sno">{idx + 1}</td>
                  <td className="desc">{i.name}{i.extraPurpose && <small>Extra: {i.extraPurpose}</small>}</td>
                  <td className="num">{i.qty}</td>
                  <td className="num">{money(i.price)}</td>
                  {hasDiscount && <td className="num">{n(i.discount) > 0 ? money(i.discount) : "-"}</td>}
                  {hasExtra && <td className="num">{n(i.extraCharge) > 0 ? money(i.extraCharge) : "-"}</td>}
                  <td className="num">{money(i.total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="bill-bottom">
          <div className="bill-notes">
            <p className="bill-words"><span className="bill-muted">Amount in words</span><strong>{amountInWords(b.final_amount)}</strong></p>
          </div>
          <dl className="bill-totals">
            {hasAdjustment && row("Gross Total", rupees(b.gross_total))}
            {n(b.discount) > 0 && row("Discount", `- ${rupees(b.discount)}`)}
            {n(b.extra_charge_total) > 0 && row("Extra Charge", rupees(b.extra_charge_total))}
            {n(b.total_amount) !== n(b.final_amount) && row("Net Total", rupees(b.total_amount))}
            {row("Grand Total", rupees(b.final_amount), "bill-grand")}
            {row("Paid Amount", rupees(b.paid_amount))}
            {n(b.later_paid) > 0 && row("Paid Later", rupees(b.later_paid))}
            {row("Balance (This Bill)", rupees(b.current_due), "bill-strong")}
            {n(b.previous_due) > 0 && row("Previous Due", rupees(b.previous_due))}
            {n(b.old_due_paid) > 0 && (
              <>
                {row("Old Due Paid", rupees(b.old_due_paid))}
                {row("Total Paid", rupees(n(b.paid_amount) + n(b.old_due_paid)))}
              </>
            )}
            {n(b.due_amount) > 0 && n(b.due_amount) !== n(b.current_due) && row("Total Due", rupees(b.due_amount), "bill-outstanding")}
          </dl>
        </div>

        <div className="bill-sign">
          <div><span className="line">Customer Signature</span></div>
          <div>
            <p>For <b>{shop?.name || "Your Shop"}</b></p>
            <span className="line">Authorised Signatory</span>
          </div>
        </div>

        <p className="bill-thanks">Thank you for your business.</p>
      </div>

      <div className="bill-actions no-print">
        <Link to={sp.get("from_history") ? (location.state?.from || "/workspace/history") : "/workspace/billing"}><button>Back</button></Link>
        <Link to="/workspace/billing"><button>New Bill</button></Link>
        <button className="primary" onClick={() => window.print()}>Print</button>
      </div>
    </div>
  );
}