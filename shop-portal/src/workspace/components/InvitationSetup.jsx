import { useEffect, useMemo, useState } from "react";
import api from "../../workspaceApi";
import "./VisitingCardSetup.css";

const DIGITAL_SIZES = [
  "8.5 x 5.5", "9 x 6", "8.25 x 10.75", "8.25 x 12",
  "12 x 6", "18 x 6", "11 x 17", "7 x 5",
  "3.5 x 6", "4 x 6", "4 x 7", "13 x 19",
];
const OFFSET_SIZES = [
  "8.5 x 5.5", "9 x 6", "8.25 x 10.75", "8.25 x 12",
  "8.25 x 14", "7 x 5", "3.5 x 6", "4 x 6",
];
const LAMINATIONS = [
  "Without Lamination",
  "Single Side (Glossy)",
  "Double Side (Glossy)",
  "Single Side (3D)",
  "Double Side (3D)",
  "Single Side (Matt)",
  "Double Side (Matt)",
];
const DEFAULTS = {
  method: "",
  size: "",
  sides: "",
  lamination: "Without Lamination",
  qty: "",
  jobs: "1",
};
const money = (value) =>
  `₹${Number(value || 0).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;

const offsetLaminations = (sides) => {
  if (!sides) return [];
  const prefix = sides === "single" ? "Single Side" : "Double Side";
  return [
    "Without Lamination",
    ...LAMINATIONS.filter((value) => value.startsWith(prefix) && value !== "Without Lamination"),
  ];
};

export default function InvitationSetup({
  onAdd,
  initial,
  title = "Invitation configuration",
  addLabel = "Add invitation",
  priceType = "customer",
  priceEndpoint = "/billing/invitation-price/",
  shopDisplay = false,
  allowRateTypeChange = false,
}) {
  const [form, setForm] = useState(() => ({ ...DEFAULTS, ...(initial || {}) }));
  const [activePriceType, setActivePriceType] = useState(
    (initial?.priceType || priceType) === "shop" ? "shop" : "customer"
  );
  const [price, setPrice] = useState(null);
  const [priceError, setPriceError] = useState("");
  const [pricing, setPricing] = useState(false);
  const quantity = Number(form.qty || 0);
  const jobs = Number(form.jobs || 1);
  const isOffset = form.method === "offset";

  const update = (key, value) => setForm((current) => ({ ...current, [key]: value }));

  useEffect(() => {
    if (!allowRateTypeChange) {
      setActivePriceType(priceType === "shop" ? "shop" : "customer");
    }
  }, [priceType, allowRateTypeChange]);

  useEffect(() => {
    let cancelled = false;
    if (
      !form.method ||
      !form.size ||
      !form.sides ||
      !form.lamination ||
      quantity < 1 ||
      (isOffset && ![500, 1000].includes(quantity)) ||
      jobs < 1 ||
      jobs > 10000
    ) {
      setPrice(null);
      setPriceError("");
      setPricing(false);
      return undefined;
    }

    setPricing(true);
    setPrice(null);
    setPriceError("");
    const timer = setTimeout(() => {
      api.get(priceEndpoint, {
        params: {
          method: form.method,
          size: form.size,
          sides: form.sides,
          lamination: form.lamination,
          qty: quantity,
          jobs,
          price_type: activePriceType,
        },
      })
        .then((response) => {
          if (cancelled) return;
          if (response.data?.available) {
            setPrice(response.data);
          } else {
            setPriceError(response.data?.error || "Price is not available for this selection.");
          }
        })
        .catch((error) => {
          if (!cancelled) {
            setPriceError(
              error.response?.data?.error || "Unable to calculate the invitation price."
            );
          }
        })
        .finally(() => {
          if (!cancelled) setPricing(false);
        });
    }, 160);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [
    form.method,
    form.size,
    form.sides,
    form.lamination,
    quantity,
    jobs,
    activePriceType,
    priceEndpoint,
    isOffset,
  ]);

  const summary = useMemo(() => {
    const details = [
      form.method ? form.method[0].toUpperCase() + form.method.slice(1) : "",
      form.size,
      form.sides === "single" ? "Single Side" : "Double Side",
      form.lamination,
      `Qty ${quantity}`,
      ...(isOffset ? [`Jobs ${jobs}`] : []),
    ].filter(Boolean);
    return details.join(" · ");
  }, [form, quantity, jobs, isOffset]);

  const ready = Boolean(price && !pricing);
  const submit = () => {
    if (!ready) return;
    const invitation = {
      method: form.method,
      size: form.size,
      sides: form.sides,
      lamination: form.lamination,
      qty: quantity,
      jobs,
      priceType: activePriceType,
    };
    onAdd?.({
      billingType: "invitation",
      name: `Invitation — ${summary}`,
      qty: quantity,
      job: jobs,
      price: Number(price.unit_price),
      total: Number(price.total),
      gross: Number(price.total),
      discount: 0,
      extraCharge: 0,
      extraPurpose: "",
      estimate: Number(price.total),
      invitation,
    });
    setForm(DEFAULTS);
    setPrice(null);
    setPriceError("");
  };

  const visibleSizes = isOffset ? OFFSET_SIZES : DIGITAL_SIZES;
  const visibleLaminations = isOffset
    ? offsetLaminations(form.sides).filter(
        (value) => !(["3.5 x 6", "4 x 6"].includes(form.size) && value.includes("(3D)"))
      )
    : LAMINATIONS;

  return (
    <section className="vc-setup card">
      <h3>{title}</h3>

      <div className="vc-section-title">Printing Type</div>
      <div className="vc-fields">
        <label>
          Printing Type
          <select
            value={form.method}
            onChange={(event) => {
              const method = event.target.value;
              setForm((current) => ({
                ...current,
                method,
                size: "",
                sides: "",
                lamination: "",
                qty: "",
                jobs: "1",
              }));
              setPrice(null);
              setPriceError("");
            }}
          >
            <option value="">Select your type</option>
            <option value="digital">Digital</option>
            <option value="offset">Offset</option>
          </select>
        </label>
      </div>

      {allowRateTypeChange && (
        <div className="vc-rate-toggle" role="group" aria-label="Invitation price type">
          <span>Price list:</span>
          {[
            ["customer", "Customer"],
            ["shop", "Shop"],
          ].map(([value, label]) => (
            <button
              type="button"
              key={value}
              className={activePriceType === value ? "active" : ""}
              onClick={() => setActivePriceType(value)}
            >
              {label}
            </button>
          ))}
        </div>
      )}

      {form.method && (
        <>
          <div className="vc-section-title">Other selections</div>
          <div className="vc-fields">
            <label>
              1. Size
              <select
                value={form.size}
                onChange={(event) => {
                  const size = event.target.value;
                  setForm((current) => ({
                    ...current,
                    size,

                  }));
                }}
              >
                <option value="">Select size</option>
                {visibleSizes.map((size) => (
                  <option key={size} value={size}>
                    {size}
                  </option>
                ))}
              </select>
            </label>

            <label>
              2. Print Variant
              <select
                value={form.sides}
                onChange={(event) => {
                  const sides = event.target.value;
                  setForm((current) => ({
                    ...current,
                    sides,
                    lamination: "",
                  }));
                }}
              >
                <option value="">Select print variant</option>
                <option value="single">Single Side</option>
                <option value="double">Double Side</option>
              </select>
            </label>

            <label>
              3. Lamination
              <select
                value={form.lamination}
                onChange={(event) => update("lamination", event.target.value)}
                disabled={isOffset && !form.sides}
              >
                <option value="">{isOffset ? "Select lamination" : "Select lamination"}</option>
                {visibleLaminations.map((lamination) => (
                  <option key={lamination} value={lamination}>
                    {lamination}
                  </option>
                ))}
                {isOffset && ["3.5 x 6", "4 x 6"].includes(form.size) && (
                  <option value="__3d_unavailable__" disabled>3D (not available for this size)</option>
                )}
              </select>
            </label>

            <label>
              4. Quantity
              {isOffset ? (
                <select value={form.qty} onChange={(event) => update("qty", event.target.value)}>
                  <option value="">Select quantity</option>
                  <option value="500">500</option>
                  <option value="1000">1000</option>
                </select>
              ) : (
                <input
                  type="number"
                  min="1"
                  max="1000000"
                  step="1"
                  value={form.qty}
                  placeholder="Enter quantity"
                  onChange={(event) =>
                    update("qty", event.target.value.replace(/\D/g, "").slice(0, 7))
                  }
                />
              )}
            </label>

            {isOffset && (
              <label>
                5. Jobs
                <input
                  type="number"
                  min="1"
                  max="10000"
                  step="1"
                  value={form.jobs}
                  onChange={(event) =>
                    update("jobs", event.target.value.replace(/\D/g, "").slice(0, 5))
                  }
                />
              </label>
            )}
          </div>
        </>
      )}

      <div className={`vc-price-preview${shopDisplay ? " vc-price-preview-total" : ""}`} aria-live="polite">
        {pricing && <span>Calculating price…</span>}
        {!pricing && price && shopDisplay && (
          <div className="vc-total-only">
            <span>Total Price</span>
            <strong>{money(price.total)}</strong>
          </div>
        )}
        {!pricing && price && !shopDisplay && (
          <>
            {isOffset ? (
              <>
                <span>Price per job: <strong>{money(price.job_price)}</strong></span>
                <span>Jobs: <strong>{jobs}</strong></span>
              </>
            ) : (
              <>
                <span>Printing rate per card: <strong>{money(price.base_unit_price)}</strong></span>
                <span>Lamination per card: <strong>{money(price.lamination_unit_price)}</strong></span>
                <span>Quantity slab: <strong>{price.quantity_slab}</strong></span>
              </>
            )}
            <span className="vc-total">Estimated total: <strong>{money(price.total)}</strong></span>
          </>
        )}
        {!pricing && priceError && <span className="vc-price-error">{priceError}</span>}
        {!pricing && !price && !priceError && (
          <span>
            {isOffset
              ? "Select size, print variant, lamination, quantity and jobs to view total price."
              : form.method === "digital"
                ? "Select size, print variant and quantity to view total price."
                : "Select Digital or Offset to configure this invitation."}
          </span>
        )}
      </div>

      <div className="vc-footer">
        <span className="vc-hint">
          {isOffset
            ? "Offset prices are per 500/1,000-card job. Total price is multiplied by Jobs."
            : form.method === "digital"
              ? "Digital invitation rates include the selected digital lamination charge."
              : ""}
        </span>
        <button type="button" className="primary" disabled={!ready} onClick={submit}>
          {addLabel}
        </button>
      </div>
    </section>
  );
}
