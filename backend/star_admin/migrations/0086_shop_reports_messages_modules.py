from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("star_admin", "0085_shop_dashboard_style")]
    operations = [
        migrations.AddField(model_name="shop", name="module_reports", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="shop", name="module_messages", field=models.BooleanField(default=False)),
    ]
