import logging
import secrets
import string
import urllib.parse
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone
from django.utils.text import slugify

from store.utils import generate_unique_slug

logger = logging.getLogger(__name__)


def _delete_stored_file(storage, file_name):
    try:
        storage.delete(file_name)
    except Exception:
        logger.exception("Unable to delete stored media file %s", file_name)


def product_image_upload_path(instance, filename):
    suffix = Path(filename).suffix.lower()[:12]
    return f"products/images/{timezone.now():%Y/%m}/{uuid4().hex}{suffix}"


def product_model_upload_path(instance, filename):
    suffix = Path(filename).suffix.lower()[:12]
    return f"products/models3d/{timezone.now():%Y/%m}/{uuid4().hex}{suffix}"


class Category(models.Model):
    name = models.CharField(max_length=140, unique=True)
    slug = models.SlugField(max_length=160, unique=True, blank=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ("name",)
        verbose_name = "Category"
        verbose_name_plural = "Categories"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = generate_unique_slug(self, self.name)
        else:
            self.slug = slugify(self.slug)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Product(models.Model):
    vendor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="products",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
    )
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    description = models.TextField(blank=True)
    price = models.DecimalField(
        "السعر (د.ك)",
        max_digits=13,
        decimal_places=3,
        validators=[MinValueValidator(Decimal("0.000"))],
    )
    discount_price = models.DecimalField(
        "سعر الخصم (د.ك)",
        max_digits=13,
        decimal_places=3,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.000"))],
    )
    stock_quantity = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Product"
        verbose_name_plural = "Products"
        indexes = [
            models.Index(
                fields=["is_active", "-created_at"],
                name="product_active_created_idx",
            ),
            models.Index(
                fields=["category", "is_active"],
                name="product_category_active_idx",
            ),
            models.Index(
                fields=["vendor", "is_active"],
                name="product_vendor_active_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(price__gte=0),
                name="product_price_non_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(stock_quantity__gte=0),
                name="product_stock_non_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(discount_price__isnull=True)
                | models.Q(discount_price__gte=0),
                name="product_discount_non_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(discount_price__isnull=True)
                | models.Q(discount_price__lte=models.F("price")),
                name="product_discount_lte_price",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = generate_unique_slug(self, self.title)
        else:
            self.slug = slugify(self.slug)
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        if (
            self.discount_price is not None
            and self.price is not None
            and self.discount_price > self.price
        ):
            raise ValidationError(
                {"discount_price": "Discount price cannot be greater than the price."}
            )

    @property
    def effective_price(self):
        if self.discount_price is not None and self.discount_price < self.price:
            return self.discount_price
        return self.price

    @property
    def discount_percentage(self):
        if self.price <= 0 or self.effective_price >= self.price:
            return Decimal("0.00")
        discount = ((self.price - self.effective_price) / self.price) * Decimal("100")
        return discount.quantize(Decimal("0.01"))

    def __str__(self):
        return self.title


class ProductSpecification(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="specifications",
    )
    spec_name = models.CharField(max_length=100)
    spec_value = models.CharField(max_length=255)

    class Meta:
        ordering = ("id",)
        verbose_name = "Product specification"
        verbose_name_plural = "Product specifications"
        constraints = [
            models.UniqueConstraint(
                fields=["product", "spec_name"],
                name="unique_product_specification_name",
            )
        ]

    def __str__(self):
        return f"{self.spec_name}: {self.spec_value}"


class ProductMedia(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="media",
    )
    image = models.ImageField(
        upload_to=product_image_upload_path,
        blank=True,
        null=True,
        help_text="Standard product image used by cards and galleries.",
    )
    model_3d = models.FileField(
        upload_to=product_model_upload_path,
        blank=True,
        null=True,
        validators=[FileExtensionValidator(allowed_extensions=["glb", "gltf"])],
        help_text="Optional Three.js-compatible .glb or .gltf asset.",
    )
    is_Feature = models.BooleanField(
        default=False,
        help_text="Marks the primary image or primary 3D asset.",
    )

    class Meta:
        ordering = ("-is_Feature", "id")
        verbose_name = "Product media"
        verbose_name_plural = "Product media"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(image__isnull=False)
                | models.Q(model_3d__isnull=False),
                name="product_media_has_asset",
            )
        ]

    def clean(self):
        super().clean()
        if not self.image and not self.model_3d:
            raise ValidationError("Provide an image, a 3D model, or both.")

    def __str__(self):
        return f"Media for {self.product.title}"


class ProductFeature(models.Model):
    """Optional workshop finish or add-on sold together with a product.

    A customer may buy the same product with different finishes (for example a
    walnut stain versus a natural oak finish). Each combination of product and
    feature becomes its own line inside the session cart, priced at
    ``product.effective_price + feature.additional_price``.
    """

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="features",
        verbose_name="المنتج",
    )
    name = models.CharField("اسم الخيار", max_length=120)
    description = models.TextField("وصف الخيار", blank=True)
    additional_price = models.DecimalField(
        "سعر الإضافة (د.ك)",
        max_digits=13,
        decimal_places=3,
        default=Decimal("0.000"),
        validators=[MinValueValidator(Decimal("0.000"))],
    )
    is_active = models.BooleanField("مفعّل", default=True)
    sort_order = models.PositiveSmallIntegerField("ترتيب العرض", default=0)

    class Meta:
        ordering = ("sort_order", "id")
        verbose_name = "Product feature"
        verbose_name_plural = "Product features"
        constraints = [
            models.UniqueConstraint(
                fields=["product", "name"],
                name="unique_product_feature_name",
            ),
            models.CheckConstraint(
                condition=models.Q(additional_price__gte=0),
                name="feature_price_non_negative",
            ),
        ]

    def __str__(self):
        return f"{self.product.title} — {self.name}"


class Order(models.Model):
    """A customer order, supporting both guests and signed-in accounts.

    Money is stored with three decimal places throughout so Kuwaiti Dinar
    fils survive every multiplication and aggregation exactly.
    """

    class Governorate(models.TextChoices):
        CAPITAL = "capital", "العاصمة"
        HAWALLI = "hawalli", "حولي"
        FARWANIYA = "farwaniya", "الفروانية"
        MUBARAK_AL_KABEER = "mubarak_al_kabeer", "مبارك الكبير"
        AHMADI = "ahmadi", "الأحمدي"
        JAHRA = "jahra", "الجهراء"

    class PaymentMethod(models.TextChoices):
        COD = "cod", "الدفع عند الاستلام"
        KNET = "knet", "كي نت (محاكاة)"
        CREDIT_CARD = "credit_card", "بطاقة ائتمانية (محاكاة)"

    class PaymentStatus(models.TextChoices):
        PENDING = "pending", "في انتظار الدفع"
        PAID = "paid", "تم الدفع بنجاح"
        FAILED = "failed", "فشلت عملية الدفع"

    class Status(models.TextChoices):
        CONFIRMED = "confirmed", "تم تأكيد الطلب"
        WOOD_PREP = "wood_prep", "تجهيز واختيار الأخشاب"
        CARPENTRY = "carpentry", "أعمال القص والنجارة"
        VARNISHING = "varnishing", "التشطيب والدهان والتلميع"
        QUALITY_PACKING = "quality_packing", "فحص الجودة والتغليف"
        DELIVERY_SCHEDULED = "delivery_scheduled", "تمت جدولة موعد التوصيل"
        OUT_FOR_DELIVERY = "out_for_delivery", "خرج للتوصيل والتركيب"
        DELIVERED = "delivered", "تم التسليم بنجاح"
        CANCELLED = "cancelled", "ملغي ومسترجع"

    order_number = models.CharField(
        "رقم الطلب",
        max_length=32,
        unique=True,
        editable=False,
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
        verbose_name="العميل المسجل",
    )
    full_name = models.CharField("الاسم الكامل", max_length=150)
    phone_number = models.CharField(
        "رقم الهاتف",
        max_length=20,
        help_text="رقم كويتي للتنسيق عبر واتساب بخصوص التوصيل والتركيب.",
    )
    email = models.EmailField("البريد الإلكتروني", blank=True, null=True)

    governorate = models.CharField(
        "المحافظة",
        max_length=32,
        choices=Governorate.choices,
        default=Governorate.CAPITAL,
    )
    area = models.CharField("المنطقة", max_length=100)
    block = models.CharField("القطعة", max_length=20)
    street = models.CharField("الشارع", max_length=100)
    building_house = models.CharField("المبنى / المنزل", max_length=50)
    apartment_floor = models.CharField(
        "الدور / الشقة",
        max_length=50,
        blank=True,
        null=True,
    )
    delivery_notes = models.TextField(
        "ملاحظات التوصيل والورشة",
        blank=True,
        null=True,
    )

    subtotal = models.DecimalField(
        "المجموع الفرعي (د.ك)",
        max_digits=10,
        decimal_places=3,
        default=Decimal("0.000"),
        validators=[MinValueValidator(Decimal("0.000"))],
    )
    delivery_fee = models.DecimalField(
        "رسوم التوصيل (د.ك)",
        max_digits=10,
        decimal_places=3,
        default=Decimal("0.000"),
        validators=[MinValueValidator(Decimal("0.000"))],
    )
    total_price = models.DecimalField(
        "إجمالي الطلب (د.ك)",
        max_digits=10,
        decimal_places=3,
        default=Decimal("0.000"),
        validators=[MinValueValidator(Decimal("0.000"))],
    )

    payment_method = models.CharField(
        "طريقة الدفع",
        max_length=20,
        choices=PaymentMethod.choices,
        default=PaymentMethod.COD,
    )
    payment_status = models.CharField(
        "حالة الدفع",
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.PENDING,
    )
    transaction_id = models.CharField(
        "معرّف العملية",
        max_length=100,
        blank=True,
        null=True,
    )

    status = models.CharField(
        "حالة الطلب",
        max_length=20,
        choices=Status.choices,
        default=Status.CONFIRMED,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Order"
        verbose_name_plural = "Orders"
        indexes = [
            models.Index(
                fields=["customer", "-created_at"],
                name="order_customer_created_idx",
            ),
            models.Index(
                fields=["status", "-created_at"],
                name="order_status_created_idx",
            ),
            models.Index(
                fields=["payment_status", "-created_at"],
                name="order_payment_created_idx",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self.order_number:
            self.order_number = self._generate_order_number()
            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                kwargs["update_fields"] = set(update_fields) | {"order_number"}
        super().save(*args, **kwargs)

    @classmethod
    def _generate_order_number(cls):
        """Return a unique human-friendly reference such as ``WRB-2026-A7K2M``."""
        year = timezone.localdate().year
        alphabet = string.ascii_uppercase + string.digits
        while True:
            candidate = f"WRB-{year}-{''.join(secrets.choice(alphabet) for _ in range(5))}"
            if not cls.objects.filter(order_number=candidate).exists():
                return candidate

    def get_whatsapp_url(self):
        """Return a WhatsApp click-to-chat link with the order summary filled in.

        The customer can open this link after checkout to send the workshop the
        order reference, name, total, payment method, and delivery area in one
        tap. ``wa.me`` expects the international number as digits only.
        """
        phone = "201507155118"
        msg = (
            f"مرحباً مصنع وربة، قمت بإتمام الطلب برقم: ({self.order_number})\n"
            f"الاسم: {self.full_name}\n"
            f"المبلغ الإجمالي: {self.total_price:.3f} د.ك\n"
            f"طريقة الدفع: {self.get_payment_method_display()}\n"
            f"العنوان: محافظة {self.get_governorate_display()}، منطقة {self.area}\n"
            f"أود متابعة حالة التصنيع والتوصيل."
        )
        return f"https://wa.me/{phone}?text={urllib.parse.quote(msg)}"

    def __str__(self):
        identifier = self.order_number or f"#{self.pk}"
        return f"{identifier} — {self.full_name} ({self.get_status_display()})"


class OrderItem(models.Model):
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_items",
    )
    product_title = models.CharField("اسم المنتج عند الشراء", max_length=255)
    selected_features = models.JSONField(
        "التخصيصات المختارة",
        default=dict,
        blank=True,
    )
    unit_price = models.DecimalField(
        "سعر الوحدة (د.ك)",
        max_digits=10,
        decimal_places=3,
    )
    quantity = models.PositiveIntegerField("الكمية", default=1)
    line_total = models.DecimalField(
        "إجمالي البند (د.ك)",
        max_digits=10,
        decimal_places=3,
    )

    class Meta:
        ordering = ("id",)
        verbose_name = "Order item"
        verbose_name_plural = "Order items"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="order_item_quantity_positive",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self.product_title and self.product_id:
            self.product_title = self.product.title
        self.line_total = (
            (self.unit_price or Decimal("0.000")) * (self.quantity or 0)
        ).quantize(Decimal("0.001"))

        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            fields = set(update_fields) | {"line_total"}
            if self.product_title:
                fields.add("product_title")
            kwargs["update_fields"] = fields

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.quantity} × {self.product_title}"


@receiver(post_delete, sender=ProductMedia)
def delete_product_media_files(sender, instance, **kwargs):
    """Delete physical image/3D files after the database delete commits."""
    file_fields = (instance.image, instance.model_3d)
    for file_field in file_fields:
        if not file_field or not file_field.name:
            continue
        storage = file_field.storage
        file_name = file_field.name
        transaction.on_commit(
            lambda storage=storage, file_name=file_name: _delete_stored_file(
                storage,
                file_name,
            )
        )
