"""Reports landing page API (admin only) - business performance of shop orders and vendor work.

    GET /api/reports/home/?date_from=&date_to=&source=&shop=&vendor=
        -> filter options, KPI summary, order distribution, revenue trend and the latest orders
    GET /api/reports/home/export/?file=xlsx|pdf&<same filters>
        -> EVERY order matching the filters (not just the latest few) as an Excel or PDF file

Filters (all optional)
    date_from / date_to   orders PLACED inside the period (default: this month)
    source                shop = partner shops | customer = direct customers (not live yet, always empty)
    shop                  one shop id
    vendor                one vendor id -> only the orders that vendor has live work on

How the numbers are defined (same rules as the Dashboard, so the two pages always agree)
    Cancelled orders are left out of every number below (the distribution shows how many were cancelled).
    Revenue       final price of the order (the estimate while no final price is set)
    Collections   revenue of the orders whose payment is confirmed (an order is paid in full, so
                  Collected = amount and Balance = 0, or Collected = 0 and Balance = amount)
    Vendor cost   agreed vendor price of every live job (assigned .. completed) of those orders
    Order expenses  delivery / other costs typed in on those orders (Profit & Loss page)
    Gross profit  collections - vendor cost - order expenses

The two URLs must stay ABOVE "reports/<kind>/" in api_urls.py.
Needs dashboard_api.py (shares its helpers). Kept in its own file so reports_api.py does not change.
"""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.utils.timezone import localtime
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from . import reports_api
from .api_views import IsSuperuser
from .dashboard_api import AMOUNT, _f, _items_text, _stage
from .models import Shop, ShopOrder, ShopOrderExpense
from .reports_api import DAILY_CHART_MAX_DAYS, _export_pdf, _export_xlsx, _period, _s
from .vendor_models import TAKEN_STATUSES, Vendor, VendorJob, annotate_assign, assign_prefetch, assign_row

ZERO = Decimal("0")
RECENT_LIMIT = 8
STAGES = ("received", "assigned", "in_production", "ready", "completed")
STAGE_LABEL = {"received": "Unassigned", "assigned": "Assigned", "in_production": "In Production",
               "ready": "Ready", "completed": "Completed"}


# ---------------------------------------------------------------- filters
def _id(value):
    value = (value or "").strip()
    return int(value) if value.isdigit() else None


def _filters(p):
    start, end = _period(p)
    source = p.get("source") if p.get("source") in ("shop", "customer") else ""
    return start, end, source, _id(p.get("shop")), _id(p.get("vendor"))


def _orders(start, end, source, shop, vendor, cancelled=False):
    """ShopOrder rows placed in the period that match the filters (cancelled ones only if asked for)."""
    qs = ShopOrder.objects.filter(created_at__date__range=(start, end))
    if source == "customer":          # direct customers are not an order source yet
        qs = qs.none()
    if shop:
        qs = qs.filter(shop_id=shop)
    if vendor:
        live = VendorJob.objects.filter(vendor_id=vendor, order__isnull=False, status__in=TAKEN_STATUSES)
        qs = qs.filter(id__in=live.values("order_id"))
    return qs.filter(status="cancelled") if cancelled else qs.exclude(status="cancelled")


def _paid(o):
    return o.payment_confirmed_at is not None


def _row(o):
    """One order as the Recent Order Report / the export shows it."""
    a = assign_row(o)
    amount = o.final_amount if o.final_amount is not None else o.total_amount
    collected = amount if _paid(o) else ZERO
    stage = _stage(o.status, a["assigned"])
    return {
        "id": o.id, "order_no": o.order_no, "shop_name": o.shop.name, "work": _items_text(o),
        "date": localtime(o.created_at).date(), "vendors": a["vendors"],
        "amount": amount, "collected": collected, "balance": amount - collected,
        "stage": stage, "status_label": STAGE_LABEL.get(stage, o.get_status_display()),
        "assign_state": a["state"],
    }


def _list(qs):
    return qs.select_related("shop").prefetch_related("items", assign_prefetch()).order_by("-created_at", "-id")


# ---------------------------------------------------------------- pieces of the overview
def _summary(qs):
    revenue = qs.aggregate(t=Sum(AMOUNT))["t"] or ZERO
    collected = qs.filter(payment_confirmed_at__isnull=False).aggregate(t=Sum(AMOUNT))["t"] or ZERO
    cost = (VendorJob.objects.filter(order__in=qs, status__in=TAKEN_STATUSES)
            .aggregate(t=Sum("vendor_price"))["t"] or ZERO)
    expenses = ShopOrderExpense.objects.filter(order__in=qs).aggregate(t=Sum("amount"))["t"] or ZERO
    return {"revenue": _f(revenue), "orders": qs.count(), "collections": _f(collected),
            "outstanding": _f(revenue - collected), "vendor_cost": _f(cost), "order_expenses": _f(expenses),
            "gross_profit": _f(collected - cost - expenses),
            "shops": qs.values("shop").distinct().count()}


def _distribution(qs):
    out = {k: 0 for k in STAGES}
    for status, n_taken in annotate_assign(qs).values_list("status", "n_taken"):
        stage = _stage(status, n_taken)
        if stage:
            out[stage] += 1
    return out


def _trend(qs, start, end):
    """Revenue and collections per day (periods up to ~2 months) or per month (longer periods)."""
    by_day = defaultdict(lambda: [ZERO, ZERO, 0])   # revenue, collected, orders
    rows = (qs.annotate(day=TruncDate("created_at")).order_by().values("day")
            .annotate(rev=Sum(AMOUNT), col=Sum(AMOUNT, filter=Q(payment_confirmed_at__isnull=False)), n=Count("id")))
    for r in rows:
        by_day[r["day"]] = [r["rev"] or ZERO, r["col"] or ZERO, r["n"]]

    daily = (end - start).days < DAILY_CHART_MAX_DAYS
    buckets = {}
    day = start
    while day <= end:
        key = day if daily else day.replace(day=1)
        b = buckets.setdefault(key, [ZERO, ZERO, 0])
        got = by_day.get(day)
        if got:
            b[0] += got[0]; b[1] += got[1]; b[2] += got[2]
        day += timedelta(days=1)
    return {"mode": "day" if daily else "month",
            "points": [{"date": k.isoformat(), "label": k.strftime("%d %b") if daily else k.strftime("%b %Y"),
                        "revenue": _f(v[0]), "collected": _f(v[1]), "orders": v[2]}
                       for k, v in sorted(buckets.items())]}


# ---------------------------------------------------------------- endpoints
@api_view(["GET"])
@permission_classes([IsSuperuser])
def reports_home(request):
    p = request.query_params
    start, end, source, shop, vendor = _filters(p)
    qs = _orders(start, end, source, shop, vendor)

    recent = []
    for o in _list(qs)[:RECENT_LIMIT]:
        r = _row(o)
        recent.append({**r, "date": r["date"].isoformat(), "amount": _f(r["amount"]),
                       "collected": _f(r["collected"]), "balance": _f(r["balance"])})

    distribution = _distribution(qs)
    distribution["cancelled"] = _orders(start, end, source, shop, vendor, cancelled=True).count()

    return Response({
        "period": {"from": start.isoformat(), "to": end.isoformat()},
        "filters": {"source": source, "shop": shop, "vendor": vendor},
        "options": {"shops": list(Shop.objects.order_by("name").values("id", "name")),
                    "vendors": list(Vendor.objects.order_by("name").values("id", "name"))},
        "summary": _summary(qs),
        "distribution": distribution,
        "trend": _trend(qs, start, end),
        "recent": recent,
        "recent_total": qs.count(),
    })


# the Excel / PDF layout, registered in the shared export table of reports_api.py
reports_api.EXPORT["shop_orders"] = ("Shop Orders Report", [
    ("Order No", lambda r: r["order_no"], "text"),
    ("Date", lambda r: r["date"], "date"),
    ("Shop", lambda r: _s(r["shop_name"]), "text"),
    ("Work", lambda r: _s(r["work"]), "text"),
    ("Vendor", lambda r: _s(", ".join(r["vendors"])), "text"),
    ("Amount", lambda r: r["amount"], "money"),
    ("Collected", lambda r: r["collected"], "money"),
    ("Balance", lambda r: r["balance"], "money"),
    ("Status", lambda r: r["status_label"], "text"),
])


@api_view(["GET"])
@permission_classes([IsSuperuser])
def reports_home_export(request):
    start, end, source, shop, vendor = _filters(request.query_params)
    rows = [_row(o) for o in _list(_orders(start, end, source, shop, vendor))]

    fmt = "pdf" if request.query_params.get("file") == "pdf" else "xlsx"
    content, mime = (_export_pdf if fmt == "pdf" else _export_xlsx)("shop_orders", rows, start, end)
    response = HttpResponse(content, content_type=mime)
    response["Content-Disposition"] = f'attachment; filename="shop-orders-report-{start}-to-{end}.{fmt}"'
    return response