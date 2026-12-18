# Links an accepted special price enquiry to the shop order created from it, and creates the missing orders
# for enquiries that were already accepted before this change.
from django.db import migrations, models
import django.db.models.deletion


def backfill_orders(apps, schema_editor):
    Enquiry = apps.get_model("star_admin", "SpecialPriceEnquiry")
    ShopOrder = apps.get_model("star_admin", "ShopOrder")
    ShopOrderItem = apps.get_model("star_admin", "ShopOrderItem")
    for enq in Enquiry.objects.filter(status="accepted", quoted_total__isnull=False):
        if ShopOrder.objects.filter(enquiry=enq).exists():
            continue
        spec = [{"label": "Price Enquiry", "value": enq.request_no}]
        if enq.specifications:
            spec.append({"label": "Specifications", "value": enq.specifications[:1000]})
        if enq.unit_price is not None:
            spec.append({"label": "Agreed Unit Price", "value": f"\u20b9{enq.unit_price:,.2f}"})
        order = ShopOrder.objects.create(
            shop_id=enq.shop_id, enquiry=enq, status="awaiting_payment", items_count=1,
            total_amount=enq.quoted_total, final_amount=enq.quoted_total,
            instructions=(f"Price enquiry {enq.request_no}. " + (enq.notes or ""))[:2000])
        ShopOrderItem.objects.create(
            order=order, kind="enquiry", service_name=enq.work_name, spec=spec,
            params={"kind": "enquiry", "qty": enq.quantity, "enquiry_id": enq.id},
            qty=enq.quantity, estimate=enq.quoted_total, files=[])


class Migration(migrations.Migration):
    dependencies = [("star_admin", "0090_shopwhatsappmessage")]

    operations = [
        migrations.AddField(
            model_name="shoporder",
            name="enquiry",
            field=models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                       related_name="order", to="star_admin.specialpriceenquiry"),
        ),
        migrations.RunPython(backfill_orders, migrations.RunPython.noop),
    ]
