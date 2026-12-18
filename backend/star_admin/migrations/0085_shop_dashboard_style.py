from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("star_admin", "0084_shop_membership_offer_modules"),
    ]

    operations = [
        migrations.AddField(
            model_name="shop",
            name="dashboard_style",
            field=models.CharField(
                choices=[("cinta", "Cinta Print Dashboard"), ("shop", "Shop Portal Dashboard")],
                default="shop",
                max_length=20,
            ),
        ),
    ]
