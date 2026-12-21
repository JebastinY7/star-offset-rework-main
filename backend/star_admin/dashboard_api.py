"""Dashboard API (staff + admin) - the Cinta Print business overview.

    GET /api/dashboard/overview/?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD

Cinta Print's job today: receive orders from partner SHOPS and give the work to VENDORS
(direct customers will be added as a second order source later).

How the numbers are defined
    Period cards      orders PLACED inside the selected period (cancelled orders are left out):
                      total orders, completed, revenue, collected, outstanding, vendor cost, pipeline, sources.
    Live cards        what needs doing RIGHT NOW, whatever the period: unassigned, in production,
                      delayed, ready for delivery, urgent list.
    Revenue           final price of the order (the estimate while no final price is set)
    Collected         revenue of orders whose payment has been confirmed
    Outstanding       revenue of orders whose payment is not confirmed yet
    Vendor cost       agreed vendor price of the live jobs (assigned .. completed) of those orders
    Order expenses    delivery / other costs typed in on those orders (Profit & Loss page)
    Gross profit      collected - vendor cost - order expenses
    Money cards (revenue / collected / outstanding / vendor cost / profit) are for admins only;
    for staff the "finance" part of the response is null.
    Actions           what is waiting for a person, whatever the period: new orders to review, orders awaiting
                      payment confirmation and (admin only) special price enquiries still to be answered.
                      "price_enquiries" is null for staff because that screen is admin-only.

Kept in its own file so api_views.py does not change (same pattern as reports_api.py).
The old /api/dashboard/ endpoint is left untouched.
"""
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.timezone import localtime
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .models import ShopOrder, ShopOrderExpense, ShopWalletTransaction, SpecialPriceEnquiry
from .reports_api import _period
from .shop_orders_admin_api import IsStaffOrAdmin
from .vendor_models import (TAKEN_STATUSES, Vendor, VendorJob, annotate_assign, assign_prefetch, assign_row,
                            jobs_queryset)

ZERO = Decimal("0")
CLOSED = ["completed", "cancelled"]                       # an order in one of these is finished
ACTIVE_JOB = ["assigned", "accepted", "in_progress", "ready"]   # vendor job still being worked on
AMOUNT = Coalesce("final_amount", "total_amount")


# ---------------------------------------------------------------- helpers
def _f(value):
    return float(value if value is not None else ZERO)


def _inr(value):
    """12345678 -> ₹1,23,45,678 (Indian digit grouping)."""
    n = int(round(float(value or 0)))
    s = str(abs(n))
    if len(s) > 3:
        head, tail, parts = s[:-3], s[-3:], []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    return ("-" if n < 0 else "") + "₹" + s


def _items_text(order):
    names = []
    for i in order.items.all():
        if i.service_name not in names:
            names.append(i.service_name)
    return ", ".join(names[:2]) + (f" +{len(names) - 2} more" if len(names) > 2 else "")


def _stage(status, n_taken):
    """The ONE pipeline stage an order is in: received (nothing given to a vendor yet) -> assigned
    -> in_production -> ready -> completed.  Cancelled orders have no stage."""
    if status == "cancelled":
        return None
    if status in ("completed", "ready", "in_production"):
        return status
    return "assigned" if n_taken else "received"


def _recent_orders(limit=6):
    qs = (ShopOrder.objects.select_related("shop")
          .prefetch_related("items", assign_prefetch()).order_by("-created_at", "-id")[:limit])
    rows = []
    for o in qs:
        a = assign_row(o)
        amount = o.final_amount if o.final_amount is not None else o.total_amount
        rows.append({
            "id": o.id, "order_no": o.order_no, "shop_name": o.shop.name, "work": _items_text(o),
            "date": localtime(o.created_at).date().isoformat(), "amount": _f(amount),
            "status": o.status, "status_label": o.get_status_display(),
            "stage": _stage(o.status, a["assigned"]), "assign_state": a["state"],
        })
    return rows


def _urgent(today, limit=6):
    """Open shop orders past (or on) their delivery date + vendor jobs past (or on) their due date."""
    rows = []
    open_orders = (ShopOrder.objects.exclude(status__in=CLOSED).filter(delivery_date__lte=today)
                   .select_related("shop").prefetch_related("items").order_by("delivery_date", "id"))
    order_total = open_orders.count()
    for o in open_orders[:limit]:
        rows.append({"type": "order", "id": o.id, "ref": o.order_no, "party": o.shop.name, "work": _items_text(o),
                     "days_over": (today - o.delivery_date).days})

    late_jobs = VendorJob.objects.filter(status__in=ACTIVE_JOB, due_date__lte=today)
    job_total = late_jobs.count()
    ids = list(late_jobs.order_by("due_date", "id").values_list("id", flat=True)[:limit])
    for j in jobs_queryset(VendorJob.objects.filter(id__in=ids)):
        lines = j.lines()
        work = (lines[0]["service_name"] + (f" +{len(lines) - 1} more" if len(lines) > 1 else "")) if lines else ""
        rows.append({"type": "job", "id": j.id, "ref": j.job_no, "party": j.vendor.name,
                     "work": f"{work} ({j.party_name})" if work else j.party_name,
                     "days_over": (today - j.due_date).days})

    rows.sort(key=lambda r: (-r["days_over"], r["type"], r["id"]))
    return {"count": order_total + job_total, "rows": rows[:limit]}


def _activity(limit=8):
    """Latest things that happened, merged from new orders / vendor assignments / finished work / payments."""
    ev = []
    for o in ShopOrder.objects.select_related("shop").order_by("-created_at")[:6]:
        ev.append((o.created_at, "order", f"New order {o.order_no} from {o.shop.name}"))
    live = VendorJob.objects.select_related("vendor")
    for j in live.filter(status__in=TAKEN_STATUSES).order_by("-created_at")[:6]:
        ev.append((j.created_at, "vendor", f"{j.job_no} assigned to {j.vendor.name}"))
    for j in live.filter(status="completed").order_by("-updated_at")[:6]:
        ev.append((j.updated_at, "done", f"{j.job_no} completed by {j.vendor.name}"))
    pays = (ShopWalletTransaction.objects.select_related("wallet__shop")
            .filter(kind="credit", status="completed", completed_at__isnull=False).order_by("-completed_at")[:6])
    for t in pays:
        ev.append((t.completed_at, "payment", f"Payment {_inr(t.amount)} received from {t.wallet.shop.name}"))
    ev.sort(key=lambda e: e[0], reverse=True)
    return [{"kind": k, "text": text, "at": localtime(at).isoformat()} for at, k, text in ev[:limit]]


# ---------------------------------------------------------------- endpoint
@api_view(["GET"])
@permission_classes([IsStaffOrAdmin])
def dashboard_overview(request):
    today = timezone.localdate()
    start, end = _period(request.query_params)
    is_admin = bool(request.user.is_superuser)

    everything = ShopOrder.objects.all()
    in_period = everything.filter(created_at__date__range=(start, end)).exclude(status="cancelled")
    open_orders = everything.exclude(status__in=CLOSED)

    # ---- live cards (not tied to the period)
    open_assign = annotate_assign(open_orders)
    unassigned = open_assign.filter(n_taken=0).count()
    # some lines given to a vendor, some still free
    partly = sum(1 for n_items, n_taken in open_assign.values_list("n_items", "n_taken") if 0 < n_taken < n_items)

    stats = {
        "total_orders": in_period.count(),
        "completed": in_period.filter(status="completed").count(),
        "unassigned": unassigned,
        "partly_assigned": partly,
        "in_production": everything.filter(status="in_production").count(),
        "ready": everything.filter(status="ready").count(),
        "delayed": open_orders.filter(delivery_date__lt=today).count(),
    }

    # ---- pipeline of the orders placed in the period
    pipeline = {"received": 0, "assigned": 0, "in_production": 0, "ready": 0, "completed": 0}
    for status, n_taken in annotate_assign(in_period).values_list("status", "n_taken"):
        stage = _stage(status, n_taken)
        if stage:
            pipeline[stage] += 1

    # ---- order sources (direct customers come later)
    sources = {"shop_orders": stats["total_orders"],
               "shops": in_period.values("shop").distinct().count()}

    # ---- vendors
    vendor_rows = (Vendor.objects
                   .annotate(active=Count("jobs", filter=Q(jobs__status__in=ACTIVE_JOB), distinct=True),
                             done=Count("jobs", filter=Q(jobs__status="completed",
                                                         jobs__updated_at__date__range=(start, end)), distinct=True))
                   .order_by("-active", "-done", "name")[:5])
    vendors = {
        "rows": [{"id": v.id, "name": v.name, "active": v.active, "completed": v.done} for v in vendor_rows],
        "total": Vendor.objects.count(),
        "quotes_waiting": VendorJob.objects.filter(status="quoted").count(),   # vendor sent a price, you decide
    }

    # ---- things waiting for a person (not tied to the period)
    actions = {
        "new_orders": everything.filter(status="submitted").count(),            # to review / send the payment request
        "awaiting_payment": everything.filter(status="awaiting_payment").count(),  # shop has to pay, admin confirms
        "price_enquiries": (SpecialPriceEnquiry.objects.filter(status__in=["pending", "review"]).count()
                            if is_admin else None),
    }

    # ---- money (admin only)
    finance = None
    if is_admin:
        revenue = in_period.aggregate(t=Sum(AMOUNT))["t"] or ZERO
        collected = in_period.filter(payment_confirmed_at__isnull=False).aggregate(t=Sum(AMOUNT))["t"] or ZERO
        vendor_cost = (VendorJob.objects
                       .filter(order__in=in_period, status__in=TAKEN_STATUSES)
                       .aggregate(t=Sum("vendor_price"))["t"] or ZERO)
        order_expenses = (ShopOrderExpense.objects.filter(order__in=in_period)
                          .aggregate(t=Sum("amount"))["t"] or ZERO)
        finance = {"revenue": _f(revenue), "collected": _f(collected), "outstanding": _f(revenue - collected),
                   "vendor_cost": _f(vendor_cost), "order_expenses": _f(order_expenses),
                   "gross_profit": _f(collected - vendor_cost - order_expenses)}
        stats["revenue"], stats["outstanding"] = finance["revenue"], finance["outstanding"]

    return Response({
        "period": {"from": start.isoformat(), "to": end.isoformat()},
        "is_admin": is_admin,
        "stats": stats,
        "pipeline": pipeline,
        "sources": sources,
        "recent_orders": _recent_orders(),
        "vendors": vendors,
        "urgent": _urgent(today),
        "actions": actions,
        "finance": finance,
        "activity": _activity(),
    })