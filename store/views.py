import logging
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Prefetch, Q
from django.db.models.deletion import ProtectedError
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_http_methods, require_safe
from rest_framework import status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from store.cart import Cart, CartError
from store.currency import format_kwd
from store.exceptions import (
    EmptyCartException,
    InsufficientStockException,
    OrderProcessingException,
)
from store.forms import OrderCreateForm
from store.models import (
    Category,
    Order,
    OrderItem,
    Product,
    ProductFeature,
    ProductMedia,
)
from store.permissions import IsAdminOrReadOnly, IsVendorOrAdmin
from store.serializers import CategorySerializer, ProductSerializer
from store.services import (
    DELIVERY_FEE,
    FREE_DELIVERY_THRESHOLD,
    LAST_ORDER_SESSION_KEY,
    OrderService,
    ZERO_MONEY,
    calculate_totals,
    quantize_money,
    send_order_confirmation_email,
)

logger = logging.getLogger(__name__)


TEST_IMAGE_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

HOME_CATEGORY_ORDER = {
    "طاولات كيرم": 0,
    "طاولات ضيافة": 1,
    "أثاث مخصص": 2,
    "ديكورات خشبية": 3,
}


def _test_image_type(filename):
    if any(character in filename for character in "/\\:\x00"):
        return None
    return TEST_IMAGE_TYPES.get(Path(filename).suffix.lower())


# ---------------------------------------------------------------------------
# Session cart
# ---------------------------------------------------------------------------
CART_ADD_MESSAGE = "تمت إضافة المنتج إلى السلة"
CART_REMOVE_MESSAGE = "تم حذف المنتج من السلة"
CART_UPDATE_MESSAGE = "تم تحديث الكمية"


def _wants_json(request):
    """True for ``fetch`` calls, ``X-Requested-With``, or an explicit JSON ask."""
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return True
    if request.GET.get("format") == "json" or request.POST.get("format") == "json":
        return True
    accept = request.headers.get("accept", "")
    return "application/json" in accept and "text/html" not in accept


def _safe_redirect_target(request, fallback_name):
    """Return a validated ``next``/``Referer`` target or the fallback URL."""
    fallback_url = reverse(fallback_name)
    candidates = (
        request.POST.get("next"),
        request.GET.get("next"),
        request.META.get("HTTP_REFERER"),
    )
    for candidate in candidates:
        if candidate and url_has_allowed_host_and_scheme(
            candidate,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return candidate
    return fallback_url


def _serialize_cart_line(line):
    thumbnail_url = line["thumbnail"].url if line["thumbnail"] else ""
    return {
        "key": line["key"],
        "product_id": line["product_id"],
        "title": line["product"].title,
        "slug": line["product"].slug,
        "url": reverse("product_detail", args=[line["product"].slug]),
        "thumbnail_url": thumbnail_url,
        "feature_id": line["feature_id"],
        "feature_name": line["feature_name"],
        "quantity": line["quantity"],
        "max_quantity": line["max_quantity"],
        "in_stock": line["in_stock"],
        "unit_price": str(line["unit_price"]),
        "unit_price_display": format_kwd(line["unit_price"]),
        "line_total": str(line["line_total"]),
        "line_total_display": format_kwd(line["line_total"]),
    }


def _cart_payload(cart):
    """Full cart snapshot so the drawer can redraw itself without a reload."""
    lines = list(cart)
    subtotal = cart.get_total_price()
    return {
        "success": True,
        "cart_count": len(cart),
        "cart_lines": len(lines),
        "cart_total": str(subtotal),
        "cart_total_display": format_kwd(subtotal),
        "items": [_serialize_cart_line(line) for line in lines],
    }


def _json_error(message, status_code=400):
    return JsonResponse({"success": False, "error": message}, status=status_code)


def _cart_response(request, cart, message, redirect_name="cart_detail"):
    if _wants_json(request):
        payload = _cart_payload(cart)
        payload["message"] = message
        return JsonResponse(payload)

    messages.success(request, message)
    return redirect(_safe_redirect_target(request, redirect_name))


@require_POST
def cart_add_view(request, product_id):
    product = Product.objects.filter(pk=product_id, is_active=True).first()
    if product is None:
        if _wants_json(request):
            return _json_error("هذا المنتج غير متوفر حالياً.", status_code=404)
        raise Http404("Product not found")

    feature = None
    feature_id = (request.POST.get("feature_id") or "").strip()

    if feature_id and feature_id.lower() != "base":
        if not feature_id.isdigit():
            if _wants_json(request):
                return _json_error("خيار التشطيب المحدد غير صالح.")
            return redirect(_safe_redirect_target(request, "product_detail"))

        feature = ProductFeature.objects.filter(
            pk=int(feature_id),
            product=product,
            is_active=True,
        ).first()
        if feature is None:
            if _wants_json(request):
                return _json_error("خيار التشطيب المحدد غير متاح لهذا المنتج.", status_code=404)
            messages.error(request, "خيار التشطيب المحدد غير متاح لهذا المنتج.")
            return redirect(_safe_redirect_target(request, "product_detail"))

    try:
        cart = Cart(request)
        cart.add(
            product=product,
            quantity=request.POST.get("quantity", 1),
            feature=feature,
            override_quantity=request.POST.get("override") in ("1", "true", "True"),
        )
    except CartError as error:
        if _wants_json(request):
            return _json_error(str(error))
        messages.error(request, str(error))
        return redirect(_safe_redirect_target(request, "product_detail"))

    return _cart_response(request, cart, CART_ADD_MESSAGE)


@require_POST
def cart_remove_view(request, item_key):
    cart = Cart(request)
    removed = cart.remove(item_key)

    if _wants_json(request):
        payload = _cart_payload(cart)
        payload["success"] = True
        payload["message"] = CART_REMOVE_MESSAGE if removed else "البند غير موجود في السلة"
        return JsonResponse(payload)

    if removed:
        messages.success(request, CART_REMOVE_MESSAGE)
    return redirect(_safe_redirect_target(request, "cart_detail"))


@require_POST
def cart_update_view(request, item_key):
    cart = Cart(request)
    quantity = request.POST.get("quantity")

    if quantity in (None, ""):
        if _wants_json(request):
            return _json_error("لم يتم إرسال كمية صحيحة.")
        return redirect(_safe_redirect_target(request, "cart_detail"))

    if item_key not in cart.cart:
        if _wants_json(request):
            return _json_error("هذا البند غير موجود في السلة.", status_code=404)
        return redirect(_safe_redirect_target(request, "cart_detail"))

    try:
        cart.update_quantity(item_key, quantity)
    except CartError as error:
        if _wants_json(request):
            return _json_error(str(error))
        messages.error(request, str(error))
        return redirect(_safe_redirect_target(request, "cart_detail"))

    if _wants_json(request):
        payload = _cart_payload(cart)
        payload["item_key"] = item_key
        payload["message"] = CART_UPDATE_MESSAGE
        return JsonResponse(payload)

    return redirect(_safe_redirect_target(request, "cart_detail"))


@require_safe
def cart_detail_view(request):
    cart = Cart(request)
    lines = list(cart)
    subtotal = cart.get_total_price()
    return render(
        request,
        "store/cart_detail.html",
        {
            "cart": cart,
            "cart_items": lines,
            "cart_subtotal": subtotal,
            "cart_total": subtotal,
        },
    )


# ---------------------------------------------------------------------------
# Checkout and atomic order creation
# ---------------------------------------------------------------------------
def _checkout_totals(lines):
    """Return ``(subtotal, delivery_fee, grand_total, remaining_for_free)``."""
    subtotal = quantize_money(
        sum((line["line_total"] for line in lines), ZERO_MONEY)
    )
    subtotal, delivery_fee, grand_total = calculate_totals(subtotal)
    remaining_for_free = (
        quantize_money(FREE_DELIVERY_THRESHOLD - subtotal)
        if subtotal < FREE_DELIVERY_THRESHOLD
        else ZERO_MONEY
    )
    return subtotal, delivery_fee, grand_total, remaining_for_free


def _checkout_initial(user):
    """Pre-fill the contact card for a signed-in customer, never for guests."""
    if not getattr(user, "is_authenticated", False):
        return {}

    initial = {}
    full_name = (user.get_full_name() or "").strip() or user.get_username()
    if full_name:
        initial["full_name"] = full_name
    if user.email:
        initial["email"] = user.email
    phone_number = (getattr(user, "phone_number", "") or "").strip()
    if phone_number:
        initial["phone_number"] = phone_number
    return initial


def _checkout_context(form, cart, lines):
    subtotal, delivery_fee, grand_total, remaining_for_free = _checkout_totals(lines)
    return {
        "form": form,
        "cart": cart,
        "cart_items": lines,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "grand_total": grand_total,
        "standard_delivery_fee": DELIVERY_FEE,
        "free_delivery_threshold": FREE_DELIVERY_THRESHOLD,
        "remaining_for_free_delivery": remaining_for_free,
    }


def _can_view_order(request, order):
    """Allow only the placing customer to open this order's receipt/gateway.

    Guests are verified against ``request.session['last_order_number']``; a
    signed-in customer may also reopen an order linked to their account.
    """
    if request.session.get(LAST_ORDER_SESSION_KEY) == order.order_number:
        return True
    user = request.user
    return bool(
        user.is_authenticated
        and order.customer_id is not None
        and order.customer_id == user.pk
    )


def _order_with_items():
    """Order queryset with item products and their first real image prefetched."""
    product_images = Prefetch(
        "product__media",
        queryset=ProductMedia.objects.filter(image__isnull=False).exclude(image=""),
        to_attr="image_assets",
    )
    item_queryset = OrderItem.objects.select_related("product").prefetch_related(
        product_images
    )
    return Order.objects.prefetch_related(
        Prefetch("items", queryset=item_queryset)
    )


def _stock_shortage(lines):
    """Return ``(product, requested_qty)`` for the first aggregated shortage."""
    requested_by_product = {}
    products_by_id = {}
    for line in lines:
        product_id = line["product_id"]
        products_by_id[product_id] = line["product"]
        requested_by_product[product_id] = (
            requested_by_product.get(product_id, 0) + int(line["quantity"])
        )

    for product_id, requested_qty in requested_by_product.items():
        product = products_by_id[product_id]
        if requested_qty > product.stock_quantity:
            return product, requested_qty
    return None


@never_cache
@require_http_methods(["GET", "POST"])
def checkout_view(request):
    """Render the glassy checkout and delegate order creation to the service."""
    cart = Cart(request)
    lines = list(cart)

    if not lines:
        messages.warning(
            request,
            "سلتك فارغة حالياً. أضف قطعة خشبية واحدة على الأقل قبل إتمام الطلب.",
        )
        return redirect("cart_detail")

    # Friendly pre-check before rendering the form. The authoritative check is
    # repeated under row-level locks inside OrderService.create_order().
    shortage = _stock_shortage(lines)
    if shortage is not None:
        product, _requested_qty = shortage
        messages.error(
            request,
            f"عذراً، الكمية المتبقية من المنتج ({product.title}) هي "
            f"({product.stock_quantity}) فقط. يرجى تعديل السلة.",
        )
        return redirect("cart_detail")

    if request.method == "POST":
        form = OrderCreateForm(request.POST)
        if form.is_valid():
            try:
                order = OrderService.create_order(request, cart, form.cleaned_data)
            except EmptyCartException:
                messages.warning(
                    request,
                    "سلتك فارغة حالياً. أضف قطعة خشبية واحدة على الأقل قبل إتمام الطلب.",
                )
                return redirect("cart_detail")
            except InsufficientStockException as exc:
                messages.error(
                    request,
                    f"عذراً، الكمية المتبقية من المنتج ({exc.product_title}) هي "
                    f"({exc.available_qty}) فقط. يرجى تعديل السلة.",
                )
                return redirect("cart_detail")
            except OrderProcessingException:
                logger.exception("Order processing failed during checkout")
                messages.error(
                    request,
                    "حدث خطأ أثناء معالجة الطلب، يرجى المحاولة مرة أخرى.",
                )
                return redirect("cart_detail")
            except Exception:
                logger.exception("Unexpected error during checkout")
                messages.error(
                    request,
                    "حدث خطأ أثناء معالجة الطلب، يرجى المحاولة مرة أخرى.",
                )
                return redirect("cart_detail")

            if order.payment_method == Order.PaymentMethod.COD:
                send_order_confirmation_email(order)
                messages.success(
                    request,
                    "تم استلام طلبكم بنجاح! سيتم التواصل معكم لتأكيد التوصيل والتركيب.",
                )
                return redirect(
                    reverse(
                        "order_success",
                        kwargs={"order_number": order.order_number},
                    )
                )

            messages.info(
                request,
                f"تم حفظ طلبكم {order.order_number}. يرجى إتمام عملية الدفع للمتابعة.",
            )
            return redirect(
                reverse(
                    "simulated_payment",
                    kwargs={"order_number": order.order_number},
                )
            )

        messages.error(
            request,
            "تعذّر إتمام الطلب. يرجى مراجعة الحقول المحددة أدناه والمحاولة مرة أخرى.",
        )
    else:
        form = OrderCreateForm(initial=_checkout_initial(request.user))

    return render(
        request,
        "store/checkout.html",
        _checkout_context(form, cart, lines),
    )


@never_cache
@require_safe
def order_success_view(request, order_number):
    """Render the printable receipt for the customer who placed the order.

    A visitor may view the receipt only when signed in as the order's customer
    or when this session holds the matching ``last_order_number`` receipt key.
    Everyone else is sent home with a warning rather than told whether the
    order number exists.
    """
    order = get_object_or_404(
        _order_with_items(),
        order_number=order_number,
    )

    is_owner = (
        request.user.is_authenticated
        and order.customer == request.user
    )
    session_matches = (
        request.session.get(LAST_ORDER_SESSION_KEY) == order.order_number
    )
    if not (is_owner or session_matches):
        messages.warning(
            request,
            "لا تملك صلاحية الوصول إلى تفاصيل هذا الطلب.",
        )
        return redirect("home")

    can_simulate_payment = (
        order.payment_status == Order.PaymentStatus.PENDING
        and order.payment_method
        in (Order.PaymentMethod.KNET, Order.PaymentMethod.CREDIT_CARD)
        and order.status != Order.Status.CANCELLED
    )
    return render(
        request,
        "store/order_success.html",
        {
            "order": order,
            "items": order.items.all(),
            "whatsapp_url": order.get_whatsapp_url(),
            "can_simulate_payment": can_simulate_payment,
        },
    )


@never_cache
@require_http_methods(["GET", "POST"])
def simulated_payment_view(request, order_number):
    """Kuwait KNET / card sandbox gateway and payment callback controller.

    Access is limited to the signed-in order owner or the guest session that
    placed the order. Paid orders redirect straight to the receipt, cancelled
    or failed orders cannot be replayed, and every state transition runs under
    an order row lock inside ``transaction.atomic()``.
    """
    order = get_object_or_404(Order, order_number=order_number)

    if not _can_view_order(request, order):
        raise PermissionDenied("You are not allowed to access this order.")

    success_url = reverse(
        "order_success",
        kwargs={"order_number": order.order_number},
    )

    # Replay protection: a paid order always goes straight to its receipt.
    if order.payment_status == Order.PaymentStatus.PAID:
        return redirect(success_url)

    if order.status == Order.Status.CANCELLED:
        messages.error(request, "هذا الطلب تم إلغاؤه مسبقاً.")
        return redirect("home")

    if order.payment_status == Order.PaymentStatus.FAILED:
        messages.error(request, "فشلت عملية الدفع لهذا الطلب مسبقاً.")
        return redirect("home")

    # Cash-on-delivery orders do not pass through an online gateway.
    if order.payment_method == Order.PaymentMethod.COD:
        return redirect(success_url)

    if request.method == "POST":
        action_type = (request.POST.get("action_type") or "").strip()

        if action_type == "approve":
            with transaction.atomic():
                locked_order = Order.objects.select_for_update().get(pk=order.pk)

                if locked_order.payment_status == Order.PaymentStatus.PAID:
                    return redirect(success_url)
                if locked_order.status == Order.Status.CANCELLED:
                    messages.error(request, "هذا الطلب تم إلغاؤه مسبقاً.")
                    return redirect("home")
                if locked_order.payment_status == Order.PaymentStatus.FAILED:
                    messages.error(request, "فشلت عملية الدفع لهذا الطلب مسبقاً.")
                    return redirect("home")

                txn_id = f"KNET-TXN-{uuid4().hex[:10].upper()}"
                locked_order.payment_status = Order.PaymentStatus.PAID
                locked_order.status = Order.Status.CONFIRMED
                locked_order.transaction_id = txn_id
                locked_order.save(
                    update_fields=(
                        "payment_status",
                        "status",
                        "transaction_id",
                        "updated_at",
                    )
                )

            send_order_confirmation_email(locked_order)
            messages.success(
                request,
                "تمت عملية الدفع بنجاح عبر بوابة الدفع الإلكتروني.",
            )
            return redirect(success_url)

        if action_type == "decline":
            with transaction.atomic():
                locked_order = Order.objects.select_for_update().get(pk=order.pk)

                if locked_order.payment_status == Order.PaymentStatus.PAID:
                    return redirect(success_url)
                if locked_order.status == Order.Status.CANCELLED:
                    messages.error(request, "هذا الطلب تم إلغاؤه مسبقاً.")
                    return redirect("home")
                if locked_order.payment_status == Order.PaymentStatus.FAILED:
                    messages.error(request, "فشلت عملية الدفع لهذا الطلب مسبقاً.")
                    return redirect("home")

                OrderService.restore_inventory(locked_order)
                locked_order.payment_status = Order.PaymentStatus.FAILED
                locked_order.status = Order.Status.CANCELLED
                locked_order.save(
                    update_fields=("payment_status", "status", "updated_at")
                )

            messages.error(
                request,
                "تم إلغاء أو رفض عملية الدفع من قبل البنك. تم استرجاع المنتجات إلى المستودع.",
            )
            return redirect(reverse("checkout"))

        messages.error(request, "إجراء الدفع المطلوب غير معروف.")
        return redirect(
            reverse(
                "simulated_payment",
                kwargs={"order_number": order.order_number},
            )
        )

    return render(
        request,
        "store/simulated_gateway.html",
        {
            "order": order,
            "order_items": order.items.all(),
        },
    )


@require_safe
def home_view(request):
    categories = sorted(
        Category.objects.all(),
        key=lambda category: HOME_CATEGORY_ORDER.get(category.name, len(HOME_CATEGORY_ORDER)),
    )
    featured_media = ProductMedia.objects.filter(product_id=OuterRef("pk"), is_Feature=True)
    products = _active_products_for_cards().order_by(
        Exists(featured_media).desc(), "-created_at", "-pk"
    )[:4]
    return render(
        request,
        "index.html",
        {
            "categories": categories,
            "products": products,
            "commission_email": settings.WARBA_COMMISSION_EMAIL,
        },
    )


def _active_products_for_cards():
    card_images = (
        ProductMedia.objects.filter(image__isnull=False)
        .exclude(image="")
        .only("product_id", "image")[:1]
    )
    return Product.objects.filter(is_active=True).select_related("category").prefetch_related(
        Prefetch("media", queryset=card_images, to_attr="card_images")
    )


@require_safe
def product_list_view(request):
    categories = Category.objects.all()
    category_slug = request.GET.get("category")
    active_category = get_object_or_404(categories, slug=category_slug) if category_slug else None
    products = _active_products_for_cards()
    if active_category:
        products = products.filter(category=active_category)

    return render(
        request,
        "store/product_list.html",
        {"categories": categories, "active_category": active_category, "products": products},
    )


@require_safe
def product_detail_view(request, slug):
    products = Product.objects.filter(is_active=True).select_related("category", "vendor")
    product = get_object_or_404(products.prefetch_related("specifications", "media"), slug=slug)
    media = product.media.all()
    return render(
        request,
        "store/product_detail.html",
        {
            "product": product,
            "features": product.features.filter(is_active=True),
            "specifications": product.specifications.all(),
            "images": [asset.image for asset in media if asset.image],
            "model_3d": next((asset.model_3d for asset in media if asset.model_3d), None),
        },
    )


@require_safe
def test_media(request, filename):
    content_type = _test_image_type(filename)
    if not settings.DEBUG or not content_type:
        raise Http404

    try:
        image = Path(settings.TEST_MEDIA_ROOT) / filename
        if image.is_symlink() or not image.is_file():
            raise Http404
        stream = image.open("rb")
    except OSError as error:
        raise Http404 from error

    response = FileResponse(stream, content_type=content_type)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


class ProductViewSet(viewsets.ModelViewSet):
    serializer_class = ProductSerializer
    lookup_field = "slug"

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            permission_classes = [AllowAny]
        else:
            permission_classes = [IsVendorOrAdmin]
        return [permission() for permission in permission_classes]

    def get_queryset(self):
        user = self.request.user
        queryset = Product.objects.select_related("vendor", "category").prefetch_related(
            "specifications",
            "media",
        )

        if user.is_authenticated and (user.is_staff or user.is_superuser):
            pass
        elif user.is_authenticated and user.is_vendor:
            queryset = queryset.filter(Q(is_active=True) | Q(vendor=user))
        else:
            queryset = queryset.filter(is_active=True)

        params = self.request.query_params

        category_value = params.get("category")
        if category_value:
            if category_value.isdigit():
                queryset = queryset.filter(category_id=int(category_value))
            else:
                queryset = queryset.filter(category__slug=category_value)

        vendor_value = params.get("vendor")
        if vendor_value:
            if vendor_value.isdigit():
                queryset = queryset.filter(vendor_id=int(vendor_value))
            else:
                queryset = queryset.filter(vendor__username__iexact=vendor_value)

        min_price = self._decimal_query_param(params, "min_price")
        max_price = self._decimal_query_param(params, "max_price")
        if min_price is not None:
            queryset = queryset.filter(price__gte=min_price)
        if max_price is not None:
            queryset = queryset.filter(price__lte=max_price)
        if min_price is not None and max_price is not None and min_price > max_price:
            raise ValidationError({"min_price": "min_price cannot exceed max_price."})

        in_stock = self._boolean_query_param(params, "in_stock")
        if in_stock is True:
            queryset = queryset.filter(stock_quantity__gt=0)
        elif in_stock is False:
            queryset = queryset.filter(stock_quantity=0)

        featured = self._boolean_query_param(params, "featured")
        if featured is True:
            queryset = queryset.filter(media__is_Feature=True).distinct()
        elif featured is False:
            queryset = queryset.exclude(media__is_Feature=True)

        is_active = self._boolean_query_param(params, "is_active")
        if is_active is not None and user.is_authenticated and (
            user.is_staff or user.is_superuser or user.is_vendor
        ):
            queryset = queryset.filter(is_active=is_active)

        search_term = params.get("search") or params.get("q")
        if search_term:
            queryset = queryset.filter(
                Q(title__icontains=search_term)
                | Q(description__icontains=search_term)
                | Q(category__name__icontains=search_term)
                | Q(specifications__spec_name__icontains=search_term)
                | Q(specifications__spec_value__icontains=search_term)
            ).distinct()

        allowed_ordering = {
            "price",
            "-price",
            "created_at",
            "-created_at",
            "title",
            "-title",
            "stock_quantity",
            "-stock_quantity",
            "updated_at",
            "-updated_at",
        }
        ordering = params.get("ordering", "-created_at")
        if ordering not in allowed_ordering:
            ordering = "-created_at"
        return queryset.order_by(ordering)

    def _decimal_query_param(self, params, name):
        raw_value = params.get(name)
        if raw_value in (None, ""):
            return None
        try:
            value = Decimal(raw_value)
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValidationError({name: "Enter a valid decimal number."}) from exc
        if not value.is_finite():
            raise ValidationError({name: "Enter a finite decimal number."})
        if value < 0:
            raise ValidationError({name: "This value cannot be negative."})
        return value

    def _boolean_query_param(self, params, name):
        raw_value = params.get(name)
        if raw_value is None or raw_value == "":
            return None
        normalized = raw_value.strip().lower()
        if normalized in ("1", "true", "yes", "on"):
            return True
        if normalized in ("0", "false", "no", "off"):
            return False
        raise ValidationError({name: "Use true or false."})

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        self.check_object_permissions(request, instance)
        try:
            instance.delete()
        except ProtectedError:
            return Response(
                {
                    "detail": (
                        "This product is referenced by an existing order and "
                        "cannot be permanently deleted. Deactivate it instead."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class CategoryViewSet(viewsets.ModelViewSet):
    serializer_class = CategorySerializer
    permission_classes = [IsAdminOrReadOnly]
    lookup_field = "slug"

    def get_queryset(self):
        queryset = Category.objects.annotate(
            product_count=Count(
                "products",
                filter=Q(products__is_active=True),
            )
        )
        search_term = self.request.query_params.get("search") or self.request.query_params.get(
            "q"
        )
        if search_term:
            queryset = queryset.filter(
                Q(name__icontains=search_term) | Q(description__icontains=search_term)
            )
        allowed_ordering = {
            "name",
            "-name",
            "product_count",
            "-product_count",
            "id",
            "-id",
        }
        ordering = self.request.query_params.get("ordering", "name")
        if ordering not in allowed_ordering:
            ordering = "name"
        return queryset.order_by(ordering)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        try:
            instance.delete()
        except ProtectedError:
            return Response(
                {
                    "detail": (
                        "This category still contains products and cannot be "
                        "deleted. Move or delete the products first."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)
