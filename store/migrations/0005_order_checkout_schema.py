# Generated for Stage 2: Kuwait checkout schema.
# Hand-written so the upgrade is non-interactive on databases that already hold
# orders: every new required column is added with a temporary default, then
# backfilled from the legacy ``user``/``shipping_address`` fields, and only then
# tightened (NOT NULL / UNIQUE) once the data is safe.

from decimal import Decimal

import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.utils import timezone


def backfill_orders(apps, schema_editor):
    Order = apps.get_model("store", "Order")
    User = Order._meta.get_field("user").related_model
    users = User.objects.in_bulk()

    updated = []
    # Legacy lifecycle values map onto the workshop-oriented stages.
    legacy_status = {
        "paid": "confirmed",
        "processing": "crafting",
        "shipped": "out_for_delivery",
    }
    # Materialise the rows before writing: MySQL does not tolerate issuing
    # UPDATEs while a server-side cursor is still reading the same table.
    for order in list(Order.objects.all()):
        customer = users.get(order.user_id)
        year = order.created_at.year if order.created_at else timezone.localdate().year

        if not order.order_number:
            order.order_number = f"WRB-{year}-{order.pk:05d}"
        if order.customer_id is None and customer is not None:
            order.customer_id = customer.pk
        if not order.full_name and customer is not None:
            order.full_name = customer.get_full_name() or customer.get_username()
        if not order.email and customer is not None and customer.email:
            order.email = customer.email
        if not order.delivery_notes:
            order.delivery_notes = order.shipping_address
        if order.subtotal == 0:
            order.subtotal = order.total_price
        if order.status == "paid":
            order.payment_status = "paid"
        if order.status in legacy_status:
            order.status = legacy_status[order.status]

        updated.append(order)

    if updated:
        Order.objects.bulk_update(
            updated,
            [
                "order_number",
                "customer",
                "full_name",
                "email",
                "delivery_notes",
                "subtotal",
                "status",
                "payment_status",
            ],
            batch_size=200,
        )


def backfill_order_items(apps, schema_editor):
    OrderItem = apps.get_model("store", "OrderItem")
    Product = apps.get_model("store", "Product")
    products = Product.objects.in_bulk()

    updated = []
    for item in list(OrderItem.objects.all()):
        product = products.get(item.product_id) if item.product_id else None
        if product is not None and not item.product_title:
            item.product_title = product.title
        item.line_total = (item.unit_price * item.quantity).quantize(Decimal("0.001"))
        updated.append(item)

    if updated:
        OrderItem.objects.bulk_update(
            updated,
            ["product_title", "line_total"],
            batch_size=200,
        )


class Migration(migrations.Migration):
    dependencies = [
        ("store", "0004_product_feature"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        # Drop the legacy user index first, so the state never holds an index
        # pointing at the field that is about to be retired.
        migrations.RemoveIndex(
            model_name="order",
            name="order_user_created_idx",
        ),
        # ---------------------------------------------------------------
        # Order: add ``customer`` beside ``user`` with a temporary reverse
        # name, copy the link in RunPython, then drop ``user`` and rename the
        # accessor to ``orders``. This avoids renaming a live FK column and
        # never leaves two reverse accessors with the same name.
        # ---------------------------------------------------------------
        migrations.AddField(
            model_name="order",
            name="customer",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="customer_orders",
                to=settings.AUTH_USER_MODEL,
                verbose_name="العميل المسجل",
            ),
        ),
        # ---------------------------------------------------------------
        # Order: customer contact and Kuwait address
        # ---------------------------------------------------------------
        migrations.AddField(
            model_name="order",
            name="full_name",
            field=models.CharField(
                default="",
                max_length=150,
                verbose_name="الاسم الكامل",
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="order",
            name="phone_number",
            field=models.CharField(
                default="",
                help_text="رقم كويتي للتنسيق عبر واتساب بخصوص التوصيل والتركيب.",
                max_length=20,
                verbose_name="رقم الهاتف",
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="order",
            name="email",
            field=models.EmailField(
                blank=True,
                null=True,
                verbose_name="البريد الإلكتروني",
            ),
        ),
        migrations.AddField(
            model_name="order",
            name="governorate",
            field=models.CharField(
                choices=[
                    ("capital", "العاصمة"),
                    ("hawalli", "حولي"),
                    ("farwaniya", "الفروانية"),
                    ("mubarak_al_kabeer", "مبارك الكبير"),
                    ("ahmadi", "الأحمدي"),
                    ("jahra", "الجهراء"),
                ],
                default="capital",
                max_length=32,
                verbose_name="المحافظة",
            ),
        ),
        migrations.AddField(
            model_name="order",
            name="area",
            field=models.CharField(default="", max_length=100, verbose_name="المنطقة"),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="order",
            name="block",
            field=models.CharField(default="", max_length=20, verbose_name="القطعة"),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="order",
            name="street",
            field=models.CharField(default="", max_length=100, verbose_name="الشارع"),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="order",
            name="building_house",
            field=models.CharField(
                default="",
                max_length=50,
                verbose_name="المبنى / المنزل",
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="order",
            name="apartment_floor",
            field=models.CharField(
                blank=True,
                max_length=50,
                null=True,
                verbose_name="الدور / الشقة",
            ),
        ),
        migrations.AddField(
            model_name="order",
            name="delivery_notes",
            field=models.TextField(
                blank=True,
                null=True,
                verbose_name="ملاحظات التوصيل والورشة",
            ),
        ),
        # ---------------------------------------------------------------
        # Order: financial fields (3-decimal KWD)
        # ---------------------------------------------------------------
        migrations.AddField(
            model_name="order",
            name="subtotal",
            field=models.DecimalField(
                decimal_places=3,
                default=Decimal("0.000"),
                max_digits=10,
                validators=[
                    django.core.validators.MinValueValidator(Decimal("0.000"))
                ],
                verbose_name="المجموع الفرعي (د.ك)",
            ),
        ),
        migrations.AddField(
            model_name="order",
            name="delivery_fee",
            field=models.DecimalField(
                decimal_places=3,
                default=Decimal("0.000"),
                max_digits=10,
                validators=[
                    django.core.validators.MinValueValidator(Decimal("0.000"))
                ],
                verbose_name="رسوم التوصيل (د.ك)",
            ),
        ),
        # ---------------------------------------------------------------
        # Order: payment and workshop lifecycle
        # ---------------------------------------------------------------
        migrations.AddField(
            model_name="order",
            name="payment_method",
            field=models.CharField(
                choices=[
                    ("cod", "الدفع عند الاستلام"),
                    ("knet", "كي نت (محاكاة)"),
                    ("credit_card", "بطاقة ائتمانية (محاكاة)"),
                ],
                default="cod",
                max_length=20,
                verbose_name="طريقة الدفع",
            ),
        ),
        migrations.AddField(
            model_name="order",
            name="payment_status",
            field=models.CharField(
                choices=[
                    ("pending", "في انتظار الدفع"),
                    ("paid", "تم الدفع بنجاح"),
                    ("failed", "فشلت عملية الدفع"),
                ],
                default="pending",
                max_length=20,
                verbose_name="حالة الدفع",
            ),
        ),
        migrations.AddField(
            model_name="order",
            name="transaction_id",
            field=models.CharField(
                blank=True,
                max_length=100,
                null=True,
                verbose_name="معرّف العملية",
            ),
        ),
        # ---------------------------------------------------------------
        # Order: order number, added non-unique first and filled by RunPython
        # ---------------------------------------------------------------
        migrations.AddField(
            model_name="order",
            name="order_number",
            field=models.CharField(
                default="",
                editable=False,
                max_length=32,
                verbose_name="رقم الطلب",
            ),
            preserve_default=False,
        ),
        migrations.AlterField(
            model_name="order",
            name="status",
            field=models.CharField(
                choices=[
                    ("pending", "قيد المراجعة"),
                    ("confirmed", "مؤكد"),
                    ("crafting", "قيد التصنيع في الورشة"),
                    ("out_for_delivery", "خرج للتوصيل"),
                    ("delivered", "تم التسليم"),
                    ("cancelled", "ملغي"),
                ],
                db_index=True,
                default="pending",
                max_length=20,
                verbose_name="حالة الطلب",
            ),
        ),
        migrations.AlterField(
            model_name="order",
            name="total_price",
            field=models.DecimalField(
                decimal_places=3,
                default=Decimal("0.000"),
                max_digits=10,
                validators=[
                    django.core.validators.MinValueValidator(Decimal("0.000"))
                ],
                verbose_name="إجمالي الطلب (د.ك)",
            ),
        ),
        migrations.RunPython(backfill_orders, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="order",
            name="order_number",
            field=models.CharField(
                editable=False,
                max_length=32,
                unique=True,
                verbose_name="رقم الطلب",
            ),
        ),
        # ---------------------------------------------------------------
        # Order: customer link is backfilled, so retire ``user`` and switch the
        # reverse accessor to the final ``orders`` name.
        # ---------------------------------------------------------------
        migrations.RemoveField(
            model_name="order",
            name="user",
        ),
        migrations.AlterField(
            model_name="order",
            name="customer",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="orders",
                to=settings.AUTH_USER_MODEL,
                verbose_name="العميل المسجل",
            ),
        ),
        # ---------------------------------------------------------------
        # Order: drop the legacy address column and add the new indexes
        # ---------------------------------------------------------------
        migrations.RemoveField(
            model_name="order",
            name="shipping_address",
        ),
        migrations.AddIndex(
            model_name="order",
            index=models.Index(
                fields=["customer", "-created_at"],
                name="order_customer_created_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="order",
            index=models.Index(
                fields=["payment_status", "-created_at"],
                name="order_payment_created_idx",
            ),
        ),
        # ---------------------------------------------------------------
        # OrderItem: purchase snapshots
        # ---------------------------------------------------------------
        migrations.AddField(
            model_name="orderitem",
            name="product_title",
            field=models.CharField(
                default="",
                max_length=255,
                verbose_name="اسم المنتج عند الشراء",
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="orderitem",
            name="selected_features",
            field=models.JSONField(
                blank=True,
                default=dict,
                verbose_name="التخصيصات المختارة",
            ),
        ),
        migrations.AddField(
            model_name="orderitem",
            name="line_total",
            field=models.DecimalField(
                decimal_places=3,
                default=Decimal("0.000"),
                max_digits=10,
                verbose_name="إجمالي البند (د.ك)",
            ),
            preserve_default=False,
        ),
        migrations.RunPython(backfill_order_items, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="orderitem",
            name="product",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="order_items",
                to="store.product",
            ),
        ),
        migrations.AlterField(
            model_name="orderitem",
            name="quantity",
            field=models.PositiveIntegerField(default=1, verbose_name="الكمية"),
        ),
        migrations.AlterField(
            model_name="orderitem",
            name="unit_price",
            field=models.DecimalField(
                decimal_places=3,
                max_digits=10,
                verbose_name="سعر الوحدة (د.ك)",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="orderitem",
            name="unique_product_per_order",
        ),
    ]
