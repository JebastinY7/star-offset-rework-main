from decimal import Decimal

from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from .models import ShopWorkspaceRecord
from .shop_portal_api import IsShopUser
from .shop_workspace_api import _collections, _money, _settled_bills

ZERO = Decimal("0")


def parse_date_safe(value):
    """Return the ISO date string, or None when missing or invalid."""
    try:
        parsed = parse_date(value or "")
    except ValueError:
        return None
    return parsed.isoformat() if parsed else None


def _allowed(shop, field):
    if not getattr(shop, field, False):
        return False
    return True


def _day(row, key):
    return str(row.get(key) or row.get("created_at") or "")[:10]


@api_view(["GET"])
@permission_classes([IsShopUser])
def shop_reports(request):
    """GET ?start=YYYY-MM-DD&end=YYYY-MM-DD (both optional = all time)."""
    shop = request.user.shop_profile
    if not _allowed(shop, "module_reports"):
        return Response({"error": "Reports access is not enabled for your shop."}, status=403)
    start = parse_date_safe(request.query_params.get("start"))
    end = parse_date_safe(request.query_params.get("end"))

    def in_period(day):
        return (not start or day >= start) and (not end or day <= end)

    records = ShopWorkspaceRecord.objects.filter(shop=shop)
    customers = {str(r.id): dict(r.data or {}, id=r.id) for r in records.filter(record_type="customer")}
    all_bills = _settled_bills(shop)  # newest first

    def name_of(row):
        c = customers.get(str(row.get("customer_id"))) or row.get("customer") or {}
        return c.get("name") or row.get("customer_name") or "-"

    sales, collections, modes, daily = [], [], {}, {}
    total_sales = discount = bill_paid = old_dues = ZERO

    def receive(day, customer, reference, kind, mode, amount):
        collections.append({"date": day, "customer": customer, "reference": reference,
                            "type": kind, "mode": mode, "amount": float(amount)})
        modes[mode] = modes.get(mode, ZERO) + amount
        daily.setdefault(day, [ZERO, ZERO])[1] += amount

    for b in all_bills:
        day = _day(b, "bill_date")
        if not in_period(day):
            continue
        amount = _money(b.get("final_amount"))
        paid, old = _money(b.get("paid_amount")), _money(b.get("old_due_paid"))
        mode = b.get("payment_mode") or "cash"
        total_sales += amount
        discount += _money(b.get("discount"))
        daily.setdefault(day, [ZERO, ZERO])[0] += amount
        sales.append({"id": b["id"], "date": day, "bill_no": b.get("bill_no", ""), "customer": name_of(b),
                      "amount": float(amount), "discount": float(_money(b.get("discount"))),
                      "received": float(_money(b.get("received_amount"))),
                      "due": float(_money(b.get("current_due"))), "status": b.get("payment_status", "")})
        if paid > 0:
            bill_paid += paid
            receive(day, name_of(b), b.get("bill_no", ""), "Bill payment", mode, paid)
        if old > 0:
            old_dues += old
            receive(day, name_of(b), b.get("bill_no", ""), "Old due", mode, old)

    for p in _collections(shop):
        day = _day(p, "date")
        amount = _money(p.get("amount"))
        if in_period(day) and amount > 0:
            old_dues += amount
            receive(day, name_of(p), p.get("receipt_no", ""), "Old due", p.get("mode") or "cash", amount)
    collections.sort(key=lambda r: r["date"], reverse=True)

    last_bill = {}
    for b in all_bills:
        last_bill.setdefault(str(b.get("customer_id")), _day(b, "bill_date"))
    dues = [{"id": c["id"], "customer": c.get("name", ""), "phone": c.get("phone", ""),
             "last_bill": last_bill.get(key, ""), "due": float(_money(c.get("due_amount")))}
            for key, c in customers.items() if _money(c.get("due_amount")) > 0]
    dues.sort(key=lambda r: r["due"], reverse=True)

    orders, status_counts = [], {}
    for row in records.filter(record_type="order").order_by("-created_at", "-id"):
        o = dict(row.data or {}, created_at=row.created_at.isoformat())
        day = _day(o, "order_date")
        if not in_period(day):
            continue
        status = o.get("status") or "pending"
        status_counts[status] = status_counts.get(status, 0) + 1
        orders.append({"id": row.id, "date": day, "work": o.get("work_name", ""), "customer": name_of(o),
                       "delivery": o.get("delivery_date") or "", "status": status,
                       "total": float(_money(o.get("total_amount"))),
                       "advance": float(_money(o.get("advance_paid")))})

    return Response({
        "summary": {
            "sales": float(total_sales), "bills": len(sales), "discount": float(discount),
            "collected": float(bill_paid + old_dues), "bill_paid": float(bill_paid), "old_dues": float(old_dues),
            "outstanding": sum(r["due"] for r in dues), "due_customers": len(dues),
        },
        "daily": [{"date": d, "sales": float(v[0]), "collected": float(v[1])} for d, v in sorted(daily.items())],
        "modes": {k: float(v) for k, v in modes.items()},
        "sales": sales, "collections": collections, "dues": dues,
        "orders": orders, "order_counts": status_counts,
    })


@api_view(["GET"])
@permission_classes([IsShopUser])
def shop_message_contacts(request):
    shop = request.user.shop_profile
    if not _allowed(shop, "module_messages"):
        return Response({"error": "Messages access is not enabled for your shop."}, status=403)
    rows = ShopWorkspaceRecord.objects.filter(shop=shop, record_type="customer").order_by("-created_at", "-id")
    return Response({"results": [{"id": r.id, "name": (r.data or {}).get("name", ""), "phone": (r.data or {}).get("phone", "")} for r in rows]})


@api_view(["GET"])
@permission_classes([IsShopUser])
def shop_sent_messages(request):
    """Private outbound WhatsApp notification history for the signed-in shop."""
    shop = request.user.shop_profile
    if not _allowed(shop, "module_messages"):
        return Response({"error": "Messages access is not enabled for your shop."}, status=403)
    rows = ShopWorkspaceRecord.objects.filter(
        shop=shop, record_type="message"
    ).order_by("-created_at", "-id")[:100]
    return Response({"results": [
        dict(r.data or {}, id=r.id, created_at=r.created_at.isoformat())
        for r in rows
    ]})
