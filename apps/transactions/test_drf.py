from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.marketplace.models import Product
from .models import Order, OrderStatusHistory, TransactionNotification


@override_settings(ROOT_URLCONF='apps.transactions.api_urls_drf')
class TransactionAPITests(TestCase):
    def setUp(self):
        users = get_user_model()
        self.buyer = users.objects.create_user(username='buyer', password='password')
        self.seller = users.objects.create_user(username='seller', password='password')
        self.other = users.objects.create_user(username='other', password='password')
        self.product = Product.objects.create(seller=self.seller, name='Jacket', price=10000, listing_type=Product.ListingType.THRIFT)
        self.client = APIClient()
        self.client.force_authenticate(self.buyer)

    def add_product(self):
        self.assertEqual(self.client.post(f'/cart/items/{self.product.pk}/').status_code, 204)

    def checkout(self):
        return self.client.post('/checkout/', {'address': 'Address', 'phone_number': '123', 'shipping_method': 'REGULAR', 'purchase_method': 'COD'}, format='json')

    def test_checkout_status_permissions_and_history(self):
        self.add_product()
        response = self.checkout()
        self.assertEqual(response.status_code, 201)
        order_id = response.data['id']
        self.product.refresh_from_db()
        self.assertFalse(self.product.is_available)
        self.assertEqual(Order.objects.get(pk=order_id).total, 13500)
        self.assertEqual(self.client.post(f'/orders/{order_id}/status/', {'status': 'CONFIRMED'}, format='json').status_code, 403)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(f'/orders/{order_id}/').status_code, 404)
        self.assertEqual(self.client.post(f'/orders/{order_id}/payment-status/').status_code, 404)
        self.client.force_authenticate(self.seller)
        self.assertEqual(self.client.post(f'/orders/{order_id}/status/', {'status': 'COMPLETED'}, format='json').status_code, 400)
        self.assertEqual(self.client.post(f'/orders/{order_id}/status/', {'status': 'CONFIRMED'}, format='json').status_code, 200)
        self.assertEqual(OrderStatusHistory.objects.filter(order_id=order_id).count(), 2)
        self.assertEqual(TransactionNotification.objects.filter(order_id=order_id, recipient=self.buyer).count(), 1)

    def test_checkout_is_paid_immediately_without_a_gateway(self):
        self.add_product()
        response = self.checkout()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['payment_status'], 'PAID')
        self.assertIsNotNone(response.data['paid_at'])
        self.assertEqual(response.data['payment_qr_url'], '')
        self.assertEqual(self.client.get('/cart/').data['items'], [])

    def test_payment_status_settles_a_pending_order_once(self):
        order = Order.objects.create(buyer=self.buyer, address='A', phone_number='1', purchase_method='COD', shipping_method='REGULAR', subtotal=10000, total=13500)
        response = self.client.post(f'/orders/{order.pk}/payment-status/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['payment_status'], 'PAID')
        paid_at = response.data['paid_at']
        again = self.client.post(f'/orders/{order.pk}/payment-status/')
        self.assertEqual(again.data['paid_at'], paid_at)

    def test_failed_orders_are_not_settled(self):
        order = Order.objects.create(buyer=self.buyer, address='A', phone_number='1', purchase_method='COD', shipping_method='REGULAR', subtotal=10000, total=13500, payment_status='FAILED')
        response = self.client.post(f'/orders/{order.pk}/payment-status/')
        self.assertEqual(response.data['payment_status'], 'FAILED')

    def test_cannot_buy_own_product(self):
        self.client.force_authenticate(self.seller)
        response = self.client.post(f'/cart/items/{self.product.pk}/')
        self.assertEqual(response.status_code, 400)
        self.assertIn('sendiri', response.data['detail'])
        self.assertEqual(self.client.get('/cart/').data['items'], [])

    def test_checkout_rejects_own_product_already_in_cart(self):
        own = Product.objects.create(seller=self.buyer, name='Own', price=5000, listing_type=Product.ListingType.THRIFT)
        session = self.client.session
        session['cart'] = [str(own.pk)]
        session.save()
        response = self.checkout()
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Order.objects.exists())
        own.refresh_from_db()
        self.assertTrue(own.is_available)

    def test_cancelling_an_order_restocks_its_products(self):
        self.add_product()
        order_id = self.checkout().data['id']
        self.product.refresh_from_db()
        self.assertFalse(self.product.is_available)
        self.client.force_authenticate(self.seller)
        response = self.client.post(f'/orders/{order_id}/status/', {'status': 'CANCELLED'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.product.refresh_from_db()
        self.assertTrue(self.product.is_available)
