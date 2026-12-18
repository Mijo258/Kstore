"""Session-backed shopping cart for the Warba workshop storefront.

Design notes
------------
Django serialises sessions with ``JSONSerializer`` by default, so ``Decimal``
values cannot be written to ``request.session`` directly. Every monetary value
stored here is therefore persisted as a plain string and converted back with
``Decimal(str(...))`` when it is read, keeping the three-decimal Kuwaiti Dinar
precision intact without resorting to floats.

Each cart line is keyed by ``f"{product.id}_{feature_id or 'base'}"`` so the same
product bought with two different wood finishes occupies two independent lines.
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.db.models import Prefetch

from store.models import Product, ProductFeature, ProductMedia

CART_SESSION_KEY = "cart"
MAX_ITEM_QUANTITY = 999
KWD_PLACES = Decimal("0.001")
ZERO_TOTAL = Decimal("0.000")


class CartError(Exception):
    """Raised when a cart operation is not valid for the current catalogue."""


def to_money(value):
    """Return ``value`` as a three-decimal ``Decimal`` rounded half up."""
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return ZERO_TOTAL
    if not amount.is_finite():
        return ZERO_TOTAL
    return amount.quantize(KWD_PLACES, rounding=ROUND_HALF_UP)


class Cart:
    """A cart bound to one request's session.

    The session payload has the shape::

        {
            "12_base": {
                "product_id": 12,
                "quantity": 2,
                "unit_price": "15.000",
                "feature_id": null,
                "feature_name": "",
            },
            "12_4": {
                "product_id": 12,
                "quantity": 1,
                "unit_price": "17.250",
                "feature_id": 4,
                "feature_name": "تشطيب جوزي فاخر",
            },
        }
    """

    def __init__(self, request):
        self.session = request.session
        cart = self.session.get(CART_SESSION_KEY)
        if not isinstance(cart, dict):
            # Keep an in-memory empty cart without writing to the session: the
            # context processor instantiates Cart on every request, and we do
            # not want to mint a session cookie for anonymous window shoppers.
            cart = {}
        self.cart = cart

    # ------------------------------------------------------------------
    # Keys and prices
    # ------------------------------------------------------------------
    @staticmethod
    def make_item_key(product_id, feature_id=None):
        """Build the stable line key shared by templates and URL routing."""
        return f"{int(product_id)}_{feature_id if feature_id else 'base'}"

    @staticmethod
    def unit_price_for(product, feature=None):
        """Effective unit price including any selected finish surcharge."""
        price = to_money(product.effective_price)
        if feature is not None:
            price += to_money(feature.additional_price)
        return to_money(price)

    def _clamp_quantity(self, product, quantity):
        try:
            quantity = int(quantity)
        except (TypeError, ValueError):
            raise CartError("الكمية المطلوبة غير صالحة.") from None
        if quantity < 1:
            raise CartError("يجب أن تكون الكمية قطعة واحدة على الأقل.")
        if product.stock_quantity <= 0:
            raise CartError("نفد المخزون من هذا المنتج حالياً.")
        return min(quantity, product.stock_quantity, MAX_ITEM_QUANTITY)

    def _validate_feature(self, product, feature):
        if feature is None:
            return None
        if feature.product_id != product.pk or not feature.is_active:
            raise CartError("خيار التشطيب المحدد غير متاح لهذا المنتج.")
        return feature

    # ------------------------------------------------------------------
    # Mutations
    # ------------------------------------------------------------------
    def add(self, product, quantity=1, feature=None, override_quantity=False):
        """Add ``product`` (optionally with ``feature``) and persist the session.

        Returns the affected line key.
        """
        feature = self._validate_feature(product, feature)
        quantity = self._clamp_quantity(product, quantity)

        feature_id = feature.pk if feature is not None else None
        item_key = self.make_item_key(product.pk, feature_id)
        unit_price = self.unit_price_for(product, feature)

        existing = self.cart.get(item_key)
        if existing is None:
            self.cart[item_key] = {
                "product_id": product.pk,
                "quantity": quantity,
                "unit_price": str(unit_price),
                "feature_id": feature_id,
                "feature_name": feature.name if feature is not None else "",
            }
        else:
            new_quantity = quantity if override_quantity else existing["quantity"] + quantity
            existing["quantity"] = self._clamp_quantity(product, new_quantity)
            # Refresh the stored price so catalogue changes are respected.
            existing["unit_price"] = str(unit_price)
            existing["feature_name"] = feature.name if feature is not None else ""

        self._save()
        return item_key

    def remove(self, item_key):
        """Delete one line, tolerating an already-absent key."""
        if item_key in self.cart:
            del self.cart[item_key]
            self._save()
            return True
        return False

    def update_quantity(self, item_key, quantity):
        """Set an absolute quantity; quantities at or below zero remove the line."""
        item = self.cart.get(item_key)
        if item is None:
            return False

        try:
            quantity = int(quantity)
        except (TypeError, ValueError):
            raise CartError("الكمية المطلوبة غير صالحة.") from None

        if quantity <= 0:
            self.remove(item_key)
            return True

        product = Product.objects.filter(pk=item.get("product_id"), is_active=True).first()
        if product is None:
            self.remove(item_key)
            raise CartError("هذا المنتج لم يعد متوفراً.")

        # Re-price from the live catalogue, preserving the stored finish choice.
        feature = None
        feature_id = item.get("feature_id")
        if feature_id:
            feature = ProductFeature.objects.filter(
                pk=feature_id, product=product, is_active=True
            ).first()
            if feature is None:
                self.remove(item_key)
                raise CartError("خيار التشطيب المحدد لم يعد متاحاً لهذا المنتج.")
            item["feature_name"] = feature.name

        item["unit_price"] = str(self.unit_price_for(product, feature))
        item["quantity"] = self._clamp_quantity(product, quantity)
        self._save()
        return True

    def clear(self):
        """Empty the cart and drop the session key entirely."""
        self.cart = {}
        self.session[CART_SESSION_KEY] = {}
        self.session.modified = True

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------
    def __iter__(self):
        """Yield hydrated line items in a single product query (+ one prefetch).

        Lines whose product has been deleted or deactivated are pruned from the
        session so the badge, the drawer, and the totals never disagree.
        """
        if not self.cart:
            return iter(())

        product_ids = {
            item.get("product_id")
            for item in self.cart.values()
            if isinstance(item, dict) and item.get("product_id")
        }
        if not product_ids:
            self.clear()
            return iter(())

        image_assets = (
            ProductMedia.objects.filter(image__isnull=False)
            .exclude(image="")
        )
        products = (
            Product.objects.filter(pk__in=product_ids, is_active=True)
            .select_related("category")
            .prefetch_related(Prefetch("media", queryset=image_assets, to_attr="image_assets"))
        )
        products_by_id = {product.pk: product for product in products}

        lines = []
        stale_keys = []
        for item_key, item in list(self.cart.items()):
            product = products_by_id.get(item.get("product_id")) if isinstance(item, dict) else None
            if product is None:
                stale_keys.append(item_key)
                continue

            try:
                quantity = int(item.get("quantity", 0))
                unit_price = Decimal(str(item.get("unit_price", "0")))
            except (TypeError, ValueError, InvalidOperation):
                stale_keys.append(item_key)
                continue

            if quantity < 1 or not unit_price.is_finite():
                stale_keys.append(item_key)
                continue

            line_total = to_money(unit_price * quantity)
            assets = getattr(product, "image_assets", [])
            thumbnail = assets[0].image if assets else None

            lines.append(
                {
                    "key": item_key,
                    "product": product,
                    "product_id": product.pk,
                    "quantity": quantity,
                    "unit_price": to_money(unit_price),
                    "line_total": line_total,
                    "feature_id": item.get("feature_id"),
                    "feature_name": item.get("feature_name", ""),
                    "features": (
                        {
                            "feature_id": item.get("feature_id"),
                            "feature_name": item.get("feature_name", ""),
                        }
                        if item.get("feature_id")
                        else {}
                    ),
                    "thumbnail": thumbnail,
                    "max_quantity": (
                        min(product.stock_quantity, MAX_ITEM_QUANTITY)
                        if product.stock_quantity > 0
                        else MAX_ITEM_QUANTITY
                    ),
                    "in_stock": product.stock_quantity > 0,
                }
            )

        if stale_keys:
            for item_key in stale_keys:
                self.cart.pop(item_key, None)
            self._save()

        return iter(lines)

    def __len__(self):
        """Total number of physical pieces across every line."""
        total = 0
        for item in self.cart.values():
            if not isinstance(item, dict):
                continue
            try:
                total += max(int(item.get("quantity", 0)), 0)
            except (TypeError, ValueError):
                continue
        return total

    @property
    def item_count(self):
        """Number of distinct lines (product + finish combinations)."""
        return len(self.cart)

    @property
    def is_empty(self):
        return len(self.cart) == 0

    def get_total_price(self):
        """Sum of every line total as a KWD ``Decimal``."""
        total = ZERO_TOTAL
        for item in self.cart.values():
            if not isinstance(item, dict):
                continue
            try:
                quantity = int(item.get("quantity", 0))
                unit_price = Decimal(str(item.get("unit_price", "0")))
            except (TypeError, ValueError, InvalidOperation):
                continue
            if quantity < 1 or not unit_price.is_finite():
                continue
            total += unit_price * quantity
        return to_money(total)

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    def _save(self):
        self.session[CART_SESSION_KEY] = self.cart
        self.session.modified = True
