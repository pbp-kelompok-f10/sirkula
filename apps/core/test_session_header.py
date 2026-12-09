from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from apps.marketplace.models import Product


class ApiSessionHeaderTests(TestCase):
    """Flutter Web cannot send the session cookie cross-site; the cart must
    still survive between requests through the X-Session-Id header."""

    def setUp(self):
        users = get_user_model()
        buyer = users.objects.create_user(username="buyer", password="password")
        seller = users.objects.create_user(username="seller", password="password")
        self.product = Product.objects.create(
            seller=seller, name="Jaket", price=10000, listing_type=Product.ListingType.THRIFT,
        )
        self.token = Token.objects.create(user=buyer).key

    def cookieless_client(self):
        client = APIClient(enforce_csrf_checks=True)
        client.credentials(HTTP_AUTHORIZATION=f"Token {self.token}")
        return client

    def test_cart_survives_through_the_session_header(self):
        client = self.cookieless_client()
        added = client.post(f"/api/v1/transactions/cart/items/{self.product.pk}/")
        self.assertEqual(added.status_code, 204)
        session_key = added["X-Session-Id"]
        self.assertTrue(session_key)

        # A new client without cookies only knows the header value.
        client = self.cookieless_client()
        client.cookies.clear()
        cart = client.get("/api/v1/transactions/cart/", HTTP_X_SESSION_ID=session_key)
        self.assertEqual([item["id"] for item in cart.data["items"]], [self.product.pk])

    def test_without_the_header_the_cart_is_empty(self):
        client = self.cookieless_client()
        session_key = client.post(f"/api/v1/transactions/cart/items/{self.product.pk}/")["X-Session-Id"]
        other = self.cookieless_client()
        other.cookies.clear()
        self.assertEqual(other.get("/api/v1/transactions/cart/").data["items"], [])
        self.assertTrue(session_key)

    def test_cookie_clients_never_receive_the_session_key(self):
        client = self.cookieless_client()
        client.post(f"/api/v1/transactions/cart/items/{self.product.pk}/")
        # APIClient keeps the session cookie from the first response.
        self.assertIn("sessionid", client.cookies)
        response = client.get("/api/v1/transactions/cart/")
        self.assertNotIn("X-Session-Id", response)
        self.assertEqual(len(response.data["items"]), 1)

    def test_non_api_paths_ignore_the_header(self):
        response = self.client.get("/", HTTP_X_SESSION_ID="abc")
        self.assertNotIn("X-Session-Id", response)

    def test_cors_preflight_allows_and_exposes_the_header(self):
        response = self.client.options(
            "/api/v1/transactions/cart/",
            HTTP_ORIGIN="http://localhost:5555",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization,x-session-id",
        )
        self.assertEqual(response["Access-Control-Allow-Origin"], "http://localhost:5555")
        self.assertIn("x-session-id", response["Access-Control-Allow-Headers"])
        actual = self.client.get("/api/v1/marketplace/products/", HTTP_ORIGIN="http://localhost:5555")
        self.assertIn("X-Session-Id", actual["Access-Control-Expose-Headers"])

    def test_cors_rejects_unknown_origins(self):
        response = self.client.get("/api/v1/marketplace/products/", HTTP_ORIGIN="https://evil.example")
        self.assertNotIn("Access-Control-Allow-Origin", response)
