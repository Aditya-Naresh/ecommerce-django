from decimal import Decimal

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Account
from carts.models import CartItem
from orders.models import Order
from store.models import Product, Variation

BILLING = {
    "first_name": "Demo", "last_name": "Customer", "phone": "123456", "email": "c@example.com",
    "address_line_1": "1 Main St", "address_line_2": "", "country": "India", "state": "KA",
    "city": "Bengaluru", "pincode": "560001", "order_note": "",
}


@override_settings(PAYPAL_CLIENT_ID="", PAYPAL_CLIENT_SECRET="")
class ShopFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0, stdout=open("/dev/null", "w"))
        cls.customer = Account.objects.get(email="customer@example.com")
        cls.admin = Account.objects.get(email="admin@example.com")
        cls.variation = Variation.objects.filter(quantity__gte=3).select_related("product__brand").first()

    def add_to_cart(self, variation=None, times=1):
        v = variation or self.variation
        for _ in range(times):
            r = self.client.post(reverse("add_cart", args=[v.product_id]), {"color": v.color_id, "size": v.size_id})
            self.assertEqual(r.status_code, 200, r.content)

    def test_public_pages_render(self):
        product = self.variation.product
        for url in [
            reverse("home"), reverse("store"), reverse("brand_list"), reverse("category_list"),
            reverse("search") + "?keyword=shirt", product.category.get_url(), product.brand.get_url(),
            product.get_url(), reverse("cart"), reverse("login"), reverse("register"), reverse("forgotPassword"),
            reverse("store") + "?sort=-price&color=1&size=2&min_price=10&max_price=500",
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_ajax_filter_returns_grid_partial(self):
        r = self.client.get(reverse("store") + "?sort=price", HTTP_X_REQUESTED_WITH="fetch")
        self.assertContains(r, "found")
        self.assertNotContains(r, "<html")

    def test_discounts_are_applied(self):
        jacket = Variation.objects.filter(product__category__category_name="Jackets").first()
        self.assertEqual(jacket.discounted_price, (jacket.price * Decimal("0.8")).quantize(Decimal("0.01")))

    def test_anonymous_cart_merges_on_login(self):
        self.add_to_cart(times=2)
        r = self.client.post(reverse("login"), {"email": "customer@example.com", "password": "customer12345"})
        self.assertRedirects(r, reverse("dashboard"))
        self.assertEqual(CartItem.objects.get(user=self.customer).quantity, 2)

    def test_login_ignores_offsite_next(self):
        r = self.client.post(reverse("login") + "?next=https://evil.example/",
                             {"email": "customer@example.com", "password": "customer12345"})
        self.assertRedirects(r, reverse("dashboard"))

    def test_checkout_cash_on_delivery_with_coupon(self):
        self.client.force_login(self.customer)
        expensive = Variation.objects.filter(quantity__gte=10).order_by("-price").first()
        stock_before = expensive.quantity
        self.add_to_cart(expensive, times=10)
        self.assertEqual(self.client.get(reverse("checkout")).status_code, 200)
        self.client.post(reverse("checkout"), {"code": "WELCOME50"})

        r = self.client.post(reverse("place_order"), BILLING)
        self.assertEqual(r.status_code, 200)
        order = Order.objects.get(user=self.customer)
        self.assertEqual(order.discount, 50)

        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post(reverse("cash_on_delivery"), {"order_number": order.order_number})
        self.assertRedirects(r, reverse("order_complete_number", args=[order.order_number]))
        order.refresh_from_db()
        self.assertTrue(order.is_ordered)
        self.assertEqual(order.payment.amount_paid, order.grand_total)
        expensive.refresh_from_db()
        self.assertEqual(expensive.quantity, stock_before - 10)
        self.assertFalse(CartItem.objects.filter(user=self.customer).exists())
        self.assertTrue(order.coupon.is_used)
        self.assertEqual(len(mail.outbox), 1)

        for url in [reverse("my_orders"), reverse("order_detail", args=[order.pk]),
                    reverse("download_invoice", args=[order.pk]), reverse("dashboard")]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_customers_cannot_see_other_orders_or_admin(self):
        order = Order.objects.create(user=self.admin, order_total=10, tax=0, is_ordered=True, **BILLING)
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("order_detail", args=[order.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("download_invoice", args=[order.pk])).status_code, 404)
        self.assertRedirects(self.client.get(reverse("products")), reverse("decorator"))
        self.assertEqual(self.client.post(reverse("delete_brand", args=[1])).status_code, 302)
        self.assertTrue(Product.objects.exists())

    def test_admin_pages_render(self):
        self.client.force_login(self.admin)
        names = ["useradmin", "customers", "admin_list", "create_admin", "categories", "add_category", "brands",
                 "add_brand", "products", "add_product", "variations", "add_variation", "colors_size", "add_size",
                 "add_color", "orders", "new_orders", "cancelled_orders", "product_offer", "add_product_offer",
                 "category_offer", "add_category_offer", "coupons", "add_coupon", "download_sales_report"]
        for name in names:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        product = self.variation.product
        self.assertEqual(self.client.get(reverse("edit_product", args=[product.pk])).status_code, 200)

    def test_review_requires_delivery(self):
        self.client.force_login(self.customer)
        product = self.variation.product
        url = reverse("submit_review", args=[product.pk])
        self.client.post(url, {"rating": 4, "subject": "Nice", "review": "Good"})
        self.assertFalse(product.reviewrating_set.exists())

    def test_registration_sends_activation_email(self):
        r = self.client.post(reverse("register"), {
            "first_name": "New", "last_name": "User", "phone_number": "999", "email": "new@example.com",
            "password": "S3cure-pass-123", "confirm_password": "S3cure-pass-123",
        })
        self.assertEqual(r.status_code, 302)
        self.assertFalse(Account.objects.get(email="new@example.com").is_active)
        self.assertIn("/accounts/activate/", mail.outbox[0].body)


class LocalImageUploadTests(TestCase):
    def test_admin_upload_without_cloudinary_uses_media(self):
        import base64, shutil, tempfile
        from django.core.files.uploadedfile import SimpleUploadedFile

        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
        )
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media)
        call_command("seed_demo", verbosity=0, stdout=open("/dev/null", "w"))
        admin = Account.objects.get(email="admin@example.com")
        product = Product.objects.first()
        self.client.force_login(admin)
        data = {
            "product_name": product.product_name, "description": "x", "is_available": "on",
            "brand": product.brand_id, "category": product.category_id, "offer": "",
            "image": SimpleUploadedFile("main.png", png, content_type="image/png"),
            "gallery": [SimpleUploadedFile("g.png", png, content_type="image/png")],
        }
        with self.settings(MEDIA_ROOT=media):
            r = self.client.post(reverse("edit_product", args=[product.pk]), data)
            self.assertRedirects(r, reverse("products"))
            product.refresh_from_db()
            self.assertTrue(product.image_url.startswith("/media/uploads/product/"))
            self.assertEqual(product.images_set.count(), 1)
            self.assertTrue(product.images_set.first().image_url.startswith("/media/"))
            self.assertEqual(self.client.get(product.get_url()).status_code, 200)


@override_settings(PAYPAL_CLIENT_ID="", PAYPAL_CLIENT_SECRET="")
class SettingsAndActivityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0, stdout=open("/dev/null", "w"))
        cls.customer = Account.objects.get(email="customer@example.com")
        cls.admin = Account.objects.get(email="admin@example.com")

    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def test_login_and_failed_login_are_logged(self):
        from activity.models import ActivityLog
        self.client.post(reverse("login"), {"email": "customer@example.com", "password": "wrong-pass"})
        self.client.post(reverse("login"), {"email": "customer@example.com", "password": "customer12345"})
        actions = list(ActivityLog.objects.values_list("action", flat=True))
        self.assertIn(ActivityLog.LOGIN, actions)
        self.assertIn(ActivityLog.LOGIN_FAILED, actions)
        self.assertEqual(self.client.get(reverse("my_activity")).status_code, 200)

    def test_admin_crud_is_logged_and_log_page_filters(self):
        from activity.models import ActivityLog
        from coupon.models import Coupon
        self.client.force_login(self.admin)
        self.client.post(reverse("add_coupon"), {"code": "TEST10", "discount_price": 10, "minimum_amount": 600})
        coupon = Coupon.objects.get(code="TEST10")
        self.client.post(reverse("delete_coupon", args=[coupon.pk]))
        logs = ActivityLog.objects.admin()
        self.assertTrue(logs.filter(action=ActivityLog.CREATE, target_repr="TEST10").exists())
        self.assertTrue(logs.filter(action=ActivityLog.DELETE, target_repr="TEST10").exists())
        r = self.client.get(reverse("activity_log") + "?scope=admin&action=delete&q=TEST")
        self.assertContains(r, "TEST10")

    def test_shop_settings_change_tax_rate(self):
        from core.models import ShopSettings
        self.client.force_login(self.admin)
        r = self.client.post(reverse("shop_settings"), {
            "store_name": "My Shop", "contact_email": "hi@shop.test", "contact_phone": "1",
            "address": "Somewhere", "tax_rate_percent": "10", "coupon_minimum_amount": 500,
        })
        self.assertRedirects(r, reverse("shop_settings"))
        self.assertEqual(ShopSettings.load().tax_rate_percent, Decimal("10"))
        self.client.force_login(self.customer)
        v = Variation.objects.filter(quantity__gte=1).first()
        CartItem.objects.create(user=self.customer, product=v.product, variation=v, quantity=1)
        totals = CartItem.objects.filter(user=self.customer).totals()
        self.assertEqual(totals.tax, (totals.subtotal / 10).quantize(Decimal("0.01")))
        self.assertContains(self.client.get(reverse("home")), "hi@shop.test")

    def test_customer_settings_disable_order_email(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("account_settings")).status_code, 200)
        self.client.post(reverse("account_settings"), {"email_shipping_updates": "on"})
        self.customer.userprofile.refresh_from_db()
        self.assertFalse(self.customer.userprofile.email_order_updates)
        self.assertTrue(self.customer.userprofile.email_shipping_updates)
        order = Order.objects.create(user=self.customer, order_total=10, tax=0, is_ordered=True, **BILLING)
        order.send_confirmation_email()
        self.assertEqual(len(mail.outbox), 0)

    def test_delete_account_keeps_orders(self):
        order = Order.objects.create(user=self.customer, order_total=10, tax=0, is_ordered=True, **BILLING)
        self.client.force_login(self.customer)
        r = self.client.post(reverse("delete_account"), {"password": "wrong", "confirm": "on"})
        self.assertEqual(r.status_code, 400)
        r = self.client.post(reverse("delete_account"), {"password": "customer12345", "confirm": "on"})
        self.assertRedirects(r, reverse("home"))
        self.assertFalse(Account.objects.filter(email="customer@example.com").exists())
        order.refresh_from_db()
        self.assertIsNone(order.user)


class SearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0, stdout=open("/dev/null", "w"))

    def test_search_and_relevance_sort(self):
        r = self.client.get(reverse("search") + "?keyword=jacket")
        self.assertContains(r, "Classic Denim Jacket")
        self.assertContains(r, "Best match")
        self.assertNotContains(r, "Linen Summer Shirt")

    def test_suggest_endpoint(self):
        self.assertEqual(self.client.get(reverse("suggest") + "?q=q").json(), {"results": []})
        results = self.client.get(reverse("suggest") + "?q=quilt").json()["results"]
        self.assertEqual(results[0]["name"], "Quilted Puffer")
        self.assertTrue(results[0]["url"].startswith("/store/product/"))

    def test_elasticsearch_unreachable_falls_back_to_database(self):
        from store.search import _backend

        with self.settings(SEARCH_BACKEND="elasticsearch", ELASTICSEARCH_URL="http://127.0.0.1:1"):
            _backend.cache_clear()
            try:
                transport_logs = self.assertLogs("elastic_transport", "WARNING")  # client's own retry noise
                transport_logs.__enter__()
                self.addCleanup(transport_logs.__exit__, None, None, None)
                with self.assertLogs("store.search.elastic", "ERROR"):
                    names = [p.product_name for p in Product.objects.search("puffer")]
                self.assertEqual(names, ["Quilted Puffer"])
                with self.assertLogs("store.search.elastic", "ERROR"), self.captureOnCommitCallbacks(execute=True):
                    Product.objects.filter(product_name="Quilted Puffer").first().save()  # indexing must not raise
            finally:
                _backend.cache_clear()


class SeedDemoTests(TestCase):
    PNG = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
        b"\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa7\x9a\xa0\xa0\x00\x00\x00\x00IEND\xaeB`\x82"
    )

    def test_skip_users_and_images(self):
        import tempfile
        from io import StringIO
        from unittest import mock

        from core.management.commands.seed_demo import Command

        with tempfile.TemporaryDirectory() as media, mock.patch.object(
            Command, "fetch_image", return_value=self.PNG
        ) as fetch, self.settings(MEDIA_ROOT=media):
            call_command("seed_demo", "--skip-users", "--images", verbosity=0, stdout=StringIO())
        self.assertFalse(Account.objects.filter(email__in=["admin@example.com", "customer@example.com"]).exists())
        self.assertEqual(Product.objects.count(), 14)
        self.assertFalse(Product.objects.filter(image="").exists())
        self.assertLessEqual(fetch.call_count, 15)  # each photo downloaded once


class BrevoBackendTests(TestCase):
    def test_posts_message_to_brevo(self):
        from unittest import mock

        from core.email_backend import BrevoEmailBackend

        message = mail.EmailMessage("Hi", "Body", "Shop <shop@example.com>", ["a@example.com"])
        with override_settings(BREVO_API_KEY="test-key"), mock.patch("core.email_backend.requests.post") as post:
            self.assertEqual(BrevoEmailBackend().send_messages([message]), 1)
        kwargs = post.call_args.kwargs
        self.assertEqual(kwargs["headers"]["api-key"], "test-key")
        self.assertEqual(kwargs["json"]["sender"], {"email": "shop@example.com", "name": "Shop"})
        self.assertEqual(kwargs["json"]["to"], [{"email": "a@example.com"}])
        self.assertEqual(kwargs["json"]["textContent"], "Body")

    def test_failure_raises_unless_silent(self):
        from unittest import mock

        from core.email_backend import BrevoEmailBackend

        message = mail.EmailMessage("Hi", "Body", "shop@example.com", ["a@example.com"])
        with mock.patch("core.email_backend.requests.post", side_effect=OSError("down")):
            with self.assertRaises(OSError):
                BrevoEmailBackend().send_messages([message])
            self.assertEqual(BrevoEmailBackend(fail_silently=True).send_messages([message]), 0)


class RegisterEmailFailureTests(TestCase):
    def test_registration_survives_mail_failure_and_login_resends(self):
        import secrets
        from unittest import mock

        from accounts.models import Account

        pw = secrets.token_urlsafe(16)
        data = {
            "first_name": "T", "last_name": "S", "phone_number": "9876543210",
            "email": "t@example.com", "password": pw, "confirm_password": pw,
        }
        with mock.patch.object(Account, "send_activation_email", side_effect=OSError("blocked")):
            response = self.client.post(reverse("register"), data)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Account.objects.filter(email="t@example.com", is_active=False).exists())
        response = self.client.post(reverse("login"), {"email": "t@example.com", "password": data["password"]})
        self.assertContains(response, "new activation link")
        self.assertEqual(len(mail.outbox), 1)
