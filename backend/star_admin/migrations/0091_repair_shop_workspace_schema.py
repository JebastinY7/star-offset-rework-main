from django.db import migrations


def ensure_shop_workspace_schema(apps, schema_editor):
    connection = schema_editor.connection

    Shop = apps.get_model("star_admin", "Shop")
    WorkspaceRecord = apps.get_model("star_admin", "ShopWorkspaceRecord")

    with connection.cursor() as cursor:
        tables = {
            table.name
            for table in connection.introspection.get_table_list(cursor)
        }

        shop_table = Shop._meta.db_table

        if shop_table in tables:
            existing_columns = {
                column.name
                for column in connection.introspection.get_table_description(
                    cursor, shop_table
                )
            }

            required_fields = {
                "dashboard_style",
                "module_billing",
                "module_customers",
                "module_manual_orders",
                "module_manual_quotations",
                "module_membership",
                "module_messages",
                "module_offers",
                "module_reports",
            }

            for field in Shop._meta.local_fields:
                if field.name in required_fields and field.column not in existing_columns:
                    schema_editor.add_field(Shop, field)
                    existing_columns.add(field.column)

        workspace_table = WorkspaceRecord._meta.db_table

        if workspace_table not in tables:
            schema_editor.create_model(WorkspaceRecord)


class Migration(migrations.Migration):

    dependencies = [
        ("star_admin", "0090_shoporder_profit_costs"),
    ]

    operations = [
        migrations.RunPython(
            ensure_shop_workspace_schema,
            reverse_code=migrations.RunPython.noop,
        ),
    ]
