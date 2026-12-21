from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("star_admin", "0085_special_price_enquiry")]

    operations = [
        migrations.AlterField(
            model_name="specialpriceenquiry",
            name="status",
            field=models.CharField(
                choices=[
                    ("pending", "Pending"), ("review", "Under Review"), ("quoted", "Quoted"),
                    ("negotiating", "Negotiating"), ("accepted", "Accepted"),
                    ("rejected", "Rejected"), ("expired", "Expired"),
                ],
                default="pending",
                max_length=16,
            ),
        ),
    ]
