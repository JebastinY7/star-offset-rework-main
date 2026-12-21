# Generated for shop-private WhatsApp conversations.
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("star_admin", "0087_special_price_enquiry_negotiation_field")]

    operations = [
        migrations.CreateModel(
            name="ShopWhatsappMessage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("phone", models.CharField(db_index=True, max_length=20)),
                ("customer_name", models.CharField(blank=True, default="", max_length=150)),
                ("direction", models.CharField(choices=[("in", "Incoming"), ("out", "Outgoing")], default="in", max_length=3)),
                ("message_type", models.CharField(blank=True, default="text", max_length=30)),
                ("body", models.TextField(blank=True, default="")),
                ("media", models.FileField(blank=True, null=True, upload_to="shop_whatsapp_media/%Y/%m/")),
                ("media_mime_type", models.CharField(blank=True, default="", max_length=100)),
                ("media_filename", models.CharField(blank=True, default="", max_length=255)),
                ("wa_message_id", models.CharField(blank=True, max_length=100, null=True, unique=True)),
                ("status", models.CharField(blank=True, default="sent", max_length=20)),
                ("is_read", models.BooleanField(default=False)),
                ("raw_payload", models.JSONField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("shop", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="whatsapp_messages", to="star_admin.shop")),
            ],
            options={"ordering": ["created_at", "id"], "indexes": [models.Index(fields=["shop", "phone", "created_at"], name="shopwa_shop_phone_idx")]},
        ),
    ]
