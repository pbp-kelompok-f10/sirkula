from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import Profile

User = get_user_model()


@override_settings(ROOT_URLCONF='apps.accounts.api_urls_drf')
class AccountsAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='alice', email='alice@example.com', password='A-strong-passphrase-412'
        )
        self.other = User.objects.create_user(
            username='bob', email='bob@example.com', password='Another-passphrase-512'
        )

    def test_registration_creates_normalized_account_and_profile(self):
        response = self.client.post('/register/', {
            'full_name': 'Jane Doe',
            'email': 'JANE@example.com',
            'password': 'A-strong-passphrase-412',
            'location': 'Depok',
        }, format='json')
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email='jane@example.com')
        self.assertTrue(user.check_password('A-strong-passphrase-412'))
        self.assertEqual(user.profile.full_name, 'Jane Doe')
        self.assertEqual(user.profile.location, 'Depok')
        self.assertNotIn('password', response.data)
        self.assertNotIn('token', response.data)

    def test_registration_rejects_duplicate_email_and_weak_password(self):
        duplicate = self.client.post('/register/', {
            'full_name': 'Alice Example', 'email': 'ALICE@example.com',
            'password': 'A-strong-passphrase-412',
        }, format='json')
        self.assertEqual(duplicate.status_code, 400)
        weak = self.client.post('/register/', {
            'full_name': 'Jane Doe', 'email': 'jane@example.com', 'password': '123',
        }, format='json')
        self.assertEqual(weak.status_code, 400)
        self.assertIn('password', weak.data)
        self.assertFalse(User.objects.filter(email='jane@example.com').exists())

    def test_login_authenticates_and_logout_revokes_token(self):
        invalid = self.client.post('/login/', {
            'email': 'alice@example.com', 'password': 'wrong',
        }, format='json')
        self.assertEqual(invalid.status_code, 400)
        response = self.client.post('/login/', {
            'email': 'ALICE@example.com', 'password': 'A-strong-passphrase-412',
        }, format='json')
        self.assertEqual(response.status_code, 200)
        token = response.data['token']
        self.client.credentials(HTTP_AUTHORIZATION='Token ' + token)
        self.assertEqual(self.client.get('/profile/').status_code, 200)
        self.assertEqual(self.client.post('/logout/').status_code, 204)
        self.assertFalse(Token.objects.filter(key=token).exists())
        self.assertIn(self.client.get('/profile/').status_code, (401, 403))

    def test_inactive_user_cannot_login(self):
        self.user.is_active = False
        self.user.save()
        response = self.client.post('/login/', {
            'email': 'alice@example.com', 'password': 'A-strong-passphrase-412',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Token.objects.filter(user=self.user).exists())

    def test_profile_update_is_confined_to_owner_and_safe_fields(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.patch('/profile/', {
            'display_name': 'New name', 'user': self.other.pk,
            'username': 'hijacked', 'email': 'hijacked@example.com',
            'reputation_score': 0, 'successful_transactions': 999,
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        profile = Profile.objects.get(user=self.user)
        self.assertEqual(profile.display_name, 'New name')
        self.assertEqual(profile.reputation_score, 100)
        self.assertEqual(profile.successful_transactions, 0)
        self.assertEqual(self.user.username, 'alice')
        self.assertEqual(self.user.email, 'alice@example.com')
        self.assertNotEqual(self.other.profile.display_name, 'New name')
        self.assertNotIn('password', response.data)
        self.assertNotIn('is_staff', response.data)

    def test_anonymous_cannot_access_profile_or_logout(self):
        self.assertIn(self.client.get('/profile/').status_code, (401, 403))
        self.assertIn(self.client.patch('/profile/', {}, format='json').status_code, (401, 403))
        self.assertIn(self.client.post('/logout/').status_code, (401, 403))

    def test_session_logout_ends_session(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.post('/logout/').status_code, 204)
        self.assertIn(self.client.get('/profile/').status_code, (401, 403))


@override_settings(
    ROOT_URLCONF='apps.accounts.api_urls_drf',
    GOOGLE_OAUTH_CLIENT_IDS=['test-web-client.apps.googleusercontent.com'],
)
class GoogleOAuthAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='alice',
            email='alice@example.com',
            password='A-strong-passphrase-412',
        )

    def _mock_response(self, status_code=200, payload=None):
        resp = Mock()
        resp.status_code = status_code
        resp.json.return_value = payload if payload is not None else {}
        return resp

    @patch('apps.accounts.oauth.httpx.get')
    def test_google_oauth_creates_new_user_and_returns_token(self, mock_get):
        mock_get.return_value = self._mock_response(
            200,
            {
                'iss': 'https://accounts.google.com',
                'aud': 'test-web-client.apps.googleusercontent.com',
                'sub': 'google-sub-123',
                'email': 'NewUser@Gmail.com',
                'email_verified': 'true',
                'name': 'Budi Santoso',
            },
        )

        response = self.client.post(
            '/oauth/google/',
            {'id_token': 'valid-id-token', 'location': 'Depok'},
            format='json',
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data['created'])
        self.assertTrue(response.data['token'])
        user = User.objects.get(email='newuser@gmail.com')
        self.assertFalse(user.has_usable_password())
        self.assertEqual(user.profile.full_name, 'Budi Santoso')
        self.assertEqual(user.profile.display_name, 'Budi Santoso')
        self.assertEqual(user.profile.location, 'Depok')

        self.client.credentials(HTTP_AUTHORIZATION='Token ' + response.data['token'])
        self.assertEqual(self.client.get('/profile/').status_code, 200)

    @patch('apps.accounts.oauth.httpx.get')
    def test_google_oauth_logs_in_existing_user_case_insensitive(self, mock_get):
        mock_get.return_value = self._mock_response(
            200,
            {
                'iss': 'accounts.google.com',
                'aud': 'test-web-client.apps.googleusercontent.com',
                'sub': 'google-sub-alice',
                'email': 'ALICE@example.com',
                'email_verified': True,
                'name': 'Alice Google',
            },
        )

        response = self.client.post(
            '/oauth/google/',
            {'id_token': 'valid-alice-token'},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data['created'])
        token = Token.objects.get(user=self.user)
        self.assertEqual(response.data['token'], token.key)
        self.assertEqual(User.objects.filter(email__iexact='alice@example.com').count(), 1)

    @patch('apps.accounts.oauth.httpx.get')
    def test_google_oauth_supports_access_token_flow(self, mock_get):
        mock_get.side_effect = [
            self._mock_response(
                200,
                {
                    'aud': 'test-web-client.apps.googleusercontent.com',
                    'sub': 'google-sub-web',
                    'email': 'webuser@example.com',
                    'email_verified': 'true',
                },
            ),
            self._mock_response(
                200,
                {
                    'sub': 'google-sub-web',
                    'email': 'webuser@example.com',
                    'email_verified': True,
                    'name': 'Web User',
                },
            ),
        ]

        response = self.client.post(
            '/oauth/google/',
            {'access_token': 'valid-access-token'},
            format='json',
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data['created'])
        self.assertTrue(User.objects.filter(email='webuser@example.com').exists())

    @patch('apps.accounts.oauth.httpx.get')
    def test_google_oauth_rejects_wrong_audience_and_unverified_email(self, mock_get):
        mock_get.return_value = self._mock_response(
            200,
            {
                'iss': 'https://accounts.google.com',
                'aud': 'other-client.apps.googleusercontent.com',
                'email': 'hacker@example.com',
                'email_verified': 'true',
            },
        )
        wrong_aud = self.client.post('/oauth/google/', {'id_token': 'tok'}, format='json')
        self.assertEqual(wrong_aud.status_code, 400)

        mock_get.return_value = self._mock_response(
            200,
            {
                'iss': 'https://accounts.google.com',
                'aud': 'test-web-client.apps.googleusercontent.com',
                'email': 'unverified@example.com',
                'email_verified': 'false',
            },
        )
        unverified = self.client.post('/oauth/google/', {'id_token': 'tok'}, format='json')
        self.assertEqual(unverified.status_code, 400)

    @patch('apps.accounts.oauth.httpx.get')
    def test_google_oauth_rejects_inactive_user(self, mock_get):
        self.user.is_active = False
        self.user.save()
        mock_get.return_value = self._mock_response(
            200,
            {
                'iss': 'https://accounts.google.com',
                'aud': 'test-web-client.apps.googleusercontent.com',
                'email': 'alice@example.com',
                'email_verified': 'true',
            },
        )
        response = self.client.post('/oauth/google/', {'id_token': 'tok'}, format='json')
        self.assertEqual(response.status_code, 400)

    @override_settings(GOOGLE_OAUTH_CLIENT_IDS=[])
    def test_google_oauth_returns_503_when_not_configured(self):
        response = self.client.post('/oauth/google/', {'id_token': 'tok'}, format='json')
        self.assertEqual(response.status_code, 503)

    def test_google_oauth_requires_token(self):
        response = self.client.post('/oauth/google/', {}, format='json')
        self.assertEqual(response.status_code, 400)


@override_settings(
    CORS_ALLOW_LOCALHOST=True,
    CORS_ALLOWED_ORIGINS=['https://sirkula.example.com'],
)
class ApiCorsTests(APITestCase):
    def test_cors_preflight_allows_localhost_flutter_web_server(self):
        response = self.client.options(
            '/api/v1/accounts/oauth/google/',
            HTTP_ORIGIN='http://localhost:8080',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Access-Control-Allow-Origin'], 'http://localhost:8080')
        allowed = response['Access-Control-Allow-Headers'].lower()
        self.assertIn('authorization', allowed)
        self.assertIn('x-session-id', allowed)

    def test_cors_blocks_unknown_origin(self):
        response = self.client.options(
            '/api/v1/accounts/oauth/google/',
            HTTP_ORIGIN='https://evil.example.com',
        )
        self.assertNotIn('Access-Control-Allow-Origin', response)


@override_settings(ROOT_URLCONF='apps.accounts.api_urls_drf')
class AccountsPasswordAndMetricsTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='carol', email='carol@example.com', password='A-strong-passphrase-412'
        )
        self.client.force_authenticate(self.user)

    def test_password_change_requires_correct_old_password(self):
        wrong = self.client.post('/password/', {
            'old_password': 'wrong', 'new_password': 'Brand-new-passphrase-77',
        }, format='json')
        self.assertEqual(wrong.status_code, 400)
        self.assertIn('old_password', wrong.data)
        weak = self.client.post('/password/', {
            'old_password': 'A-strong-passphrase-412', 'new_password': '123',
        }, format='json')
        self.assertEqual(weak.status_code, 400)
        self.assertIn('new_password', weak.data)
        ok = self.client.post('/password/', {
            'old_password': 'A-strong-passphrase-412', 'new_password': 'Brand-new-passphrase-77',
        }, format='json')
        self.assertEqual(ok.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Brand-new-passphrase-77'))

    def test_password_change_requires_authentication(self):
        self.client.force_authenticate(None)
        response = self.client.post('/password/', {
            'old_password': 'A-strong-passphrase-412', 'new_password': 'Brand-new-passphrase-77',
        }, format='json')
        self.assertEqual(response.status_code, 401)

    def test_successful_transactions_counts_completed_orders_and_barters(self):
        from apps.bartering.models import BarterOffer
        from apps.marketplace.models import Product
        from apps.transactions.models import Order, OrderItem

        seller = User.objects.create_user(username='dave', password='x')
        bought = Product.objects.create(seller=seller, name='Kaos', price=1000,
                                        listing_type=Product.ListingType.THRIFT)
        sold = Product.objects.create(seller=self.user, name='Celana', price=1000,
                                      listing_type=Product.ListingType.THRIFT)
        for buyer, product, status in [
            (self.user, bought, Order.Status.COMPLETED),
            (seller, sold, Order.Status.COMPLETED),
            (seller, sold, Order.Status.CANCELLED),
        ]:
            order = Order.objects.create(buyer=buyer, address='A', phone_number='1',
                                         purchase_method='COD', shipping_method='REGULAR',
                                         subtotal=1000, total=2000, status=status)
            OrderItem.objects.create(order=order, product=product, price=1000)
        mine = Product.objects.create(seller=self.user, name='Jaket', price=1,
                                      listing_type=Product.ListingType.BARTER)
        theirs = Product.objects.create(seller=seller, name='Topi', price=1,
                                        listing_type=Product.ListingType.BARTER)
        BarterOffer.objects.create(proposer=self.user, recipient=seller, requested_product=theirs,
                                   offered_product=mine, status=BarterOffer.Status.COMPLETED)
        response = self.client.get('/profile/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['successful_transactions'], 3)
