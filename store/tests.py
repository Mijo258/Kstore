from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import patch

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.template import Context, Template
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from analytics.models import SiteVisit
from store.forms import OrderCreateForm
from store.models import (
    Category,
    Order,
    OrderItem,
    Product,
    ProductMedia,
    ProductSpecification,
)


class KwdPriceFilterTests(SimpleTestCase):
    def test_formats_numeric_values_and_leaves_missing_values_blank(self):
        template = Template("{% load currency_tags %}{{ price|kwd_price }}")
        for price, expected in (
            (15, "15.000 د.ك"),
            (Decimal("12.50"), "12.500 د.ك"),
            ("12.5005", "12.501 د.ك"),
            (0, "0.000 د.ك"),
            (None, ""),
            ("NaN", ""),
        ):
            with self.subTest(price=price):
                self.assertEqual(template.render(Context({"price": price})), expected)


class StorefrontTests(TestCase):
    client_class = APIClient

    @classmethod
    def setUpTestData(cls):
        cls.vendor = get_user_model().objects.create_user(
            username="vendor", email="vendor@example.com", is_vendor=True
        )
        cls.category = Category.objects.create(name="ألعاب الطاولة", slug="table-games")
        cls.carrom = Product.objects.create(
            vendor=cls.vendor,
            category=cls.category,
            title="طاولة الكيرم",
            slug="carrom-table",
            price=Decimal("15.00"),
            discount_price=Decimal("12.505"),
            stock_quantity=2,
        )

    def test_storefront_pages_use_arabic_rtl_and_both_local_fonts(self):
        for url, heading in (
            (reverse("home"), "أصالة الخشب وعراقة الصنعة"),
            (reverse("product_list"), "المجموعات"),
            (reverse("product_detail", args=[self.carrom.slug]), self.carrom.title),
            (reverse("storefront_sign_in"), "تسجيل الدخول"),
            (reverse("storefront_register"), "إنشاء حساب"),
        ):
            with self.subTest(url=url):
                response = self.client.get(url, headers={"Accept-Language": "en-US"})
                self.assertEqual(response.headers["Content-Language"], "ar")
                self.assertTrue(response.headers["Content-Type"].startswith("text/html"))
                self.assertContains(response, '<html lang="ar" dir="rtl" class="dark">')
                self.assertContains(response, "/static/fonts/font-file.ttf")
                self.assertContains(response, "/static/fonts/naskh-arabic.ttf")
                self.assertContains(response, "/static/fonts/naskh-arabic-bold.ttf")
                self.assertContains(response, "thmanyahserifdisplay-Regular.woff2")
                self.assertContains(response, 'id="theme-toggle-btn"')
                self.assertContains(response, 'id="sun-icon"')
                self.assertContains(response, 'id="moon-icon"')
                self.assertContains(response, 'warba_theme')
                self.assertContains(response, "مصنع وربة")
                self.assertContains(response, 'class="brand-title"')
                self.assertContains(response, heading)

    def test_home_renders_the_film_and_catalog_prices(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, 'data-src="/static/videos/hero_wood.mp4"')
        self.assertContains(response, 'poster="/static/images/final_still.webp"')
        self.assertContains(response, 'src="/static/images/final_still.webp"')
        self.assertContains(response, 'autoplay muted playsinline preload="auto"')
        self.assertContains(response, "تخطي المقدمة")
        self.assertContains(response, "تشغيل الصوت")
        self.assertContains(response, "استكشف الكتالوج الكامل")
        self.assertContains(response, "طلب تفصيل وتصميم خاص")
        self.assertContains(response, '<bdi class="kwd-price" dir="ltr">12.505 د.ك</bdi>')
        self.assertContains(response, '<del><bdi class="kwd-price" dir="ltr">15.000 د.ك</bdi></del>')

    def test_sign_in_returns_to_the_muted_home_intro(self):
        self.vendor.set_password("workshop-test-password")
        self.vendor.save(update_fields=["password"])
        response = self.client.post(
            reverse("storefront_sign_in"),
            {"username": self.vendor.username, "password": "workshop-test-password"},
            follow=True,
        )
        self.assertRedirects(response, reverse("home"))
        self.assertContains(response, 'id="intro-video"')
        self.assertContains(response, 'autoplay muted playsinline preload="auto"')

    def test_home_features_products_with_primary_media_ahead_of_recent_arrivals(self):
        ProductMedia.objects.create(product=self.carrom, image="products/cover.jpg", is_Feature=True)
        for number in range(4):
            Product.objects.create(
                vendor=self.vendor, category=self.category, title=f"قطعة {number}", price=1,
            )
        response = self.client.get(reverse("home"))
        preview = list(response.context["products"])
        self.assertEqual(len(preview), 4)
        self.assertEqual(preview[0], self.carrom)
        self.assertContains(response, 'src="/media/products/cover.jpg"')

    def test_admin_keeps_its_theme_toggle(self):
        response = self.client.get(reverse("admin:login"))
        self.assertEqual(response.status_code, 200)
        head = response.content.split(b"</head>", 1)[0]
        self.assertLess(head.index(b"window.localStorage"), head.index(b"store/theme.css"))
        self.assertContains(response, 'type="button" data-theme-toggle', count=1)

    def test_inactive_product_is_hidden_from_the_home_preview(self):
        Product.objects.filter(pk=self.carrom.pk).update(is_active=False)
        response = self.client.get(reverse("home"))
        self.assertNotContains(response, self.carrom.title)
        self.assertNotContains(response, "12.505 د.ك")

    @override_settings(WARBA_COMMISSION_EMAIL="studio@example.com")
    def test_home_links_to_the_html_catalog_and_its_categories(self):
        response = self.client.get(reverse("home"))
        catalog_url = reverse("product_list")
        self.assertContains(response, f'href="{catalog_url}">المجموعات</a>')
        self.assertContains(response, f'href="{catalog_url}?category={self.category.slug}"')
        for name in ("طاولات كيرم", "طاولات ضيافة", "أثاث مخصص", "ديكورات خشبية"):
            with self.subTest(category=name):
                category = Category.objects.get(name=name)
                self.assertContains(response, f'href="{catalog_url}?category={category.slug}">{name}</a>')
                filtered = self.client.get(catalog_url, {"category": category.slug})
                self.assertEqual(filtered.context["active_category"], category)
        self.assertContains(response, 'href="#commission"')
        self.assertContains(response, "تواصل معنا")
        self.assertContains(
            response,
            'href="https://wa.me/201507155118?text=',
        )
        self.assertContains(response, 'target="_blank"')
        self.assertNotContains(response, 'href="/api/')

    def test_catalog_filters_categories_and_hides_inactive_products_from_their_owner(self):
        other_category = Category.objects.create(name="ملحقات", slug="accessories")
        other_product = Product.objects.create(
            vendor=self.vendor,
            category=other_category,
            title="قطع اللعب",
            price=Decimal("7.007"),
        )
        inactive = Product.objects.create(
            vendor=self.vendor,
            category=self.category,
            title="منتج غير منشور",
            price=Decimal("3.000"),
            is_active=False,
        )
        self.client.force_login(self.vendor)
        catalog_url = reverse("product_list")
        detail_url = reverse("product_detail", args=[self.carrom.slug])
        response = self.client.get(catalog_url)
        self.assertTemplateUsed(response, "store/product_list.html")
        self.assertContains(response, f'href="{detail_url}">عرض التفاصيل</a>')
        self.assertContains(response, "12.505 د.ك")
        self.assertContains(response, "15.000 د.ك")
        self.assertContains(response, other_product.title)
        self.assertContains(response, "نفد المخزون")
        self.assertNotContains(response, inactive.title)

        filtered = self.client.get(catalog_url, {"category": self.category.slug})
        self.assertEqual(filtered.context["active_category"], self.category)
        self.assertContains(
            filtered, f'href="{catalog_url}?category={self.category.slug}" aria-current="page"'
        )
        self.assertContains(filtered, self.carrom.title)
        self.assertNotContains(filtered, other_product.title)
        self.assertNotContains(filtered, inactive.title)
        self.assertEqual(
            self.client.get(reverse("product_detail", args=[inactive.slug])).status_code, 404
        )

    def test_catalog_and_detail_render_the_primary_image_and_detail_media(self):
        ProductMedia.objects.create(product=self.carrom, image="products/alternate.jpg")
        ProductMedia.objects.create(
            product=self.carrom,
            image="products/primary.jpg",
            model_3d="products/carrom.glb",
            is_Feature=True,
        )
        ProductSpecification.objects.create(
            product=self.carrom, spec_name="الخامة", spec_value="خشب الجوز"
        )
        catalog_url = reverse("product_list")
        catalog = self.client.get(catalog_url)
        self.assertContains(catalog, 'src="/media/products/primary.jpg"')
        self.assertNotContains(catalog, "/media/products/alternate.jpg")

        detail = self.client.get(reverse("product_detail", args=[self.carrom.slug]))
        self.assertTemplateUsed(detail, "store/product_detail.html")
        self.assertContains(detail, 'src="/media/products/primary.jpg"')
        self.assertContains(detail, 'href="/media/products/alternate.jpg"')
        self.assertContains(detail, 'data-model-url="/media/products/carrom.glb"')
        self.assertContains(detail, "store/product-gallery.js")
        self.assertContains(detail, "خشب الجوز")
        self.assertContains(detail, "12.505 د.ك")
        self.assertContains(detail, f'href="mailto:{self.vendor.email}?subject=')

    def test_headless_api_only_renders_json(self):
        for route in ("store:api-root", "store:product-list", "store:category-list"):
            with self.subTest(route=route):
                url = reverse(route)
                response = self.client.get(
                    url, headers={"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers["Content-Type"], "application/json")
                self.assertNotIn("orders", response.json())

                html_only = self.client.get(url, headers={"Accept": "text/html"})
                self.assertEqual(html_only.status_code, 406)
                self.assertEqual(html_only.headers["Content-Type"], "application/json")
                self.assertEqual(self.client.get(url, {"format": "api"}).status_code, 404)

    def test_catalog_accepts_fils_and_returns_display_prices(self):
        self.client.force_authenticate(self.vendor)
        list_url = reverse("store:product-list")
        data = {"category": self.category.pk, "title": "قطع اللعب", "price": "7.007"}
        created = self.client.post(list_url, data, format="json")
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["price"], "7.007")
        self.assertEqual(created.data["price_display"], "7.007 د.ك")
        self.assertEqual(
            self.client.post(list_url, {**data, "price": "7.0071"}, format="json").status_code,
            400,
        )

        detail = self.client.get(reverse("store:product-detail", args=[self.carrom.slug]))
        self.assertEqual(detail.data["price"], "15.000")
        self.assertEqual(detail.data["discount_price"], "12.505")
        self.assertEqual(detail.data["effective_price_display"], "12.505 د.ك")


class OrderAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.customer = user_model.objects.create_user(username="buyer", email="buyer@example.com")
        cls.vendor = user_model.objects.create_user(
            username="seller", email="seller@example.com", is_vendor=True
        )
        cls.staff = user_model.objects.create_user(
            username="staff", email="staff@example.com", is_staff=True
        )
        cls.admin = user_model.objects.create_superuser(
            username="admin", email="admin@example.com"
        )
        category = Category.objects.create(name="ألعاب الطاولة")
        cls.product = Product.objects.create(
            vendor=cls.vendor, category=category, title="طاولة الكيرم", price=Decimal("12.505")
        )
        cls.order = Order.objects.create(
            customer=cls.customer,
            full_name="مشتري تجريبي",
            phone_number="+96550000000",
            governorate=Order.Governorate.CAPITAL,
            area="مدينة الكويت",
            block="1",
            street="شارع الخليج",
            building_house="10",
        )

    def test_old_order_endpoints_return_json_404_for_every_role(self):
        for user in (None, self.customer, self.vendor, self.staff, self.admin):
            with self.subTest(user=user):
                if user is not None:
                    self.client.force_login(user)
                for response in (
                    self.client.get("/api/store/orders/"),
                    self.client.get(f"/api/store/orders/{self.order.pk}/"),
                    self.client.post("/api/store/orders/"),
                ):
                    self.assertEqual(response.status_code, 404)
                    self.assertEqual(response.headers["Content-Type"], "application/json")
                    self.assertEqual(response.json(), {"detail": "Not Found"})

    def test_order_admin_requires_staff_status_and_model_permissions(self):
        admin_url = reverse("admin:store_order_changelist")
        item_url = reverse("admin:store_orderitem_changelist")
        for user, status in ((self.customer, 302), (self.vendor, 302), (self.staff, 403)):
            with self.subTest(user=user):
                self.client.force_login(user)
                self.assertEqual(self.client.get(admin_url).status_code, status)
                self.assertEqual(self.client.get(item_url).status_code, status)

    def test_admin_creates_order_with_inline_item_and_preserves_fils(self):
        self.client.force_login(self.admin)
        added = self.client.post(
            reverse("admin:store_order_add"),
            {
                "customer": self.customer.pk,
                "full_name": "مشتري تجريبي",
                "phone_number": "+96550000001",
                "email": "buyer@example.com",
                "governorate": Order.Governorate.HAWALLI,
                "area": "حولي",
                "block": "2",
                "street": "شارع 2",
                "building_house": "12",
                "apartment_floor": "الدور الأول",
                "delivery_notes": "الاتصال قبل الوصول",
                "subtotal": "25.010",
                "delivery_fee": "0.000",
                "total_price": "25.010",
                "payment_method": Order.PaymentMethod.COD,
                "payment_status": Order.PaymentStatus.PENDING,
                "transaction_id": "",
                "status": Order.Status.CONFIRMED,
                "items-TOTAL_FORMS": "1",
                "items-INITIAL_FORMS": "0",
                "items-0-product": self.product.pk,
                "items-0-quantity": "2",
                "items-0-unit_price": "12.505",
                "_save": "1",
            },
        )
        self.assertEqual(added.status_code, 302)
        order = Order.objects.exclude(pk=self.order.pk).get()
        self.assertTrue(order.order_number.startswith("WRB-"))
        self.assertEqual(order.total_price, Decimal("25.010"))
        item = order.items.get()
        self.assertEqual(item.product_title, self.product.title)
        self.assertEqual(item.line_total, Decimal("25.010"))

        order_list = self.client.get(reverse("admin:store_order_changelist"))
        self.assertContains(order_list, '<bdi dir="ltr">25.010 د.ك</bdi>', html=True)
        order_edit = self.client.get(reverse("admin:store_order_change", args=[order.pk]))
        self.assertContains(order_edit, 'name="items-0-unit_price"')
        self.assertContains(order_edit, '<bdi dir="ltr">25.010 د.ك</bdi>', html=True)

    def test_admin_actions_advance_orders_through_workshop_stages(self):
        self.client.force_login(self.admin)
        url = reverse("admin:store_order_changelist")
        response = self.client.post(
            url,
            {
                "action": "mark_as_carpentry",
                "_selected_action": [self.order.pk],
            },
        )
        self.assertEqual(response.status_code, 302)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.CARPENTRY)

        self.client.post(
            url,
            {
                "action": "mark_as_delivered_and_settled",
                "_selected_action": [self.order.pk],
            },
        )
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.DELIVERED)
        self.assertEqual(self.order.payment_status, Order.PaymentStatus.PAID)


class AdminDashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.admin = users.create_superuser(username="owner", email="owner@example.com")
        cls.analyst = users.create_user(
            username="analyst", email="analyst@example.com", is_staff=True
        )
        cls.analyst.user_permissions.add(
            Permission.objects.get(content_type__app_label="analytics", codename="view_sitevisit")
        )
        for amount, status, created in (
            ("15.005", Order.Status.DELIVERED, datetime(2025, 12, 15, tzinfo=UTC)),
            ("25.010", Order.Status.CARPENTRY, datetime(2026, 1, 7, tzinfo=UTC)),
            ("6.001", Order.Status.CANCELLED, datetime(2025, 1, 5, tzinfo=UTC)),
        ):
            order = Order.objects.create(
                customer=cls.admin,
                full_name="عميل المتجر",
                phone_number="+96550000000",
                governorate=Order.Governorate.JAHRA,
                area="الجهراء",
                block="3",
                street="شارع 3",
                building_house="5",
                status=status,
                total_price=Decimal(amount),
            )
            Order.objects.filter(pk=order.pk).update(created_at=created)
        SiteVisit.objects.create(path="/products/", method="GET")
        content_type = ContentType.objects.get_for_model(Order)
        for entry_flag, label in (
            (ADDITION, "Logged order add"),
            (CHANGE, "Logged order edit"),
            (DELETION, "Logged order delete"),
        ):
            LogEntry.objects.create(
                user=cls.admin,
                content_type=content_type,
                object_id="1",
                object_repr=label,
                action_flag=entry_flag,
            )

    def test_superuser_dashboard_shows_native_models_metrics_and_recent_actions(self):
        self.client.force_login(self.admin)
        with patch("store.admin.timezone.localdate", return_value=date(2026, 1, 15)):
            response = self.client.get(reverse("admin:index"))

        self.assertTemplateUsed(response, "admin/index.html")
        self.assertContains(response, 'lang="ar" dir="rtl"')
        self.assertContains(response, "admin/css/glassy_admin.css")
        apps = {
            app["app_label"]: {model["object_name"] for model in app["models"]}
            for app in response.context["app_list"]
        }
        self.assertEqual(apps, {
            "accounts": {"CustomUser"},
            "analytics": {"SiteVisit"},
            "auth": {"Group"},
            "store": {
                "Category",
                "Order",
                "OrderItem",
                "Product",
                "ProductFeature",
                "ProductMedia",
                "ProductSpecification",
            },
        })
        self.assertContains(response, reverse("admin:store_order_add"))
        self.assertContains(response, reverse("admin:store_order_changelist"))
        self.assertNotContains(response, reverse("admin:analytics_sitevisit_add"))
        metrics = response.context["metrics"]
        self.assertEqual(metrics["orders"]["total_orders"], 3)
        self.assertEqual(metrics["orders"]["completed_orders"], 1)
        self.assertEqual(metrics["orders"]["active_orders"], 1)
        self.assertEqual(metrics["visits"], 1)
        self.assertEqual(metrics["users"], 2)
        self.assertContains(response, "46.016 د.ك")
        self.assertContains(response, "15.339 د.ك")
        self.assertEqual(
            [period["total"] for period in metrics["trend"]["periods"]],
            [0, 0, 0, 0, Decimal("15.005"), Decimal("25.010")],
        )
        for state in ("teal", "ochre", "coral"):
            self.assertContains(response, f'data-state="{state}"')

    def test_analytics_only_staff_cannot_see_revenue_or_other_users_activity(self):
        self.client.force_login(self.analyst)
        response = self.client.get(reverse("admin:index"))
        self.assertEqual(response.context["metrics"], {"visits": 1})
        self.assertContains(response, reverse("admin:analytics_sitevisit_changelist"))
        self.assertNotContains(response, reverse("admin:store_order_changelist"))
        self.assertNotContains(response, "إجمالي إيرادات المتجر")
        self.assertNotContains(response, "Logged order add")


class CheckoutSchemaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vendor = get_user_model().objects.create_user(
            username="schema-vendor", is_vendor=True
        )
        cls.category = Category.objects.create(
            name="أثاث اختبار الدفع", slug="checkout-test-furniture"
        )
        cls.product = Product.objects.create(
            vendor=cls.vendor,
            category=cls.category,
            title="طاولة قهوة",
            slug="checkout-coffee-table",
            price=Decimal("12.505"),
            stock_quantity=5,
        )

    def _form_data(self, **overrides):
        data = {
            "full_name": "محمد أحمد العلي",
            "phone_number": "+965 5123 4567",
            "email": "mohammed@example.com",
            "governorate": Order.Governorate.HAWALLI,
            "area": "السالمية",
            "block": "4",
            "street": "شارع 12",
            "building_house": "25",
            "apartment_floor": "الدور الثالث - شقة 7",
            "delivery_notes": "الاتصال قبل التوصيل",
            "payment_method": Order.PaymentMethod.COD,
        }
        data.update(overrides)
        return data

    def test_kuwait_phone_numbers_are_normalised_to_e164(self):
        for raw, expected in (
            ("+965 5123 4567", "+96551234567"),
            ("96551234567", "+96551234567"),
            ("00965 5123 4567", "+96551234567"),
            ("51234567", "+96551234567"),
            ("2222 3344", "+96522223344"),
        ):
            with self.subTest(raw=raw):
                form = OrderCreateForm(data=self._form_data(phone_number=raw))
                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(form.cleaned_data["phone_number"], expected)

    def test_invalid_phone_numbers_are_rejected(self):
        for raw in ("12345", "12345678", "+96512345678", "abc12345"):
            with self.subTest(raw=raw):
                form = OrderCreateForm(data=self._form_data(phone_number=raw))
                self.assertFalse(form.is_valid())
                self.assertIn("phone_number", form.errors)

    def test_form_creates_a_guest_order_with_three_decimal_defaults(self):
        form = OrderCreateForm(data=self._form_data())
        self.assertTrue(form.is_valid(), form.errors)
        order = form.save()

        self.assertIsNone(order.customer)
        self.assertEqual(order.governorate, Order.Governorate.HAWALLI)
        self.assertEqual(order.payment_status, Order.PaymentStatus.PENDING)
        self.assertEqual(order.status, Order.Status.CONFIRMED)
        self.assertEqual(order.subtotal, Decimal("0.000"))
        self.assertEqual(order.delivery_fee, Decimal("0.000"))
        self.assertEqual(order.total_price, Decimal("0.000"))

    def test_order_numbers_are_unique_and_follow_the_wrb_pattern(self):
        first = Order.objects.create(
            full_name="عميل أول",
            phone_number="+96550000001",
            governorate=Order.Governorate.CAPITAL,
            area="الشرق",
            block="1",
            street="شارع 1",
            building_house="1",
        )
        second = Order.objects.create(
            full_name="عميل ثانٍ",
            phone_number="+96550000002",
            governorate=Order.Governorate.JAHRA,
            area="الجهراء",
            block="2",
            street="شارع 2",
            building_house="2",
        )
        self.assertNotEqual(first.order_number, second.order_number)
        for order in (first, second):
            self.assertRegex(order.order_number, r"^WRB-\d{4}-[A-Z0-9]{5}$")

    def test_order_item_snapshots_title_and_computes_line_total(self):
        order = Order.objects.create(
            full_name="عميل ثالث",
            phone_number="+96550000003",
            governorate=Order.Governorate.AHMADI,
            area="الفنطاس",
            block="3",
            street="شارع 3",
            building_house="3",
        )
        item = OrderItem.objects.create(
            order=order,
            product=self.product,
            unit_price=Decimal("12.505"),
            quantity=3,
        )
        self.assertEqual(item.product_title, "طاولة قهوة")
        self.assertEqual(item.line_total, Decimal("37.515"))

        # Changing the product afterwards must not rewrite the snapshot.
        Product.objects.filter(pk=self.product.pk).update(title="اسم جديد")
        item.refresh_from_db()
        self.assertEqual(item.product_title, "طاولة قهوة")
