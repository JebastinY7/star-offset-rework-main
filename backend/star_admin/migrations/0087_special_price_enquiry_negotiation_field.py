from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("star_admin", "0086_special_price_enquiry_negotiation")]

    operations = [
        migrations.AddField(
            model_name="specialpriceenquiry",
            name="negotiation",
            field=models.JSONField(blank=True, default=list),
        ),
    ]
