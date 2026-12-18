from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("star_admin", "0082_billitem_specifications")]
    operations = [
        migrations.AddField("shop", "module_customers", models.BooleanField(default=False)),
        migrations.AddField("shop", "module_billing", models.BooleanField(default=False)),
        migrations.AddField("shop", "module_manual_orders", models.BooleanField(default=False)),
        migrations.AddField("shop", "module_manual_quotations", models.BooleanField(default=False)),
        migrations.CreateModel(
            name="ShopWorkspaceRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("record_type", models.CharField(choices=[("customer", "Customer"), ("billing", "Billing"), ("order", "Manual Order"), ("quotation", "Manual Quotation")], max_length=20)),
                ("data", models.JSONField(default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("shop", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="workspace_records", to="star_admin.shop")),
            ],
            options={"ordering": ["-created_at", "-id"]},
        ),
    ]
