"""Reports > Shop Performance / Vendor Performance / Work Analysis (admin only).

    GET /api/reports/analysis/<kind>/?date_from=&date_to=&source=&shop=&vendor=
        kind = shops | vendors | work
        -> {period, filters, options, summary, results}
    GET /api/reports/analysis/<kind>/export/?file=xlsx|pdf&<same filters>
        -> the same rows as an Excel or PDF file

These are the three cards of the Reports landing page (reports_home_api.py) that used to be missing or
pointed at the wrong screen. They use the SAME filters and the SAME rules as the landing page, so the totals
here always tie to its KPI cards:

    orders in scope   orders PLACED inside the period that match source / shop / vendor (cancelled left out)
    Revenue           final price of the order (the estimate while no final price is set)
    Collected         revenue of the orders whose payment is confirmed
    Vendor cost       agreed vendor price of every live job (assigned .. completed) of those orders
    Order expenses    delivery / other costs typed in on the orders (Profit & Loss page)
    Gross profit      collected - vendor cost - order expenses      (shops)
                      revenue  - vendor cost                        (work analysis: it is about the work, not the payment)

shops     one row per shop that placed an order in the period
vendors   one row per vendor that has work on those orders (the vendor filter narrows it to one row)
work      one row per product / service name. An order is split over its lines in proportion to each line's
          estimate (equal split when no line has an estimate); a vendor job's price is split over the lines
          it holds the same way, so sales and cost add up to the order totals.

The URLs must stay ABOVE "reports/<kind>/" in api_urls.py. Kept in its own file so reports_api.py,
reports_home_api.py and dashboard_api.py do not change.
"""
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal

from django.db.models import Count, Max, Prefetch, Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from django.utils.timezone import localtime
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from . import reports_api
from .api_views import IsSuperuser
from .dashboard_api import ACTIVE_JOB, AMOUNT, _f
from .models import Shop, ShopOrderExpense
from .reports_api import _export_pdf, _export_xlsx, _s
from .reports_home_api import _filters, _orders
from .vendor_models import TAKEN_STATUSES, Vendor, VendorJob

ZERO = Decimal("0")
KINDS = ("shops", "vendors", "work")


def _pct(part, whole):
    """'23.5%' (text, for the Excel / PDF) - blank when there is nothing to divide by."""
    return f"{float(part) / float(whole) * 100:.1f}%" if whole else ""


def _ratio(part, whole):
    return round(float(part) / float(whole) * 100, 1) if whole else None


def _day(value):
    return localtime(value).date() if isinstance(value, datetime) else value


# ---------------------------------------------------------------- shops
def _shop_rows(qs):
    cost = {r["order__shop_id"]: r["t"] or ZERO for r in
            VendorJob.objects.filter(order__in=qs, status__in=TAKEN_STATUSES).order_by()
            .values("order__shop_id").annotate(t=Sum("vendor_price"))}
    spent = {r["order__shop_id"]: r["t"] or ZERO for r in
             ShopOrderExpense.objects.filter(order__in=qs).order_by()
             .values("order__shop_id").annotate(t=Sum("amount"))}
    rows = []
    for r in (qs.order_by().values("shop_id", "shop__name", "shop__phone")
              .annotate(orders=Count("id"), completed=Count("id", filter=Q(status="completed")),
                        revenue=Sum(AMOUNT),
                        collected=Sum(AMOUNT, filter=Q(payment_confirmed_at__isnull=False)),
                        last=Max("created_at"))):
        revenue, collected = r["revenue"] or ZERO, r["collected"] or ZERO
        vendor_cost = cost.get(r["shop_id"], ZERO)
        expenses = spent.get(r["shop_id"], ZERO)
        rows.append({"id": r["shop_id"], "name": r["shop__name"], "phone": r["shop__phone"],
                     "orders": r["orders"], "completed": r["completed"], "revenue": revenue,
                     "average": (revenue / r["orders"]) if r["orders"] else ZERO,
                     "collected": collected, "outstanding": revenue - collected,
                     "vendor_cost": vendor_cost, "order_expenses": expenses,
                     "gross_profit": collected - vendor_cost - expenses, "last_order": _day(r["last"])})
    rows.sort(key=lambda x: (x["revenue"], x["orders"]), reverse=True)
    return rows


def _shop_summary(rows):
    revenue = sum((r["revenue"] for r in rows), ZERO)
    collected = sum((r["collected"] for r in rows), ZERO)
    cost = sum((r["vendor_cost"] for r in rows), ZERO)
    expenses = sum((r["order_expenses"] for r in rows), ZERO)
    return {"shops": len(rows), "orders": sum(r["orders"] for r in rows), "revenue": revenue,
            "collected": collected, "outstanding": revenue - collected, "vendor_cost": cost,
            "order_expenses": expenses, "gross_profit": collected - cost - expenses,
            "top": {"name": rows[0]["name"], "revenue": rows[0]["revenue"]} if rows else None}


# --------------------------------------------------------------- vendors
def _vendor_rows(qs, vendor):
    today = timezone.localdate()
    jobs = VendorJob.objects.filter(order__in=qs)
    if vendor:
        jobs = jobs.filter(vendor_id=vendor)
    rows = []
    for r in (jobs.order_by().values("vendor_id", "vendor__name", "vendor__phone")
              .annotate(jobs=Count("id", filter=Q(status__in=TAKEN_STATUSES)),
                        completed=Count("id", filter=Q(status="completed")),
                        active=Count("id", filter=Q(status__in=ACTIVE_JOB)),
                        delayed=Count("id", filter=Q(status__in=ACTIVE_JOB, due_date__lt=today)),
                        rejected=Count("id", filter=Q(status="rejected")),
                        paid=Sum("vendor_price", filter=Q(status__in=TAKEN_STATUSES)),
                        last=Max("created_at"))):
        if not (r["jobs"] or r["rejected"]):          # only price requests so far - no work given out
            continue
        paid = r["paid"] or ZERO
        rows.append({"id": r["vendor_id"], "name": r["vendor__name"], "phone": r["vendor__phone"],
                     "jobs": r["jobs"], "completed": r["completed"], "active": r["active"],
                     "delayed": r["delayed"], "rejected": r["rejected"],
                     "completion_rate": _ratio(r["completed"], r["jobs"]), "paid": paid,
                     "average": (paid / r["jobs"]) if r["jobs"] else ZERO, "last_job": _day(r["last"])})
    rows.sort(key=lambda x: (x["jobs"], x["paid"]), reverse=True)
    return rows


def _vendor_summary(rows):
    jobs = sum(r["jobs"] for r in rows)
    done = sum(r["completed"] for r in rows)
    return {"vendors": len(rows), "jobs": jobs, "completed": done, "active": sum(r["active"] for r in rows),
            "delayed": sum(r["delayed"] for r in rows), "rejected": sum(r["rejected"] for r in rows),
            "paid": sum((r["paid"] for r in rows), ZERO), "completion_rate": _ratio(done, jobs),
            "top": {"name": rows[0]["name"], "jobs": rows[0]["jobs"]} if rows else None}


# ------------------------------------------------------------------ work
def _split(amount, weights):
    """Share `amount` over the keys of `weights` in proportion to the weights (equally if they are all zero)."""
    total = sum(weights.values(), ZERO)
    if total > 0:
        return {k: amount * w / total for k, w in weights.items()}
    return {k: amount / len(weights) for k in weights} if weights else {}


def _work_rows(qs):
    live = Prefetch("vendor_jobs", queryset=VendorJob.objects.filter(status__in=TAKEN_STATUSES)
                    .prefetch_related("items"), to_attr="live_jobs")
    agg = defaultdict(lambda: {"qty": 0, "orders": set(), "sales": ZERO, "cost": ZERO})
    for o in qs.prefetch_related("items", live):
        items = list(o.items.all())
        if not items:
            continue
        name_of = {i.id: (i.service_name or "").strip() or "Other" for i in items}
        weight = {i.id: i.estimate or ZERO for i in items}
        amount = o.final_amount if o.final_amount is not None else o.total_amount
        for i in items:
            a = agg[name_of[i.id]]
            a["qty"] += i.qty or 0
            a["orders"].add(o.id)
        for item_id, part in _split(amount, weight).items():
            agg[name_of[item_id]]["sales"] += part
        for job in o.live_jobs:
            price = job.vendor_price or ZERO
            held = {i.id: weight.get(i.id, ZERO) for i in job.items.all() if i.id in name_of}
            for item_id, part in _split(price, held).items():
                agg[name_of[item_id]]["cost"] += part

    rows = []
    for name, a in agg.items():
        profit = a["sales"] - a["cost"]
        rows.append({"name": name, "qty": a["qty"], "orders": len(a["orders"]), "sales": a["sales"],
                     "cost": a["cost"], "profit": profit, "margin": _ratio(profit, a["sales"])})
    rows.sort(key=lambda x: (x["sales"], x["qty"]), reverse=True)
    return rows


def _work_summary(rows):
    sales = sum((r["sales"] for r in rows), ZERO)
    cost = sum((r["cost"] for r in rows), ZERO)
    best = max(rows, key=lambda r: r["profit"], default=None)
    return {"works": len(rows), "qty": sum(r["qty"] for r in rows), "sales": sales, "cost": cost,
            "profit": sales - cost, "margin": _ratio(sales - cost, sales),
            "top_sales": {"name": rows[0]["name"], "sales": rows[0]["sales"]} if rows else None,
            "top_profit": {"name": best["name"], "profit": best["profit"]} if best else None}


def _build(kind, qs, vendor):
    if kind == "shops":
        rows = _shop_rows(qs)
        return rows, _shop_summary(rows)
    if kind == "vendors":
        rows = _vendor_rows(qs, vendor)
        return rows, _vendor_summary(rows)
    rows = _work_rows(qs)
    return rows, _work_summary(rows)


# -------------------------------------------------------------- endpoints
def _plain(value):
    """Decimal -> float and date -> ISO text, so the rows go straight into JSON."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


@api_view(["GET"])
@permission_classes([IsSuperuser])
def analysis(request, kind):
    if kind not in KINDS:
        return Response({"detail": "Unknown report"}, status=404)
    start, end, source, shop, vendor = _filters(request.query_params)
    rows, summary = _build(kind, _orders(start, end, source, shop, vendor), vendor)
    return Response({
        "kind": kind,
        "period": {"from": start.isoformat(), "to": end.isoformat()},
        "filters": {"source": source, "shop": shop, "vendor": vendor},
        "options": {"shops": list(Shop.objects.order_by("name").values("id", "name")),
                    "vendors": list(Vendor.objects.order_by("name").values("id", "name"))},
        "summary": _plain(summary),
        "results": _plain(rows),
    })


# the Excel / PDF layouts, registered in the shared export table of reports_api.py
reports_api.EXPORT["analysis_shops"] = ("Shop Performance Report", [
    ("Shop", lambda r: _s(r["name"]), "text"), ("Phone", lambda r: _s(r["phone"]), "text"),
    ("Orders", lambda r: r["orders"], "int"), ("Completed", lambda r: r["completed"], "int"),
    ("Revenue", lambda r: r["revenue"], "money"), ("Collected", lambda r: r["collected"], "money"),
    ("Outstanding", lambda r: r["outstanding"], "money"), ("Vendor Cost", lambda r: r["vendor_cost"], "money"),
    ("Order Expenses", lambda r: r["order_expenses"], "money"),
    ("Gross Profit", lambda r: r["gross_profit"], "money"), ("Last Order", lambda r: r["last_order"], "date"),
])
reports_api.EXPORT["analysis_vendors"] = ("Vendor Performance Report", [
    ("Vendor", lambda r: _s(r["name"]), "text"), ("Phone", lambda r: _s(r["phone"]), "text"),
    ("Jobs", lambda r: r["jobs"], "int"), ("Completed", lambda r: r["completed"], "int"),
    ("Active", lambda r: r["active"], "int"), ("Delayed", lambda r: r["delayed"], "int"),
    ("Rejected", lambda r: r["rejected"], "int"),
    ("Completion Rate", lambda r: "" if r["completion_rate"] is None else f"{r['completion_rate']}%", "text"),
    ("Paid to Vendor", lambda r: r["paid"], "money"), ("Last Job", lambda r: r["last_job"], "date"),
])
reports_api.EXPORT["analysis_work"] = ("Work Analysis Report", [
    ("Work", lambda r: _s(r["name"]), "text"), ("Quantity", lambda r: r["qty"], "int"),
    ("Orders", lambda r: r["orders"], "int"), ("Sales", lambda r: r["sales"], "money"),
    ("Vendor Cost", lambda r: r["cost"], "money"), ("Profit", lambda r: r["profit"], "money"),
    ("Margin", lambda r: _pct(r["profit"], r["sales"]), "text"),
])


@api_view(["GET"])
@permission_classes([IsSuperuser])
def analysis_export(request, kind):
    if kind not in KINDS:
        return Response({"detail": "Unknown report"}, status=404)
    start, end, source, shop, vendor = _filters(request.query_params)
    rows, _summary = _build(kind, _orders(start, end, source, shop, vendor), vendor)

    fmt = "pdf" if request.query_params.get("file") == "pdf" else "xlsx"
    content, mime = (_export_pdf if fmt == "pdf" else _export_xlsx)(f"analysis_{kind}", rows, start, end)
    response = HttpResponse(content, content_type=mime)
    response["Content-Disposition"] = f'attachment; filename="{kind}-analysis-report-{start}-to-{end}.{fmt}"'
    return response
