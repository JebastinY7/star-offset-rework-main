import "../pages/invoiceBill.css";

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

const MODES = { cash: "Cash", upi: "UPI", bank: "Bank" };
const STATUS = { paid: "Paid", partial: "Partly paid", due: "Due" };
const MIN_ROWS = 10; // short bills are padded so the ruled table fills the page like a printed bill book

// The printed bill. Used by the Invoice page and by Bill History's "Print".
export default function InvoiceSheet({ bill: b, shop }) {
  const c = b.customer;
  const showMode = b.payment_mode && b.payment_mode !== "credit" && (n(b.paid_amount) > 0 || n(b.old_due_paid) > 0);
  const hasDiscount = b.items.some((i) => n(i.discount) > 0);
  const hasExtra = b.items.some((i) => n(i.extraCharge) > 0);
  const cols = 5 + (hasDiscount ? 1 : 0) + (hasExtra ? 1 : 0);
  const blank = Math.max(MIN_ROWS - b.items.length, 0);
  const itemsTotal = b.items.reduce((s, i) => s + n(i.total), 0);
  const billDiscount = Math.max(n(b.discount) - b.items.reduce((s, i) => s + n(i.discount), 0), 0);
  const row = (label, value, cls) => <div className={cls}><dt>{label}</dt><dd>{value}</dd></div>;

  return (
    <div className="bill-sheet">
      <div className="bill-box">
        <div className="bill-title">
          <span>{shop?.gst_number ? <>GSTIN: <b>{shop.gst_number}</b></> : null}</span>
          <h2>INVOICE / CASH BILL</h2>
          <span>Original for recipient</span>
        </div>

        <header className="bill-head">
          {shop?.logo_url ? <img src={shop.logo_url} alt="" className="bill-logo" /> : null}
          <div>
            <h1>{shop?.name || "Your Shop"}</h1>
            {shop?.address && <p className="bill-address">{shop.address}</p>}
            <p>{[shop?.phone && `Phone: ${shop.phone}`, shop?.email && `Email: ${shop.email}`].filter(Boolean).join("   |   ")}</p>
          </div>
        </header>

        <section className="bill-party">
          <div>
            <p className="bill-muted">Billed to</p>
            <b>{c.name}</b>
            {c.address && <p className="bill-address">{c.address}</p>}
            {c.phone && <p>Phone: {c.phone}</p>}
            {c.is_member && c.member_id && <p>Member ID: {c.member_id}</p>}
          </div>
          <dl className="bill-meta">
            <dt>Bill No</dt><dd>{b.bill_no}</dd>
            <dt>Date</dt><dd>{fmtDate(b.bill_date)}</dd>
            {showMode && <><dt>Payment mode</dt><dd>{MODES[b.payment_mode] || b.payment_mode}</dd></>}
            <dt>Status</dt><dd>{STATUS[b.payment_status] || b.payment_status}</dd>
          </dl>
        </section>

        <div className="bill-scroll">
          <table className="bill-items">
            <thead>
              <tr>
                <th className="sno">S.No</th><th>Description of service</th><th className="num">Qty</th><th className="num">Rate (₹)</th>
                {hasDiscount && <th className="num">Discount (₹)</th>}
                {hasExtra && <th className="num">Extra (₹)</th>}
                <th className="num">Amount (₹)</th>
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
              {blank > 0 && (
                <tr className="filler" style={{ height: blank * 26 }}>
                  {Array.from({ length: cols }, (_, k) => <td key={k} />)}
                </tr>
              )}
            </tbody>
            <tbody className="bill-sum">
              <tr><td colSpan={cols - 1} className="num">Total</td><td className="num">{money(itemsTotal)}</td></tr>
            </tbody>
          </table>
        </div>

        <div className="bill-bottom">
          <div className="bill-words">
            <p className="bill-muted">Amount in words</p>
            <strong>{amountInWords(b.final_amount)}</strong>
          </div>
          <dl className="bill-totals">
            {billDiscount > 0.004 && row("Bill discount", `- ${rupees(billDiscount)}`)}
            {row("Grand Total", rupees(b.final_amount), "bill-grand")}
            {row("Paid", rupees(b.paid_amount))}
            {n(b.later_paid) > 0 && row("Paid later", rupees(b.later_paid))}
            {row("Balance (this bill)", rupees(b.current_due), "bill-strong")}
            {n(b.previous_due) > 0 && row("Previous due", rupees(b.previous_due))}
            {n(b.old_due_paid) > 0 && row("Old due paid", rupees(b.old_due_paid))}
            {n(b.due_amount) > 0 && n(b.due_amount) !== n(b.current_due) && row("Total due", rupees(b.due_amount), "bill-strong")}
          </dl>
        </div>

        <div className="bill-sign">
          <div><span>Customer signature</span></div>
          <div>
            <p>For <b>{shop?.name || "Your Shop"}</b></p>
            <span>Authorised signatory</span>
          </div>
        </div>
      </div>
      <p className="bill-thanks">Thank you for your business.</p>
    </div>
  );
}
