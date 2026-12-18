"""Shop-private WhatsApp inbox and chat API.

The shop uses the existing Meta WhatsApp Business connection configured on this
installation. Conversations are stored separately from the Cinta Print admin inbox
and are always filtered by the authenticated shop.

Incoming customer messages and delivery statuses are saved by the webhook
(star_admin/views.py -> whatsapp_webhook, URL /webhook/).

    GET  /api/shop/messages/inbox/        one row per customer: ?q= ?filter=all|unread|needs_reply|replied
                                          ?from=YYYY-MM-DD ?to=YYYY-MM-DD ?page= ?page_size=  (+ stats)
    GET  /api/shop/messages/unread/       sidebar badge: conversations with unread customer messages
    GET  /api/shop/messages/chat/<phone>/ thread (+ ?after=<id> polling), marks read
    POST /api/shop/messages/chat/<phone>/ free-text reply (24-hour window)
    GET  /api/shop/messages/templates/    approved templates, prefilled for ?phone=
    POST /api/shop/messages/chat/<phone>/template/
"""
from datetime import datetime, time as dtime, timedelta

import requests
from django.core.files.base import ContentFile
from django.db.models import Count, Max, Q
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.decorators import api_view, permission_classes
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from .models import ShopWhatsappMessage, ShopWorkspaceRecord, Shop
from .notification_models import ShopNotification
from .shop_portal_api import IsShopUser
from .utils import TOKEN, PHONE_NUMBER_ID, download_whatsapp_media
from .wa_content import describe_message

MEDIA_TYPES = ("image", "document", "video", "audio", "sticker")
NO_ACCESS = {"error": "Messages access is not enabled for your shop."}


def _shop(request):
    return request.user.shop_profile


def _digits(value):
    return "".join(ch for ch in str(value or "") if ch.isdigit())


def _norm(phone):
    """Phone as WhatsApp reports it: country code + number (10-digit Indian numbers get 91)."""
    d = _digits(phone)
    return f"91{d}" if len(d) == 10 else d


def _thread(shop, phone):
    """Every message of one customer, whichever way the number was written (+91 / 91 / 10 digits)."""
    return ShopWhatsappMessage.objects.filter(shop=shop, phone__endswith=_digits(phone)[-10:])


def _body(m):
    """Stored text; for older incoming rows saved empty, rebuild it from the webhook payload."""
    if m.body or m.direction != "in" or (m.message_type or "text") in MEDIA_TYPES + ("text",):
        return m.body
    return describe_message(m.raw_payload or {"type": m.message_type})


def _payload(m):
    return {
        "id": m.id, "phone": m.phone, "customer_name": m.customer_name,
        "direction": m.direction, "message_type": m.message_type or "text",
        "body": _body(m), "media_url": m.media.url if m.media else "",
        "media_filename": m.media_filename, "media_mime_type": m.media_mime_type,
        "status": m.status, "is_read": m.is_read,
        "created_at": timezone.localtime(m.created_at).isoformat(),
    }


def _customer_names(shop):
    """{last 10 digits of phone: name} from the shop's own customer list (one query for the whole screen)."""
    names = {}
    for row in ShopWorkspaceRecord.objects.filter(shop=shop, record_type="customer").only("data"):
        data = row.data or {}
        tail = _digits(data.get("phone"))[-10:]
        if tail and data.get("name"):
            names.setdefault(tail, str(data["name"]))
    return names


def _customer_name(shop, phone, names=None):
    names = names if names is not None else _customer_names(shop)
    return names.get(_digits(phone)[-10:], "")


def _send(phone, payload):
    if not TOKEN or not PHONE_NUMBER_ID:
        return None, "WhatsApp API is not configured on the backend."
    try:
        resp = requests.post(
            f"https://graph.facebook.com/v25.0/{PHONE_NUMBER_ID}/messages",
            headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
            json={"messaging_product": "whatsapp", "to": _norm(phone), **payload},
            timeout=20,
        )
        result = resp.json()
    except (requests.RequestException, ValueError) as exc:
        return None, f"Could not reach WhatsApp: {exc}"
    if not result.get("messages"):
        return None, (result.get("error") or {}).get("message") or "Meta did not accept the message."
    return result, None


def _date(value):
    try:
        return parse_date(value or "")
    except ValueError:
        return None


class InboxPagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"  # the chat screen's left list asks for 100
    max_page_size = 100


def _unread_conversations(shop):
    return (ShopWhatsappMessage.objects.filter(shop=shop, direction="in", is_read=False)
            .order_by().values("phone").distinct().count())


@api_view(["GET"])
@permission_classes([IsShopUser])
def shop_whatsapp_inbox(request):
    """One row per customer phone, newest conversation first."""
    shop = _shop(request)
    if not shop.module_messages:
        return Response(NO_ACCESS, status=403)
    params = request.query_params
    q = (params.get("q") or "").strip()
    flt = params.get("filter") or "all"
    d_from, d_to = _date(params.get("from")), _date(params.get("to"))

    mine = ShopWhatsappMessage.objects.filter(shop=shop)
    names = _customer_names(shop)

    # newest message of every phone -> who wrote last
    last_ids = mine.order_by().values("phone").annotate(last_id=Max("id")).values("last_id")
    last_in = mine.filter(id__in=last_ids, direction="in")
    last_out = mine.filter(id__in=last_ids, direction="out")
    stats = {  # always for the whole inbox, not for the current filter
        "conversations": mine.order_by().values("phone").distinct().count(),
        "unread": _unread_conversations(shop),
        "needs_reply": last_in.count(),
    }

    base = mine
    if flt == "unread":
        base = base.filter(phone__in=mine.filter(direction="in", is_read=False).order_by().values("phone"))
    elif flt == "needs_reply":
        base = base.filter(phone__in=last_in.order_by().values("phone"))
    elif flt == "replied":
        base = base.filter(phone__in=last_out.order_by().values("phone"))

    if q:
        match = Q(phone__icontains=q) | Q(customer_name__icontains=q) | Q(body__icontains=q)
        # names kept in the shop's customer list (not on the message rows) are searchable too
        tails = [tail for tail, name in names.items() if q.lower() in name.lower()]
        for tail in tails:
            match |= Q(phone__endswith=tail)
        base = base.filter(phone__in=base.filter(match).order_by().values("phone"))

    groups = base.order_by().values("phone").annotate(
        last_time=Max("created_at"), last_id=Max("id"),
        unread=Count("id", filter=Q(direction="in", is_read=False)),
    )
    if d_from:
        groups = groups.filter(last_time__gte=timezone.make_aware(datetime.combine(d_from, dtime.min)))
    if d_to:
        groups = groups.filter(last_time__lt=timezone.make_aware(datetime.combine(d_to + timedelta(days=1), dtime.min)))
    groups = groups.order_by("-last_time", "-last_id")

    pager = InboxPagination()
    page = pager.paginate_queryset(groups, request)
    last = ShopWhatsappMessage.objects.in_bulk([g["last_id"] for g in page])
    rows = []
    for g in page:
        m = last[g["last_id"]]
        rows.append({
            "phone": g["phone"],
            "customer_name": _customer_name(shop, g["phone"], names) or m.customer_name or None,
            "unread": g["unread"], "needs_reply": m.direction == "in", "last_message": _payload(m),
        })
    response = pager.get_paginated_response(rows)
    response.data["stats"] = stats
    response.data["unread_conversations"] = stats["unread"]
    response.data["configured"] = bool(TOKEN and PHONE_NUMBER_ID)
    return response


@api_view(["GET"])
@permission_classes([IsShopUser])
def shop_whatsapp_unread(request):
    """Sidebar badge."""
    shop = _shop(request)
    if not shop.module_messages:
        return Response({"count": 0})
    return Response({"count": _unread_conversations(shop)})


@api_view(["GET", "POST"])
@permission_classes([IsShopUser])
def shop_whatsapp_chat(request, phone):
    shop = _shop(request)
    if not shop.module_messages:
        return Response(NO_ACCESS, status=403)
    if len(_digits(phone)) < 10:
        return Response({"error": "Enter a valid customer phone number."}, status=400)
    phone = _norm(phone)
    customer_name = _customer_name(shop, phone)
    thread = _thread(shop, phone)
    if request.method == "POST":
        body = str(request.data.get("message") or "").strip()  # line breaks are kept
        if not body:
            return Response({"error": "Type a message first."}, status=400)
        if len(body) > 4096:
            return Response({"error": "A WhatsApp message can have at most 4096 characters."}, status=400)
        last_in = thread.filter(direction="in").order_by("-created_at").first()
        if not last_in or timezone.now() - last_in.created_at >= timedelta(hours=24):
            return Response({"error": "The 24-hour reply window has closed. Send an approved template instead."}, status=400)
        result, error = _send(phone, {"type": "text", "text": {"body": body}})
        if error:
            return Response({"error": error}, status=502)
        known = thread.order_by("-id").values_list("phone", flat=True).first()
        msg = ShopWhatsappMessage.objects.create(
            shop=shop, phone=known or phone, customer_name=customer_name, direction="out",
            message_type="text", body=body, wa_message_id=result["messages"][0].get("id"),
            status="sent", is_read=True, raw_payload=result,
        )
        return Response(_payload(msg), status=201)

    # Refresh signed media URLs without changing read status or notifications.
    if request.query_params.get("refresh_media") == "1":
        media_messages = thread.exclude(media="")
        return Response({
            "media_urls": [
                {
                    "id": m.id,
                    "media_url": m.media.url,
                }
                for m in media_messages
                if m.media
            ]
        })

    after = request.query_params.get("after")
    if after and after.isdigit():
        messages = list(thread.filter(id__gt=int(after)).order_by("created_at", "id"))
    else:
        messages = list(thread.order_by("created_at", "id"))
        for m in messages:
            if m.message_type in MEDIA_TYPES and not m.media:
                media_id = ((m.raw_payload or {}).get(m.message_type) or {}).get("id")
                if media_id:
                    try:
                        content, mime = download_whatsapp_media(media_id)
                        if content:
                            name = m.media_filename or f"{media_id}.bin"
                            m.media.save(name, ContentFile(content), save=False)
                            m.media_mime_type = m.media_mime_type or mime or ""
                            m.save(update_fields=["media", "media_mime_type"])
                    except Exception:
                        pass
    thread.filter(direction="in", is_read=False).update(is_read=True)
    # reading the chat also clears this customer's bell notifications
    cleared = ShopNotification.objects.filter(
        shop=shop, kind="whatsapp", link__endswith=_digits(phone)[-10:], read_at__isnull=True,
    ).update(read_at=timezone.now())
    last_in = thread.filter(direction="in").order_by("-created_at").values_list("created_at", flat=True).first()
    window_open = bool(last_in and timezone.now() - last_in < timedelta(hours=24))
    return Response({"phone": phone, "customer_name": customer_name or None, "window_open": window_open,
                     "notifications_cleared": cleared, "messages": [_payload(m) for m in messages]})


TEMPLATES = {
    "order_completed": {
        "label": "Order completed", "language": "en",
        "body": "Hello {{1}}, your order \"{{2}}\" is completed and ready for pickup.",
        "params": [{"key": "customer_name", "label": "Customer name"}, {"key": "work_name", "label": "Work / order name"}],
    },
    "special_discount_offer": {
        "label": "Special discount offer", "language": "en",
        "body": "Hello {{1}}, {{2}}. For details call us on {{3}}.",
        "params": [{"key": "customer_name", "label": "Customer name"}, {"key": "offer_message", "label": "Offer message"}, {"key": "shop_number", "label": "Shop number"}],
    },
}


@api_view(["GET"])
@permission_classes([IsShopUser])
def shop_whatsapp_templates(request):
    shop = _shop(request)
    if not shop.module_messages:
        return Response(NO_ACCESS, status=403)
    phone = request.query_params.get("phone") or ""
    defaults = {"customer_name": _customer_name(shop, phone), "shop_number": shop.phone}
    return Response({"templates": [
        {"name": key, "label": tpl["label"], "body": tpl["body"],
         "params": [{**p, "value": defaults.get(p["key"], "")} for p in tpl["params"]]}
        for key, tpl in TEMPLATES.items()
    ]})


@api_view(["POST"])
@permission_classes([IsShopUser])
def shop_whatsapp_send_template(request, phone):
    shop = _shop(request)
    if not shop.module_messages:
        return Response(NO_ACCESS, status=403)
    if len(_digits(phone)) < 10:
        return Response({"error": "Enter a valid customer phone number."}, status=400)
    phone = _norm(phone)
    name = request.data.get("template")
    tpl = TEMPLATES.get(name)
    if not tpl:
        return Response({"error": "Choose an approved template."}, status=400)
    given = request.data.get("params") or {}
    values = []
    for p in tpl["params"]:
        value = " ".join(str(given.get(p["key"]) or "").split())
        if not value:
            return Response({"error": f"{p['label']} is required."}, status=400)
        if len(value) > 1000:
            return Response({"error": f"{p['label']} is too long."}, status=400)
        values.append(value)
    body = tpl["body"]
    for i, value in enumerate(values, 1):
        body = body.replace("{{%d}}" % i, value)
    payload = {"type": "template", "template": {
        "name": name, "language": {"code": tpl["language"]},
        "components": [{"type": "body", "parameters": [{"type": "text", "text": v} for v in values]}],
    }}
    result, error = _send(phone, payload)
    if error:
        return Response({"error": error}, status=502)
    known = _thread(shop, phone).order_by("-id").values_list("phone", flat=True).first()
    msg = ShopWhatsappMessage.objects.create(
        shop=shop, phone=known or phone, customer_name=_customer_name(shop, phone),
        direction="out", message_type="template", body=body,
        wa_message_id=result["messages"][0].get("id"), status="sent",
        is_read=True, raw_payload=result,
    )
    return Response(_payload(msg), status=201)