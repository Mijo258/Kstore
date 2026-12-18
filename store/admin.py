from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html, format_html_join

from analytics.models import SiteVisit
from store.currency import format_kwd
from store.models import (
    Category,
    Order,
    OrderItem,
    Product,
    ProductFeature,
    ProductMedia,
    ProductSpecification,
)
from store.services import OrderService, quantize_money


ORDER_STATUS_STATES = {
    Order.Status.CONFIRMED: "blue",
    Order.Status.WOOD_PREP: "indigo",
    Order.Status.CARPENTRY: "amber",
    Order.Status.VARNISHING: "purple",
    Order.Status.QUALITY_PACKING: "teal",
    Order.Status.DELIVERY_SCHEDULED: "sky",
    Order.Status.OUT_FOR_DELIVERY: "orange",
    Order.Status.DELIVERED: "emerald",
    Order.Status.CANCELLED: "red",
}

ORDER_STATUS_ICONS = {
    Order.Status.CONFIRMED: "",
    Order.Status.WOOD_PREP: "🪵",
    Order.Status.CARPENTRY: "🪚",
    Order.Status.VARNISHING: "🎨",
    Order.Status.QUALITY_PACKING: "📦",
    Order.Status.DELIVERY_SCHEDULED: "📅",
    Order.Status.OUT_FOR_DELIVERY: "🚚",
    Order.Status.DELIVERED: "✅",
    Order.Status.CANCELLED: "⚠️",
}

ORDER_STATUS_LABELS = {
    Order.Status.CONFIRMED: "تم التأكيد",
    Order.Status.WOOD_PREP: "تجهيز الأخشاب",
    Order.Status.CARPENTRY: "أعمال النجارة",
    Order.Status.VARNISHING: "التشطيب والدهان",
    Order.Status.QUALITY_PACKING: "الفحص والتغليف",
    Order.Status.DELIVERY_SCHEDULED: "جدولة التوصيل",
    Order.Status.OUT_FOR_DELIVERY: "خرج للتوصيل",
    Order.Status.DELIVERED: "تم التسليم بنجاح",
    Order.Status.CANCELLED: "ملغي",
}

ACTIVE_ORDER_STATUSES = (
    Order.Status.CONFIRMED,
    Order.Status.WOOD_PREP,
    Order.Status.CARPENTRY,
    Order.Status.VARNISHING,
    Order.Status.QUALITY_PACKING,
    Order.Status.DELIVERY_SCHEDULED,
    Order.Status.OUT_FOR_DELIVERY,
)

WORKSHOP_QUEUE_STATUSES = (
    Order.Status.WOOD_PREP,
    Order.Status.CARPENTRY,
    Order.Status.VARNISHING,
    Order.Status.QUALITY_PACKING,
)

PAYMENT_STATUS_STATES = {
    Order.PaymentStatus.PAID: "teal",
    Order.PaymentStatus.PENDING: "ochre",
    Order.PaymentStatus.FAILED: "coral",
}

PAYMENT_STATUS_ICONS = {
    Order.PaymentStatus.PAID: "✓",
    Order.PaymentStatus.PENDING: "⏳",
    Order.PaymentStatus.FAILED: "✕",
}

PAYMENT_METHOD_ICONS = {
    Order.PaymentMethod.COD: "💵",
    Order.PaymentMethod.KNET: "🏦",
    Order.PaymentMethod.CREDIT_CARD: "💳",
}

TOP_LEVEL_METRIC_KEYS = (
    "total_paid_revenue",
    "pending_cod_revenue",
    "total_orders_count",
    "crafting_queue_count",
    "out_for_delivery_count",
    "paid_orders_count",
    "pending_cod_orders_count",
    "pending_payment_orders_count",
    "pending_orders_count",
    "confirmed_orders_count",
    "wood_prep_count",
    "carpentry_count",
    "varnishing_count",
    "quality_packing_count",
    "delivery_scheduled_count",
    "delivered_orders_count",
    "cancelled_orders_count",
    "revenue_axis",
    "revenue_data",
    "revenue_chart",
    "recent_orders",
)


def _monthly_revenue(orders):
    today = timezone.localdate()
    current_month = today.year * 12 + today.month - 1
    months = [
        date(month // 12, month % 12 + 1, 1)
        for month in range(current_month - 5, current_month + 2)
    ]
    tz = timezone.get_current_timezone()
    boundaries = [datetime.combine(month, time.min, tzinfo=tz) for month in months]
    buckets = {
        f"month_{i}": Sum(
            "total_price",
            filter=Q(created_at__gte=start, created_at__lt=end),
            default=Decimal("0"),
        )
        for i, (start, end) in enumerate(zip(boundaries, boundaries[1:]))
    }
    totals = orders.filter(
        created_at__gte=boundaries[0], created_at__lt=boundaries[-1]
    ).aggregate(**buckets)
    peak = max(totals.values()) or Decimal("1")
    periods = [
        {
            "month": month,
            "total": totals[f"month_{i}"],
            "x": 20 + i * 104,
            "y": 134 - round(112 * totals[f"month_{i}"] / peak, 2),
        }
        for i, month in enumerate(months[:-1])
    ]
    points = " ".join(f"{p['x']},{p['y']}" for p in periods)
    return {"periods": periods, "points": points, "area": f"20,134 {points} 540,134"}


def _daily_revenue(orders, days=30):
    """Aggregate non-cancelled order totals for the last ``days`` local days."""
    today = timezone.localdate()
    start_day = today - timedelta(days=days - 1)
    tz = timezone.get_current_timezone()
    start = datetime.combine(start_day, time.min, tzinfo=tz)
    end = datetime.combine(today + timedelta(days=1), time.min, tzinfo=tz)

    rows = (
        orders.exclude(status=Order.Status.CANCELLED)
        .filter(created_at__gte=start, created_at__lt=end)
        .annotate(day=TruncDate("created_at", tzinfo=tz))
        .values("day")
        .annotate(total=Sum("total_price", default=Decimal("0.000")))
        .order_by("day")
    )
    by_day = {
        row["day"]: quantize_money(row["total"] or Decimal("0.000"))
        for row in rows
    }
    day_list = [start_day + timedelta(days=offset) for offset in range(days)]
    totals = [by_day.get(day, Decimal("0.000")) for day in day_list]
    peak = max(totals) if totals else Decimal("0.000")
    chart_peak = peak if peak > 0 else Decimal("1.000")
    step = 520 / max(days - 1, 1)
    periods = []
    for index, (day, total) in enumerate(zip(day_list, totals)):
        x = round(20 + index * step, 2)
        y = round(134 - 112 * total / chart_peak, 2)
        periods.append(
            {
                "date": day,
                "label": day.strftime("%m/%d"),
                "total": total,
                "x": x,
                "y": y,
            }
        )
    points = " ".join(f"{period['x']},{period['y']}" for period in periods)
    area = f"20,134 {points} 540,134"
    return (
        [day.strftime("%m/%d") for day in day_list],
        totals,
        {
            "periods": periods,
            "points": points,
            "area": area,
            "peak": peak,
            "total": quantize_money(sum(totals, Decimal("0.000"))),
            "days": days,
        },
    )


def _unique_visitor_ips():
    return (
        SiteVisit.objects.filter(ip_address__isnull=False)
        .values("ip_address")
        .distinct()
        .count()
    )


def dashboard_metrics(site, request):
    metrics = {}
    order_access = False
    for model, key in (
        (Order, "orders"),
        (SiteVisit, "visits"),
        (get_user_model(), "users"),
    ):
        model_admin = site.get_model_admin(model)
        if not (
            model_admin.has_module_permission(request)
            and model_admin.has_view_or_change_permission(request)
        ):
            continue
        objects = model_admin.get_queryset(request)
        if model is Order:
            order_access = True
            orders = objects.aggregate(
                total_revenue=Sum("total_price", default=Decimal("0")),
                total_orders=Count("id"),
                completed_orders=Count("id", filter=Q(status=Order.Status.DELIVERED)),
                active_orders=Count(
                    "id",
                    filter=Q(status__in=ACTIVE_ORDER_STATUSES),
                ),
            )
            orders["average_order"] = (
                orders["total_revenue"] / orders["total_orders"]
                if orders["total_orders"]
                else Decimal("0")
            )
            metrics["orders"] = orders
            metrics["trend"] = _monthly_revenue(objects)

            live = objects.exclude(status=Order.Status.CANCELLED).aggregate(
                total_paid_revenue=Sum(
                    "total_price",
                    filter=Q(payment_status=Order.PaymentStatus.PAID),
                    default=Decimal("0.000"),
                ),
                pending_cod_revenue=Sum(
                    "total_price",
                    filter=Q(
                        payment_method=Order.PaymentMethod.COD,
                        payment_status=Order.PaymentStatus.PENDING,
                    ),
                    default=Decimal("0.000"),
                ),
                total_orders_count=Count("id"),
                crafting_queue_count=Count(
                    "id", filter=Q(status__in=WORKSHOP_QUEUE_STATUSES)
                ),
                out_for_delivery_count=Count(
                    "id", filter=Q(status=Order.Status.OUT_FOR_DELIVERY)
                ),
                paid_orders_count=Count(
                    "id", filter=Q(payment_status=Order.PaymentStatus.PAID)
                ),
                pending_cod_orders_count=Count(
                    "id",
                    filter=Q(
                        payment_method=Order.PaymentMethod.COD,
                        payment_status=Order.PaymentStatus.PENDING,
                    ),
                ),
                pending_payment_orders_count=Count(
                    "id", filter=Q(payment_status=Order.PaymentStatus.PENDING)
                ),
                pending_orders_count=Count(
                    "id", filter=Q(status=Order.Status.CONFIRMED)
                ),
                confirmed_orders_count=Count(
                    "id", filter=Q(status=Order.Status.CONFIRMED)
                ),
                wood_prep_count=Count(
                    "id", filter=Q(status=Order.Status.WOOD_PREP)
                ),
                carpentry_count=Count(
                    "id", filter=Q(status=Order.Status.CARPENTRY)
                ),
                varnishing_count=Count(
                    "id", filter=Q(status=Order.Status.VARNISHING)
                ),
                quality_packing_count=Count(
                    "id", filter=Q(status=Order.Status.QUALITY_PACKING)
                ),
                delivery_scheduled_count=Count(
                    "id", filter=Q(status=Order.Status.DELIVERY_SCHEDULED)
                ),
                delivered_orders_count=Count(
                    "id", filter=Q(status=Order.Status.DELIVERED)
                ),
            )
            for money_key in ("total_paid_revenue", "pending_cod_revenue"):
                live[money_key] = quantize_money(live[money_key])
            live["cancelled_orders_count"] = objects.filter(
                status=Order.Status.CANCELLED
            ).count()
            metrics.update(live)
            axis, data, chart = _daily_revenue(objects)
            metrics["revenue_axis"] = axis
            metrics["revenue_data"] = data
            metrics["revenue_chart"] = chart
            metrics["recent_orders"] = list(
                objects.select_related("customer").order_by("-created_at")[:5]
            )
        else:
            metrics[key] = objects.count()
    if order_access and "visits" in metrics:
        metrics["traffic"] = {
            "total_visits": metrics["visits"],
            "unique_ips": _unique_visitor_ips(),
        }
    return metrics


def _kwd_cell(value):
    if value is not None:
        return format_html('<bdi dir="ltr">{}</bdi>', format_kwd(value))


def _status_pill(label, state, icon=None):
    """Render a Glassy Admin pill using its existing ``gd-status`` tokens."""
    if icon:
        return format_html(
            '<span class="gd-status" data-state="{}"><span aria-hidden="true">{}</span> {}</span>',
            state,
            icon,
            label,
        )
    return format_html(
        '<span class="gd-status" data-state="{}">{}</span>',
        state,
        label,
    )


@admin.display(description="إجمالي البند (د.ك)")
def line_total_display(item):
    if item is None or item.pk is None:
        return "—"
    return _kwd_cell(item.line_total)


@admin.display(description="الصورة")
def order_item_thumbnail(item):
    """Show the product's primary image inside the order inline."""
    if item is None or item.pk is None or item.product_id is None:
        return "—"
    media = next(
        (asset for asset in item.product.media.all() if asset.image),
        None,
    )
    if media is None:
        return "—"
    return format_html(
        '<img src="{}" alt="" loading="lazy" '
        'style="width:44px;height:44px;border-radius:8px;object-fit:cover;'
        'border:1px solid var(--gd-line, rgba(91, 57, 31, .23));">',
        media.image.url,
    )


@admin.display(description="التخصيصات")
def order_item_customizations(item):
    """Render the JSON snapshot of selected wood finishes and options."""
    if item is None:
        return "—"
    features = item.selected_features
    if not features:
        return "—"
    if isinstance(features, dict):
        pairs = [(str(key), str(value)) for key, value in features.items()]
        return format_html_join(
            "<br>",
            "<span><bdi>{}</bdi>: <bdi>{}</bdi></span>",
            pairs,
        )
    if isinstance(features, (list, tuple)):
        return format_html_join(
            "<br>",
            "<span><bdi>{}</bdi></span>",
            ((str(value),) for value in features),
        )
    return str(features)


@admin.display(description="التخصيصات")
def order_item_formatted_features(item):
    """Render wood finish snapshots as a compact Arabic specification line."""
    if item is None:
        return "—"
    features = item.selected_features
    pairs = []
    if isinstance(features, dict):
        feature_name = features.get("feature_name")
        if feature_name:
            pairs.append(("التشطيب", str(feature_name)))
        for key, value in features.items():
            if key in ("feature_id", "feature_name") or not value:
                continue
            pairs.append((str(key), str(value)))
    elif isinstance(features, (list, tuple)):
        pairs = [("خيار", str(value)) for value in features if value]
    if not pairs:
        return format_html(
            '<span class="gd-tag">التشطيب الأساسي</span>'
        )
    return format_html_join(
        " | ",
        '<span class="gd-tag"><bdi>{}</bdi>: <bdi>{}</bdi></span>',
        pairs,
    )


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "active_product_count", "description")
    search_fields = ("name", "description")
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("name",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            active_products=Count(
                "products",
                filter=Q(products__is_active=True),
            )
        )

    @admin.display(description="Active products", ordering="active_products")
    def active_product_count(self, obj):
        return obj.active_products


class ProductSpecificationInline(admin.TabularInline):
    model = ProductSpecification
    extra = 1
    fields = ("spec_name", "spec_value")
    verbose_name = "Specification"
    verbose_name_plural = "Specifications"


class ProductMediaInline(admin.TabularInline):
    model = ProductMedia
    extra = 1
    fields = ("image", "model_3d", "is_Feature")
    verbose_name = "Media asset"
    verbose_name_plural = "Media assets"


class ProductFeatureInline(admin.TabularInline):
    model = ProductFeature
    extra = 1
    fields = ("name", "additional_price", "is_active", "sort_order")
    verbose_name = "Finish / add-on"
    verbose_name_plural = "Finishes and add-ons"


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "vendor",
        "category",
        "price_display",
        "discount_price_display",
        "stock_quantity",
        "is_active",
        "created_at",
    )
    list_filter = ("is_active", "category", "vendor", "created_at")
    search_fields = ("title", "description", "slug", "vendor__username")
    prepopulated_fields = {"slug": ("title",)}
    readonly_fields = ("created_at", "updated_at")
    inlines = (ProductFeatureInline, ProductSpecificationInline, ProductMediaInline)
    list_per_page = 50
    date_hierarchy = "created_at"
    fieldsets = (
        (
            "Product",
            {
                "fields": (
                    "title",
                    "slug",
                    "description",
                    "vendor",
                    "category",
                    "is_active",
                )
            },
        ),
        (
            "Pricing and stock",
            {"fields": ("price", "discount_price", "stock_quantity")},
        ),
        (
            "Timestamps",
            {"fields": ("created_at", "updated_at")},
        ),
    )

    @admin.display(description="السعر (د.ك)", ordering="price")
    def price_display(self, obj):
        return _kwd_cell(obj.price)

    @admin.display(description="سعر الخصم (د.ك)", ordering="discount_price")
    def discount_price_display(self, obj):
        return _kwd_cell(obj.discount_price)


@admin.register(ProductSpecification)
class ProductSpecificationAdmin(admin.ModelAdmin):
    list_display = ("product", "spec_name", "spec_value")
    search_fields = ("product__title", "spec_name", "spec_value")
    list_filter = ("spec_name",)


@admin.register(ProductMedia)
class ProductMediaAdmin(admin.ModelAdmin):
    list_display = ("product", "image", "model_3d", "is_Feature")
    search_fields = ("product__title",)
    list_filter = ("is_Feature",)


@admin.register(ProductFeature)
class ProductFeatureAdmin(admin.ModelAdmin):
    list_display = ("name", "product", "additional_price_display", "is_active", "sort_order")
    list_select_related = ("product",)
    search_fields = ("name", "product__title")
    list_filter = ("is_active",)
    list_editable = ("is_active", "sort_order")

    @admin.display(description="سعر الإضافة (د.ك)", ordering="additional_price")
    def additional_price_display(self, obj):
        return _kwd_cell(obj.additional_price)


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False
    fields = (
        order_item_thumbnail,
        "product",
        "product_title",
        order_item_formatted_features,
        "unit_price",
        "quantity",
        line_total_display,
    )
    readonly_fields = (
        order_item_thumbnail,
        "product_title",
        order_item_formatted_features,
        line_total_display,
    )
    verbose_name = "بند الطلب"
    verbose_name_plural = "بنود الطلب"

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("product")
            .prefetch_related("product__media")
        )


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "order_link",
        "full_name",
        "phone_whatsapp",
        "governorate",
        "total_display",
        "payment_method_badge",
        "payment_status_badge",
        "status_badge",
        "created_at",
    )
    list_select_related = ("customer",)
    list_filter = (
        "status",
        "payment_status",
        "payment_method",
        "governorate",
        "created_at",
    )
    search_fields = (
        "order_number",
        "full_name",
        "phone_number",
        "area",
        "street",
        "transaction_id",
    )
    readonly_fields = (
        "order_number",
        "customer",
        "subtotal",
        "delivery_fee",
        "total_price",
        "payment_method",
        "transaction_id",
        "created_at",
        "updated_at",
    )
    inlines = (OrderItemInline,)
    date_hierarchy = "created_at"
    list_per_page = 50
    actions = (
        "mark_as_wood_prep",
        "mark_as_carpentry",
        "mark_as_varnishing",
        "mark_as_quality_packing",
        "mark_as_delivery_scheduled",
        "mark_as_out_for_delivery",
        "mark_as_delivered_and_settled",
        "cancel_order_and_restore_inventory",
    )
    fieldsets = (
        (
            "معلومات الطلب وهوية العميل",
            {
                "fields": (
                    "order_number",
                    "customer",
                    "full_name",
                    "phone_number",
                    "email",
                )
            },
        ),
        (
            "عنوان التوصيل التفصيلي في الكويت",
            {
                "fields": (
                    "governorate",
                    "area",
                    "block",
                    "street",
                    "building_house",
                    "apartment_floor",
                    "delivery_notes",
                )
            },
        ),
        (
            "البيانات المالية وحالة الدفع",
            {
                "fields": (
                    "subtotal",
                    "delivery_fee",
                    "total_price",
                    "payment_method",
                    "payment_status",
                    "transaction_id",
                )
            },
        ),
        (
            "حالة التنفيذ والمتابعة في الورشة",
            {
                "fields": (
                    "status",
                    "created_at",
                    "updated_at",
                )
            },
        ),
    )

    def get_readonly_fields(self, request, obj=None):
        if obj is None:
            return ("order_number", "created_at", "updated_at")
        return self.readonly_fields

    @admin.display(description="رقم الطلب", ordering="order_number")
    def order_link(self, obj):
        url = reverse("admin:store_order_change", args=[obj.pk])
        return format_html(
            '<strong><a class="gd-order-ref" href="{}">{}</a></strong>',
            url,
            obj.order_number,
        )

    @admin.display(description="الهاتف / واتساب", ordering="phone_number")
    def phone_whatsapp(self, obj):
        if obj is None or not obj.phone_number:
            return "—"
        digits = "".join(char for char in obj.phone_number if char.isdigit())
        return format_html(
            '<span class="gd-phone-cell">'
            '<bdi dir="ltr">{}</bdi>'
            '<a class="gd-wa-badge" href="https://wa.me/{}" target="_blank" '
            'rel="noopener noreferrer" title="محادثة واتساب مع العميل" '
            'aria-label="محادثة واتساب مع {}">واتساب</a>'
            '</span>',
            obj.phone_number,
            digits,
            obj.full_name,
        )

    @admin.display(description="إجمالي الطلب (د.ك)", ordering="total_price")
    def total_display(self, obj):
        return _kwd_cell(obj.total_price)

    @admin.display(description="طريقة الدفع", ordering="payment_method")
    def payment_method_badge(self, obj):
        state = (
            "ochre"
            if obj.payment_method == Order.PaymentMethod.COD
            else "teal"
        )
        return _status_pill(
            obj.get_payment_method_display(),
            state,
            PAYMENT_METHOD_ICONS.get(obj.payment_method, "💳"),
        )

    @admin.display(description="حالة الدفع", ordering="payment_status")
    def payment_status_badge(self, obj):
        state = PAYMENT_STATUS_STATES.get(obj.payment_status, "ochre")
        return _status_pill(
            obj.get_payment_status_display(),
            state,
            PAYMENT_STATUS_ICONS.get(obj.payment_status, "⏳"),
        )

    @admin.display(description="حالة الطلب", ordering="status")
    def status_badge(self, obj):
        state = ORDER_STATUS_STATES.get(obj.status, "amber")
        label = ORDER_STATUS_LABELS.get(obj.status, obj.get_status_display())
        icon = ORDER_STATUS_ICONS.get(obj.status, "")
        if icon:
            return format_html(
                '<span class="gd-status" data-state="{}">{} {}</span>',
                state,
                label,
                icon,
            )
        return format_html(
            '<span class="gd-status" data-state="{}">{}</span>',
            state,
            label,
        )

    def _transition_status(self, request, queryset, status, label):
        updated = queryset.exclude(status=Order.Status.CANCELLED).update(
            status=status,
            updated_at=timezone.now(),
        )
        if updated:
            self.message_user(
                request,
                f"تم تحويل {updated} طلب إلى «{label}».",
                messages.SUCCESS,
            )
        else:
            self.message_user(
                request,
                "لم يتم تحويل أي طلب؛ الطلبات المحددة ملغاة مسبقاً.",
                messages.WARNING,
            )

    @admin.action(description="🪵 1. تحويل إلى: تجهيز واختيار الأخشاب")
    def mark_as_wood_prep(self, request, queryset):
        self._transition_status(
            request, queryset, Order.Status.WOOD_PREP, "تجهيز واختيار الأخشاب"
        )

    @admin.action(description="🪚 2. تحويل إلى: أعمال القص والنجارة")
    def mark_as_carpentry(self, request, queryset):
        self._transition_status(
            request, queryset, Order.Status.CARPENTRY, "أعمال القص والنجارة"
        )

    @admin.action(description="🎨 3. تحويل إلى: التشطيب والدهان والتلميع")
    def mark_as_varnishing(self, request, queryset):
        self._transition_status(
            request, queryset, Order.Status.VARNISHING, "التشطيب والدهان والتلميع"
        )

    @admin.action(description="📦 4. تحويل إلى: فحص الجودة والتغليف")
    def mark_as_quality_packing(self, request, queryset):
        self._transition_status(
            request, queryset, Order.Status.QUALITY_PACKING, "فحص الجودة والتغليف"
        )

    @admin.action(description="📅 5. تحويل إلى: تمت جدولة موعد التوصيل")
    def mark_as_delivery_scheduled(self, request, queryset):
        self._transition_status(
            request, queryset, Order.Status.DELIVERY_SCHEDULED, "تمت جدولة موعد التوصيل"
        )

    @admin.action(description="🚚 6. تحويل إلى: خرج للتوصيل والتركيب")
    def mark_as_out_for_delivery(self, request, queryset):
        self._transition_status(
            request, queryset, Order.Status.OUT_FOR_DELIVERY, "خرج للتوصيل والتركيب"
        )

    @admin.action(description="✅ 7. تحويل إلى: تم التسليم بنجاح (وتأكيد استلام الدفع)")
    def mark_as_delivered_and_settled(self, request, queryset):
        delivered = 0
        settled = 0
        skipped = 0
        with transaction.atomic():
            for order in queryset.select_for_update():
                if order.status == Order.Status.CANCELLED:
                    skipped += 1
                    continue
                update_fields = ["status", "updated_at"]
                order.status = Order.Status.DELIVERED
                if (
                    order.payment_method == Order.PaymentMethod.COD
                    and order.payment_status == Order.PaymentStatus.PENDING
                ):
                    order.payment_status = Order.PaymentStatus.PAID
                    update_fields.append("payment_status")
                    settled += 1
                order.save(update_fields=update_fields)
                delivered += 1
        level = messages.SUCCESS if delivered else messages.WARNING
        detail = (
            f"تم تعليم {delivered} طلب كـ «تم التسليم» "
            f"وتحصيل {settled} مبلغ دفع عند الاستلام."
        )
        if skipped:
            detail += f" تم تجاهل {skipped} طلب ملغي."
        self.message_user(request, detail, level)

    @admin.action(description="⚠️ إلغاء الطلبات واسترجاع المخزون للمستودع")
    def cancel_order_and_restore_inventory(self, request, queryset):
        cancelled = 0
        skipped = 0
        with transaction.atomic():
            for order in queryset.select_for_update():
                if order.status == Order.Status.CANCELLED:
                    skipped += 1
                    continue
                OrderService.restore_inventory(order)
                order.status = Order.Status.CANCELLED
                order.save(update_fields=("status", "updated_at"))
                cancelled += 1
        level = messages.SUCCESS if cancelled else messages.WARNING
        detail = f"تم إلغاء {cancelled} طلب واسترجاع كمياتها إلى المخزون."
        if skipped:
            detail += f" تم تجاهل {skipped} طلب ملغي مسبقاً."
        self.message_user(request, detail, level)


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = (
        "order",
        "product_title",
        "quantity",
        "unit_price_display",
        line_total_display,
    )
    list_select_related = ("order", "product")
    search_fields = ("order__order_number", "product_title")
    list_filter = ("order__status",)
    fields = (
        "order",
        "product",
        "product_title",
        "selected_features",
        "unit_price",
        "quantity",
        line_total_display,
    )
    readonly_fields = ("product_title", line_total_display)

    @admin.display(description="سعر الوحدة (د.ك)", ordering="unit_price")
    def unit_price_display(self, obj):
        return _kwd_cell(obj.unit_price)
