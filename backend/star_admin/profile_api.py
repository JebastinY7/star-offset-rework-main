"""My Profile API - any signed-in admin / manager / staff account edits their OWN details.

    GET   /api/auth/me/             -> {"user": {..., name, email, phone}}   (replaces api_views.me)
    GET   /api/profile/             -> {"profile": {...}}
    PATCH /api/profile/             {name?, email?, phone?}  -> {"profile": {...}}
    POST  /api/profile/password/    {current_password, new_password, confirm_password}

The User ID (username) is shown but never changed here. Name / email / mobile use the same
validation as Settings > Staff & Roles, so the two screens always agree.
"""
from django.contrib.auth import update_session_auth_hash
from django.db import IntegrityError, transaction
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from rest_framework.response import Response

from .api_views import ADMIN_MIN_PASSWORD_LEN, user_payload
from .models import StaffProfile
from .settings_api import EMAIL_NEEDED, _clean_email, _clean_name, _clean_phone, _split_name

MAX_PASSWORD_LEN = 128


def _full_name(user):
    return f"{user.first_name} {user.last_name}".strip()


def _phone(user):
    profile = StaffProfile.objects.filter(user=user).first()
    return profile.phone if profile else ""


def profile_payload(user):
    return {
        **user_payload(user),
        "name": _full_name(user),
        "email": user.email,
        "phone": _phone(user),
    }


@api_view(["GET"])
@permission_classes([AllowAny])
def me(request):
    if not request.user.is_authenticated:
        return Response({"user": None})
    return Response({"user": profile_payload(request.user)})


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated])
def profile(request):
    user = request.user
    if not (user.is_staff or user.is_superuser):
        return Response({"error": "Not allowed"}, status=403)

    if request.method == "PATCH":
        d = request.data
        try:
            if "name" in d:
                user.first_name, user.last_name = _split_name(_clean_name(d.get("name")))
            if "email" in d:
                user.email = _clean_email(d.get("email"), user.pk)
            if not user.email:
                raise ValueError(EMAIL_NEEDED)
            phone = _clean_phone(d.get("phone"), user.pk) if "phone" in d else None
        except ValueError as e:
            return Response({"error": str(e)}, status=400)

        try:
            with transaction.atomic():
                user.save(update_fields=["first_name", "last_name", "email"])
                if phone is not None:
                    p, _ = StaffProfile.objects.get_or_create(user=user)
                    p.phone = phone
                    p.save(update_fields=["phone"])
        except IntegrityError:
            return Response({"error": "Email or mobile number already exists"}, status=400)

    return Response({"profile": profile_payload(user)})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def profile_password(request):
    user = request.user
    d = request.data
    current = d.get("current_password") or ""
    new = d.get("new_password") or ""
    confirm = d.get("confirm_password") or ""
    if not user.check_password(current):
        return Response({"error": "Current password is incorrect"}, status=400)
    if new != confirm:
        return Response({"error": "Passwords do not match"}, status=400)
    if len(new) < ADMIN_MIN_PASSWORD_LEN:
        return Response({"error": f"Password must be at least {ADMIN_MIN_PASSWORD_LEN} characters"}, status=400)
    if len(new) > MAX_PASSWORD_LEN:
        return Response({"error": f"Password can be at most {MAX_PASSWORD_LEN} characters"}, status=400)
    try:
        validate_password(new, user=user)
    except ValidationError as exc:
        return Response({"error": " ".join(exc.messages)}, status=400)

    user.set_password(new)
    user.save()
    update_session_auth_hash(request, user)  # stay signed in
    return Response({"ok": True})
