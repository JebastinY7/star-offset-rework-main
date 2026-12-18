from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("star_admin", "0083_shop_workspace_modules")]
    operations = [
        migrations.AddField("shop", "module_membership", models.BooleanField(default=False)),
        migrations.AddField("shop", "module_offers", models.BooleanField(default=False)),
        migrations.AlterField("shopworkspacerecord", "record_type", models.CharField(choices=[("customer", "Customer"), ("billing", "Billing"), ("order", "Manual Order"), ("quotation", "Manual Quotation"), ("membership", "Membership Renewal"), ("offer", "Offer")], max_length=20)),
    ]
