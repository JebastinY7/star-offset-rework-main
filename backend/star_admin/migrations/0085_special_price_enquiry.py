from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [("star_admin", "0084_shop_dashboard_style_shop_module_billing_and_more")]
    operations = [
        migrations.CreateModel(
            name="SpecialPriceEnquiry",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("request_no", models.CharField(blank=True, max_length=24, unique=True)),
                ("work_name", models.CharField(max_length=200)),
                ("quantity", models.PositiveIntegerField()),
                ("specifications", models.TextField(blank=True, default="")),
                ("expected_budget", models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True)),
                ("notes", models.TextField(blank=True, default="")),
                ("attachment", models.FileField(blank=True, null=True, upload_to="special_price_enquiries/")),
                ("status", models.CharField(choices=[("pending", "Pending"), ("review", "Under Review"), ("quoted", "Quoted"), ("accepted", "Accepted"), ("rejected", "Rejected"), ("expired", "Expired")], default="pending", max_length=16)),
                ("quoted_total", models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True)),
                ("unit_price", models.DecimalField(blank=True, decimal_places=4, max_digits=12, null=True)),
                ("valid_until", models.DateField(blank=True, null=True)),
                ("admin_remarks", models.TextField(blank=True, default="")),
                ("shop_response", models.TextField(blank=True, default="")),
                ("responded_at", models.DateTimeField(blank=True, null=True)),
                ("quoted_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("shop", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="special_price_enquiries", to="star_admin.shop")),
            ],
            options={"ordering": ["-created_at", "-id"]},
        ),
    ]
