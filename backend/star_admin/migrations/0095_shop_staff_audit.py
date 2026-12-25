import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

pk = lambda: models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")
shop = lambda name: models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name=name, to="star_admin.shop")


class Migration(migrations.Migration):
    dependencies = [
        ("star_admin", "0094_rename_star_admin__shop_id_e3cf77_idx_shopwa_shop_phone_idx_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.AddField("shop", "module_staff", models.BooleanField(default=False)),
        migrations.CreateModel("ShopStaff", [
            ("id", pk()),
            ("shop", shop("staff_members")),
            ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="shop_staff", to=settings.AUTH_USER_MODEL)),
            ("name", models.CharField(max_length=100)),
            ("phone", models.CharField(blank=True, default="", max_length=10)),
            ("permissions", models.JSONField(blank=True, default=list)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
        ], options={"ordering": ["name", "id"]}),
        migrations.CreateModel("ShopAuditLog", [
            ("id", pk()),
            ("shop", shop("audit_logs")),
            ("username", models.CharField(max_length=150)),
            ("role", models.CharField(max_length=10)),
            ("action", models.CharField(max_length=200)),
            ("ip_address", models.GenericIPAddressField(blank=True, null=True)),
            ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
        ], options={"ordering": ["-created_at", "-id"]}),
    ]
