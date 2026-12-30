"""Vendor password setup: the admin never types a vendor's password.

    POST /api/settings/vendors/<id>/send-setup/           (superuser) e-mail a new setup / reset link
    GET  /api/vendor/auth/setup-password/<uid>/<token>/   is the link still good?
    POST /api/vendor/auth/setup-password/                 {uid, token, password, confirm_password}

The link works once (the token depends on the password hash) and expires after PASSWORD_RESET_TIMEOUT.
"""
import logging

from django.conf import settings as django_settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .api_views import MIN_PASSWORD_LEN, IsSuperuser
from .models import LoginAttempt
from .shops_api import _email_configured
from .vendor_models import Vendor
from .vendor_recovery_api import MAX_PASSWORD_LEN, _eligible_vendor, _from_email

logger = logging.getLogger(__name__)
BAD_LINK = "This link has expired or was already used. Ask Cinta Print to send a new one."


def _portal_url():
    url = (getattr(django_settings, "VENDOR_PORTAL_URL", "") or "").strip().rstrip("/")
    if not url and django_settings.DEBUG:
        url = "http://localhost:5175"  # vendor portal dev server
    return url


def send_setup_email(vendor):
    """-> {"sent": bool, "to": str, "error": str|None}.  Never raises."""
    result = {"sent": False, "to": vendor.email, "error": None}
    base = _portal_url()
    if not base:
        result["error"] = "VENDOR_PORTAL_URL is not set on the server."
        return result
    if not _email_configured():
        result["error"] = "E-mail delivery is not configured on the server."
        return result
    user = vendor.user
    link = f"{base}/set-password/{urlsafe_base64_encode(force_bytes(user.pk))}/{default_token_generator.make_token(user)}"
    days = max(1, django_settings.PASSWORD_RESET_TIMEOUT // 86400)
    try:
        send_mail(
            "Set up your Vendor Portal account",
            f"Hello {vendor.owner_name},\n\n"
            f"A Vendor Portal account is ready for {vendor.name}.\n"
            f"Your User ID: {user.username}\n\n"
            f"Set your password using this secure link:\n{link}\n\n"
            f"The link works once and expires in {days} day(s).\n"
            f"After that, sign in at {base} with your User ID and password.",
            _from_email(), [vendor.email], fail_silently=False,
        )
    except Exception:  # noqa: BLE001
        logger.exception("Could not send the vendor setup email")
        result["error"] = "The e-mail could not be sent. Check the server's e-mail settings."
        return result
    result["sent"] = True
    return result


def _vendor_from_link(uid, token):
    try:
        pk = int(force_str(urlsafe_base64_decode(uid)))
    except (TypeError, ValueError, OverflowError):
        return None
    vendor = _eligible_vendor(user_id=pk)
    if vendor is None or not default_token_generator.check_token(vendor.user, token):
        return None
    return vendor


@api_view(["POST"])
@permission_classes([IsSuperuser])
def vendor_send_setup(request, pk):
    vendor = Vendor.objects.select_related("user").filter(pk=pk).first()
    if vendor is None:
        return Response({"error": "Vendor not found."}, status=404)
    if not (vendor.user.is_active and vendor.portal_access):
        return Response({"error": "Activate the account and enable portal access first."}, status=400)
    result = send_setup_email(vendor)
    if not result["sent"]:
        return Response({"error": result["error"]}, status=503)
    return Response({"email": result})


@api_view(["GET"])
@permission_classes([AllowAny])
def vendor_setup_check(request, uid, token):
    vendor = _vendor_from_link(uid, token)
    if vendor is None:
        return Response({"valid": False})
    return Response({"valid": True, "vendor_name": vendor.name, "username": vendor.user.username})


@api_view(["POST"])
@permission_classes([AllowAny])
def vendor_setup_password(request):
    d = request.data
    vendor = _vendor_from_link(d.get("uid") or "", d.get("token") or "")
    if vendor is None:
        return Response({"error": BAD_LINK}, status=400)
    password = d.get("password") or ""
    if password != (d.get("confirm_password") or ""):
        return Response({"error": "Passwords do not match."}, status=400)
    if not MIN_PASSWORD_LEN <= len(password) <= MAX_PASSWORD_LEN:
        return Response({"error": f"Password must be {MIN_PASSWORD_LEN} to {MAX_PASSWORD_LEN} characters."}, status=400)
    user = vendor.user
    user.set_password(password)
    user.save(update_fields=["password"])
    LoginAttempt.objects.filter(email=f"vendor:u:{user.username.lower()}"[:250]).delete()
    return Response({"ok": True, "user_id": user.username})
