# Generated for the Stage 1 session cart: per-product finish add-ons.

from decimal import Decimal

import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("store", "0003_workshop_categories"),
    ]

    operations = [
        migrations.CreateModel(
            name="ProductFeature",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("name", models.CharField(max_length=120, verbose_name="اسم الخيار")),
                ("description", models.TextField(blank=True, verbose_name="وصف الخيار")),
                (
                    "additional_price",
                    models.DecimalField(
                        decimal_places=3,
                        default=Decimal("0.000"),
                        max_digits=13,
                        validators=[django.core.validators.MinValueValidator(Decimal("0.000"))],
                        verbose_name="سعر الإضافة (د.ك)",
                    ),
                ),
                ("is_active", models.BooleanField(default=True, verbose_name="مفعّل")),
                (
                    "sort_order",
                    models.PositiveSmallIntegerField(default=0, verbose_name="ترتيب العرض"),
                ),
                (
                    "product",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="features",
                        to="store.product",
                        verbose_name="المنتج",
                    ),
                ),
            ],
            options={
                "verbose_name": "Product feature",
                "verbose_name_plural": "Product features",
                "ordering": ("sort_order", "id"),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("product", "name"),
                        name="unique_product_feature_name",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(additional_price__gte=0),
                        name="feature_price_non_negative",
                    ),
                ],
            },
        ),
    ]
