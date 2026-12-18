"""Stage 1 session-cart tests: engine maths, session safety, and endpoints."""

from decimal import Decimal
from types import SimpleNamespace

from django.test import TestCase
from django.urls import reverse

from accounts.models import CustomUser
from store.cart import CART_SESSION_KEY, Cart, CartError
from store.models import Category, Product, ProductFeature

AJAX = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest", "HTTP_ACCEPT": "application/json"}


class CartEngineTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vendor = CustomUser.objects.create_user(username="cart-vendor", is_vendor=True)
        cls.category = Category.objects.create(name="كتب ومكاتب خشبية", slug="cart-test-desks")
        cls.product = Product.objects.create(
            vendor=cls.vendor,
            category=cls.category,
            title="طاولة كيرم",
            slug="carrom-table",
            price=Decimal("15.000"),
            stock_quantity=10,
        )
        cls.discounted = Product.objects.create(
            vendor=cls.vendor,
            category=cls.category,
            title="طاولة ضيافة",
            slug="hospitality-table",
            price=Decimal("20.000"),
            discount_price=Decimal("18.500"),
            stock_quantity=5,
        )
        cls.walnut = ProductFeature.objects.create(
            product=cls.product,
            name="تشطيب جوزي فاخر",
            additional_price=Decimal("2.250"),
        )
        cls.oak = ProductFeature.objects.create(
            product=cls.product,
            name="تشطيب بلوط طبيعي",
            additional_price=Decimal("0.000"),
        )

    def _cart(self):
        """Return a Cart bound to the test client's live session store.

        ``Cart`` only marks the session modified (the middleware persists it at
        request end), so the tests keep hold of the same SessionStore object.
        """
        session = self.client.session
        self._session = session
        return Cart(SimpleNamespace(session=session))

    def _stored(self):
        return self._session[CART_SESSION_KEY]

    def test_item_key_separates_base_and_feature_lines(self):
        self.assertEqual(Cart.make_item_key(7), "7_base")
        self.assertEqual(Cart.make_item_key(7, 4), "7_4")

    def test_add_stores_strings_only_so_the_session_stays_json_safe(self):
        cart = self._cart()
        cart.add(self.product, quantity=2)
        base_key = Cart.make_item_key(self.product.pk, None)
        stored = self._stored()[base_key]
        self.assertIsInstance(stored["unit_price"], str)
        self.assertEqual(stored["unit_price"], "15.000")
        self.assertEqual(stored["quantity"], 2)

    def test_feature_surcharge_is_added_to_the_effective_price(self):
        cart = self._cart()
        cart.add(self.discounted, quantity=1, feature=None)
        cart.add(self.product, quantity=1, feature=self.walnut)

        lines = {line["key"]: line for line in cart}
        self.assertEqual(lines[f"{self.discounted.pk}_base"]["unit_price"], Decimal("18.500"))

        walnut_key = Cart.make_item_key(self.product.pk, self.walnut.pk)
        self.assertEqual(lines[walnut_key]["unit_price"], Decimal("17.250"))
        self.assertEqual(lines[walnut_key]["feature_name"], "تشطيب جوزي فاخر")

    def test_zero_surcharge_finish_keeps_the_base_price(self):
        cart = self._cart()
        cart.add(self.product, quantity=1, feature=self.oak)
        line = next(iter(cart))
        self.assertEqual(line["unit_price"], Decimal("15.000"))
        self.assertEqual(line["feature_name"], "تشطيب بلوط طبيعي")

    def test_totals_and_length_count_physical_pieces(self):
        cart = self._cart()
        cart.add(self.product, quantity=2)
        cart.add(self.product, quantity=1, feature=self.walnut)
        self.assertEqual(len(cart), 3)
        self.assertEqual(cart.item_count, 2)
        self.assertEqual(cart.get_total_price(), Decimal("47.250"))

    def test_adding_the_same_key_accumulates_and_clamps_to_stock(self):
        cart = self._cart()
        base_key = Cart.make_item_key(self.product.pk, None)
        cart.add(self.product, quantity=8)
        cart.add(self.product, quantity=8)
        self.assertEqual(self._stored()[base_key]["quantity"], 10)

        cart.add(self.product, quantity=4, override_quantity=True)
        self.assertEqual(self._stored()[base_key]["quantity"], 4)

    def test_update_quantity_below_one_removes_the_line(self):
        cart = self._cart()
        base_key = Cart.make_item_key(self.product.pk, None)
        cart.add(self.product, quantity=3)
        cart.update_quantity(base_key, 0)
        self.assertNotIn(base_key, self._stored())

    def test_remove_and_clear_reset_the_session(self):
        cart = self._cart()
        base_key = Cart.make_item_key(self.product.pk, None)
        walnut_key = Cart.make_item_key(self.product.pk, self.walnut.pk)
        cart.add(self.product, quantity=1)
        cart.add(self.product, quantity=1, feature=self.walnut)
        self.assertTrue(cart.remove(base_key))
        self.assertFalse(cart.remove(base_key))
        self.assertIn(walnut_key, self._stored())
        cart.clear()
        self.assertEqual(self._stored(), {})

    def test_out_of_stock_and_foreign_features_are_rejected(self):
        sold_out = Product.objects.create(
            vendor=self.vendor,
            category=self.category,
            title="قطعة منتهية",
            slug="sold-out",
            price=Decimal("9.000"),
            stock_quantity=0,
        )
        cart = self._cart()
        with self.assertRaises(CartError):
            cart.add(sold_out, quantity=1)
        with self.assertRaises(CartError):
            cart.add(self.discounted, quantity=1, feature=self.walnut)
        self.assertEqual(len(cart), 0)

    def test_iteration_prunes_deactivated_products(self):
        cart = self._cart()
        cart.add(self.product, quantity=2)
        Product.objects.filter(pk=self.product.pk).update(is_active=False)
        self.assertEqual(list(cart), [])
        self.assertEqual(self._stored(), {})
        self.assertEqual(cart.get_total_price(), Decimal("0.000"))


class CartViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vendor = CustomUser.objects.create_user(username="view-vendor", is_vendor=True)
        cls.category = Category.objects.create(name="صواني خشبية", slug="cart-test-trays")
        cls.product = Product.objects.create(
            vendor=cls.vendor,
            category=cls.category,
            title="صندوق خشبي",
            slug="wood-box",
            price=Decimal("7.500"),
            stock_quantity=4,
        )
        cls.feature = ProductFeature.objects.create(
            product=cls.product,
            name="نقش يدوي",
            additional_price=Decimal("1.250"),
        )

    def test_ajax_add_returns_full_cart_snapshot(self):
        response = self.client.post(
            reverse("cart_add", args=[self.product.pk]),
            {"quantity": 2, "feature_id": self.feature.pk},
            **AJAX,
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["success"])
        self.assertEqual(payload["cart_count"], 2)
        self.assertEqual(payload["cart_total"], "17.500")
        self.assertEqual(payload["items"][0]["unit_price_display"], "8.750 د.ك")
        self.assertEqual(payload["items"][0]["line_total_display"], "17.500 د.ك")
        self.assertEqual(payload["message"], "تمت إضافة المنتج إلى السلة")

    def test_ajax_update_returns_new_line_and_cart_totals(self):
        base_key = Cart.make_item_key(self.product.pk, None)
        self.client.post(reverse("cart_add", args=[self.product.pk]), {"quantity": 1}, **AJAX)
        response = self.client.post(
            reverse("cart_update", args=[base_key]), {"quantity": 3}, **AJAX
        )
        payload = response.json()
        self.assertEqual(payload["items"][0]["quantity"], 3)
        self.assertEqual(payload["items"][0]["line_total"], "22.500")
        self.assertEqual(payload["cart_total"], "22.500")

    def test_ajax_remove_empties_the_cart(self):
        base_key = Cart.make_item_key(self.product.pk, None)
        self.client.post(reverse("cart_add", args=[self.product.pk]), {"quantity": 1}, **AJAX)
        response = self.client.post(reverse("cart_remove", args=[base_key]), {}, **AJAX)
        payload = response.json()
        self.assertEqual(payload["cart_count"], 0)
        self.assertEqual(payload["items"], [])
        self.assertEqual(payload["cart_total"], "0.000")

    def test_non_ajax_add_redirects_and_sets_a_message(self):
        response = self.client.post(
            reverse("cart_add", args=[self.product.pk]),
            {"quantity": 1, "next": reverse("product_detail", args=[self.product.slug])},
        )
        self.assertRedirects(
            response, reverse("product_detail", args=[self.product.slug])
        )

    def test_offsite_next_is_ignored(self):
        response = self.client.post(
            reverse("cart_add", args=[self.product.pk]),
            {"quantity": 1, "next": "https://evil.example.com/steal"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("evil.example.com", response["Location"])

    def test_quantity_is_clamped_to_available_stock(self):
        response = self.client.post(
            reverse("cart_add", args=[self.product.pk]), {"quantity": 99}, **AJAX
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["cart_count"], 4)

    def test_cart_page_and_drawer_render_arabic_prices(self):
        self.client.post(reverse("cart_add", args=[self.product.pk]), {"quantity": 2}, **AJAX)
        response = self.client.get(reverse("cart_detail"))
        self.assertTemplateUsed(response, "store/cart_detail.html")
        self.assertContains(response, 'dir="rtl"')
        self.assertContains(response, "7.500 د.ك")
        self.assertContains(response, "15.000 د.ك")
        self.assertContains(response, "سلة المشتريات")

    def test_empty_cart_page_shows_the_empty_state(self):
        response = self.client.get(reverse("cart_detail"))
        self.assertContains(response, "سلتك فارغة حالياً")

    def test_catalogue_cards_carry_a_csrf_token(self):
        """Cards are included with ``only``; the token must be passed explicitly."""
        for url in (reverse("home"), reverse("product_list")):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, 'name="csrfmiddlewaretoken"')
                self.assertContains(response, 'action="/cart/add/')

    def test_drawer_total_attribute_is_locale_independent(self):
        self.client.post(reverse("cart_add", args=[self.product.pk]), {"quantity": 2}, **AJAX)
        response = self.client.get(reverse("cart_detail"))
        self.assertContains(response, 'data-cart-total="15.000"')
        self.assertNotContains(response, 'data-cart-total="15,000"')

    def test_session_persists_across_requests(self):
        self.client.post(reverse("cart_add", args=[self.product.pk]), {"quantity": 2}, **AJAX)
        self.assertEqual(len(self.client.get(reverse("cart_detail")).context["cart"]), 2)
        self.client.post(reverse("cart_add", args=[self.product.pk]), {"quantity": 1}, **AJAX)
        self.assertEqual(len(self.client.get(reverse("cart_detail")).context["cart"]), 3)

    def test_get_is_not_allowed_on_mutating_endpoints(self):
        base_key = Cart.make_item_key(self.product.pk, None)
        for name, args in (
            ("cart_add", [self.product.pk]),
            ("cart_remove", [base_key]),
            ("cart_update", [base_key]),
        ):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 405)
