"""Invitation digital and offset price tables shared by ERP and Shop Portal."""
from decimal import Decimal, ROUND_HALF_UP

SIZE_OPTIONS = (
    "8.5 x 5.5", "9 x 6", "8.25 x 10.75", "8.25 x 12", "12 x 6", "18 x 6",
    "11 x 17", "7 x 5", "3.5 x 6", "4 x 6", "4 x 7", "13 x 19",
)
# Offset prices were supplied only for these sizes. 8.25 x 14 is included
# because it appears in the supplied offset price sheet.
OFFSET_SIZE_OPTIONS = (
    "8.5 x 5.5", "9 x 6", "8.25 x 10.75", "8.25 x 12",
    "8.25 x 14", "7 x 5", "3.5 x 6", "4 x 6",
)
# Digital per-card rates by size and quantity slab. Each row is
# (shop single, shop double, customer single, customer double).
DIGITAL_RATES = {
    "8.5 x 5.5": [
        (5, 8, 8, 16), (5, 8, 8, 15), (5, 7, 7, 14),
        (5, 7, 7, 13), (5, 7, 6, 12), (5, 7, 6, 11), (5, 7, 5, 10),
    ],
    "9 x 6": [
        (5, 8, 8, 16), (5, 8, 8, 15), (5, 7, 7, 14),
        (5, 7, 7, 13), (5, 7, 6, 12), (5, 7, 6, 11), (5, 7, 5, 10),
    ],
    "8.25 x 10.75": [
        (10, 16, 16, 31), (10, 15, 15, 29), (10, 14, 14, 27),
        (10, 13, 13, 25), (9, 13, 12, 23), (9, 13, 11, 21), (9, 13, 10, 19),
    ],
    "8.25 x 12": [
        (10, 16, 16, 31), (10, 15, 15, 29), (10, 14, 14, 27),
        (10, 13, 13, 25), (9, 13, 12, 23), (9, 13, 11, 21), (9, 13, 10, 19),
    ],
    "12 x 6": [
        (10, 16, 16, 31), (10, 15, 15, 29), (10, 14, 14, 27),
        (10, 13, 13, 25), (9, 13, 12, 23), (9, 13, 11, 21), (9, 13, 10, 19),
    ],
    "18 x 6": [
        (10, 16, 16, 31), (10, 15, 15, 29), (10, 14, 14, 27),
        (10, 13, 13, 25), (9, 13, 12, 23), (9, 13, 11, 21), (9, 13, 10, 19),
    ],
    "11 x 17": [
        (20, 32, 32, 62), (20, 30, 30, 58), (19, 28, 28, 54),
        (19, 26, 26, 50), (18, 26, 24, 46), (18, 26, 22, 42), (18, 26, 20, 38),
    ],
    "7 x 5": [
        (5, 8, 8, 16), (5, 8, 8, 15), (5, 7, 7, 14),
        (5, 7, 7, 13), (5, 7, 6, 12), (5, 7, 6, 11), (5, 7, 5, 10),
    ],
    "3.5 x 6": [
        (2, 4, 4, 7), (2, 3, 3, 6), (2, 3, 3, 6),
        (2, 3, 3, 5), (2, 3, 3, 5), (2, 3, 3, 5), (2, 3, 2, 4),
    ],
    "4 x 6": [
        (3, 4, 4, 7), (3, 4, 4, 7), (3, 4, 4, 6),
        (3, 3, 3, 6), (2, 3, 3, 6), (2, 3, 3, 5), (2, 3, 3, 5),
    ],
    "4 x 7": [
        (3, 5, 5, 9), (3, 5, 5, 9), (3, 4, 4, 8),
        (3, 4, 4, 8), (3, 4, 4, 7), (3, 4, 4, 6), (3, 4, 3, 6),
    ],
    "13 x 19": [
        (20, 32, 32, 62), (20, 30, 30, 58), (19, 28, 28, 54),
        (19, 26, 26, 50), (18, 26, 24, 46), (18, 26, 22, 42), (18, 26, 20, 38),
    ],
}

# Digital lamination surcharge per card, keyed by size -> finish ->
# (single-side lamination, double-side lamination).
DIGITAL_LAMINATION_RATES = {
    "8.5 x 5.5": {"Glossy": (3, 5), "3D": (4, 8), "Matt": (3, 6)},
    "9 x 6": {"Glossy": (3, 5), "3D": (4, 8), "Matt": (3, 6)},
    "8.25 x 10.75": {"Glossy": (5, 10), "3D": (8, 15), "Matt": (6, 12)},
    "8.25 x 12": {"Glossy": (5, 10), "3D": (8, 15), "Matt": (6, 12)},
    "12 x 6": {"Glossy": (5, 10), "3D": (8, 15), "Matt": (6, 12)},
    "18 x 6": {"Glossy": (5, 10), "3D": (8, 15), "Matt": (6, 12)},
    "11 x 17": {"Glossy": (10, 20), "3D": (15, 30), "Matt": (12, 24)},
    "7 x 5": {"Glossy": (3, 5), "3D": (4, 8), "Matt": (3, 6)},
    "3.5 x 6": {"Glossy": (1, 2), "3D": (2, 3), "Matt": (2, 3)},
    "4 x 6": {"Glossy": (2, 3), "3D": (2, 4), "Matt": (2, 3)},
    "4 x 7": {"Glossy": (2, 3), "3D": (3, 5), "Matt": (2, 4)},
    "13 x 19": {"Glossy": (10, 20), "3D": (15, 30), "Matt": (12, 24)},
}

LAMINATION_OPTIONS = (
    "Without Lamination", "Single Side (Glossy)", "Double Side (Glossy)",
    "Single Side (3D)", "Double Side (3D)", "Single Side (Matt)",
    "Double Side (Matt)",
)

# Offset rates are complete-job prices (not per-card prices), keyed by
# size -> price type -> side -> lamination -> quantity.
# None means the supplied sheet explicitly has no price for that combination.
OFFSET_RATES = {
    "8.5 x 5.5": {
        "shop": {
            "single": {"Glossy": {500:2100, 1000:3000}, "Matt": {500:2300, 1000:3200}, "3D": {500:2450, 1000:3200}},
            "double": {"Glossy": {500:3200, 1000:4200}, "Matt": {500:3600, 1000:4400}, "3D": {500:3650, 1000:4850}},
        },
        "customer": {
            "single": {"Glossy": {500:2900, 1000:3800}, "Matt": {500:3100, 1000:4000}, "3D": {500:3250, 1000:4000}},
            "double": {"Glossy": {500:4000, 1000:5000}, "Matt": {500:4400, 1000:5200}, "3D": {500:4450, 1000:5650}},
        },
    },
    "9 x 6": {
        "shop": {
            "single": {"Glossy": {500:2350, 1000:3350}, "Matt": {500:2550, 1000:3600}, "3D": {500:2700, 1000:3600}},
            "double": {"Glossy": {500:3600, 1000:4700}, "Matt": {500:4000, 1000:5200}, "3D": {500:4050, 1000:5400}},
        },
        "customer": {
            "single": {"Glossy": {500:3150, 1000:4150}, "Matt": {500:3350, 1000:4400}, "3D": {500:3500, 1000:4400}},
            "double": {"Glossy": {500:4400, 1000:5500}, "Matt": {500:4800, 1000:6000}, "3D": {500:4850, 1000:6200}},
        },
    },
    "8.25 x 10.75": {
        "shop": {
            "single": {"Glossy": {500:3100, 1000:4400}, "Matt": {500:3300, 1000:4700}, "3D": {500:3550, 1000:4700}},
            "double": {"Glossy": {500:4700, 1000:6200}, "Matt": {500:5300, 1000:6700}, "3D": {500:5350, 1000:7150}},
        },
        "customer": {
            "single": {"Glossy": {500:3900, 1000:5200}, "Matt": {500:4100, 1000:5500}, "3D": {500:4350, 1000:5500}},
            "double": {"Glossy": {500:5500, 1000:7000}, "Matt": {500:6100, 1000:7500}, "3D": {500:6150, 1000:7950}},
        },
    },
    "8.25 x 12": {
        "shop": {
            "single": {"Glossy": {500:3500, 1000:5000}, "Matt": {500:3800, 1000:5400}, "3D": {500:4100, 1000:5500}},
            "double": {"Glossy": {500:5450, 1000:7200}, "Matt": {500:6000, 1000:7700}, "3D": {500:6200, 1000:8300}},
        },
        "customer": {
            "single": {"Glossy": {500:4300, 1000:5800}, "Matt": {500:4600, 1000:6200}, "3D": {500:4900, 1000:6300}},
            "double": {"Glossy": {500:6250, 1000:8000}, "Matt": {500:6800, 1000:8500}, "3D": {500:7000, 1000:9100}},
        },
    },
    "8.25 x 14": {
        "shop": {
            "single": {"Glossy": {500:3700, 1000:5450}, "Matt": {500:4050, 1000:5900}, "3D": {500:4650, 1000:6200}},
            "double": {"Glossy": {500:5450, 1000:7400}, "Matt": {500:6200, 1000:8200}, "3D": {500:7100, 1000:9450}},
        },
        "customer": {
            "single": {"Glossy": {500:4500, 1000:6250}, "Matt": {500:4850, 1000:6700}, "3D": {500:5450, 1000:7000}},
            "double": {"Glossy": {500:6250, 1000:8200}, "Matt": {500:7000, 1000:9000}, "3D": {500:7900, 1000:10250}},
        },
    },
    "7 x 5": {
        "shop": {
            "single": {"Glossy": {500:1700, 1000:2300}, "Matt": {500:1800, 1000:2450}, "3D": {500:1800, 1000:2450}},
            "double": {"Glossy": {500:2450, 1000:3200}, "Matt": {500:2700, 1000:3500}, "3D": {500:2600, 1000:3700}},
        },
        "customer": {
            "single": {"Glossy": {500:2500, 1000:3100}, "Matt": {500:2600, 1000:3250}, "3D": {500:2600, 1000:3250}},
            "double": {"Glossy": {500:3250, 1000:4000}, "Matt": {500:3500, 1000:4300}, "3D": {500:3400, 1000:4500}},
        },
    },
    "3.5 x 6": {
        "shop": {
            "single": {"Glossy": {500:930, 1000:1275}, "Matt": {500:990, 1000:1350}, "3D": {500:None, 1000:None}},
            "double": {"Glossy": {500:1350, 1000:1725}, "Matt": {500:1500, 1000:1875}, "3D": {500:None, 1000:None}},
        },
        "customer": {
            "single": {"Glossy": {500:1950, 1000:2250}, "Matt": {500:2100, 1000:2400}, "3D": {500:None, 1000:None}},
            "double": {"Glossy": {500:2700, 1000:3150}, "Matt": {500:2850, 1000:3300}, "3D": {500:None, 1000:None}},
        },
    },
    "4 x 6": {
        "shop": {
            "single": {"Glossy": {500:1240, 1000:1700}, "Matt": {500:1320, 1000:1800}, "3D": {500:None, 1000:None}},
            "double": {"Glossy": {500:1800, 1000:2300}, "Matt": {500:2000, 1000:2500}, "3D": {500:None, 1000:None}},
        },
        "customer": {
            "single": {"Glossy": {500:2600, 1000:3000}, "Matt": {500:2800, 1000:3200}, "3D": {500:None, 1000:None}},
            "double": {"Glossy": {500:3600, 1000:4200}, "Matt": {500:3800, 1000:4400}, "3D": {500:None, 1000:None}},
        },
    },
}

def _size(value):
    return " ".join(str(value or "").lower().replace("×", "x").split())

def _slab(qty):
    if qty <= 10: return 0, "1-10"
    if qty <= 30: return 1, "11-30"
    if qty <= 50: return 2, "31-50"
    if qty <= 70: return 3, "51-70"
    if qty <= 90: return 4, "71-90"
    if qty <= 100: return 5, "91-100"
    return 6, "above 100"

def calculate_invitation_price(*, size, sides, qty, lamination="Without Lamination",
                                price_type="customer", method="digital", jobs=1):
    try:
        quantity = int(qty)
        job_count = int(jobs or 1)
    except (TypeError, ValueError):
        raise ValueError("Enter a valid invitation quantity and job count.")
    if job_count < 1 or job_count > 10000:
        raise ValueError("Job count must be between 1 and 10,000.")
    if quantity < 1 or quantity > 1_000_000:
        raise ValueError("Quantity must be between 1 and 1,000,000.")

    actual_size = _size(size)
    if actual_size not in {_size(x) for x in SIZE_OPTIONS + OFFSET_SIZE_OPTIONS}:
        raise ValueError("Select a valid invitation size.")
    side = str(sides or "").strip().lower()
    if side not in ("single", "double"):
        raise ValueError("Select Single Side or Double Side.")
    lam = str(lamination or "").strip()
    if lam not in LAMINATION_OPTIONS:
        raise ValueError("Select a valid lamination option.")
    rate_type = "shop" if str(price_type).lower() == "shop" else "customer"
    method_value = str(method or "digital").strip().lower()

    if method_value == "offset":
        if actual_size not in OFFSET_RATES:
            raise ValueError(f"Offset price has not been supplied yet for size {actual_size}.")
        if quantity not in (500, 1000):
            raise ValueError("Offset quantity must be 500 or 1,000 per job.")
        if lam == "Without Lamination":
            # Derive the no-lamination job rate from the matching Glossy
            # rate, less the agreed fixed reduction for the selected print side.
            glossy_rate = OFFSET_RATES[actual_size][rate_type][side]["Glossy"].get(quantity)
            if glossy_rate is None:
                raise ValueError("Price is not available for this size and quantity.")
            reduction = Decimal("200") if side == "single" else Decimal("300")
            rate = max(Decimal("0"), Decimal(str(glossy_rate)) - reduction)
        else:
            expected_lamination_prefix = "Single Side" if side == "single" else "Double Side"
            if not lam.startswith(expected_lamination_prefix):
                raise ValueError("Select a lamination that matches the selected print variant.")
            finish = "Glossy" if "Glossy" in lam else "Matt" if "Matt" in lam else "3D" if "3D" in lam else ""
            if not finish:
                raise ValueError("Select a valid Offset lamination.")
            rate = OFFSET_RATES[actual_size][rate_type][side][finish].get(quantity)
        if rate is None:
            raise ValueError("Price is not available for this size, print variant and lamination combination.")
        one_job_price = Decimal(str(rate)).quantize(Decimal("0.01"))
        total = (one_job_price * job_count).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        per_card = (one_job_price / Decimal(quantity)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        return {
            "available": True, "rate_type": rate_type, "method": "offset", "size": actual_size,
            "sides": side, "side_name": "Single Side" if side == "single" else "Double Side",
            "lamination": lam, "quantity": quantity, "quantity_slab": f"{quantity} cards per job",
            "jobs": job_count, "base_unit_price": str(per_card), "lamination_unit_price": "0.00",
            "unit_price": str(per_card), "job_price": str(one_job_price),
            "rate": str(one_job_price), "total": str(total), "estimate": str(total),
        }

    if method_value != "digital":
        raise ValueError("Select a printing type: Digital or Offset.")
    if actual_size not in {_size(x) for x in SIZE_OPTIONS}:
        raise ValueError("Select a valid digital invitation size.")
    slab_index, slab = _slab(quantity)
    if actual_size not in DIGITAL_RATES:
        raise ValueError(f"Digital price has not been supplied yet for size {actual_size}.")
    rate_row = DIGITAL_RATES[actual_size][slab_index]
    base_index = (0 if rate_type == "shop" else 2) + (0 if side == "single" else 1)
    base = Decimal(str(rate_row[base_index])).quantize(Decimal("0.01"))

    lamination_rate = Decimal("0.00")
    if lam != "Without Lamination":
        finish = "Glossy" if "Glossy" in lam else "3D" if "3D" in lam else "Matt"
        lamination_side = 0 if lam.startswith("Single Side") else 1
        size_lamination = DIGITAL_LAMINATION_RATES.get(actual_size, {})
        if finish not in size_lamination:
            raise ValueError(f"Digital {finish} lamination price has not been supplied for size {actual_size}.")
        lamination_rate = Decimal(str(size_lamination[finish][lamination_side])).quantize(Decimal("0.01"))

    unit = (base + lamination_rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total = (unit * quantity * job_count).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return {
        "available": True, "rate_type": rate_type, "method": "digital", "size": actual_size,
        "sides": side, "side_name": "Single Side" if side == "single" else "Double Side",
        "lamination": lam, "quantity": quantity, "quantity_slab": slab, "jobs": job_count,
        "base_unit_price": str(base), "lamination_unit_price": str(lamination_rate),
        "unit_price": str(unit), "job_price": str(unit * quantity),
        "total": str(total), "estimate": str(total),
    }
