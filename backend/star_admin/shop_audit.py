"""Writes ShopAuditLog: every successful change made in the Shop Portal, sign in / out and failed sign-ins."""
import json
import logging

from .activity import client_ip
from .models import Shop, ShopAuditLog, ShopStaff
from .shop_portal_api import _shop_of

logger = logging.getLogger(__name__)

LOGIN, LOGOUT = "/api/shop/auth/login/", "/api/shop/auth/logout/"
VERBS = {"POST": "Created / submitted", "PUT": "Updated", "PATCH": "Updated", "DELETE": "Deleted"}
SKIP = ("price", "visiting-card-price", "invitation-price", "ws-ticket", "push", "notifications", "auth")


def describe(method, path):
    parts = [p for p in path.split("/")[3:] if p and p not in ("workspace", "workspace-api")]
    number = next((p for p in parts if p.isdigit()), "")
    words = " ".join(p.replace("-", " ") for p in parts if not p.isdigit())
    return f"{VERBS[method]}: {words}{f' #{number}' if number else ''}"[:200]


class ShopAuditMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        if request.method not in VERBS or not path.startswith("/api/shop/"):
            return self.get_response(request)
        typed = ""
        if path == LOGIN:
            try:
                data = json.loads(request.body) if request.content_type == "application/json" else request.POST
                typed = str(data.get("username") or "").strip()
            except Exception:
                pass
        before = request.user  # logout replaces request.user, so keep who it was
        before_shop = _shop_of(before) if path == LOGOUT else None
        response = self.get_response(request)
        try:
            self.record(request, response.status_code, path, typed, before, before_shop)
        except Exception:
            logger.exception("shop audit failed")  # never break the real request
        return response

    def record(self, request, status, path, typed, before, before_shop):
        ok = 200 <= status < 300
        user, shop, action = request.user, None, ""
        if path == LOGOUT:
            user, shop, action = before, before_shop, "Signed out"
        elif path == LOGIN and not ok:
            owner = Shop.objects.filter(user__username__iexact=typed).first()
            member = None if owner else ShopStaff.objects.filter(user__username__iexact=typed).first()
            shop = owner or (member and member.shop)
            if shop:
                ShopAuditLog.objects.create(shop=shop, username=typed[:150], role="staff" if member else "owner",
                                            action="Failed sign-in", ip_address=client_ip(request))
            return
        elif ok:
            parts = path.split("/")
            if path != LOGIN and parts[3] in SKIP:
                return
            shop = _shop_of(user)
            action = "Signed in" if path == LOGIN else describe(request.method, path)
        if shop and action:
            ShopAuditLog.objects.create(
                shop=shop, username=user.username, action=action, ip_address=client_ip(request),
                role="staff" if getattr(shop, "staff_member", None) else "owner")
