import { useCallback, useEffect, useState } from "react";
import { useParams, Navigate } from "react-router-dom";
import api, { errorText } from "../api";
import { useAuth } from "../AuthContext";
import "./shopWorkspace.css";

const MODULES = {
  customers: { permission:"customers", title:"Customers", singular:"Customer", desc:"Manage your shop's customer database.", fields:[["name","Customer Name","text",true],["phone","Mobile Number","tel",true],["category","Customer Type","select",false],["email","Email Address","email",false],["address","Address","textarea",false],["notes","Notes","textarea",false]] },
  billing: { permission:"billing", title:"Billing", singular:"Bill", desc:"Create and manage bills for walk-in and shop customers.", fields:[["customer_name","Customer Name","text",true],["phone","Mobile Number","tel",false],["bill_date","Bill Date","date",true],["payment_mode","Payment Mode","select",false],["discount","Discount (₹)","number",false],["paid_amount","Paid Amount (₹)","number",false],["notes","Notes","textarea",false]], items:true },
  "manual-orders": { permission:"manual_orders", title:"Orders", singular:"Order", desc:"Manage manually received print jobs independently of online portal orders.", fields:[["customer_name","Customer Name","text",true],["phone","Mobile Number","tel",false],["work_name","Work / Job Name","text",true],["order_date","Order Date","date",true],["delivery_date","Delivery Date","date",false],["status","Order Status","select",false],["advance_paid","Advance Paid (₹)","number",false],["notes","Work Details / Notes","textarea",false]], items:true },
  "manual-quotations": { permission:"manual_quotations", title:"Quotations", singular:"Quotation", desc:"Prepare, track and manage quotations for your customers.", fields:[["customer_name","Customer Name","text",true],["phone","Mobile Number","tel",false],["quotation_date","Quotation Date","date",true],["valid_until","Valid Until","date",false],["status","Quotation Status","select",false],["discount","Discount (₹)","number",false],["terms","Terms & Conditions","textarea",false]], items:true },
};
const today = () => new Date().toLocaleDateString("en-CA");
const emptyItem = () => ({ description:"", specification:"", qty:"1", rate:"0", amount:"0" });
const emptyForm = (cfg) => ({
  ...Object.fromEntries(cfg.fields.map(([k])=>[k, k==="bill_date"||k==="order_date"||k==="quotation_date" ? today() : k==="payment_mode" ? "cash" : k==="status" ? (cfg.title==="Orders"?"pending":"draft") : ""])),
  items: cfg.items ? [emptyItem()] : [],
});
const money = (v) => `₹${Number(v||0).toLocaleString("en-IN",{minimumFractionDigits:2,maximumFractionDigits:2})}`;
const num = (v) => Number(v||0);

export default function ShopWorkspacePage() {
  const { module } = useParams();
  const { shop } = useAuth();
  const cfg = MODULES[module];
  const [rows,setRows] = useState([]);
  const [catalog,setCatalog] = useState([]);
  const [catalogDetails,setCatalogDetails] = useState({});
  const [pricingBusy,setPricingBusy] = useState({});
  const [form,setForm] = useState({});
  const [editing,setEditing] = useState(null);
  const [open,setOpen] = useState(false);
  const [loading,setLoading] = useState(true);
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  const [query,setQuery] = useState("");
  const [filter,setFilter] = useState("all");
  const [selected,setSelected] = useState(null);
  const allowed = cfg && shop?.permissions?.[cfg.permission];

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const r = await api.get(`/shop/workspace/${module}/`);
      setRows(r.data.results || []);
      setError("");
    } catch(e) { setError(errorText(e)); }
    finally { setLoading(false); }
  },[module]);
  useEffect(()=>{ if(allowed) load(); },[allowed,load]);
  // The workspace uses the same shop-facing catalogue and shop-rate calculator as online ordering.
  useEffect(()=>{
    if(!allowed || !cfg?.items) return;
    api.get("/shop/services/").then(r=>setCatalog(r.data.services||[])).catch(()=>setCatalog([]));
  },[allowed,module]);
  if (!cfg || !allowed) return <Navigate to="/" replace />;

  const total = (items=[]) => items.reduce((s,i)=>s+num(i.qty)*num(i.rate),0);
  const subtotal = total(form.items||[]);
  const discount = num(form.discount);
  const grandTotal = Math.max(0,subtotal-discount);
  const setField = (key,value) => setForm(old=>({...old,[key]:value}));
  const setItem = (idx,key,value) => setForm(old=>({...old,items:old.items.map((it,i)=>i===idx?{...it,[key]:value,...(key==="qty"||key==="rate"?{amount:(num(key==="qty"?value:it.qty)*num(key==="rate"?value:it.rate)).toFixed(2)}:{})}:it)}));
  const chooseService = async (idx, serviceKey) => {
    const service = catalog.find(x=>x.key===serviceKey);
    if(!service){ setItem(idx,"service_key",""); return; }
    try {
      const detail = await api.get(`/shop/services/${service.kind}/${service.id}/`);
      setCatalogDetails(old=>({...old,[service.key]:detail.data}));
      setForm(old=>({...old,items:old.items.map((it,i)=>i===idx?{...it,service_key:service.key,kind:service.kind,service_id:service.id,description:service.name,specification:"",size_id:"",variant_id:"",rate:"0",qty:it.qty||"1"}:it)}));
    } catch(e) { setError(errorText(e)); }
  };
  const priceCatalogItem = async (idx, patch={}) => {
    const item = {...(form.items||[])[idx],...patch};
    const service = catalog.find(x=>x.key===item.service_key);
    if(!service || service.kind!=="normal" || !item.size_id || !item.variant_id || !item.qty) return;
    setPricingBusy(old=>({...old,[idx]:true}));
    try {
      const result = await api.get("/shop/price/",{params:{kind:"normal",service_id:item.service_id,size_id:item.size_id,variant_id:item.variant_id,qty:item.qty}});
      if(!result.data.available) throw new Error("No shop price is configured for this combination.");
      const detail = catalogDetails[item.service_key];
      const size = detail?.sizes?.find(x=>String(x.id)===String(item.size_id));
      const variant = size?.variants?.find(x=>String(x.id)===String(item.variant_id));
      setForm(old=>({...old,items:old.items.map((it,i)=>i===idx?{...it,...patch,description:service.name,specification:[size?.name,variant?.name].filter(Boolean).join(" / "),rate:(num(result.data.estimate)/Math.max(1,num(item.qty))).toFixed(2),amount:num(result.data.estimate).toFixed(2)}:it)}));
    } catch(e) { setError(e.response?errorText(e):e.message); }
    finally { setPricingBusy(old=>({...old,[idx]:false})); }
  };
  const startNew = () => { setEditing(null); setForm(emptyForm(cfg)); setOpen(true); setSelected(null); };
  const startEdit = (row) => { setEditing(row.id); setForm({...emptyForm(cfg),...row,items:row.items?.length?row.items:[emptyItem()]}); setOpen(true); setSelected(null); };
  const save = async (e) => {
    e.preventDefault(); setBusy(true); setError("");
    const body = {...form};
    if(cfg.items) {
      body.subtotal = subtotal.toFixed(2);
      body.total_amount = grandTotal.toFixed(2);
      body.items = (form.items||[]).filter(i=>i.description.trim()).map(i=>({...i,amount:(num(i.qty)*num(i.rate)).toFixed(2)}));
      if(!body.items.length){setError("Add at least one item or work description.");setBusy(false);return;}
    }
    if(module==="billing"){body.payment_status=num(body.paid_amount)>=grandTotal?"paid":num(body.paid_amount)>0?"partial":"due";body.due_amount=Math.max(0,grandTotal-num(body.paid_amount)).toFixed(2);}
    if(module==="manual-orders"){body.due_amount=Math.max(0,grandTotal-num(body.advance_paid)).toFixed(2);}
    try {
      if(editing) await api.patch(`/shop/workspace/${module}/${editing}/`,body);
      else await api.post(`/shop/workspace/${module}/`,body);
      setOpen(false);setEditing(null);await load();
    } catch(e){setError(errorText(e));}
    finally{setBusy(false);}
  };
  const remove = async (id) => {
    if(!window.confirm(`Delete this ${cfg.singular.toLowerCase()}?`)) return;
    try{await api.delete(`/shop/workspace/${module}/${id}/`);setSelected(null);await load();}
    catch(e){setError(errorText(e));}
  };
  const filtered = rows.filter(r=>{
    const hay=JSON.stringify(r).toLowerCase();
    const matches=hay.includes(query.toLowerCase());
    const state=String(r.status||r.payment_status||"").toLowerCase();
    return matches && (filter==="all" || state===filter);
  });
  const amount = (r)=>num(r.total_amount||r.subtotal);
  const sum = rows.reduce((s,r)=>s+amount(r),0);
  const stats = [
    ["Total Records",rows.length],
    [module==="customers"?"Active Customers":"Total Value",module==="customers"?rows.length:money(sum)],
    [module==="billing"?"Outstanding":module==="manual-orders"?"Pending Jobs":module==="manual-quotations"?"Open Quotations":"This Month",module==="billing"?money(rows.reduce((s,r)=>s+num(r.due_amount),0)):rows.filter(r=>!["completed","paid","billed","cancelled"].includes(String(r.status||r.payment_status||"").toLowerCase())).length],
  ];
  const fieldInput = ([key,label,type,required]) => {
    const options = key==="category"?["Customer","Shop","Student"]:key==="payment_mode"?["cash","upi","bank","credit"]:key==="status"?(module==="manual-orders"?["pending","progress","completed","delivered","cancelled"]:["draft","sent","accepted","rejected","billed"]):[];
    return <label className={`sw-field ${type==="textarea"?"wide":""}`} key={key}><span>{label}{required&&<b className="sw-required"> *</b>}</span>
      {type==="textarea"?<textarea rows={3} value={form[key]||""} required={required} onChange={e=>setField(key,e.target.value)}/>:
      type==="select"?<select value={form[key]||options[0]||""} onChange={e=>setField(key,e.target.value)}>{options.map(v=><option key={v} value={v}>{v.charAt(0).toUpperCase()+v.slice(1)}</option>)}</select>:
      <input type={type} min={type==="number"?"0":undefined} step={type==="number"?"0.01":undefined} value={form[key]||""} required={required} onChange={e=>setField(key,e.target.value)}/>}
    </label>;
  };

  return <div className="sw-page">
    <div className="sw-heading"><div><div className="sw-eyebrow">{shop?.name||"SHOP WORKSPACE"}</div><h1>{cfg.title}</h1><p>{cfg.desc}</p></div><button className="sw-primary" onClick={startNew}>＋ Add {cfg.singular}</button></div>
    <div className="sw-stats">{stats.map(([label,value],i)=><div className="sw-stat" key={label}><span>{label}</span><strong>{value}</strong><i className={`sw-dot d${i}`}/></div>)}</div>
    {error&&<div className="sw-alert">{error}</div>}
    {open&&<div className="sw-panel">
      <div className="sw-panel-head"><div><span>{editing?"UPDATE RECORD":"NEW ENTRY"}</span><h2>{editing?`Edit ${cfg.singular}`:`New ${cfg.singular}`}</h2></div><button type="button" className="sw-close" onClick={()=>setOpen(false)}>✕</button></div>
      <form onSubmit={save}>
        <div className="sw-form-grid">{cfg.fields.map(fieldInput)}</div>
        {cfg.items&&<div className="sw-items"><div className="sw-section-head"><div><h3>Items / Work Details</h3><p>Add each product or print job as a separate line.</p></div><button type="button" className="sw-outline" onClick={()=>setForm(old=>({...old,items:[...(old.items||[]),emptyItem()]}))}>＋ Add Item</button></div>
          <div className="sw-item-head"><span>Description</span><span>Specification</span><span>Qty</span><span>Rate (₹)</span><span>Amount</span><span/></div>
          {(form.items||[]).map((it,i)=>{
            const service=catalog.find(x=>x.key===it.service_key);
            const detail=catalogDetails[it.service_key];
            const sizes=detail?.sizes||[];
            const selectedSize=sizes.find(x=>String(x.id)===String(it.size_id));
            const variants=selectedSize?.variants||[];
            return <div className="sw-item-block" key={i}>
              <div className="sw-item-catalog">
                <label><span>Catalogue service (uses configured shop price)</span><select value={it.service_key||""} onChange={e=>chooseService(i,e.target.value)}><option value="">Manual item / custom rate</option>{catalog.filter(x=>x.kind==="normal").map(x=><option key={x.key} value={x.key}>{x.name}</option>)}</select></label>
                {service&&<><label><span>Size</span><select value={it.size_id||""} onChange={e=>{const patch={size_id:e.target.value,variant_id:""};setItem(i,"size_id",e.target.value);setItem(i,"variant_id","");setItem(i,"rate","0");}}><option value="">Select size</option>{sizes.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
                <label><span>Variant</span><select value={it.variant_id||""} onChange={e=>{const patch={variant_id:e.target.value};setItem(i,"variant_id",e.target.value);priceCatalogItem(i,patch);}}><option value="">Select option</option>{variants.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label></>}
              </div>
              <div className="sw-item-row">
                <input aria-label="Description" placeholder="Item / work name" value={it.description} onChange={e=>setItem(i,"description",e.target.value)}/>
                <input aria-label="Specification" placeholder="Size / details" value={it.specification} onChange={e=>setItem(i,"specification",e.target.value)}/>
                <input aria-label="Quantity" type="number" min="1" value={it.qty} onChange={e=>{setItem(i,"qty",e.target.value);if(service&&it.variant_id)priceCatalogItem(i,{qty:e.target.value});}}/>
                <input aria-label="Rate" type="number" min="0" step="0.01" value={it.rate} readOnly={Boolean(service)} onChange={e=>setItem(i,"rate",e.target.value)}/>
                <strong>{pricingBusy[i]?"Pricing…":money(num(it.qty)*num(it.rate))}</strong>
                <button type="button" className="sw-remove" disabled={(form.items||[]).length===1} onClick={()=>setForm(old=>({...old,items:old.items.filter((_,j)=>j!==i)}))}>✕</button>
              </div>
            </div>;
          })}
          <div className="sw-totals"><div><span>Subtotal</span><b>{money(subtotal)}</b></div>{module!=="manual-orders"&&<div><span>Discount</span><b>{money(discount)}</b></div>}<div className="grand"><span>Total Amount</span><b>{money(grandTotal)}</b></div></div>
        </div>}
        <div className="sw-form-actions"><button type="button" className="sw-outline" onClick={()=>setOpen(false)}>Cancel</button><button className="sw-primary" disabled={busy}>{busy?"Saving…":editing?"Update":"Save"} {cfg.singular}</button></div>
      </form>
    </div>}
    <div className="sw-register">
      <div className="sw-register-top"><div><h2>{cfg.title} Register</h2><span>{filtered.length} records</span></div><button className="sw-outline" onClick={load}>↻ Refresh</button></div>
      <div className="sw-toolbar"><div className="sw-search"><span>⌕</span><input placeholder={`Search ${cfg.title.toLowerCase()}...`} value={query} onChange={e=>setQuery(e.target.value)}/></div>
        {module!=="customers"&&<select value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">All Status</option>{(module==="billing"?["paid","partial","due"]:module==="manual-orders"?["pending","progress","completed","delivered","cancelled"]:["draft","sent","accepted","rejected","billed"]).map(s=><option key={s} value={s}>{s[0].toUpperCase()+s.slice(1)}</option>)}</select>}
        <button className="sw-outline" disabled={!query&&filter==="all"} onClick={()=>{setQuery("");setFilter("all")}}>Clear</button>
      </div>
      {loading?<div className="sw-empty">Loading records…</div>:filtered.length===0?<div className="sw-empty"><strong>No {cfg.title.toLowerCase()} found</strong><span>{query||filter!=="all"?"Try changing your search or filters.":"Add your first record to get started."}</span></div>:
      <div className="sw-table-wrap"><table className="sw-table"><thead><tr>{(module==="customers"?["Customer","Mobile","Type","Created"]:module==="billing"?["Bill / Customer","Date","Total","Paid","Due","Status"]:module==="manual-orders"?["Order / Customer","Work","Delivery","Total","Status"]:["Quotation / Customer","Date","Valid Until","Total","Status"]).map(h=><th key={h}>{h}</th>)}<th className="right">Actions</th></tr></thead>
        <tbody>{filtered.map(r=><tr key={r.id}>
          {module==="customers"?<><td><b>{r.name}</b><small>#{r.id}</small></td><td>{r.phone||"—"}</td><td>{r.category||"Customer"}</td><td>{new Date(r.created_at).toLocaleDateString("en-IN")}</td></>:
          module==="billing"?<><td><b>BL-{String(r.id).padStart(4,"0")}</b><small>{r.customer_name}</small></td><td>{r.bill_date||"—"}</td><td>{money(r.total_amount)}</td><td>{money(r.paid_amount)}</td><td>{money(r.due_amount)}</td><td><em className={`sw-status ${r.payment_status||"due"}`}>{r.payment_status||"due"}</em></td></>:
          module==="manual-orders"?<><td><b>OR-{String(r.id).padStart(4,"0")}</b><small>{r.customer_name}</small></td><td>{r.work_name||r.items?.map(i=>i.description).join(", ")||"—"}</td><td>{r.delivery_date||"—"}</td><td>{money(r.total_amount)}</td><td><em className={`sw-status ${r.status||"pending"}`}>{r.status||"pending"}</em></td></>:
          <><td><b>QT-{String(r.id).padStart(4,"0")}</b><small>{r.customer_name}</small></td><td>{r.quotation_date||"—"}</td><td>{r.valid_until||"—"}</td><td>{money(r.total_amount)}</td><td><em className={`sw-status ${r.status||"draft"}`}>{r.status||"draft"}</em></td></>}
          <td className="right"><button className="sw-action" onClick={()=>setSelected(r)}>View</button><button className="sw-action" onClick={()=>startEdit(r)}>Edit</button><button className="sw-action danger" onClick={()=>remove(r.id)}>Delete</button></td>
        </tr>)}</tbody></table></div>}
    </div>
    {selected&&<div className="sw-modal-bg" onClick={()=>setSelected(null)}><div className="sw-modal" onClick={e=>e.stopPropagation()}><div className="sw-panel-head"><div><span>RECORD DETAILS</span><h2>{cfg.singular} #{selected.id}</h2></div><button className="sw-close" onClick={()=>setSelected(null)}>✕</button></div><div className="sw-detail-grid">{Object.entries(selected).filter(([k,v])=>!["id","created_at","updated_at","items"].includes(k)&&v!==""&&v!==null&&v!==undefined).map(([k,v])=><div key={k}><span>{k.replaceAll("_"," ")}</span><b>{String(v)}</b></div>)}</div>{selected.items?.length>0&&<div className="sw-table-wrap"><table className="sw-table"><thead><tr><th>Item</th><th>Specification</th><th>Qty</th><th>Rate</th><th>Amount</th></tr></thead><tbody>{selected.items.map((it,i)=><tr key={i}><td>{it.description}</td><td>{it.specification}</td><td>{it.qty}</td><td>{money(it.rate)}</td><td>{money(num(it.qty)*num(it.rate))}</td></tr>)}</tbody></table></div>}<div className="sw-form-actions"><button className="sw-outline" onClick={()=>setSelected(null)}>Close</button><button className="sw-primary" onClick={()=>startEdit(selected)}>Edit Record</button></div></div></div>}
  </div>;
}
