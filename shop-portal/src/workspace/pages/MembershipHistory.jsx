import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api, { errorText } from "../../workspaceApi";
import { useAuth } from "../../AuthContext";
import Icon from "../components/Icon";
import Pagination from "../components/Pagination";
import "./billing.css";
import "./orders.css";
import "./billhistory.css";

const money = v => "₹" + Number(v || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 });
const date = v => v ? new Date(v.length === 10 ? v + "T00:00:00" : v).toLocaleDateString("en-IN", {day:"2-digit",month:"short",year:"numeric"}) : "—";
export default function MembershipHistory() {
 const {shop}=useAuth(); const [rows,setRows]=useState([]),[customers,setCustomers]=useState([]),[count,setCount]=useState(0),[summary,setSummary]=useState({amount:0,count:0});
 const [q,setQ]=useState(""),[payment,setPayment]=useState(""),[page,setPage]=useState(1),[show,setShow]=useState(false),[busy,setBusy]=useState(false),[msg,setMsg]=useState(""),[notice,setNotice]=useState("");
 const [form,setForm]=useState({customer_id:"",amount:"",payment_method:"cash",validity_days:"365"});
 const load=useCallback(()=>api.get("/memberships/",{params:{q,payment,page}}).then(r=>{setRows(r.data.results||[]);setCount(r.data.count||0);setSummary(r.data.summary||{});}).catch(e=>setMsg(errorText(e))),[q,payment,page]);
 useEffect(()=>{const t=setTimeout(load,200);return()=>clearTimeout(t)},[load]);
 const open=async()=>{setMsg("");try{const first=await api.get("/customers/",{params:{page:1}});const pages=Math.ceil((first.data.count||0)/8);const rest=await Promise.all(Array.from({length:Math.max(0,pages-1)},(_,i)=>api.get("/customers/",{params:{page:i+2}})));setCustomers([...(first.data.results||[]),...rest.flatMap(x=>x.data.results||[])]);setShow(true)}catch(e){setMsg(errorText(e))}};
 const save=async e=>{e.preventDefault();setBusy(true);setMsg("");try{await api.post("/memberships/",form);setNotice("Membership renewed successfully.");setShow(false);setForm({customer_id:"",amount:"",payment_method:"cash",validity_days:"365"});load()}catch(e){setMsg(errorText(e))}finally{setBusy(false)}};
 if(!shop?.permissions?.membership)return <div className="card">Membership access is not enabled for this shop.</div>;
 return <><div className="od-head"><div><h1>Membership History</h1><p className="muted">View membership payments and renew memberships for your customers.</p></div><button className="primary big" onClick={open}><Icon name="plus" size={16}/> Renew Membership</button></div>
 <div className="od-stats bh-stats"><div className="od-stat total"><b>{count}</b><span>Renewals</span></div><div className="od-stat billed"><b>{money(summary.amount)}</b><span>Total Collected</span></div></div>
 <div className="card od-filters"><div className="bh-filter-row"><input placeholder="Search customer / phone / member ID" value={q} onChange={e=>{setQ(e.target.value);setPage(1)}}/><select value={payment} onChange={e=>{setPayment(e.target.value);setPage(1)}}><option value="">All Payment Methods</option><option value="cash">Cash</option><option value="upi">UPI</option><option value="card">Card</option></select><button onClick={()=>{setQ("");setPayment("");setPage(1)}}>Clear</button></div></div>
 {msg&&<div className="error">{msg}</div>}{notice&&<div className="success">{notice}</div>}
 <div className="card od-register"><div className="od-reg-head"><h3>Membership register <span className="muted">{count} records</span></h3><button className="bh-btn-ico" onClick={load}><Icon name="refresh" size={16}/>Refresh</button></div><div className="od-table-wrap"><table className="od-table bh-table"><thead><tr><th>Customer</th><th>Paid On</th><th>Type</th><th>Amount</th><th>Payment</th><th>Valid From</th><th>Valid Till</th></tr></thead><tbody>{rows.length===0?<tr><td colSpan="7" className="od-empty">No membership payments yet</td></tr>:rows.map(m=><tr key={m.id}><td><b>{m.customer?.name}</b><span className="od-sub">{m.customer?.phone} · {m.customer?.member_id||""}</span></td><td>{date(m.created_at)}</td><td>{m.type}</td><td><b>{money(m.amount)}</b></td><td>{String(m.payment_method||"").toUpperCase()}</td><td>{date(m.start_date)}</td><td>{date(m.end_date)}</td></tr>)}</tbody></table></div><div className="od-foot-row"><span className="muted">Page {page} · {count} records</span>{Math.ceil(count/10)>1&&<Pagination page={page} pages={Math.ceil(count/10)} onChange={setPage}/>}</div></div>
 {show&&<div className="modal-bg"><form className="card modal" onSubmit={save}><h2>Renew Membership</h2><label>Customer<select required value={form.customer_id} onChange={e=>setForm({...form,customer_id:e.target.value})}><option value="">Select customer</option>{customers.map(c=><option key={c.id} value={c.id}>{c.name} · {c.phone}</option>)}</select></label><label>Renewal Amount (₹)<input required type="number" min="0" step="0.01" value={form.amount} onChange={e=>setForm({...form,amount:e.target.value})}/></label><label>Validity (days)<input required type="number" min="1" max="3650" value={form.validity_days} onChange={e=>setForm({...form,validity_days:e.target.value})}/></label><label>Payment Method<select value={form.payment_method} onChange={e=>setForm({...form,payment_method:e.target.value})}><option value="cash">Cash</option><option value="upi">UPI</option><option value="card">Card</option></select></label><div className="row"><button type="button" onClick={()=>setShow(false)}>Cancel</button><button className="primary" disabled={busy}>{busy?"Saving…":"Renew Membership"}</button></div></form></div>}
 </>;
}
