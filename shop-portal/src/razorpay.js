import api, { errorText } from "./api";

// Razorpay Checkout helper. The backend creates the Razorpay order and verifies the payment signature;
// the money is credited to the shop wallet only after that verification (see backend wallet_api.py).
function loadCheckout() {
  if (window.Razorpay) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = "https://checkout.razorpay.com/v1/checkout.js";
    s.onload = resolve;
    s.onerror = () => reject(new Error("Could not load Razorpay. Check your internet connection and try again."));
    document.body.appendChild(s);
  });
}

// Look & feel shared by every Razorpay window (order payment here, wallet top-up in Wallet.jsx).
// The checkout itself is hosted by Razorpay, so only branding, colours, and which payment methods
// are shown (and in what order) can be controlled from here.
export function checkoutLook(description) {
  return {
    name: "Star Offset Printing",
    description,
    image: `${window.location.origin}/images/logo.png`, // shown instead of the plain "S" letter tile
    theme: { color: "#0f766e", backdrop_color: "rgba(15, 23, 42, 0.65)", hide_topbar: false },
    retry: { enabled: true, max_count: 3 },
    timeout: 900, // window expires after 15 minutes
    config: {
      display: {
        // UPI first (most used in India), then cards and net banking. Wallets / Pay Later are hidden.
        // To show Razorpay's default list again, delete this whole `config` block.
        blocks: {
          upi: { name: "Pay using UPI", instruments: [{ method: "upi" }] },
          cards: { name: "Cards", instruments: [{ method: "card" }] },
          netbanking: { name: "Net Banking", instruments: [{ method: "netbanking" }] },
        },
        sequence: ["block.upi", "block.cards", "block.netbanking"],
        preferences: { show_default_blocks: false },
      },
    },
  };
}

// Opens Razorpay for `amount` (rupees). Resolves "paid" once the backend has verified and credited the
// payment, or "cancelled" if the shop closed the window. Rejects with an Error if the payment failed.
// purpose "order" = paying an order online (allows amounts below the normal Rs 100 top-up minimum).
export async function payOnline(amount, purpose = "topup") {
  const { data } = await api.post("/shop/wallet/topup/create/", { amount: Number(amount).toFixed(2), purpose });
  await loadCheckout();
  return new Promise((resolve, reject) => {
    let paying = false;      // handler is verifying - the modal closing must not count as a cancel
    let lastFailure = "";    // Razorpay lets the shop retry inside the window, so only report a failure if they give up
    const checkout = new window.Razorpay({
      ...checkoutLook(purpose === "order" ? "Printing order payment" : "Shop wallet top-up"),
      key: data.key_id, amount: data.amount, currency: data.currency,
      order_id: data.razorpay_order_id,
      prefill: { name: data.shop_name, email: data.email, contact: data.phone },
      handler: async (response) => {
        paying = true;
        try {
          await api.post("/shop/wallet/topup/verify/", response);
          resolve("paid");
        } catch (e) {
          reject(e);
        }
      },
      modal: {
        backdropclose: false, // clicking outside must not close the window - only the X button
        escape: false,
        ondismiss: () => {
          if (paying) return;
          if (lastFailure) reject(new Error(lastFailure)); else resolve("cancelled");
        },
      },
    });
    checkout.on("payment.failed", (r) => { lastFailure = r?.error?.description || "Payment failed. Please try again."; });
    checkout.open();
  });
}

// Readable message for anything payOnline can throw (API errors or plain Errors)
export const payError = (e) => (e?.response ? errorText(e) : e?.message || "Payment failed. Please try again.");