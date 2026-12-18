from django.db import migrations, models


OLD_TO_NEW_STATUS = {
    "pending": "confirmed",
    "crafting": "carpentry",
}

NEW_TO_OLD_STATUS = {
    "wood_prep": "crafting",
    "carpentry": "crafting",
    "varnishing": "crafting",
    "quality_packing": "crafting",
    "delivery_scheduled": "out_for_delivery",
}


def forwards(apps, schema_editor):
    Order = apps.get_model("store", "Order")
    for old_status, new_status in OLD_TO_NEW_STATUS.items():
        Order.objects.filter(status=old_status).update(status=new_status)


def backwards(apps, schema_editor):
    Order = apps.get_model("store", "Order")
    for new_status, old_status in NEW_TO_OLD_STATUS.items():
        Order.objects.filter(status=new_status).update(status=old_status)


class Migration(migrations.Migration):

    dependencies = [
        ("store", "0005_order_checkout_schema"),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
        migrations.AlterField(
            model_name="order",
            name="status",
            field=models.CharField(
                choices=[
                    ("confirmed", "تم تأكيد الطلب"),
                    ("wood_prep", "تجهيز واختيار الأخشاب"),
                    ("carpentry", "أعمال القص والنجارة"),
                    ("varnishing", "التشطيب والدهان والتلميع"),
                    ("quality_packing", "فحص الجودة والتغليف"),
                    ("delivery_scheduled", "تمت جدولة موعد التوصيل"),
                    ("out_for_delivery", "خرج للتوصيل والتركيب"),
                    ("delivered", "تم التسليم بنجاح"),
                    ("cancelled", "ملغي ومسترجع"),
                ],
                db_index=True,
                default="confirmed",
                max_length=20,
                verbose_name="حالة الطلب",
            ),
        ),
    ]
