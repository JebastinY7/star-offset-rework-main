from django.db import migrations

RENAMES = (
    ("XEROX BLACK & WHITE", "BLACK & WHITE PRINT"),
    ("XEROX EXECUTIVE BOND", "PRINT EXECUTIVE BOND"),
    ("COLOR INKJET XEROX", "COLOR INKJET PRINT"),
    ("COLOR LASER XEROX", "COLOR LASER PRINT"),
)


def rename(apps, pairs):
    Category = apps.get_model("pricing", "Category")
    for old, new in pairs:
        Category.objects.filter(name__iexact=old).update(name=new)


def forwards(apps, schema_editor):
    rename(apps, RENAMES)


def backwards(apps, schema_editor):
    rename(apps, [(new, old) for old, new in RENAMES])


class Migration(migrations.Migration):
    dependencies = [("pricing", "0018_add_designing_minimum_basic")]

    operations = [migrations.RunPython(forwards, backwards)]
