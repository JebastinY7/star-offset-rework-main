"""Shop Portal > Settings: the owner's staff logins and audit log (IsShopUser blocks staff from these URLs).

    GET/POST     /api/shop/staff/
    PATCH/DELETE /api/shop/staff/<id>/
    GET          /api/shop/audit/?q=&date_from=&date_to=&role=&kind=&page=&page_size=
"""
from datetime import date

from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.utils.timezone import localtime
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .api_views import MIN_PASSWORD_LEN
from .models import STAFF_MODULES, ShopAuditLog, ShopStaff
from .shop_portal_api import IsShopUser


# "activity" filter of the audit log -> how the action text starts (see shop_audit.py)
AUDIT_KINDS = {"signin": "Signed", "failed": "Failed", "created": "Created",
               "updated": "Updated", "deleted": "Deleted"}


def _bad(message, status=400):
    return Response({"error": message}, status=status)


def _row(m):
    return {"id": m.id, "name": m.name, "phone": m.phone, "username": m.user.username,
            "is_active": m.user.is_active, "permissions": m.permissions}


def _save(shop, d, member=None):
    name = str(d.get("name", member.name if member else "")).strip()[:100]
    phone = str(d.get("phone", member.phone if member else "")).strip()
    password = str(d.get("password") or "")
    username = member.user.username if member else str(d.get("username") or "").strip()
    if not name:
        return _bad("Enter the staff member's name.")
    if phone and not (phone.isdigit() and len(phone) == 10):
        return _bad("Mobile number must be 10 digits.")
    if not member:
        if not username or len(username) > 150 or " " in username:
            return _bad("Enter a User ID without spaces.")
        if User.objects.filter(username__iexact=username).exists():
            return _bad("This User ID is already taken.")
    if (not member or password) and len(password) < MIN_PASSWORD_LEN:
        return _bad(f"Password must be at least {MIN_PASSWORD_LEN} characters.")
    wanted = d.get("permissions", member.permissions if member else [])
    wanted = wanted if isinstance(wanted, list) else []

    with transaction.atomic():
        user = member.user if member else User(username=username)
        if "is_active" in d:
            user.is_active = d["is_active"] in (True, "true")
        if password:
            user.set_password(password)  # also signs that staff member out everywhere
        user.save()
        member = member or ShopStaff(shop=shop, user=user)
        member.name, member.phone = name, phone
        member.permissions = [k for k in STAFF_MODULES if k in wanted and getattr(shop, f"module_{k}")]
        member.save()
    return Response(_row(member))


@api_view(["GET", "POST"])
@permission_classes([IsShopUser])
def staff_list(request):
    shop = request.user.shop_profile
    if not shop.module_staff:
        return _bad("Staff management is not enabled for your shop.", 403)
    if request.method == "POST":
        return _save(shop, request.data)
    return Response({"results": [_row(m) for m in shop.staff_members.select_related("user")]})


@api_view(["PATCH", "DELETE"])
@permission_classes([IsShopUser])
def staff_detail(request, pk):
    shop = request.user.shop_profile
    if not shop.module_staff:
        return _bad("Staff management is not enabled for your shop.", 403)
    member = ShopStaff.objects.select_related("user").filter(shop=shop, pk=pk).first()
    if not member:
        return _bad("Staff member not found.", 404)
    if request.method == "DELETE":
        member.delete()
        return Response({"ok": True})
    return _save(shop, request.data, member)


@api_view(["GET"])
@permission_classes([IsShopUser])
def audit_log(request):
    shop = request.user.shop_profile
    if not shop.module_staff:
        return _bad("The audit log is not enabled for your shop.", 403)
    p = request.query_params
    rows = ShopAuditLog.objects.filter(shop=shop)
    q = (p.get("q") or "").strip()
    if q:
        rows = rows.filter(Q(username__icontains=q) | Q(action__icontains=q))
    for key, lookup in (("date_from", "created_at__date__gte"), ("date_to", "created_at__date__lte")):
        try:
            rows = rows.filter(**{lookup: date.fromisoformat(p.get(key) or "")})
        except ValueError:
            pass
    if p.get("role") in ("owner", "staff"):
        rows = rows.filter(role=p["role"])
    if p.get("kind") in AUDIT_KINDS:
        rows = rows.filter(action__startswith=AUDIT_KINDS[p["kind"]])
    try:
        size = min(max(int(p.get("page_size") or 20), 1), 500)
    except ValueError:
        size = 20
    page = Paginator(rows, size).get_page(p.get("page"))
    return Response({
        "page": page.number, "pages": page.paginator.num_pages, "total": page.paginator.count,
        "results": [{"id": r.id, "username": r.username, "role": r.role, "action": r.action,
                     "ip_address": r.ip_address, "created_at": localtime(r.created_at).isoformat()} for r in page],
    })