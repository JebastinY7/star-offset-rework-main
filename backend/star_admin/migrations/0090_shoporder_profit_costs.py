from django.db import migrations, models
import django.db.models.deletion
from django.utils import timezone


def backfill_completed_at(apps, schema_editor):
    ShopOrder = apps.get_model("star_admin", "ShopOrder")
    ShopOrder.objects.filter(status="completed", completed_at__isnull=True).update(completed_at=models.F("updated_at"))


class Migration(migrations.Migration):
    dependencies = [("star_admin", "0089_shoporder_enquiry")]
    operations = [
        migrations.AddField(model_name="shoporder", name="completed_at", field=models.DateTimeField(blank=True, db_index=True, null=True)),
        migrations.RunPython(backfill_completed_at, migrations.RunPython.noop),
        migrations.CreateModel(name="ShopOrderExpense", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("expense_date", models.DateField(db_index=True)),
            ("category", models.CharField(choices=[("delivery", "Delivery charge"), ("other", "Other order expense")], default="other", max_length=20)),
            ("description", models.CharField(blank=True, default="", max_length=200)),
            ("amount", models.DecimalField(decimal_places=2, max_digits=10)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="auth.user")),
            ("order", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="direct_expenses", to="star_admin.shoporder")),
        ], options={"ordering": ["-expense_date", "-id"]}),
    ]
