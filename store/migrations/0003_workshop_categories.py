from django.db import migrations


def add_workshop_categories(apps, schema_editor):
    categories = apps.get_model("store", "Category").objects.using(schema_editor.connection.alias)
    for name, base_slug in (
        ("طاولات كيرم", "carrom-tables"),
        ("طاولات ضيافة", "hospitality-tables"),
        ("أثاث مخصص", "custom-furniture"),
        ("ديكورات خشبية", "wooden-decor"),
    ):
        if categories.filter(name=name).exists():
            continue
        slug = base_slug
        suffix = 2
        while categories.filter(slug=slug).exists():
            slug = f"{base_slug}-{suffix}"
            suffix += 1
        categories.create(name=name, slug=slug)


class Migration(migrations.Migration):
    dependencies = [("store", "0002_kwd_precision")]
    operations = [migrations.RunPython(add_workshop_categories, migrations.RunPython.noop)]
