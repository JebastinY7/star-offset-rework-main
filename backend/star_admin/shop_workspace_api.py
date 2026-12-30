"""Shop-private workspace APIs.

These endpoints intentionally store customers, bills, manual orders and quotations in
ShopWorkspaceRecord JSON rows. They never read or write the Cinta Print ERP transaction
models. Catalogue and pricing lookups are read-only and use the existing pricing tables.
"""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.db.models import Q
from django.db import transaction
from django.http import HttpResponse
import csv
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from pricing.models import (Category, Size, Variant, DigitalCategory, DigitalGSM,
                            DigitalProduct, DigitalLamination, DeliveryType, DigitalPrice)
from .models import Setting, Shop, ShopWorkspaceRecord
from .shop_portal_api import IsShopUser
from .shop_pricing_api import estimate_for, _printing_rate_card_total
from pricing.code_prices import get_price_rule as get_code_price_rule, get_latest_price_rule
from pricing.code_prices import BILL_BOOK_MEMBER_DISCOUNT, is_bill_book
from .paper_prices import get_paper_rates
from .visiting_card_pricing import calculate_visiting_card_price
from .invitation_pricing import calculate_invitation_price

# Legacy workspace endpoints remain available for the old compact form.
MODULES = {
    "customers": ("customer", "module_customers"),
    "billing": ("billing", "module_billing"),
    "manual-orders": ("order", "module_manual_orders"),
    "manual-quotations": ("quotation", "module_manual_quotations"),
}
REQUIRED = {
    "customer": ("name",), "billing": ("customer_id",),
    "order": ("customer_id", "work_name"), "quotation": ("work_name",),
}
RESOURCE_TYPE = {"customers": "customer", "bills": "billing", "orders": "order", "quotations": "quotation"}
RESOURCE_PERMISSION = {"customers": "module_customers", "bills": "module_billing", "orders": "module_manual_orders", "quotations": "module_manual_quotations"}
PAGE_SIZE = {"customers": 8, "bills": 7, "orders": 7, "quotations": 7}


def _shop(request):
    return request.user.shop_profile


@api_view(["GET"])
@permission_classes([IsShopUser])
def shop_membership_settings(request):
    """Membership duration set in admin Settings, used to pre-fill the expiry date."""
    setting = Setting.objects.first()
    return Response({"membership_validity_days": setting.membership_validity_days if setting else 365})


def _resource_enabled(shop, resource):
    if resource == "customers":
        return any((shop.module_customers, shop.module_billing, shop.module_manual_orders, shop.module_manual_quotations, shop.module_membership, shop.module_offers))
    return bool(getattr(shop, RESOURCE_PERMISSION[resource], False))


def _records(request, resource):
    rows = ShopWorkspaceRecord.objects.filter(
        shop=_shop(request),
        record_type=RESOURCE_TYPE[resource],
    )

    if resource == "orders":
        return rows.order_by("-data__order_date", "-created_at", "-id")

    return rows.order_by("-created_at", "-id")


def _payload(row):
    d = dict(row.data or {})
    d.update({"id": row.id, "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat()})
    return d


def _customer(request, pk):
    row = ShopWorkspaceRecord.objects.filter(shop=_shop(request), record_type="customer", pk=pk).first()
    return _payload(row) if row else None


def _with_customer(request, data):
    d = dict(data or {})
    cid = d.get("customer_id")
    d["customer"] = _customer(request, cid) if cid else d.get("customer")
    return d


def _page(rows, request, resource):
    try: page = max(1, int(request.query_params.get("page", 1)))
    except (TypeError, ValueError): page = 1
    size = PAGE_SIZE[resource]
    start = (page - 1) * size
    return {"count": len(rows), "results": rows[start:start + size]}


def _money(v):
    try: return Decimal(str(v or 0))
    except (InvalidOperation, TypeError, ValueError): return Decimal("0")


def _collections(shop):
    """Payments collected from the Customers page, newest first."""
    rows = ShopWorkspaceRecord.objects.filter(shop=shop, record_type="customer_payment").order_by("-created_at", "-id")
    return [dict(r.data or {}) for r in rows]


# def _settled_bills(shop):
#     """All bills of the shop (newest first) with their CURRENT due position.

#     Money collected later (Customers page, or "old due" on a newer bill) only lowers the
#     customer's balance. That balance is matched against the bills from the newest backwards,
#     so the oldest dues count as paid first. Stored bill data is not changed.
#     """
#     records = ShopWorkspaceRecord.objects.filter(shop=shop)
#     left = {str(r.id): _money((r.data or {}).get("due_amount")) for r in records.filter(record_type="customer")}
#     bills = [_payload(r) for r in records.filter(record_type="billing").order_by("-created_at", "-id")]
#     for b in bills:
#         b.setdefault("final_amount", b.get("total_amount", "0"))
#         b.setdefault("current_due", b.get("due_amount", "0"))
#         own = _money(b.get("current_due"))
#         paid = _money(b.get("paid_amount"))
#         cid = str(b.get("customer_id"))
#         open_due = own
#         if cid in left:
#             open_due = max(Decimal("0"), min(own, left[cid]))
#             b["due_amount"] = str(left[cid])  # still owed up to and including this bill
#             left[cid] -= open_due
#         later = own - open_due
#         b["current_due"] = str(open_due)
#         b["later_paid"] = str(later)
#         b["received_amount"] = str(paid + later)
#         b["payment_status"] = "paid" if open_due <= 0 else "partial" if paid + later > 0 else "due"
#     return bills

def _settled_bills(shop):
    """Return bills while preserving imported historical balances."""

    records = ShopWorkspaceRecord.objects.filter(shop=shop)

    left = {
        str(r.id): _money((r.data or {}).get("due_amount"))
        for r in records.filter(record_type="customer")
    }

    bills = [
        _payload(r)
        for r in records.filter(record_type="billing").order_by(
            "-created_at", "-id"
        )
    ]

    for b in bills:
        b.setdefault("final_amount", b.get("total_amount", "0"))
        b.setdefault("current_due", b.get("due_amount", "0"))

        # Preserve original Star Offset historical financial values.
        if b.get("legacy_source") == "star_offset_railway":
            b.setdefault("later_paid", "0")
            b.setdefault(
                "received_amount",
                str(_money(b.get("paid_amount"))
                    + _money(b.get("old_due_paid")))
            )
            continue

        own = _money(b.get("current_due"))
        paid = _money(b.get("paid_amount"))
        cid = str(b.get("customer_id"))

        open_due = own

        if cid in left:
            open_due = max(
                Decimal("0"),
                min(own, left[cid])
            )
            b["due_amount"] = str(left[cid])
            left[cid] -= open_due

        later = own - open_due

        b["current_due"] = str(open_due)
        b["later_paid"] = str(later)
        b["received_amount"] = str(paid + later)
        b["payment_status"] = (
            "paid" if open_due <= 0
            else "partial" if paid + later > 0
            else "due"
        )

    return bills


def _total(items):
    return sum((_money(i.get("total", i.get("amount", 0))) for i in (items or [])), Decimal("0"))


def _order_total(data):
    """Order total. An order made from a quotation keeps its discount / extra charges."""
    total = _total(data.get("items"))
    if data.get("quotation_id"):
        total = max(Decimal("0"), total - _money(data.get("discount")) + _money(data.get("extra_charge")))
    return total


def _quotation_code(data, row_id):
    data = data or {}

    for key in ("quotation_no", "quotation_number", "code"):
        value = str(data.get(key) or "").strip()
        if value:
            return value

    return f"Q{row_id:04d}"


def _next_quotation_number(shop):
    highest = 0

    existing = ShopWorkspaceRecord.objects.filter(
        shop=shop,
        record_type="quotation",
    ).values_list("data", flat=True)

    for item in existing:
        data = item or {}

        for key in ("quotation_no", "quotation_number", "code"):
            value = str(data.get(key) or "").strip().upper()

            if value.startswith("Q") and value[1:].isdigit():
                highest = max(highest, int(value[1:]))
                break

    return f"Q{highest + 1:04d}"


@transaction.atomic
def _record_create(request, resource, data):
    data = dict(data or {})
    quote = None
    if resource == "customers":
        if not data.get("name") or not data.get("phone"):
            return Response({"error": "Customer name and phone are required."}, status=400)
        phone = str(data.get("phone", "")).strip()
        duplicate = _records(request, "customers").filter(data__phone=phone).exists()
        if duplicate: return Response({"error": "This mobile number already exists in your shop customers."}, status=400)
        data.update({"phone": phone, "category": data.get("category") or "Customer", "is_member": bool(data.get("is_member")), "points": int(data.get("points") or 0), "due_amount": str(_money(data.get("due_amount")))})
        data.setdefault("Customer_code", f"SC{ShopWorkspaceRecord.objects.filter(shop=_shop(request), record_type='customer').count()+1:04d}")
    elif resource == "orders":
        if not data.get("customer_id") or not data.get("work_name"):
            return Response({"error": "Please select a customer and enter the work name."}, status=400)
        customer = _customer(request, data.get("customer_id"))
        if not customer: return Response({"error": "Customer not found in this shop."}, status=400)
        data["items"] = data.get("items") or []  # items can be added later from Edit order
        # Converted from a quotation: lock it so it cannot be converted twice.
        if data.get("quotation_id"):
            quote = ShopWorkspaceRecord.objects.select_for_update().filter(
                shop=_shop(request), record_type="quotation", pk=data.get("quotation_id")).first()
            if not quote:
                return Response({"error": "Quotation not found for this shop."}, status=404)
            qd = dict(quote.data or {})
            if qd.get("is_billed"):
                return Response({"error": "This quotation is already billed."}, status=400)
            if qd.get("order_id"):
                return Response({"error": "This quotation is already converted to an order."}, status=400)
            data.update({"quotation_id": quote.id, "quotation_no": _quotation_code(qd, quote.id),
                         "discount": str(_money(qd.get("discount"))), "extra_charge": str(_money(qd.get("extra_charge")))})
        else:
            for key in ("quotation_id", "quotation_no", "discount", "extra_charge"):
                data.pop(key, None)
        total = _order_total(data); advance = max(_money(data.get("advance_paid")), Decimal("0"))
        if data["items"]: advance = min(advance, total)  # without items there is no total to cap against
        data.update({"customer": customer, "total_amount": str(total), "advance_paid": str(advance), "due_amount": str(max(total-advance, Decimal("0"))), "status": data.get("status") or "pending", "is_billed": False})
    elif resource == "quotations":
        if not data.get("work_name") or not data.get("items"):
            return Response({"error": "Work name and at least one item are required."}, status=400)
        for key in ("order_id", "order_code", "bill_id", "bill_no"):
            data.pop(key, None)
        sub = _total(data.get("items")); discount = _money(data.get("discount")); extra = _money(data.get("extra_charge")); total = max(Decimal("0"), sub-discount+extra)
        data.update({"subtotal": str(sub), "discount": str(discount), "extra_charge": str(extra), "total_amount": str(total), "is_billed": False, "customer_name": str(data.get("customer_name") or "").strip(), "customer_phone": str(data.get("customer_phone") or "").strip()})
    elif resource == "bills":
        customer = _customer(request, data.get("customer_id"))
        if not customer: return Response({"error": "Select a customer from this shop."}, status=400)
        items = data.get("items") or []
        if not items: return Response({"error": "Add at least one item."}, status=400)
        previous_due = _money(customer.get("due_amount")); old_paid = min(previous_due, _money(data.get("old_due_payment")))
        item_total = _total(items)
        # Clamp bill-level discount to the remaining bill value after line discounts.
        extra_discount = min(max(_money(data.get("extra_discount")), Decimal("0")), max(item_total, Decimal("0")))
        total = max(Decimal("0"), item_total-extra_discount)
        data["extra_discount"] = str(extra_discount)
        # When a bill is generated from an order, its advance has already been
        # received. Include that amount in the bill's paid total automatically.
        order = None
        order_advance = Decimal("0")
        if data.get("order_id"):
            order = _records(request, "orders").filter(pk=data.get("order_id")).first()
            if not order:
                return Response({"error": "Order not found for this shop."}, status=404)
            order_data = dict(order.data or {})
            if order_data.get("is_billed"):
                return Response({"error": "This order has already been billed."}, status=400)
            order_advance = min(max(_money(order_data.get("advance_paid")), Decimal("0")), total)
            # billing the order also marks its source quotation as billed
            if order_data.get("quotation_id"):
                data["quotation_id"] = order_data["quotation_id"]
            else:
                data.pop("quotation_id", None)
        elif data.get("quotation_id"):
            direct = _records(request, "quotations").filter(pk=data.get("quotation_id")).first()
            if not direct:
                return Response({"error": "Quotation not found for this shop."}, status=404)
            if (direct.data or {}).get("is_billed"):
                return Response({"error": "This quotation is already billed."}, status=400)
            if (direct.data or {}).get("order_id"):
                return Response({"error": "This quotation has an order. Generate the bill from the order."}, status=400)
        paid = min(max(_money(data.get("paid_amount")), order_advance, Decimal("0")), total)
        data["order_advance_applied"] = str(order_advance)
        current_due = max(Decimal("0"), total-paid)
        new_due = max(Decimal("0"), current_due+previous_due-old_paid)
        gross_total = sum((_money(i.get("gross", i.get("total", 0))) for i in items), Decimal("0"))
        line_discount = sum((_money(i.get("discount")) for i in items), Decimal("0"))
        extra_charge_total = sum((_money(i.get("extraCharge")) for i in items), Decimal("0"))
        data.update({"customer": customer, "previous_due": str(previous_due), "old_due_paid": str(old_paid), "gross_total": str(gross_total), "total_amount": str(total), "final_amount": str(total), "discount": str(line_discount+extra_discount), "extra_charge_total": str(extra_charge_total), "paid_amount": str(paid), "due_amount": str(new_due), "current_due": str(current_due), "bill_no": f"SB{ShopWorkspaceRecord.objects.filter(shop=_shop(request), record_type='billing').count()+1:05d}", "bill_date": timezone.localdate().isoformat(), "payment_status": "paid" if current_due == 0 else "partial" if paid else "due", "payment_mode": data.get("payment_mode") or "cash"})
        customer["due_amount"] = str(new_due)
        c_row = ShopWorkspaceRecord.objects.filter(shop=_shop(request), record_type="customer", pk=customer["id"]).first()
        if c_row:
            c_row.data = {k:v for k,v in customer.items() if k not in ("id","created_at","updated_at")}; c_row.save(update_fields=["data","updated_at"])
    shop = _shop(request)

    if resource == "orders" and shop.id in (3, 5):
        with transaction.atomic():
            shop = Shop.objects.select_for_update().get(pk=shop.id)

            data["order_number"] = shop.next_manual_order_number
            shop.next_manual_order_number += 1
            shop.save(update_fields=["next_manual_order_number"])

            row = ShopWorkspaceRecord.objects.create(
                shop=shop,
                record_type=RESOURCE_TYPE[resource],
                data=data,
            )

    elif resource == "quotations":
        with transaction.atomic():
            shop = Shop.objects.select_for_update().get(pk=shop.id)

            data["quotation_no"] = _next_quotation_number(shop)

            row = ShopWorkspaceRecord.objects.create(
                shop=shop,
                record_type=RESOURCE_TYPE[resource],
                data=data,
            )

    else:
        row = ShopWorkspaceRecord.objects.create(
            shop=shop,
            record_type=RESOURCE_TYPE[resource],
            data=data,
        )
    if resource == "orders" and quote:
        qd = dict(quote.data or {})
        qd["order_id"] = row.id
        qd["order_code"] = f"W{data.get('order_number') or row.id:03d}"
        quote.data = qd; quote.save(update_fields=["data", "updated_at"])
    if resource == "bills":
        if data.get("order_id"):
            order = _records(request, "orders").filter(pk=data.get("order_id")).first()
            if order:
                od = dict(order.data); od["is_billed"] = True; od["bill_id"] = row.id; od["bill_no"] = data["bill_no"]
                order.data = od; order.save(update_fields=["data", "updated_at"])
        if data.get("quotation_id"):
            quote = _records(request, "quotations").filter(pk=data.get("quotation_id")).first()
            if quote:
                qd = dict(quote.data); qd["is_billed"] = True; qd["bill_id"] = row.id; qd["bill_no"] = data["bill_no"]
                quote.data = qd; quote.save(update_fields=["data", "updated_at"])
    return Response(_payload(row), status=201)


@api_view(["GET", "POST"])
@permission_classes([IsShopUser])
def resource_collection(request, resource):
    if resource not in RESOURCE_TYPE: return Response({"error":"Unknown workspace resource."}, status=404)
    if not _resource_enabled(_shop(request), resource): return Response({"error":"This workspace module is not enabled."}, status=403)
    if request.method == "POST": return _record_create(request, resource, request.data)
    rows = _settled_bills(_shop(request)) if resource == "bills" else [_payload(x) for x in _records(request, resource)]
    if resource == "quotations":
        for r in rows:
            r["code"] = _quotation_code(r, r["id"])
    p = request.query_params
    q = (p.get("q") or p.get("search") or "").strip().lower()
    if q:
        if resource == "orders":
            rows = [
                r for r in rows
                if q in str(r).lower()
                or q in f"W{r.get('order_number') or r.get('legacy_id') or r.get('id')}".lower()
                or q == "w" + str(r.get('order_number') or r.get('legacy_id') or r.get('id')).zfill(3)
            ]
        else:
            rows = [r for r in rows if q in str(r).lower()]
    if resource == "customers":
        cat = p.get("category")
        if cat and cat != "All": rows = [r for r in rows if r.get("category") == cat]
        due = p.get("due")
        if due == "due": rows = [r for r in rows if _money(r.get("due_amount")) > 0]
        elif due == "clear": rows = [r for r in rows if _money(r.get("due_amount")) <= 0]
        membership = p.get("membership")
        today = timezone.localdate().isoformat()
        if membership == "active": rows = [r for r in rows if r.get("is_member") and (not r.get("expiry_date") or r.get("expiry_date") >= today)]
        elif membership == "expired": rows = [r for r in rows if r.get("is_member") and r.get("expiry_date") and r.get("expiry_date") < today]
        elif membership == "none": rows = [r for r in rows if not r.get("is_member")]
        for r in rows: r.setdefault("points", 0); r.setdefault("due_amount", "0"); r.setdefault("is_member", False)
        result = _page(rows, request, resource)
        return Response(result)
    if resource == "bills":
        status = p.get("status")
        if status: rows = [r for r in rows if r.get("payment_status") == status]
        today = timezone.localdate()
        rng = p.get("range")
        if rng:
            start = today
            if rng == "7d": start = today - timedelta(days=6)
            elif rng == "30d": start = today - timedelta(days=29)
            elif rng == "month": start = today.replace(day=1)
            elif rng == "last_month": start = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
            if rng == "last_month": end = today.replace(day=1) - timedelta(days=1)
            else: end = today
            if rng == "today": start = end = today
            rows = [r for r in rows if r.get("bill_date") and start.isoformat() <= r.get("bill_date") <= end.isoformat()]
        all_bills = _settled_bills(_shop(request))
        collected = sum((_money(x.get("amount")) for x in _collections(_shop(request))), Decimal("0"))
        summary = {"total":len(all_bills), "billed":str(sum((_money(r.get("final_amount", r.get("total_amount"))) for r in all_bills),Decimal("0"))), "received":str(sum((_money(r.get("paid_amount"))+_money(r.get("old_due_paid")) for r in all_bills),collected)), "outstanding":str(sum((_money(r.get("current_due")) for r in all_bills),Decimal("0")))}
    elif resource == "orders":
        status = p.get("status")
        today = timezone.localdate()
        if status == "overdue": rows = [r for r in rows if (r.get("delivery_date") or "9999") < today.isoformat() and r.get("status") not in ("delivered","cancelled")]
        elif status: rows = [r for r in rows if r.get("status") == status]
        delivery = p.get("delivery")
        if delivery == "today": rows = [r for r in rows if r.get("delivery_date") == today.isoformat()]
        elif delivery == "tomorrow": rows = [r for r in rows if r.get("delivery_date") == (today+timedelta(days=1)).isoformat()]
        elif delivery == "week": rows = [r for r in rows if r.get("delivery_date") and today.isoformat() <= r.get("delivery_date") <= (today+timedelta(days=7)).isoformat()]
        for r in rows: r["is_overdue"] = bool(r.get("delivery_date") and r["delivery_date"] < today.isoformat() and r.get("status") not in ("delivered","cancelled")); r.setdefault("customer", _customer(request,r.get("customer_id")) or {})
        allrows = [_payload(x) for x in _records(request,"orders")]
        summary = {"total":len(allrows),"pending":sum(r.get("status")=="pending" for r in allrows),"progress":sum(r.get("status")=="progress" for r in allrows),"completed":sum(r.get("status")=="completed" for r in allrows),"overdue":sum(bool(r.get("delivery_date") and r["delivery_date"]<today.isoformat() and r.get("status") not in ("delivered","cancelled")) for r in allrows)}
    else:
        billed = p.get("billed")
        if billed == "yes": rows = [r for r in rows if r.get("is_billed")]
        elif billed == "no": rows = [r for r in rows if not r.get("is_billed")]
        validity = p.get("validity"); today = timezone.localdate().isoformat()
        if validity == "valid": rows = [r for r in rows if not r.get("valid_until") or r.get("valid_until") >= today]
        elif validity == "expired": rows = [r for r in rows if r.get("valid_until") and r.get("valid_until") < today]
        if p.get("date_from"): rows = [r for r in rows if (r.get("quotation_date") or "") >= p.get("date_from")]
        if p.get("date_to"): rows = [r for r in rows if (r.get("quotation_date") or "") <= p.get("date_to")]
        allrows = [_payload(x) for x in _records(request,"quotations")]
        summary = {"total":len(allrows),"this_month":sum((r.get("quotation_date") or "")[:7] == today[:7] for r in allrows),"amount":str(sum((_money(r.get("total_amount")) for r in allrows),Decimal("0"))),"billed":sum(bool(r.get("is_billed")) for r in allrows)}
    result = _page(rows, request, resource); result["summary"] = summary
    if resource in ("orders", "bills"):
        for r in result["results"]: r["customer"] = _customer(request,r.get("customer_id")) or r.get("customer") or {}
    if resource == "quotations":
        for r in result["results"]:
            r["code"] = _quotation_code(r, r["id"])
    return Response(result)


@api_view(["GET", "PUT", "PATCH", "DELETE"])
@permission_classes([IsShopUser])
def resource_detail(request, resource, pk):
    if resource not in RESOURCE_TYPE: return Response({"error":"Unknown workspace resource."}, status=404)
    if not _resource_enabled(_shop(request), resource): return Response({"error":"This workspace module is not enabled."}, status=403)
    row = _records(request, resource).filter(pk=pk).first()
    if not row: return Response({"detail":"Not found"}, status=404)
    if request.method == "DELETE":
        old = dict(row.data or {})
        if resource == "bills":
            old_customer = _customer(request, old.get("customer_id"))
            if old_customer:
                old_customer["due_amount"] = str(max(Decimal("0"), _money(old_customer.get("due_amount")) - _money(old.get("due_amount"))))
                c_row = _records(request,"customers").filter(pk=old_customer["id"]).first()
                if c_row:
                    c_row.data = {k:v for k,v in old_customer.items() if k not in ("id","created_at","updated_at")}; c_row.save(update_fields=["data","updated_at"])
            for rel_resource, rel_pk in (("orders", old.get("order_id")), ("quotations", old.get("quotation_id"))):
                if rel_pk:
                    rel = _records(request, rel_resource).filter(pk=rel_pk).first()
                    if rel:
                        rd = dict(rel.data); rd["is_billed"] = False; rd.pop("bill_id", None); rd.pop("bill_no", None); rel.data=rd; rel.save(update_fields=["data","updated_at"])
        # deleting an unbilled order frees its quotation to be converted again
        if resource == "orders" and old.get("quotation_id"):
            rel = _records(request, "quotations").filter(pk=old.get("quotation_id")).first()
            if rel and str(rel.data.get("order_id")) == str(row.id):
                rd = dict(rel.data); rd.pop("order_id", None); rd.pop("order_code", None)
                rel.data = rd; rel.save(update_fields=["data", "updated_at"])
        row.delete(); return Response(status=204)
    if request.method in ("PUT", "PATCH"):
        old_data = dict(row.data or {})
        data = dict(old_data); data.update(request.data)
        # conversion links are set by the server only
        if resource in ("orders", "quotations"):
            for key in ("quotation_id", "order_id", "order_code"):
                if key in old_data: data[key] = old_data[key]
                else: data.pop(key, None)
        if resource == "quotations" and (old_data.get("order_id") or old_data.get("is_billed")):
            return Response({"error": "A converted quotation cannot be edited."}, status=400)
        if resource == "customers":
            phone = str(data.get("phone") or "").strip()
            if not data.get("name") or not phone: return Response({"error":"Customer name and phone are required."}, status=400)
            if _records(request,"customers").exclude(pk=pk).filter(data__phone=phone).exists(): return Response({"error":"This mobile number already exists in your shop."}, status=400)
        if resource == "orders":
            customer = _customer(request,data.get("customer_id"))
            if not customer: return Response({"error":"Customer not found in this shop."},status=400)
            total = _order_total(data); advance=max(_money(data.get("advance_paid")),Decimal("0"))
            if data.get("items"): advance=min(advance,total)
            data.update({"customer":customer,"total_amount":str(total),"advance_paid":str(advance),"due_amount":str(max(total-advance,Decimal("0")))})
        if resource == "quotations":
            sub=_total(data.get("items")); total=max(Decimal("0"),sub-_money(data.get("discount"))+_money(data.get("extra_charge")))
            data.update({"subtotal":str(sub),"total_amount":str(total)})
        if resource == "bills":
            customer = _customer(request, data.get("customer_id"))
            if not customer: return Response({"error":"Customer not found in this shop."}, status=400)
            items = data.get("items") or []
            item_total = _total(items)
            # Clamp bill-level discount to the remaining bill value after line discounts.
            extra_discount = min(max(_money(data.get("extra_discount")), Decimal("0")), max(item_total, Decimal("0")))
            total=max(Decimal("0"),item_total-extra_discount)
            data["extra_discount"] = str(extra_discount)
            previous_due = _money(old_data.get("previous_due")); old_paid=min(previous_due,_money(data.get("old_due_payment",old_data.get("old_due_paid"))))
            paid=min(max(_money(data.get("paid_amount")),Decimal("0")),total); current_due=max(Decimal("0"),total-paid); new_due=max(Decimal("0"),current_due+previous_due-old_paid)
            gross_total=sum((_money(i.get("gross",i.get("total",0))) for i in items),Decimal("0")); line_discount=sum((_money(i.get("discount")) for i in items),Decimal("0")); extra_charge_total=sum((_money(i.get("extraCharge")) for i in items),Decimal("0"))
            data.update({"customer":customer,"previous_due":str(previous_due),"old_due_paid":str(old_paid),"gross_total":str(gross_total),"total_amount":str(total),"final_amount":str(total),"discount":str(line_discount+extra_discount),"extra_charge_total":str(extra_charge_total),"paid_amount":str(paid),"due_amount":str(new_due),"current_due":str(current_due),"payment_status":"paid" if current_due==0 else "partial" if paid else "due"})
            old_customer_id = old_data.get("customer_id"); old_due = _money(old_data.get("due_amount"))
            if str(old_customer_id) == str(data.get("customer_id")):
                customer["due_amount"] = str(max(Decimal("0"),_money(customer.get("due_amount"))-old_due+new_due))
                c_row = _records(request,"customers").filter(pk=customer["id"]).first()
                if c_row: c_row.data={k:v for k,v in customer.items() if k not in ("id","created_at","updated_at")}; c_row.save(update_fields=["data","updated_at"])
            else:
                old_customer = _customer(request,old_customer_id)
                if old_customer:
                    old_customer["due_amount"] = str(max(Decimal("0"),_money(old_customer.get("due_amount"))-old_due))
                    old_row = _records(request,"customers").filter(pk=old_customer_id).first()
                    if old_row: old_row.data={k:v for k,v in old_customer.items() if k not in ("id","created_at","updated_at")}; old_row.save(update_fields=["data","updated_at"])
                customer["due_amount"] = str(_money(customer.get("due_amount"))+new_due)
                c_row = _records(request,"customers").filter(pk=customer["id"]).first()
                if c_row: c_row.data={k:v for k,v in customer.items() if k not in ("id","created_at","updated_at")}; c_row.save(update_fields=["data","updated_at"])
        row.data=data; row.save(update_fields=["data","updated_at"])
    d = _payload(row)
    if resource == "quotations":
        d["code"] = _quotation_code(d, row.id)
    if resource in ("bills", "orders"):
        d["customer"] = _customer(request,d.get("customer_id")) or d.get("customer") or {}
    if resource == "bills":
        current = next(b for b in _settled_bills(_shop(request)) if b["id"] == row.id)
        for key in ("final_amount", "current_due", "due_amount", "later_paid", "received_amount", "payment_status"):
            d[key] = current.get(key)
        d.setdefault("extra_charge_total", "0")
        #d["payments"] = ([{"receipt_no": f"SR{row.id:05d}", "amount": d.get("paid_amount", "0"), "mode": d.get("payment_mode", "cash"), "date": d.get("bill_date"), "note": "Bill payment"}] if _money(d.get("paid_amount")) > 0 else [])
        if d.get("legacy_source") == "star_offset_railway":
            d["payments"] = []
        else:
            d["payments"] = ([{"receipt_no": f"SR{row.id:05d}", "amount": d.get("paid_amount", "0"), "mode": d.get("payment_mode", "cash"), "date": d.get("bill_date"), "note": "Bill payment"}] if _money(d.get("paid_amount")) > 0 else [])
            if _money(d.get("old_due_paid")) > 0:
                d["payments"].append({"receipt_no": f"SR{row.id:05d}-D", "amount": d.get("old_due_paid"), "mode": d.get("payment_mode", "cash"), "date": d.get("bill_date"), "note": "Previous due payment"})
            if _money(d.get("later_paid")) > 0:
                cid = str(d.get("customer_id"))
                dates = [x.get("date") for x in _collections(_shop(request)) if str(x.get("customer_id")) == cid]
                dates += [b.get("bill_date") for b in _settled_bills(_shop(request))
                        if str(b.get("customer_id")) == cid and b["id"] > row.id and _money(b.get("old_due_paid")) > 0]
                d["payments"].append({"receipt_no": f"SR{row.id:05d}-L", "amount": d["later_paid"], "mode": "-",
                                    "date": max((x for x in dates if x), default=d.get("bill_date")), "note": "Paid later (due collection)"})
        if _money(d.get("old_due_paid")) > 0: d["payments"].append({"receipt_no": f"SR{row.id:05d}-D", "amount": d.get("old_due_paid"), "mode": d.get("payment_mode", "cash"), "date": d.get("bill_date"), "note": "Previous due payment"})
        if _money(d.get("later_paid")) > 0:
            cid = str(d.get("customer_id"))
            dates = [x.get("date") for x in _collections(_shop(request)) if str(x.get("customer_id")) == cid]
            dates += [b.get("bill_date") for b in _settled_bills(_shop(request))
                      if str(b.get("customer_id")) == cid and b["id"] > row.id and _money(b.get("old_due_paid")) > 0]
            d["payments"].append({"receipt_no": f"SR{row.id:05d}-L", "amount": d["later_paid"], "mode": "-",
                                  "date": max((x for x in dates if x), default=d.get("bill_date")), "note": "Paid later (due collection)"})
    if resource == "quotations": d.setdefault("code",f"Q{row.id:04d}")
    return Response(d)


@api_view(["POST"])
@permission_classes([IsShopUser])
def customer_collect_payment(request, pk):
    """Record an account-level collection against this shop's private customer balance."""
    customer = _customer(request, pk)
    if not customer:
        return Response({"error": "Customer not found in this shop."}, status=404)
    due = _money(customer.get("due_amount"))
    amount = _money(request.data.get("amount"))
    mode = str(request.data.get("mode") or "cash").lower()
    note = str(request.data.get("note") or "").strip()
    if amount <= 0:
        return Response({"error": "Enter a payment amount greater than zero."}, status=400)
    if amount > due:
        return Response({"error": "Payment cannot be greater than the customer's outstanding due."}, status=400)
    if mode not in ("cash", "upi", "bank"):
        return Response({"error": "Select a valid payment mode."}, status=400)

    remaining = due - amount
    customer["due_amount"] = str(remaining.quantize(Decimal("0.01")))
    customer_row = _records(request, "customers").filter(pk=pk).first()
    if not customer_row:
        return Response({"error": "Customer not found in this shop."}, status=404)
    customer_row.data = {k:v for k,v in customer.items() if k not in ("id","created_at","updated_at")}
    customer_row.save(update_fields=["data", "updated_at"])

    receipt_count = ShopWorkspaceRecord.objects.filter(shop=_shop(request), record_type="customer_payment").count() + 1
    payment = ShopWorkspaceRecord.objects.create(
        shop=_shop(request),
        record_type="customer_payment",
        data={
            "customer_id": str(pk),
            "customer_name": customer.get("name", ""),
            "amount": str(amount.quantize(Decimal("0.01"))),
            "mode": mode,
            "note": note,
            "date": timezone.localdate().isoformat(),
            "receipt_no": f"CPR{receipt_count:05d}",
            "balance_before": str(due.quantize(Decimal("0.01"))),
            "balance_after": str(remaining.quantize(Decimal("0.01"))),
        },
    )
    result = _payload(payment)
    result["customer"] = _customer(request, pk)
    return Response(result, status=201)


@api_view(["GET"])
@permission_classes([IsShopUser])
def customer_live_search(request):
    shop = _shop(request)
    if not any((shop.module_customers, shop.module_billing, shop.module_manual_orders, shop.module_manual_quotations)): return Response({"customers":[]})
    q=(request.query_params.get("q") or "").strip().lower()
    rows=[_payload(x) for x in _records(request,"customers") if q in str(x.data).lower()][:12]
    return Response({"customers":rows})


@api_view(["GET"])
@permission_classes([IsShopUser])
def customer_summary(request):
    rows=[_payload(x) for x in _records(request,"customers")]
    return Response({"total":len(rows),"active_members":sum(bool(r.get("is_member")) for r in rows),"shops":sum(str(r.get("category")).lower()=="shop" for r in rows),"total_due":str(sum((_money(r.get("due_amount")) for r in rows),Decimal("0")))})


@api_view(["GET"])
@permission_classes([IsShopUser])
def customer_profile(request, pk):
    c=_customer(request,pk)
    if not c: return Response({"detail":"Not found"},status=404)
    bills=[b for b in _settled_bills(_shop(request)) if str(b.get("customer_id"))==str(pk)]
    orders=[_payload(x) for x in _records(request,"orders") if str(x.data.get("customer_id"))==str(pk)]
    customer_payments=[_payload(x) for x in ShopWorkspaceRecord.objects.filter(
        shop=_shop(request), record_type="customer_payment", data__customer_id=str(pk)
    ).order_by("-created_at", "-id")]
    # Membership renewals are private to this shop and belong on the customer
    # profile's Membership tab (not in a separate sidebar history page).
    renewals=[_payload(x) for x in ShopWorkspaceRecord.objects.filter(
        shop=_shop(request), record_type="membership", data__customer_id=pk
    ).order_by("-created_at", "-id")]
    today = timezone.localdate()
    expiry = c.get("expiry_date")
    membership_status = "none" if not c.get("is_member") else ("expired" if expiry and expiry < today.isoformat() else "active")
    try: days_left = (date.fromisoformat(expiry)-today).days if expiry else None
    except (TypeError, ValueError): days_left = None
    c["membership_status"] = membership_status; c["days_left"] = days_left
    for b in bills:
        b["customer"] = c; b.setdefault("final_amount",b.get("total_amount","0")); b.setdefault("current_due",b.get("due_amount","0")); b.setdefault("extra_charge_total","0")
        b["payments"] = ([{"receipt_no":f"SR{b['id']:05d}","amount":b.get("paid_amount","0"),"mode":b.get("payment_mode","cash"),"date":b.get("bill_date"),"note":"Bill payment"}] if _money(b.get("paid_amount"))>0 else [])
        if _money(b.get("old_due_paid"))>0: b["payments"].append({"receipt_no":f"SR{b['id']:05d}-D","amount":b.get("old_due_paid"),"mode":b.get("payment_mode","cash"),"date":b.get("bill_date"),"note":"Previous due payment"})
    for o in orders: o["customer"] = c
    counts = {k:sum(o.get("status")==k for o in orders) for k in ("pending","progress","completed","delivered","cancelled")}
    billed = sum((_money(b.get("final_amount",b.get("total_amount"))) for b in bills),Decimal("0"))
    paid = sum((_money(b.get("paid_amount"))+_money(b.get("old_due_paid")) for b in bills),Decimal("0"))
    collected_total=sum((_money(x.get("amount")) for x in customer_payments),Decimal("0"))
    activity = [{"kind":"bill","text":f"Bill {b.get('bill_no')} created","at":b.get("created_at")} for b in bills] + [{"kind":"order","text":f"Order {o.get('work_name')} created","at":o.get("created_at")} for o in orders] + [{"kind":"payment","text":f"Payment received · ₹{x.get('amount')} ({x.get('receipt_no')})","at":x.get("date") or x.get("created_at")} for x in customer_payments]
    activity.sort(key=lambda x:x.get("at") or "",reverse=True)
    return Response({"customer":c,"bills":bills,"customer_payments":customer_payments,"orders":{"counts":counts,"recent":orders[:5]},"totals":{"outstanding":c.get("due_amount","0"),"billed":str(billed),"paid":str(paid+collected_total),"points":c.get("points",0),"bill_count":len(bills)},"renewals":renewals,"points":[],"activity":activity})


@api_view(["POST"])
@permission_classes([IsShopUser])
def order_action(request, pk, action):
    row=_records(request,"orders").filter(pk=pk).first()
    if not row: return Response({"detail":"Not found"},status=404)
    d=dict(row.data)
    if getattr(_shop(request), "staff_member", None) and (
            action == "cancel" or (action == "status" and (request.data.get("status") == "cancelled" or d.get("status") == "cancelled"))):
        return Response({"error": "Only the shop owner can cancel or restore an order."}, status=403)
    if action == "status": d["status"] = request.data.get("status") or d.get("status")
    elif action == "cancel": d["status"] = "cancelled"
    elif action == "whatsapp":
        shop = _shop(request)
        if not shop.module_messages:
            return Response({"error": "WhatsApp sending is not enabled for your shop. Ask Cinta Print to enable Messages access."}, status=403)
        if d.get("status") not in ("completed", "delivered"):
            return Response({"error": "You can send the delivery message only after the order is completed."}, status=400)
        if d.get("whatsapp_sent_at"):
            return Response({"error": "The delivery WhatsApp message has already been sent for this order."}, status=409)
        customer = _customer(request, d.get("customer_id"))
        if not customer:
            return Response({"error": "Customer not found in this shop."}, status=400)
        phone = str(customer.get("phone") or "").strip()
        if len("".join(ch for ch in phone if ch.isdigit())) < 10:
            return Response({"error": "Add a valid customer mobile number before sending WhatsApp."}, status=400)
        try:
            from types import SimpleNamespace
            from .utils import TOKEN, PHONE_NUMBER_ID, send_order_complete_message
            if not TOKEN or not PHONE_NUMBER_ID:
                return Response({"error": "WhatsApp is not set up for this shop yet. Please contact Cinta Print support."}, status=503)
            result = send_order_complete_message(SimpleNamespace(
                id=row.id,
                customer=SimpleNamespace(name=str(customer.get("name") or "Customer"), phone=phone),
                work_name=str(d.get("work_name") or "your order"),
            ))
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Shop order WhatsApp send failed")
            return Response({"error": "WhatsApp could not be reached. Please try again."}, status=502)
        messages = result.get("messages") if isinstance(result, dict) else None
        if not messages:
            error = (result or {}).get("error", {}) if isinstance(result, dict) else {}
            return Response({"error": error.get("message") or "Meta did not accept the WhatsApp message. Check the WhatsApp API configuration and approved template."}, status=502)
        sent_at = timezone.now().isoformat()
        message_id = str(messages[0].get("id") or "")
        d.update({"whatsapp_sent_at": sent_at, "whatsapp_message_id": message_id, "whatsapp_status": "sent"})
        row.data = d
        row.save(update_fields=["data", "updated_at"])
        from .models import ShopWhatsappMessage
        from .utils import format_phone
        ShopWhatsappMessage.objects.create(
            shop=shop, phone=format_phone(phone), customer_name=str(customer.get("name") or ""),
            direction="out", message_type="template",
            body=f"Hello {customer.get('name', 'Customer')}, your order {d.get('work_name', '')} is completed and ready for pickup.",
            wa_message_id=message_id, status="sent", is_read=True,
        )
        ShopWorkspaceRecord.objects.create(shop=shop, record_type="message", data={
            "kind": "order_delivery",
            "order_id": row.id,
            "order_no": f"W{d.get('order_number') or d.get('legacy_id') or row.id:03d}",
            "customer_id": d.get("customer_id"), "customer_name": customer.get("name", ""),
            "phone": phone, "template": "order_completed", "body": f"Hello {customer.get('name', 'Customer')}, your order {d.get('work_name', '')} is completed.",
            "status": "sent", "message_id": message_id, "sent_at": sent_at,
        })
        return Response({"ok": True, "status": "sent", "sent_at": sent_at, "message_id": message_id})
    else: return Response({"detail":"Unknown action"},status=404)
    row.data=d; row.save(update_fields=["data","updated_at"])
    return Response({"ok":True})


# Read-only catalogue / price helpers. They intentionally use the same global catalogue
# and the same shop-facing rate calculations as the normal Shop Portal price pages.
@api_view(["GET"])
@permission_classes([IsShopUser])
def billing_lookup(request, lookup):
    p=request.query_params
    if lookup == "meta":
        return Response({"categories":list(Category.objects.values("id","name")),"digital_categories":list(DigitalCategory.objects.values("id","name")),"delivery_types":list(DeliveryType.objects.order_by("display_order","name").values("id","name"))})
    if lookup == "sizes":
        category = Category.objects.filter(pk=p.get("category_id")).first()
        if category and "bill book" in (category.name or "").casefold():
            # Keep the legacy A5/2 record untouched. Billing uses the canonical
            # A4, A5, A6 and LEGAL catalogue entries.
            rows = []
            for size_name in ("A4", "A5", "A6", "LEGAL"):
                size, _ = Size.objects.get_or_create(
                    category=category,
                    name=size_name,
                )
                rows.append({"id": size.id, "name": size_name})
            return Response({"sizes": rows})

        qs = Size.objects.filter(category=category) if category else Size.objects.none()
        return Response({"sizes": list(qs.values("id", "name"))})

    if lookup == "variants":
        size = Size.objects.select_related("category").filter(
            pk=p.get("size_id")
        ).first()

        if size and size.category and "bill book" in (size.category.name or "").casefold():
            rows = []
            for order, variant_name in enumerate(("Dupl. Print", "Dupl. Low Print")):
                variant, _ = Variant.objects.get_or_create(
                    size=size,
                    name=variant_name,
                    defaults={"display_order": order},
                )
                rows.append({"id": variant.id, "name": variant_name})
            return Response({"variants": rows})

        qs = Variant.objects.filter(size_id=p.get("size_id"))
        # Sticker sizes (A4/A3 Sticker) offer only the "Sticker" variant.
        if size and "sticker" in size.name.lower() and qs.filter(name__iexact="Sticker").exists():
            qs = qs.filter(name__iexact="Sticker")
        return Response({
            "variants": list(qs.order_by("display_order", "name").values("id", "name"))
        })
    if lookup == "digital-gsm": return Response({"gsms":list(DigitalGSM.objects.filter(category_id=p.get("category_id")).values("id","name"))})
    if lookup == "digital-products": return Response({"products":list(DigitalProduct.objects.filter(gsm_id=p.get("gsm_id")).distinct().values("id","name"))})
    if lookup == "digital-laminations": return Response({"laminations":list(DigitalLamination.objects.filter(product_id=p.get("product_id")).distinct().values("id","name"))})
    if lookup == "price":
        try: qty=int(p.get("qty") or 0)
        except ValueError: qty=0
        cat=Category.objects.filter(pk=p.get("category_id")).first(); size=Size.objects.filter(pk=p.get("size_id"),category=cat).first() if cat else None; var=Variant.objects.filter(pk=p.get("variant_id"),size=size).first() if size else None
        if not (cat and size and var and qty>0): return Response({"price":0,"shop_discount":0,"cs_discount":0,"shop_available":False,"shop_total":None,"shop_rate":0})
        # Customer/member rates come from the same code-managed quantity slab
        # as the main billing API. Shop rates are calculated separately below.
        rule=get_code_price_rule(cat.name,size.name,var.name,qty)
        latest=rule or get_latest_price_rule(cat.name,size.name,var.name)
        customer_rate=float(rule.price or 0) if rule else 0
        estimate=estimate_for({"kind":"normal","service_id":cat.id,"size_id":size.id,"variant_id":var.id,"qty":qty})
        card_total=_printing_rate_card_total(cat.name,size.name,var.name,qty)
        rate=(float(card_total)/qty if card_total is not None and qty else (float(estimate.get("estimate") or 0)/qty if estimate.get("available") and qty else 0))
        return Response({
            "price":customer_rate,
            "shop_discount":float(latest.shop_discount or 0) if latest else 0,
            "cs_discount":BILL_BOOK_MEMBER_DISCOUNT if is_bill_book(cat.name) else (float(latest.cs_discount or 0) if latest else 0),
            "paper_rates":get_paper_rates(),
            "shop_available":bool(estimate.get("available")),
            "shop_total":estimate.get("estimate"),
            "shop_rate":rate,
            "notes":(rule.notes or "") if rule else "",
        })
    if lookup == "digital-price":
        try: qty=int(p.get("qty") or 0)
        except ValueError: qty=0
        row=DigitalPrice.objects.filter(lamination_id=p.get("lamination_id"),side=p.get("side"),delivery_type_id=p.get("delivery_type"),min_qty__lte=qty).filter(Q(max_qty__gte=qty)|Q(max_qty__isnull=True)).order_by("-min_qty").first()
        if not row: return Response({"success":False})
        return Response({
            "success": True,
            "shop_rate": float(row.shop_rate),
            "customer_rate": float(row.customer_rate),
            "customer_discount": float(row.customer_discount),
        })
    if lookup == "visiting-card-price":
        try: return Response(calculate_visiting_card_price(gsm=p.get("gsm"),size=p.get("size"),qty=p.get("qty"),sides=p.get("sides","single"),price_type="shop",method=p.get("method"),lamination=p.get("lamination","Without Lamination"),jobs=p.get("jobs",1)))
        except ValueError as exc: return Response({"available":False,"error":str(exc)},status=400)
    if lookup == "invitation-price":
        try: return Response(calculate_invitation_price(size=p.get("size"),sides=p.get("sides"),qty=p.get("qty"),lamination=p.get("lamination","Without Lamination"),price_type="shop",method=p.get("method","digital"),jobs=p.get("jobs",1)))
        except ValueError as exc: return Response({"available":False,"error":str(exc)},status=400)
    return Response({"detail":"Unknown lookup"},status=404)


# Backward-compatible endpoints used by the original compact shop workspace.
@api_view(["GET", "POST"])
@permission_classes([IsShopUser])
def workspace_records(request, module):
    cfg=MODULES.get(module)
    if not cfg: return Response({"error":"Unknown module"},status=404)
    record_type, permission_field=cfg; shop=_shop(request)
    if not getattr(shop,permission_field): return Response({"error":"This module is not enabled for your shop."},status=403)
    qs=ShopWorkspaceRecord.objects.filter(shop=shop,record_type=record_type)
    if request.method=="GET": return Response({"results":[_payload(r) for r in qs]})
    data=request.data.get("data",request.data)
    if not isinstance(data,dict): return Response({"error":"Invalid record data."},status=400)
    for field in REQUIRED[record_type]:
        if not str(data.get(field,"")).strip(): return Response({"error":f"{field.replace('_',' ').title()} is required."},status=400)
    row=ShopWorkspaceRecord.objects.create(shop=shop,record_type=record_type,data=data)
    return Response(_payload(row),status=201)


@api_view(["PATCH", "DELETE"])
@permission_classes([IsShopUser])
def workspace_record_detail(request, module, pk):
    cfg=MODULES.get(module)
    if not cfg: return Response({"error":"Unknown module"},status=404)
    record_type,permission_field=cfg; shop=_shop(request)
    if not getattr(shop,permission_field): return Response({"error":"This module is not enabled for your shop."},status=403)
    row=ShopWorkspaceRecord.objects.filter(shop=shop,record_type=record_type,pk=pk).first()
    if not row: return Response({"error":"Record not found."},status=404)
    if request.method=="DELETE": row.delete(); return Response({"ok":True})
    data=request.data.get("data",request.data)
    if not isinstance(data,dict): return Response({"error":"Invalid record data."},status=400)
    for field in REQUIRED[record_type]:
        if not str(data.get(field,"")).strip(): return Response({"error":f"{field.replace('_',' ').title()} is required."},status=400)
    row.data=data; row.save(update_fields=["data","updated_at"]); return Response(_payload(row))


@api_view(["GET"])
@permission_classes([IsShopUser])
def resource_export(request, resource):
    if resource not in ("orders", "bills") or not getattr(_shop(request), RESOURCE_PERMISSION[resource]):
        return Response({"error":"Export is not available."}, status=403)
    rows=_settled_bills(_shop(request)) if resource == "bills" else [_payload(x) for x in _records(request, resource)]
    response=HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="shop-{resource}.csv"'
    writer=csv.writer(response)
    if resource == "orders":
        writer.writerow(["Order ID","Customer","Phone","Work","Order Date","Delivery Date","Total","Advance","Due","Status"])
        for r in rows:
            c=_customer(request,r.get("customer_id")) or {}
            writer.writerow([r.get("id"),c.get("name"),c.get("phone"),r.get("work_name"),r.get("order_date"),r.get("delivery_date"),r.get("total_amount"),r.get("advance_paid"),r.get("due_amount"),r.get("status")])
    else:
        writer.writerow(["Bill No","Customer","Phone","Date","Total","Paid","Due","Status"])
        for r in rows:
            c=_customer(request,r.get("customer_id")) or {}
            writer.writerow([r.get("bill_no"),c.get("name"),c.get("phone"),r.get("bill_date"),r.get("final_amount",r.get("total_amount")),r.get("received_amount"),r.get("current_due"),r.get("payment_status")])
    return response


# ---------------------------------------------------------------------------
# Shop-private membership renewals and WhatsApp offers. These records are stored
# only in ShopWorkspaceRecord and never touch Cinta Print Customer/OffersHistory.
from datetime import date as _date
from threading import Thread as _Thread
import time as _time
from django.db import connection as _connection
from django.utils.dateparse import parse_date as _parse_date
from .utils import send_whatsapp_template as _send_whatsapp_template

SHOP_OFFER_JOBS = {}

def _module_allowed(shop, key):
    return bool(getattr(shop, {"membership": "module_membership", "offers": "module_offers"}[key], False))

def _private_rows(shop, kind):
    return ShopWorkspaceRecord.objects.filter(shop=shop, record_type=kind).order_by("-created_at", "-id")

def _customer_record(shop, customer_id):
    try: return ShopWorkspaceRecord.objects.filter(shop=shop, record_type="customer", pk=int(customer_id)).first()
    except (TypeError, ValueError): return None

@api_view(["GET", "POST"])
@permission_classes([IsShopUser])
def shop_memberships(request):
    shop = _shop(request)
    if not _module_allowed(shop, "membership"):
        return Response({"error": "Membership access is not enabled for your shop."}, status=403)
    if request.method == "POST":
        d = dict(request.data)
        customer_row = _customer_record(shop, d.get("customer_id"))
        if not customer_row: return Response({"error": "Choose a customer from your shop."}, status=400)
        customer = dict(customer_row.data or {})
        try:
            amount = max(Decimal("0"), Decimal(str(d.get("amount") or 0)))
            days = max(1, min(3650, int(d.get("validity_days") or 365)))
        except (InvalidOperation, ValueError, TypeError):
            return Response({"error": "Enter a valid amount and membership duration."}, status=400)
        method = str(d.get("payment_method") or "cash").lower()
        if method not in ("cash", "upi", "card"): return Response({"error": "Choose Cash, UPI or Card."}, status=400)
        today = timezone.localdate()
        old_expiry = _parse_date(str(customer.get("expiry_date") or ""))
        start = max(today, old_expiry + timedelta(days=1)) if old_expiry and old_expiry >= today else today
        end = start + timedelta(days=days - 1)
        member_id = customer.get("member_id") or f"{shop.id}M{customer_row.id:05d}"
        customer.update({"is_member": True, "member_id": member_id, "join_date": customer.get("join_date") or today.isoformat(), "expiry_date": end.isoformat()})
        customer_row.data = customer; customer_row.save(update_fields=["data", "updated_at"])
        record = ShopWorkspaceRecord.objects.create(shop=shop, record_type="membership", data={
            "customer_id": customer_row.id, "customer": {"id": customer_row.id, "name": customer.get("name", ""), "phone": customer.get("phone", ""), "member_id": member_id},
            "type": "renewal" if old_expiry else "new", "amount": str(amount), "payment_method": method,
            "start_date": start.isoformat(), "end_date": end.isoformat(),
        })
        return Response(_payload(record), status=201)
    rows = [_payload(r) for r in _private_rows(shop, "membership")]
    p = request.query_params; q = (p.get("q") or "").lower(); method = p.get("payment") or ""
    if q: rows = [r for r in rows if q in str(r.get("customer", {}).get("name", "")).lower() or q in str(r.get("customer", {}).get("phone", "")) or q in str(r.get("customer", {}).get("member_id", "")).lower()]
    if method: rows = [r for r in rows if r.get("payment_method") == method]
    try: page = max(1, int(p.get("page", 1)))
    except ValueError: page = 1
    start = (page - 1) * 10
    total = sum((Decimal(str(r.get("amount") or 0)) for r in rows), Decimal("0"))
    return Response({"count": len(rows), "results": rows[start:start+10], "summary": {"count": len(rows), "amount": str(total)}})

@api_view(["POST"])
@permission_classes([IsShopUser])
def shop_offer_collection(request):
    shop = _shop(request)
    if not _module_allowed(shop, "offers"):
        return Response({"error": "Offer access is not enabled for your shop."}, status=403)
    d = dict(request.data); action = d.get("action") or "draft"
    if d.get("id") and getattr(shop, "staff_member", None):
        return Response({"error": "Only the shop owner can edit a saved offer."}, status=403)
    title = str(d.get("title") or "").strip(); message = str(d.get("message") or "").strip()
    if not title or len(title) > 100: return Response({"error": "Offer title is required (maximum 100 characters)."}, status=400)
    if action == "send" and (not message or not str(d.get("shop_number") or "").strip()): return Response({"error": "Message and shop contact number are required."}, status=400)
    group = d.get("group") or "all"
    if group not in ("all", "members", "non_members", "selected"): return Response({"error": "Invalid recipient group."}, status=400)
    if group == "selected":
        ids = set()
        for v in d.get("customer_ids", []):
            try: ids.add(int(v))
            except (TypeError, ValueError): pass
        qs = _private_rows(shop, "customer").filter(pk__in=ids)
    else:
        qs = _private_rows(shop, "customer")
    recipients = []
    for row in qs:
        c = row.data or {}; phone = str(c.get("phone") or "").strip()
        if not phone: continue
        if group == "members" and not c.get("is_member"): continue
        if group == "non_members" and c.get("is_member"): continue
        if d.get("category") and d.get("category") != "all" and str(c.get("category", "")).lower() != str(d.get("category")).lower(): continue
        recipients.append((row.id, str(c.get("name") or "Customer"), phone))
    data = {"title": title, "message": message, "group": group, "category": d.get("category") or "all", "shop_number": str(d.get("shop_number") or ""), "valid_from": d.get("valid_from") or "", "valid_until": d.get("valid_until") or "", "total_recipients": len(recipients), "total_sent": 0, "failed": 0, "status": "draft" if action == "draft" else "sending", "customer_ids": [x[0] for x in recipients]}
    if action == "draft":
        row = ShopWorkspaceRecord.objects.filter(shop=shop, record_type="offer", pk=d.get("id"), data__status="draft").first() if d.get("id") else None
        if row:
            row.data = data; row.save(update_fields=["data", "updated_at"])
        else:
            row = ShopWorkspaceRecord.objects.create(shop=shop, record_type="offer", data=data)
        return Response(_payload(row), status=201)
    if not recipients: return Response({"error": "No shop customers with mobile numbers match this audience."}, status=400)
    row = ShopWorkspaceRecord.objects.filter(shop=shop, record_type="offer", pk=d.get("id"), data__status="draft").first() if d.get("id") else None
    if row:
        row.data = data; row.save(update_fields=["data", "updated_at"])
    else:
        row = ShopWorkspaceRecord.objects.create(shop=shop, record_type="offer", data=data)
    job = {"id": row.id, "total": len(recipients), "success": 0, "failed": 0, "done": False}
    SHOP_OFFER_JOBS[row.id] = job
    clean = " ".join(f"{title} - {message}".split())
    def run():
        try:
            for _cid, name, phone in recipients:
                try:
                    ok = bool(_send_whatsapp_template(phone=phone, customer_name=name, offer_message=clean, shop_number=data["shop_number"]).get("messages"))
                except Exception:
                    ok = False
                job["success" if ok else "failed"] += 1
                current = dict(row.data); current.update({"total_sent": job["success"], "failed": job["failed"]}); row.data = current; row.save(update_fields=["data", "updated_at"])
                _time.sleep(1)
        finally:
            current = dict(row.data); current.update({"status": "sent" if job["failed"] == 0 else "partial" if job["success"] else "failed", "total_sent": job["success"], "failed": job["failed"]}); row.data = current; row.save(update_fields=["data", "updated_at"]); job["done"] = True; _connection.close()
    _Thread(target=run, daemon=True).start()
    return Response(job, status=202)

@api_view(["GET"])
@permission_classes([IsShopUser])
def shop_offer_history(request):
    shop = _shop(request)
    if not _module_allowed(shop, "offers"): return Response({"error": "Offer access is not enabled for your shop."}, status=403)
    rows = [_payload(r) for r in _private_rows(shop, "offer")]
    p=request.query_params; q=(p.get("q") or "").lower(); status=p.get("status") or ""
    if q: rows=[r for r in rows if q in str(r.get("title", "")).lower()]
    if status: rows=[r for r in rows if r.get("status")==status]
    try: page=max(1,int(p.get("page",1)))
    except ValueError: page=1
    start=(page-1)*8
    return Response({"count":len(rows), "results":rows[start:start+8]})

@api_view(["GET", "DELETE"])
@permission_classes([IsShopUser])
def shop_offer_detail(request, pk):
    shop=_shop(request)
    if not _module_allowed(shop, "offers"): return Response({"error":"Offer access is not enabled for your shop."},status=403)
    row=ShopWorkspaceRecord.objects.filter(shop=shop,record_type="offer",pk=pk).first()
    if not row: return Response({"error":"Offer not found."},status=404)
    if request.method=="DELETE": row.delete(); return Response(status=204)
    return Response(_payload(row))

@api_view(["GET"])
@permission_classes([IsShopUser])
def shop_offer_progress(request, pk):
    shop=_shop(request)
    if not _module_allowed(shop, "offers"): return Response({"error":"Offer access is not enabled for your shop."},status=403)
    row=ShopWorkspaceRecord.objects.filter(shop=shop,record_type="offer",pk=pk).first()
    if not row: return Response({"error":"Offer not found."},status=404)
    d=dict(row.data or {}); job=SHOP_OFFER_JOBS.get(pk)
    if job:
        done = bool(job.get("done"))
    else:
        done = d.get("status") != "sending"
        if not done:  # worker state is process-local; settle safely after a server restart
            success, failed = int(d.get("total_sent") or 0), int(d.get("failed") or 0)
            d["status"] = "sent" if failed == 0 and success else "partial" if success else "failed"
            row.data = d; row.save(update_fields=["data", "updated_at"])
            done = True
    return Response({"id":pk,"total":d.get("total_recipients",0),"success":d.get("total_sent",0),"failed":d.get("failed",0),"done":done})



@api_view(["GET"])
@permission_classes([IsShopUser])
def shop_dashboard_overview(request):
    """Cinta Print-style dashboard populated only from this shop's private workspace records."""
    shop = _shop(request)
    today = timezone.localdate()
    records = ShopWorkspaceRecord.objects.filter(shop=shop)
    def rows(kind):
        return [dict(r.data or {}, id=r.id, created_at=timezone.localtime(r.created_at).isoformat(), updated_at=timezone.localtime(r.updated_at).isoformat())
                for r in records.filter(record_type=kind).order_by("-created_at", "-id")]

    customers = rows("customer")
    bills = rows("billing")
    orders = rows("order")
    quotations = rows("quotation")

    def amount(value):
        return _money(value)

    def date_value(row, *keys):
        for key in keys:
            value = row.get(key)
            if value:
                return str(value)[:10]
        return ""

    today_key = today.isoformat()
    today_bills = [b for b in bills if date_value(b, "bill_date", "created_at") == today_key]
    sales = sum((amount(b.get("final_amount", b.get("total_amount"))) for b in today_bills), Decimal("0"))
    discount = sum((amount(b.get("discount")) for b in today_bills), Decimal("0"))
    # old dues received today: on a new bill, or from the Customers page
    collected = sum((amount(b.get("old_due_paid")) for b in today_bills), Decimal("0"))
    collected += sum((amount(p.get("amount")) for p in _collections(shop) if p.get("date") == today_key), Decimal("0"))

    status_counts = {
        "pending": sum(o.get("status") == "pending" for o in orders),
        "progress": sum(o.get("status") == "progress" for o in orders),
        "completed": sum(o.get("status") == "completed" for o in orders),
        "delivered": sum(o.get("status") == "delivered" for o in orders),
        "overdue": sum(bool(date_value(o, "delivery_date") and date_value(o, "delivery_date") < today_key
                            and o.get("status") not in ("delivered", "cancelled")) for o in orders),
    }

    due_customers = [c for c in customers if amount(c.get("due_amount")) > 0]
    due_customers.sort(key=lambda c: amount(c.get("due_amount")), reverse=True)
    recent_due = []
    for c in due_customers[:6]:
        customer_bills = [b for b in bills if str(b.get("customer_id")) == str(c["id"])]
        customer_bills.sort(key=lambda b: date_value(b, "bill_date", "created_at"), reverse=True)
        last = customer_bills[0] if customer_bills else {}
        recent_due.append({
            "id": c["id"], "name": c.get("name", ""), "phone": c.get("phone", ""),
            "category": c.get("category", "Customer"), "due_amount": str(amount(c.get("due_amount"))),
            "last_bill_no": last.get("bill_no", ""), "last_bill_id": last.get("id"),
        })

    expiring = []
    for c in customers:
        expiry = date_value(c, "expiry_date")
        if not c.get("is_member") or not expiry:
            continue
        try:
            days_left = (date.fromisoformat(expiry) - today).days
        except (TypeError, ValueError):
            continue
        if 0 <= days_left <= 5:
            expiring.append({"id": c["id"], "name": c.get("name", ""), "phone": c.get("phone", ""), "days_left": days_left})
    expiring.sort(key=lambda c: c["days_left"])

    recent_bills = sorted(bills, key=lambda b: date_value(b, "bill_date", "created_at"), reverse=True)[:5]
    recent_quotes = sorted(quotations, key=lambda q: date_value(q, "quotation_date", "created_at"), reverse=True)[:5]
    activity = []
    for kind, source, label_key in (
        ("bill", bills, "bill_no"), ("quotation", quotations, "quotation_no"),
        ("order", orders, "work_name"), ("customer", customers, "name"),
    ):
        for row in source:
            activity.append({
                "kind": kind,
                "text": (f"Bill {row.get(label_key, '')} created" if kind == "bill" else
                         f"Quotation {row.get(label_key, '')} created" if kind == "quotation" else
                         f"Order {row.get(label_key, '')} created" if kind == "order" else
                         f"Customer {row.get(label_key, '')} added"),
                "at": row.get("created_at", ""),
            })
    activity.sort(key=lambda a: a.get("at") or "", reverse=True)

    return Response({
        "today": {"sales": str(sales), "bill_count": len(today_bills), "discount": str(discount), "collected": str(collected)},
        "recent_due_customers": recent_due,
        "orders": status_counts,
        "expiring_customers": expiring[:6],
        "recent_bills": [{
            "id": b["id"], "bill_no": b.get("bill_no", ""), "customer": b.get("customer", {}).get("name", ""),
            "final_amount": str(amount(b.get("final_amount", b.get("total_amount")))),
        } for b in recent_bills],
        "recent_quotations": [{
            "id": q["id"], "quotation_no": q.get("quotation_no", q.get("code", f"Q{q['id']:04d}")),
            "customer": q.get("customer_name", ""), "total_amount": str(amount(q.get("total_amount"))),
        } for q in recent_quotes],
        "activity": activity[:12],
    })