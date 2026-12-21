
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('star_admin', '0083_merge_0080_paperrate_0082_billitem_specifications'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[],
            state_operations=[
                migrations.AddField(
                    model_name='shop',
                    name='dashboard_style',
                    field=models.CharField(
                        choices=[
                            ('cinta', 'Cinta Print Dashboard'),
                            ('shop', 'Shop Portal Dashboard'),
                        ],
                        default='shop',
                        max_length=20,
                    ),
                ),
                migrations.AddField(
                    model_name='shop',
                    name='module_billing',
                    field=models.BooleanField(default=False),
                ),
                migrations.AddField(
                    model_name='shop',
                    name='module_customers',
                    field=models.BooleanField(default=False),
                ),
                migrations.AddField(
                    model_name='shop',
                    name='module_manual_orders',
                    field=models.BooleanField(default=False),
                ),
                migrations.AddField(
                    model_name='shop',
                    name='module_manual_quotations',
                    field=models.BooleanField(default=False),
                ),
                migrations.AddField(
                    model_name='shop',
                    name='module_membership',
                    field=models.BooleanField(default=False),
                ),
                migrations.AddField(
                    model_name='shop',
                    name='module_messages',
                    field=models.BooleanField(default=False),
                ),
                migrations.AddField(
                    model_name='shop',
                    name='module_offers',
                    field=models.BooleanField(default=False),
                ),
                migrations.AddField(
                    model_name='shop',
                    name='module_reports',
                    field=models.BooleanField(default=False),
                ),
                migrations.CreateModel(
                    name='ShopWorkspaceRecord',
                    fields=[
                        (
                            'id',
                            models.BigAutoField(
                                auto_created=True,
                                primary_key=True,
                                serialize=False,
                                verbose_name='ID',
                            ),
                        ),
                        (
                            'record_type',
                            models.CharField(
                                choices=[
                                    ('customer', 'Customer'),
                                    ('billing', 'Billing'),
                                    ('order', 'Manual Order'),
                                    ('quotation', 'Manual Quotation'),
                                    ('membership', 'Membership Renewal'),
                                    ('offer', 'Offer'),
                                ],
                                max_length=20,
                            ),
                        ),
                        ('data', models.JSONField(default=dict)),
                        ('created_at', models.DateTimeField(auto_now_add=True)),
                        ('updated_at', models.DateTimeField(auto_now=True)),
                        (
                            'shop',
                            models.ForeignKey(
                                on_delete=django.db.models.deletion.CASCADE,
                                related_name='workspace_records',
                                to='star_admin.shop',
                            ),
                        ),
                    ],
                    options={
                        'ordering': ['-created_at', '-id'],
                    },
                ),
            ],
        ),
    ]
