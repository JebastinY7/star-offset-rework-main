import logging
import os
import threading
from decimal import Decimal, InvalidOperation
from django.conf import settings as django_settings
from django.core.mail import EmailMessage
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import ShopOrder, ShopOrderItem, SpecialPriceEnquiry
from .shop_portal_api import IsShopUser
from .realtime import push_shop, push_staff
from .notification_models import notify, notify_shop

logger = logging.getLogger(__name__)


def _order_of(obj):
    return ShopOrder.objects.filter(enquiry=obj).first()


def _order_note(obj):
    order = _order_of(obj)
    return f"Order {order.order_no} created." if order else ""


def _data(obj):
    order = _order_of(obj)
    return {
        "order_id": order.id if order else None, "order_no": order.order_no if order else "",
        "order_status": order.status if order else "",
        "id": obj.id, "request_no": obj.request_no, "shop_id": obj.shop_id,
        "shop_name": obj.shop.name, "work_name": obj.work_name, "quantity": obj.quantity,
        "specifications": obj.specifications,
        "notes": obj.notes, "attachment_url": obj.attachment.url if obj.attachment else "",
        "status": obj.status,
        "quoted_total": str(obj.quoted_total) if obj.quoted_total is not None else "",
        "unit_price": str(obj.unit_price) if obj.unit_price is not None else "",
        "valid_until": obj.valid_until.isoformat() if hasattr(obj.valid_until, "isoformat") else (str(obj.valid_until) if obj.valid_until else ""),
        "admin_remarks": obj.admin_remarks, "shop_response": obj.shop_response,
         "negotiation": obj.negotiation or [],
        "current_offer_by": next((x.get("by") for x in reversed(obj.negotiation or []) if x.get("kind") in ("quote", "counter", "offer")), ""),
        "created_at": obj.created_at.isoformat(), "updated_at": obj.updated_at.isoformat(),
    }


def _push(obj, actor):
    payload = {"type": "price_enquiry", "id": obj.id, "request_no": obj.request_no,
               "status": obj.status, "actor": actor, "updated_at": obj.updated_at.isoformat()}
    push_shop(obj.shop_id, payload)
    push_staff(payload)


def _money(v):
    return f"\u20b9{float(v):,.2f}" if v is not None else ""


def _alert(obj, actor, title, text):
    """Bell + toast + Web Push for the OTHER side of the negotiation (never raises)."""
    if actor == "shop":
        notify("price_enquiry", title, text, "/price-enquiries")
    else:
        notify_shop(obj.shop_id, "price_enquiry", title, text, "/price-enquiries")


def _email_new_enquiry(obj):
    """Also mail a brand-new price enquiry to orders@cintaprint.in (set ENQUIRY_EMAIL in .env to change).
    Extra to the live notification: it is sent from a background thread and never raises, so a mail
    problem can never fail or slow down the enquiry itself."""
    try:
        to_addr = getattr(django_settings, "ENQUIRY_EMAIL", None) or "orders@cintaprint.in"
        from_addr = getattr(django_settings, "ORDER_FROM_EMAIL", None) or getattr(
            django_settings, "DEFAULT_FROM_EMAIL", None)
        shop = obj.shop
        body = "\n".join([
            f"NEW PRICE ENQUIRY {obj.request_no}", "",
            f"Shop: {shop.name}",
            f"Owner: {shop.owner_name or 'Not available'}",
            f"Username: {shop.user.username}",
            f"Phone: {shop.phone or 'Not available'}",
            f"Email: {shop.email or 'Not available'}", "",
            f"Work name: {obj.work_name}",
            f"Quantity: {obj.quantity:,}",
            f"Specifications: {obj.specifications or '-'}",
            f"Notes: {obj.notes or '-'}",
            f"Attachment: {os.path.basename(obj.attachment.name) if obj.attachment else 'None'}", "",
            "Reply to this enquiry from the admin portal (Price Enquiries).",
        ])
        msg = EmailMessage(f"New Price Enquiry {obj.request_no} - {shop.name} - {obj.work_name}", body,
                           from_addr, [to_addr], reply_to=[shop.email] if shop.email else None)
        if obj.attachment:
            try:
                with obj.attachment.open("rb") as fh:
                    msg.attach(os.path.basename(obj.attachment.name), fh.read(), "application/octet-stream")
            except Exception:  # noqa: BLE001 - mail still goes out without the file
                logger.exception("Could not attach the enquiry file to the email")
    except Exception:  # noqa: BLE001
        logger.exception("Could not build the price enquiry email")
        return

    def send():
        try:
            msg.send(fail_silently=False)
        except Exception:  # noqa: BLE001
            logger.exception("Could not email price enquiry %s", obj.request_no)

    if getattr(django_settings, "NOTIFY_ASYNC", True):
        threading.Thread(target=send, daemon=True).start()
    else:
        send()


def _log(obj, by, kind, price=None, note=""):
    steps = list(obj.negotiation or [])
    steps.append({"by": by, "kind": kind, "price": str(price) if price is not None else "",
                  "note": str(note or "")[:5000], "at": timezone.now().isoformat()})
    obj.negotiation = steps


def _amount(value):
    try:
        amount = Decimal(str(value))
        if amount <= 0:
            raise InvalidOperation
        return amount
    except (InvalidOperation, TypeError, ValueError):
        return None


def create_order_from_enquiry(obj):
    """An accepted enquiry becomes a normal shop order (ORD-xxxx) so it is tracked, paid, assigned to a vendor
    and invoiced exactly like every other order. Safe to call twice: one enquiry only ever has one order.
    The agreed price is final, so the order starts at 'Awaiting Payment'; staff confirm payment as usual."""
    existing = _order_of(obj)
    if existing:
        return existing
    total = obj.quoted_total
    spec = [{"label": "Price Enquiry", "value": obj.request_no}]
    if obj.specifications:
        spec.append({"label": "Specifications", "value": obj.specifications[:1000]})
    if obj.unit_price is not None:
        spec.append({"label": "Agreed Unit Price", "value": f"\u20b9{obj.unit_price:,.2f}"})
    files = []
    if obj.attachment:
        try:
            size = obj.attachment.size
        except Exception:  # noqa: BLE001 - file may be missing on disk
            size = 0
        files.append({"name": os.path.basename(obj.attachment.name), "size": size})
    with transaction.atomic():
        order = ShopOrder.objects.create(
            shop=obj.shop, enquiry=obj, status="awaiting_payment", items_count=1,
            total_amount=total, final_amount=total,
            instructions=(f"Price enquiry {obj.request_no}. " + (obj.notes or ""))[:2000])
        ShopOrderItem.objects.create(
            order=order, kind="enquiry", service_name=obj.work_name, spec=spec,
            params={"kind": "enquiry", "qty": obj.quantity, "enquiry_id": obj.id},
            qty=obj.quantity, estimate=total, files=files)
    return order


def _save(obj, actor):
    obj.save()
    _push(obj, actor)
    return Response(_data(obj))


@api_view(["GET", "POST"])
@permission_classes([IsShopUser])
def shop_enquiries(request):
    qs = SpecialPriceEnquiry.objects.filter(shop=request.user.shop_profile).select_related("shop")
    if request.method == "GET":
        return Response({"results": [_data(x) for x in qs]})
    d = request.data
    work = str(d.get("work_name", "")).strip()
    try:
        qty = int(d.get("quantity"))
    except (TypeError, ValueError):
        qty = 0
    if not work or qty < 1:
        return Response({"error": "Work name and a quantity greater than zero are required."}, status=400)
    f = request.FILES.get("attachment")
    if f and f.size > 10 * 1024 * 1024:
        return Response({"error": "Attachment must be 10 MB or smaller."}, status=400)
    obj = SpecialPriceEnquiry.objects.create(
        shop=request.user.shop_profile, work_name=work, quantity=qty,
        specifications=str(d.get("specifications", ""))[:10000],
        notes=str(d.get("notes", ""))[:10000], attachment=f,
        negotiation=[{"by": "shop", "kind": "request", "price": "", "note": str(d.get("notes", ""))[:5000],
                      "at": timezone.now().isoformat()}],
    )
    _push(obj, "shop")
    _alert(obj, "shop", "New price enquiry",
           f"{obj.shop.name} requested a price for {obj.work_name} ({obj.quantity:,} qty) - {obj.request_no}.")
    _email_new_enquiry(obj)
    return Response(_data(obj), status=201)


@api_view(["GET", "POST"])
@permission_classes([IsShopUser])
def shop_enquiry_detail(request, pk):
    obj = SpecialPriceEnquiry.objects.filter(shop=request.user.shop_profile, pk=pk).select_related("shop").first()
    if not obj:
        return Response({"error": "Enquiry not found."}, status=404)
    if request.method == "GET":
        return Response(_data(obj))
    d = request.data
    action = d.get("action")
    note = str(d.get("note", d.get("response", "")))[:5000]
    if action == "propose_price":
        if obj.status not in ("quoted", "negotiating"):
            return Response({"error": "You can negotiate after Cinta Print sends its quotation."}, status=400)
        amount = _amount(d.get("quoted_total"))
        if amount is None:
            return Response({"error": "Enter a valid proposed total price."}, status=400)
        obj.quoted_total = amount
        obj.unit_price = amount / Decimal(obj.quantity)
        obj.shop_response = note
        obj.status = "negotiating"
        _log(obj, "shop", "offer", amount, note)
    elif action == "accept":
        if obj.status not in ("quoted", "negotiating") or obj.quoted_total is None or next((x.get("by") for x in reversed(obj.negotiation or []) if x.get("kind") in ("quote", "counter", "offer")), "") != "admin":
            return Response({"error": "There is no active Cinta Print offer to accept."}, status=400)
        obj.status = "accepted"
        obj.shop_response = note
        obj.responded_at = timezone.now()
        _log(obj, "shop", "accept", obj.quoted_total, note)
    elif action == "reject":
        if obj.status not in ("quoted", "negotiating"):
            return Response({"error": "There is no active quotation to reject."}, status=400)
        obj.status = "rejected"
        obj.shop_response = note
        obj.responded_at = timezone.now()
        _log(obj, "shop", "reject", obj.quoted_total, note)
    else:
        return Response({"error": "Unsupported action."}, status=400)
    with transaction.atomic():
        obj.save()
        if obj.status == "accepted":
            create_order_from_enquiry(obj)
    _push(obj, "shop")
    _shop_text = {
        "propose_price": ("Shop counter offer", f"{obj.shop.name} proposed {_money(obj.quoted_total)} for {obj.request_no}."),
        "accept": ("Quotation accepted", f"{obj.shop.name} accepted {_money(obj.quoted_total)} for {obj.request_no}. {_order_note(obj)}".strip()),
        "reject": ("Quotation rejected", f"{obj.shop.name} rejected the quotation for {obj.request_no}."),
    }[action]
    _alert(obj, "shop", *_shop_text)
    return Response(_data(obj))


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def admin_enquiries(request):
    if not request.user.is_superuser:
        return Response({"error": "Admin access required."}, status=403)
    qs = SpecialPriceEnquiry.objects.select_related("shop").all()
    status = request.query_params.get("status")
    if status and status != "all":
        qs = qs.filter(status=status)
    shop_id = request.query_params.get("shop")
    if shop_id:
        qs = qs.filter(shop_id=shop_id)
    q = (request.query_params.get("q") or "").strip()
    if q:
        from django.db.models import Q
        qs = qs.filter(Q(work_name__icontains=q) | Q(request_no__icontains=q) | Q(shop__name__icontains=q))
    all_rows = SpecialPriceEnquiry.objects.all()
    return Response({"results": [_data(x) for x in qs], "counts": {
        "total": all_rows.count(),
        "pending": all_rows.filter(status="pending").count(),
        "review": all_rows.filter(status="review").count(),
        "quoted": all_rows.filter(status__in=["quoted", "negotiating"]).count(),
    }})


@api_view(["GET", "POST", "PATCH"])
@permission_classes([IsAuthenticated])
def admin_enquiry_detail(request, pk):
    if not request.user.is_superuser:
        return Response({"error": "Admin access required."}, status=403)
    obj = SpecialPriceEnquiry.objects.select_related("shop").filter(pk=pk).first()
    if not obj:
        return Response({"error": "Enquiry not found."}, status=404)
    if request.method == "GET":
        return Response(_data(obj))
    d = request.data
    action = d.get("action")
    note = str(d.get("admin_remarks", d.get("note", "")))[:5000]
    if action == "review":
        if obj.status not in ("pending", "review"):
            return Response({"error": "This enquiry is no longer awaiting review."}, status=400)
        obj.status = "review"
        _log(obj, "admin", "review", None, note)
    elif action in ("send_quote", "counter_offer"):
        amount = _amount(d.get("quoted_total"))
        if amount is None:
            return Response({"error": "Enter a valid quotation amount."}, status=400)
        if action == "send_quote" and obj.status not in ("pending", "review"):
            return Response({"error": "This enquiry is already being negotiated."}, status=400)
        if action == "counter_offer" and obj.status not in ("quoted", "negotiating"):
            return Response({"error": "A counter-offer can only be sent during negotiation."}, status=400)
        obj.quoted_total = amount
        obj.unit_price = amount / Decimal(obj.quantity)
        raw_valid = d.get("valid_until")
        if raw_valid:
            valid_until = parse_date(str(raw_valid)[:10])
            if valid_until is None:
                return Response({"error": "Enter a valid 'valid until' date."}, status=400)
            obj.valid_until = valid_until
        obj.admin_remarks = note
        obj.status = "quoted" if action == "send_quote" else "negotiating"
        obj.quoted_at = timezone.now()
        _log(obj, "admin", "quote" if action == "send_quote" else "counter", amount, note)
    elif action == "accept_shop_offer":
        latest_by = next((x.get("by") for x in reversed(obj.negotiation or []) if x.get("kind") in ("quote", "counter", "offer")), "")
        if obj.status != "negotiating" or latest_by != "shop":
            return Response({"error": "There is no latest shop offer awaiting acceptance."}, status=400)
        latest = next((x for x in reversed(obj.negotiation or []) if x.get("by") == "shop" and x.get("kind") == "offer"), None)
        if not latest or not latest.get("price"):
            return Response({"error": "No shop price offer was found."}, status=400)
        amount = _amount(latest["price"])
        obj.quoted_total = amount
        obj.unit_price = amount / Decimal(obj.quantity)
        obj.status = "accepted"
        obj.responded_at = timezone.now()
        _log(obj, "admin", "accept", amount, note)
    elif action == "reject":
        if obj.status not in ("quoted", "negotiating"):
            return Response({"error": "This enquiry cannot be rejected now."}, status=400)
        obj.status = "rejected"
        obj.responded_at = timezone.now()
        _log(obj, "admin", "reject", obj.quoted_total, note)
    else:
        return Response({"error": "Unsupported action."}, status=400)
    with transaction.atomic():
        obj.save()
        if obj.status == "accepted":
            create_order_from_enquiry(obj)
    _push(obj, "admin")
    _admin_text = {
        "review": ("Enquiry under review", f"Cinta Print is reviewing your enquiry {obj.request_no}."),
        "send_quote": ("Quotation received", f"Cinta Print quoted {_money(obj.quoted_total)} for {obj.request_no}."),
        "counter_offer": ("Counter offer received", f"Cinta Print offered {_money(obj.quoted_total)} for {obj.request_no}."),
        "accept_shop_offer": ("Your offer was accepted", f"Cinta Print accepted {_money(obj.quoted_total)} for {obj.request_no}. {_order_note(obj)}".strip()),
        "reject": ("Quotation rejected", f"Cinta Print closed the enquiry {obj.request_no}."),
    }[action]
    _alert(obj, "admin", *_admin_text)
    return Response(_data(obj))