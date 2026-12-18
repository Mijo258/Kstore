"""Transactional order service for the Warba wood workshop checkout.

All order mutations live here so the HTTP layer never manipulates inventory or
financial snapshots directly. Every write runs inside ``transaction.atomic()``
and inventory rows are locked with ``select_for_update()`` before stock is
checked or changed.
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.db.models import F
from django.template.loader import render_to_string

from store.exceptions import (
    EmptyCartException,
    InsufficientStockException,
    OrderProcessingException,
)
from store.models import Order, OrderItem, Product

logger = logging.getLogger(__name__)

DELIVERY_FEE = Decimal("3.000")
FREE_DELIVERY_THRESHOLD = Decimal("50.000")
ZERO_MONEY = Decimal("0.000")
KWD_QUANTUM = Decimal("0.001")

# The receipt/gateway pages read this exact session key so only the customer
# who placed the order can open its confirmation page.
LAST_ORDER_SESSION_KEY = "last_order_number"

VALID_PAYMENT_METHODS = {
    Order.PaymentMethod.COD.value,
    Order.PaymentMethod.KNET.value,
    Order.PaymentMethod.CREDIT_CARD.value,
}


def quantize_money(value):
    """Return ``value`` as a three-decimal Kuwaiti Dinar ``Decimal``."""
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return ZERO_MONEY
    if not amount.is_finite():
        return ZERO_MONEY
    return amount.quantize(KWD_QUANTUM, rounding=ROUND_HALF_UP)


def calculate_delivery_fee(subtotal):
    """Flat Kuwait delivery fee, waived from the free-delivery threshold up."""
    subtotal = quantize_money(subtotal)
    if subtotal >= FREE_DELIVERY_THRESHOLD:
        return ZERO_MONEY
    return quantize_money(DELIVERY_FEE)


def calculate_totals(subtotal):
    """Return ``(subtotal, delivery_fee, total_price)`` at three decimals."""
    subtotal = quantize_money(subtotal)
    delivery_fee = calculate_delivery_fee(subtotal)
    total_price = quantize_money(subtotal + delivery_fee)
    return subtotal, delivery_fee, total_price


def send_order_confirmation_email(order):
    """
    Renders and sends a high-end HTML invoice email to the customer.
    Fail-safe execution ensures SMTP issues do not break the checkout session.
    """
    if not order.email:
        logger.warning(
            f"Order {order.order_number} has no customer email. Skipping invoice email."
        )
        return False

    subject = f"تأكيد طلبك وفاتورة الشراء #{order.order_number} • مصنع وربة للأعمال الخشبية"
    from_email = getattr(settings, "DEFAULT_FROM_EMAIL", "mijogiddo@gmail.com")
    to = [order.email]

    try:
        context = {
            "order": order,
            "items": order.items.all(),
            "whatsapp_url": order.get_whatsapp_url(),
            "support_phone": "+201507155118",
        }
        html_content = render_to_string("emails/order_confirmation.html", context)
        text_content = (
            f"شكراً لثقتكم بمصنع وربة للأعمال الخشبية.\n"
            f"تم تأكيد طلبك رقم: {order.order_number}\n"
            f"المبلغ الإجمالي: {order.total_price:.3f} د.ك\n"
            f"طريقة الدفع: {order.get_payment_method_display()}\n"
            f"لأي استفسار يرجى التواصل عبر واتساب: +201507155118"
        )
        email = EmailMultiAlternatives(subject, text_content, from_email, to)
        email.attach_alternative(html_content, "text/html")
        email.send(fail_silently=False)
        logger.info(
            f"Invoice email successfully sent to {order.email} for Order {order.order_number}"
        )
        return True
    except Exception as e:
        logger.error(
            f"Failed to send confirmation email for Order {order.order_number}: {e}",
            exc_info=True,
        )
        return False


class OrderService:
    """Atomic checkout operations shared by the storefront controller."""

    @staticmethod
    def create_order(request, cart, cleaned_data):
        """Create an order and its items, decrement stock, and clear the cart.

        The whole database mutation is one transaction. The cart and the
        session receipt key are only updated after that transaction commits,
        so a rollback leaves the customer's cart untouched.
        """
        try:
            with transaction.atomic():
                order = OrderService._create_order_locked(
                    request=request,
                    cart=cart,
                    cleaned_data=cleaned_data,
                )
        except (InsufficientStockException, EmptyCartException):
            raise
        except OrderProcessingException:
            raise
        except Exception as exc:
            raise OrderProcessingException(
                "Unexpected error while processing the order."
            ) from exc

        cart.clear()
        session = getattr(request, "session", None)
        if session is not None:
            session[LAST_ORDER_SESSION_KEY] = order.order_number
            try:
                session.modified = True
            except AttributeError:
                # Plain dict sessions in lightweight tests have no ``modified``.
                pass

        return order

    @staticmethod
    def _create_order_locked(request, cart, cleaned_data):
        lines = list(cart)
        if not lines:
            raise EmptyCartException("Cannot create an order from an empty cart.")

        product_ids = sorted({int(line["product_id"]) for line in lines})
        requested_by_product = {}
        fallback_titles = {}
        for line in lines:
            product_id = int(line["product_id"])
            quantity = int(line["quantity"])
            if quantity < 1:
                raise OrderProcessingException("A cart line has an invalid quantity.")
            requested_by_product[product_id] = (
                requested_by_product.get(product_id, 0) + quantity
            )
            product = line.get("product")
            fallback_titles[product_id] = getattr(product, "title", "") or ""

        # Pessimistic row locks in primary-key order prevent two checkouts from
        # reading the same stock value and avoid lock-order deadlocks.
        locked_products = {
            product.id: product
            for product in Product.objects.select_for_update()
            .filter(id__in=product_ids, is_active=True)
            .order_by("pk")
        }

        for product_id in product_ids:
            if product_id not in locked_products:
                raise InsufficientStockException(
                    product_title=fallback_titles.get(product_id) or "منتج غير متوفر",
                    requested_qty=requested_by_product[product_id],
                    available_qty=0,
                )

        # Aggregate per product before comparing to stock: the same product can
        # occupy two cart lines with two different wood finishes.
        for product_id, requested_qty in requested_by_product.items():
            product = locked_products[product_id]
            if requested_qty > product.stock_quantity:
                raise InsufficientStockException(
                    product_title=product.title,
                    requested_qty=requested_qty,
                    available_qty=product.stock_quantity,
                )

        subtotal, delivery_fee, total_price = calculate_totals(cart.get_total_price())

        payment_method = str(
            cleaned_data.get("payment_method") or Order.PaymentMethod.COD.value
        )
        if payment_method not in VALID_PAYMENT_METHODS:
            raise OrderProcessingException("Unsupported payment method.")

        user = getattr(request, "user", None)
        customer = user if user is not None and user.is_authenticated else None

        order = Order.objects.create(
            customer=customer,
            full_name=cleaned_data.get("full_name") or "",
            phone_number=cleaned_data.get("phone_number") or "",
            email=cleaned_data.get("email") or None,
            governorate=cleaned_data.get("governorate") or Order.Governorate.CAPITAL,
            area=cleaned_data.get("area") or "",
            block=cleaned_data.get("block") or "",
            street=cleaned_data.get("street") or "",
            building_house=cleaned_data.get("building_house") or "",
            apartment_floor=cleaned_data.get("apartment_floor") or None,
            delivery_notes=cleaned_data.get("delivery_notes") or None,
            subtotal=subtotal,
            delivery_fee=delivery_fee,
            total_price=total_price,
            payment_method=payment_method,
            payment_status=Order.PaymentStatus.PENDING,
            status=Order.Status.CONFIRMED,
        )

        for line in lines:
            product = locked_products[int(line["product_id"])]
            quantity = int(line["quantity"])
            unit_price = quantize_money(line["unit_price"])
            line_total = quantize_money(unit_price * quantity)
            selected_features = OrderService._selected_features_snapshot(line)

            OrderItem.objects.create(
                order=order,
                product=product,
                product_title=product.title,
                selected_features=selected_features,
                unit_price=unit_price,
                quantity=quantity,
                line_total=line_total,
            )

        # Rows are already locked, so an in-memory decrement is safe and exact.
        for product_id, requested_qty in requested_by_product.items():
            product = locked_products[product_id]
            product.stock_quantity -= requested_qty
            product.save(update_fields=["stock_quantity"])

        return order

    @staticmethod
    def _selected_features_snapshot(line):
        """Return an immutable copy of the chosen wood finish / engraving data."""
        features = line.get("features")
        if isinstance(features, dict):
            return dict(features)

        feature_id = line.get("feature_id")
        if feature_id:
            return {
                "feature_id": feature_id,
                "feature_name": line.get("feature_name") or "",
            }
        return {}

    @staticmethod
    def restore_inventory(order):
        """
        Safely returns stock to products when an order fails or is cancelled.
        """
        with transaction.atomic():
            items = sorted(
                (
                    item
                    for item in order.items.select_related("product").all()
                    if item.product_id is not None and item.quantity > 0
                ),
                key=lambda item: (item.product_id, item.pk),
            )
            for item in items:
                # Use F() expression to prevent lost updates.
                Product.objects.filter(id=item.product_id).update(
                    stock_quantity=F("stock_quantity") + item.quantity
                )
