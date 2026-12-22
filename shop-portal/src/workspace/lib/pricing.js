// Pricing rules ported 1:1 from the old billing.html script.
// Pure functions only (no DOM), so they can be unit-tested.

export const round2 = (n) => Math.round(n * 100) / 100;

// 0.5 and above rounds up (same as customRoundAmount in the old page)
export function customRound(amount) {
  const whole = Math.floor(amount);
  return amount - whole < 0.5 ? whole : whole + 1;
}

/* ---------------- BILL BOOK ---------------- */
export function billBookRoundOff(amount) {
  const rounded = Math.round(amount);
  const d = rounded % 10;
  if (d === 0 || d === 5) return rounded;
  if (d >= 1 && d <= 4) return rounded + (5 - d);
  return rounded + (10 - d);
}

const BILL_BOOK_PRINT_RATES = {
  shop: {
    a4: [[199,100],[299,125],[500,150],[1000,180]],
    a5: [[199,100],[299,125],[500,150],[1000,180]],
    a6: [[199,100],[299,125],[500,150],[1000,180]],
    legal: [[199,130],[299,160],[500,180],[1000,200]],
  },
  customer: {
    // Customer printing slabs are based on ORIGINAL paper quantity only.
    // A4: 100–199 = 200; 200–1,000 = 250.
    // A5: 100–200 = 200; 300–2,000 = 250.
    // A6: 100–400 = 200; 401–4,000 = 250.
    a4: [[199,200],[1000,250]],
    a5: [[200,200],[2000,250]],
    a6: [[400,200],[4000,250]],
    legal: [[1000,300]],
  },
};

export function billBookPrintCost(originalPaperCount, sizeKey, customerType = "shop") {
  const rates = BILL_BOOK_PRINT_RATES[customerType === "shop" ? "shop" : "customer"][sizeKey] || BILL_BOOK_PRINT_RATES.shop.a4;
  if (originalPaperCount <= 0) return 0;
  const maxBlock = rates[rates.length - 1][0];
  const fullBlocks = Math.floor(originalPaperCount / maxBlock);
  const remainder = originalPaperCount % maxBlock;
  let total = fullBlocks * rates[rates.length - 1][1];
  if (remainder) total += (rates.find(([limit]) => remainder <= limit) || rates[rates.length - 1])[1];
  return total;
}

export function calculateBillBookPrice(qty, job, variantText, sizeText, paperRates = {}, customerType = "shop") {
  qty = Math.max(0, parseFloat(qty) || 0);
  job = parseFloat(job) || 1;
  variantText = (variantText || "").toLowerCase();
  sizeText = (sizeText || "").toLowerCase();

  const totalBooks = qty;
  const originalPaperCount = totalBooks * 100;
  const isLegal = sizeText.includes("legal");
  const sizeKey = isLegal ? "legal" : sizeText.includes("a5") ? "a5" : sizeText.includes("a6") ? "a6" : "a4";
  const isDuplicate = variantText.includes("dupl");
  const standardOriginal = Number(paperRates.standard_original ?? 0.42);
  const lowOriginal = Number(paperRates.low_original ?? 0.35);
  const duplicatePaper = Number(paperRates.duplicate ?? 0.3);
  const legalOriginal = Number(paperRates.legal_original ?? 0.6);
  const legalDuplicate = Number(paperRates.legal_duplicate ?? 0.4);

  const divisor = sizeKey === "a5" ? 2 : sizeKey === "a6" ? 4 : 1;
  const originalRate = isLegal ? legalOriginal : (variantText.includes("low") ? lowOriginal : standardOriginal) / divisor;
  const duplicateRate = isLegal ? legalDuplicate : duplicatePaper / divisor;
  const paperCost = Math.round((originalPaperCount * originalRate + (isDuplicate ? originalPaperCount * duplicateRate : 0)) * 100) / 100;

  const shop = customerType === "shop";
  const designCharge = totalBooks > 0 ? (shop ? (isLegal ? 130 : 100) : (isLegal ? 200 : 150)) : 0;
  const printCost = billBookPrintCost(originalPaperCount, sizeKey, customerType);
  const bindingSlabs = shop ? { a4:[40,32,24], a5:[24,20,16], a6:[16,12,10], legal:[48,40,32] }
    : { a4:[50,40,30], a5:[30,25,20], a6:[20,15,12], legal:[60,50,40] };
  const [small, medium, large] = bindingSlabs[sizeKey];
  const bindingRate = totalBooks <= 10 ? small : totalBooks <= 30 ? medium : large;
  const bindingCost = totalBooks * bindingRate;
  const gross = Math.round((paperCost + printCost + designCharge + bindingCost) * job * 100) / 100;
  return billBookRoundOff(gross);
}
/* ---------------- NOTICE ---------------- */
export function calculateNoticePrice(qty, job, sizeText, variantText, paperRates = {}, customerType = "shop") {
  qty = Math.max(0, Math.floor(parseFloat(qty) || 0));
  job = parseFloat(job) || 1;
  sizeText = (sizeText || "").toLowerCase();
  variantText = (variantText || "").toLowerCase();
  if (!qty) return 0;
  const isLegal = sizeText.includes("legal") || sizeText.includes("lgl");
  const isA5 = sizeText.includes("a5");
  const isDouble = variantText.includes("double");

  if (customerType !== "shop") {
    const rates = isA5 ? [
      [100,275,525],[200,300,550],[300,350,630],[500,425,725],[1000,600,950],
      [2000,850,1200],[3000,1350,1950],[4000,1600,2200],[5000,2100,2950],[10000,3850,5200]
    ] : isLegal ? [
      [100,450,830],[200,540,940],[300,630,1050],[500,820,1300],[1000,1200,1700],
      [2000,2200,3000],[3000,3200,4300],[4000,4200,5600],[5000,5200,6900],[10000,10200,13400]
    ] : [
      [100,350,650],[200,430,760],[300,500,850],[500,650,1050],[1000,900,1300],
      [2000,1650,2300],[3000,2400,3300],[4000,3150,4300],[5000,3900,5300],[10000,7650,10300]
    ];
    let remaining = qty, total = 0;
    while (remaining > 0) {
      const block = [...rates].reverse().find(([max]) => max <= remaining) || rates.find(([max]) => remaining <= max);
      if (!block) return 0;
      total += isDouble ? block[2] : block[1];
      remaining -= Math.min(block[0], remaining);
    }
    return Math.round(total * job * 100) / 100;
  }

  const standard = Number(paperRates.standard_original ?? 0.42);
  const legal = Number(paperRates.legal_original ?? 0.6);
  const paperRate = isLegal ? legal : isA5 ? standard / 2 : standard;
  const slabs = isA5 ? [[100,35],[200,45],[300,55],[400,62.5],[500,70],[1000,80]]
    : isLegal ? [[100,80],[200,100],[300,120],[400,135],[500,150],[1000,170]]
    : [[100,70],[200,90],[300,110],[400,125],[500,140],[1000,160]];
  const master = isDouble ? 35 : 25, design = isDouble ? 180 : 90;
  let remaining = qty, total = 0, designAdded = false;
  while (remaining > 0) {
    const blockQty = Math.min(1000, remaining);
    const slab = slabs.find(([max]) => blockQty <= max);
    if (!slab) return 0;
    total += blockQty * paperRate + slab[1] * (isDouble ? 2 : 1) + master;
    if (!designAdded) { total += design; designAdded = true; }
    remaining -= blockQty;
  }
  return Math.round(total * job * 100) / 100;
}

/* ---------------- NORMAL PRINT: gross amount ----------------
   category / size / variant are lower-cased names, dbPrice is the
   per-unit price from the price table. Returns {gross, price}. */
export function normalGross({ category, size, variant, qty, job, dbPrice, paperRates, customerType }) {
  let price = dbPrice;
  let gross = 0;
  const has = (s, t) => s.includes(t);

  if (has(category, "designing")) {
    // Designing rate is per selected design unit; quantity scales the selected rate.
    gross = price * qty * job;
  } else if (["banner", "poster", "letter pad", "printing", "invitation"].some((t) => has(category, t))) {
    gross = price * job;
  } else if (has(category, "notice")) {
    gross = calculateNoticePrice(qty, job, size, variant, paperRates, customerType);
    price = gross;
  } else if (has(category, "bill book")) {
    gross = calculateBillBookPrice(qty, job, variant, size, paperRates, customerType);
    price = gross;
  } else if (has(category, "train ticket")) {
    // Customer rates from the supplied rate card (PDF, page 4).
    // Shop rates are calculated by the backend shop rate-card path.
    if (customerType === "shop") {
      if (has(size, "minimum")) gross = 30 + (qty - 1) * 15;
      else if (has(size, "thakkal")) gross = 50 + (qty - 1) * 15;
      else if (has(size, "premium")) gross = 75 + (qty - 1) * 15;
    } else {
      if (has(size, "minimum")) gross = 50 + (qty - 1) * 25;
      else if (has(size, "thakkal")) gross = 75 + (qty - 1) * 20;
      else if (has(size, "premium")) gross = 100 + (qty - 1) * 20;
    }
    if (gross) price = gross;
  } else if (has(category, "online application")) {
    if (has(size, "patta") || has(size, "chitta") || has(size, "ec")) {
      gross = qty <= 3 ? 20 : 20 + (qty - 3) * 5;
    } else gross = qty * price * job;
  } else if (has(category, "print out")) {
    const blackS = has(variant, "black s"), blackD = has(variant, "black d");
    const inkS = has(variant, "color inkjet s"), inkD = has(variant, "color inkjet d");
    const a4 = has(size, "a4") || has(size, "legal");
    const regular = qty * price * job;

    if (has(size, "sticker")) {
      gross = regular;
    } else if (blackS || blackD) {
      if (a4) {
        if (blackS) {
          if (qty <= 10) { gross = 10 + (qty - 1) * 3; price = gross; }
          else if (qty <= 20) { gross = 37 + (qty - 10) * 3; price = gross; }
          else gross = regular;
        } else {
          if (qty <= 10) { gross = 10 + (qty - 1) * 4; price = gross; }
          else if (qty <= 20) { gross = 46 + (qty - 10) * 4; price = gross; }
          else gross = regular;
        }
      } else if (has(size, "a3")) {
        if (qty <= 9) { gross = (blackS ? 15 : 20) + (qty - 1) * 7; price = gross; }
        else gross = regular;
      } else gross = regular;
    } else if (inkS || inkD) {
      if (a4) {
        if (qty <= 10) { gross = (inkS ? 15 : 25) + (qty - 1) * 10; price = gross; }
        else gross = regular;
      } else gross = regular;
    } else gross = regular;
  } else {
    gross = qty * price * job;
  }
  return { gross, price };
}

// Categories that are priced by a formula even when no row exists in the price table
export const FORMULA_CATEGORIES = ["print out", "bill book", "notice", "train ticket"];

// Discount % for an item, by customer type ("shop" | "member" | "customer")
export function discountPercent({ category, qty, customerType, shopDiscount, csDiscount }) {
  let shop, member;
  if (category.includes("print out")) {
    if (qty <= 1) { shop = 40; member = 25; } else { shop = 25; member = 10; }
  } else if (category.includes("train ticket")) {
    shop = 0;
    member = 5; // customer rate-card member discount shown on page 4
  } else { shop = shopDiscount; member = csDiscount; }
  return customerType === "shop" ? shop : customerType === "member" ? member : 0;
}

// Full preview of one normal-print line. Returns null when no price can be worked out.
export function previewNormal({ category, size, variant, qty, job, extraCharge, dbData, customerType, remainingOldDue }) {
  const dbPrice = parseFloat(dbData.price || 0);

  // Shop customers use the final Shop Portal amount (already includes the
  // correct shop rate-card slab). Never apply an additional discount.
  if (customerType === "shop" && dbData.shop_available && dbData.shop_total != null) {
    const gross = round2(parseFloat(dbData.shop_total || 0) * (parseFloat(job) || 1));
    return {
      // Display the actual backend slab rate, not rounded total / quantity.
      // The total can be rounded independently (e.g. 31 × ₹2.50 = ₹77.50 -> ₹78).
      price: round2(parseFloat(dbData.shop_rate ?? (qty > 0 ? gross / qty : 0)) * (parseFloat(job) || 1)),
      gross,
      discountPercent: 0,
      fullDiscount: 0,
      discount: 0,
      total: gross + extraCharge,
    };
  }

  if (dbPrice <= 0 && !FORMULA_CATEGORIES.some((t) => category.includes(t))) return null;

  const { gross, price } = normalGross({ category, size, variant, qty, job, dbPrice, paperRates: dbData.paper_rates, customerType });
  const pct = discountPercent({
    category, qty, customerType,
    shopDiscount: parseFloat(dbData.shop_discount || 0),
    csDiscount: parseFloat(dbData.cs_discount || 0),
  });
  // fullDiscount is remembered on the item; it only takes effect once no old due is pending
  const fullDiscount = gross * (pct / 100);
  const discount = remainingOldDue <= 0 ? fullDiscount : 0;
  return { price, gross, discountPercent: pct, fullDiscount, discount, total: gross - discount + extraCharge };
}

// Digital print: slab price, one rate per line (not qty x price)
export function previewDigital({ data, job, extraCharge, customerType }) {
  const shop = customerType === "shop";
  const member = customerType === "member";
  const basePrice = shop ? parseFloat(data.shop_rate || 0) : parseFloat(data.customer_rate || 0);
  const pct = member ? parseFloat(data.customer_discount || 0) : 0;
  const gross = basePrice * job;
  const discount = gross * (pct / 100);
  return { price: basePrice, gross, discountPercent: pct, fullDiscount: discount, discount, total: gross - discount + extraCharge };
}
