"""Customers page directory (staff + admin) - READ ONLY.

    GET /api/directory/shops/?q=&status=active|inactive&account=enabled|disabled&page=&page_size=
        -> {results, count, page, pages, page_size, stats}
    GET /api/directory/vendors/?q=&status=active|inactive
        -> {results, stats}

The Customers page is open to staff, but the Settings APIs behind its Shops / Vendors tabs (settings_shops,
settings_vendors) are superuser-only because they also create and edit accounts - so staff got a 403 there.
These two endpoints list the same people with CONTACT details only (no notes, GST number, address, portal modules
or password state) and cannot change anything. Creating / editing stays in Settings (admin only).

Kept in its own file so shops_api.py / vendors_admin_api.py do not change (same pattern as dashboard_api.py).
"""
from django.core.paginator import Paginator
from django.db.models import Count, Max, Q
from django.utils import timezone
from django.utils.timezone import localtime
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .models import Shop
from .shop_orders_admin_api import IsStaffOrAdmin
from .shops_api import SHOP_TYPE_LABEL
from .vendor_models import Vendor, VendorJob

ACTIVE_JOB = ["assigned", "accepted", "in_progress", "ready"]   # vendor job still being worked on
DEFAULT_PAGE_SIZE = 10


def _shop_row(s):
    last = s.last_order
    return {
        "id": s.id, "name": s.name, "owner_name": s.owner_name, "phone": s.phone, "email": s.email,
        "username": s.user.username, "shop_type_label": SHOP_TYPE_LABEL.get(s.shop_type, ""),
        "portal_access": s.portal_access, "is_active": s.user.is_active,
        "orders": s.order_count, "last_order": localtime(last).date().isoformat() if last else None,
    }


def _vendor_row(v):
    return {
        "id": v.id, "name": v.name, "owner_name": v.owner_name, "phone": v.phone, "email": v.email,
        "username": v.user.username, "works": v.works or [], "portal_access": v.portal_access,
        "is_active": v.user.is_active, "open_jobs": v.open_jobs,
    }


@api_view(["GET"])
@permission_classes([IsStaffOrAdmin])
def directory_shops(request):
    p = request.query_params
    everyone = Shop.objects.all()
    month_start = timezone.localtime().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    total = everyone.count()
    active = everyone.filter(user__is_active=True).count()
    stats = {"total": total, "active": active, "inactive": total - active,
             "new_this_month": everyone.filter(created_at__gte=month_start).count()}

    qs = (Shop.objects.select_related("user")
          .annotate(order_count=Count("orders"), last_order=Max("orders__created_at"))
          .order_by("name", "id"))
    q = (p.get("q") or "").strip()[:100]
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(owner_name__icontains=q) | Q(phone__icontains=q)
                       | Q(email__icontains=q) | Q(user__username__icontains=q))
    if p.get("status") in ("active", "inactive"):
        qs = qs.filter(user__is_active=(p.get("status") == "active"))
    if p.get("account") in ("enabled", "disabled"):
        qs = qs.filter(portal_access=(p.get("account") == "enabled"))

    try:
        size = min(max(int(p.get("page_size") or DEFAULT_PAGE_SIZE), 1), 100)
        number = int(p.get("page") or 1)
    except ValueError:
        size, number = DEFAULT_PAGE_SIZE, 1
    paginator = Paginator(qs, size)
    page = paginator.get_page(number)
    return Response({"results": [_shop_row(s) for s in page.object_list], "count": paginator.count,
                     "page": page.number, "pages": paginator.num_pages, "page_size": size, "stats": stats})


@api_view(["GET"])
@permission_classes([IsStaffOrAdmin])
def directory_vendors(request):
    p = request.query_params
    everyone = Vendor.objects.all()
    total = everyone.count()
    active = everyone.filter(user__is_active=True).count()
    stats = {"total": total, "active": active, "inactive": total - active,
             "open_jobs": VendorJob.objects.filter(status__in=ACTIVE_JOB).count()}

    qs = (Vendor.objects.select_related("user")
          .annotate(open_jobs=Count("jobs", filter=Q(jobs__status__in=ACTIVE_JOB), distinct=True))
          .order_by("name", "id"))
    q = (p.get("q") or "").strip()[:100]
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(owner_name__icontains=q) | Q(phone__icontains=q)
                       | Q(email__icontains=q) | Q(user__username__icontains=q))
    if p.get("status") in ("active", "inactive"):
        qs = qs.filter(user__is_active=(p.get("status") == "active"))
    return Response({"results": [_vendor_row(v) for v in qs], "stats": stats})