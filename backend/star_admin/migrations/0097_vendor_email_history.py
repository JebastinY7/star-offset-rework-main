# Generated for VendorEmailLog.
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("star_admin", "0096_shop_next_manual_order_number"),
    ]

    operations = [
        migrations.CreateModel(
            name="VendorEmailLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("vendor_name", models.CharField(max_length=150)),
                ("recipient", models.EmailField(max_length=254)),
                ("sender", models.CharField(blank=True, default="", max_length=254)),
                ("email_type", models.CharField(choices=[("work_order", "Work order"), ("price_request", "Price request"), ("counter_offer", "Counter offer")], db_index=True, max_length=24)),
                ("subject", models.CharField(max_length=255)),
                ("body", models.TextField(blank=True, default="")),
                ("status", models.CharField(choices=[("sending", "Sending"), ("sent", "Sent"), ("failed", "Failed")], db_index=True, default="sending", max_length=10)),
                ("error", models.TextField(blank=True, default="")),
                ("sent_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("job", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="email_logs", to="star_admin.vendorjob")),
                ("vendor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="email_logs", to="star_admin.vendor")),
            ],
            options={"ordering": ["-created_at", "-id"]},
        ),
        migrations.AddIndex(
            model_name="vendoremaillog",
            index=models.Index(fields=["vendor", "-created_at"], name="vendor_email_vendor_date_idx"),
        ),
    ]
