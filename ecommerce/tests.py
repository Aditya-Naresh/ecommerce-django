"""Smoke and security tests for the storefront.

Run with ``python manage.py test``. The environment variables it needs are listed in the CI workflow
(.github/workflows/ci.yml).
"""

import unittest

from django.test import Client, TestCase

from accounts.models import Account

PUBLIC_PAGES = [
    "/",
    "/store/",
    "/cart/",
    "/accounts/login/",
    "/accounts/register/",
    "/accounts/forgotPassword/",
]

LOGIN_REQUIRED_PAGES = [
    "/accounts/dashboard/",
    "/admin/",
]


class PublicPagesTests(TestCase):
    def test_public_pages_render(self):
        for url in PUBLIC_PAGES:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_unknown_url_is_404(self):
        self.assertEqual(self.client.get("/definitely-not-a-page/").status_code, 404)


class AccessControlTests(TestCase):
    def test_anonymous_users_are_sent_to_login(self):
        for url in LOGIN_REQUIRED_PAGES:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn("/accounts/login/", response["Location"])

    def test_django_admin_requires_login(self):
        response = self.client.get("/dj-admin/")
        self.assertEqual(response.status_code, 302)

    @unittest.expectedFailure
    def test_anonymous_requests_never_500(self):
        # Known bug found while adding CI: these views are missing a login check and crash
        # for anonymous visitors (TypeError: expected a number but got AnonymousUser).
        # Remove the expectedFailure decorator once they redirect to the login page.
        client = Client(raise_request_exception=False)
        for url in ["/accounts/my_orders/", "/wishlist/", "/orders/place_order/"]:
            with self.subTest(url=url):
                self.assertLess(client.get(url).status_code, 500)


class AuthenticationTests(TestCase):
    EMAIL = "shopper@example.com"
    PASSWORD = "S3cure-Test-Pass!"

    @classmethod
    def setUpTestData(cls):
        cls.user = Account.objects.create_user(
            first_name="Test",
            last_name="Shopper",
            username="shopper",
            email=cls.EMAIL,
            password=cls.PASSWORD,
        )

    def test_password_is_hashed(self):
        self.assertNotEqual(self.user.password, self.PASSWORD)
        self.assertTrue(self.user.check_password(self.PASSWORD))

    def test_login_with_wrong_password_does_not_authenticate(self):
        self.client.post("/accounts/login/", {"email": self.EMAIL, "password": "wrong-password"})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_for_unknown_email_does_not_authenticate(self):
        self.client.post("/accounts/login/", {"email": "nobody@example.com", "password": self.PASSWORD})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_blocked_user_cannot_log_in(self):
        Account.objects.filter(pk=self.user.pk).update(is_blocked=True, is_active=True)
        self.client.post("/accounts/login/", {"email": self.EMAIL, "password": self.PASSWORD})
        self.assertNotIn("_auth_user_id", self.client.session)


class CsrfTests(TestCase):
    def test_login_post_without_csrf_token_is_rejected(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post("/accounts/login/", {"email": "a@example.com", "password": "x"})
        self.assertEqual(response.status_code, 403)
