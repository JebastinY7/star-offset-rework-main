import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useParams, useSearchParams } from "react-router-dom";
import api, { errorText } from "../../workspaceApi";
import { useAuth } from "../../AuthContext";
import InvoiceSheet from "../components/InvoiceSheet";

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

  return (
    <div className="bill-page">
      <InvoiceSheet bill={bill} shop={shop} />

      <div className="bill-actions no-print">
        <Link to={sp.get("from_history") ? (location.state?.from || "/workspace/history") : "/workspace/billing"}><button>Back</button></Link>
        <Link to="/workspace/billing"><button>New Bill</button></Link>
        <button className="primary" onClick={() => window.print()}>Print</button>
      </div>
    </div>
  );
}