from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.marketplace.models import Product
from .models import BarterOffer, BarterTransaction


@override_settings(ROOT_URLCONF='apps.bartering.api_urls_drf')
class BarterAPITests(TestCase):
    def setUp(self):
        users = get_user_model()
        self.proposer = users.objects.create_user(username='proposer', password='password')
        self.recipient = users.objects.create_user(username='recipient', password='password')
        self.other = users.objects.create_user(username='other', password='password')
        self.requested = Product.objects.create(seller=self.recipient, name='Requested', price=100, listing_type=Product.ListingType.BARTER)
        self.offered = Product.objects.create(seller=self.proposer, name='Offered', price=100, listing_type=Product.ListingType.BARTER)
        self.client = APIClient()
        self.client.force_authenticate(self.proposer)

    def create_offer(self):
        return self.client.post('/offers/', {'requested_product': self.requested.pk, 'offered_product': self.offered.pk}, format='json')

    def test_offer_ownership_conflicts_and_privacy(self):
        response = self.create_offer()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['offered_product_name'], 'Offered')
        self.assertEqual(response.data['requested_product_name'], 'Requested')
        self.assertEqual(response.data['proposer_username'], 'proposer')
        self.assertEqual(response.data['recipient_username'], 'recipient')
        self.assertEqual(self.create_offer().status_code, 400)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(f"/offers/{response.data['id']}/").status_code, 404)
        self.assertEqual(self.client.post(f"/offers/{response.data['id']}/accept/").status_code, 404)
        self.assertEqual(self.create_offer().status_code, 400)

    def test_accept_shipping_and_receipt(self):
        response = self.create_offer()
        offer_id = response.data['id']
        self.assertEqual(self.client.post(f'/offers/{offer_id}/accept/').status_code, 403)
        self.client.force_authenticate(self.recipient)
        self.assertEqual(self.client.post(f'/offers/{offer_id}/accept/').status_code, 200)
        self.requested.refresh_from_db()
        self.offered.refresh_from_db()
        self.assertFalse(self.requested.is_available)
        self.assertFalse(self.offered.is_available)
        self.assertTrue(BarterTransaction.objects.filter(offer_id=offer_id).exists())
        self.assertEqual(self.client.post(f'/offers/{offer_id}/received/').status_code, 400)
        self.client.post(f'/offers/{offer_id}/agree_mou/')
        self.client.post(f'/offers/{offer_id}/shipping/', {'tracking_number': 'R1'}, format='json')
        self.client.force_authenticate(self.proposer)
        self.client.post(f'/offers/{offer_id}/agree_mou/')
        self.client.post(f'/offers/{offer_id}/shipping/', {'tracking_number': 'R2'}, format='json')
        self.client.post(f'/offers/{offer_id}/received/')
        self.client.force_authenticate(self.recipient)
        self.client.post(f'/offers/{offer_id}/received/')
        offer = BarterOffer.objects.get(pk=offer_id)
        self.assertEqual(offer.status, BarterOffer.Status.COMPLETED)
        self.assertIsNotNone(offer.transaction.completed_at)

    def accepted_offer(self):
        offer_id = self.create_offer().data['id']
        self.client.force_authenticate(self.recipient)
        self.client.post(f'/offers/{offer_id}/accept/')
        return offer_id

    def test_shipping_requires_own_mou_agreement(self):
        offer_id = self.accepted_offer()
        response = self.client.post(f'/offers/{offer_id}/shipping/', {'tracking_number': 'R1'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'mou_required')
        self.assertEqual(BarterOffer.objects.get(pk=offer_id).recipient_tracking_number, '')

        # Persetujuan pihak lain tidak berlaku untuk penerima.
        self.client.force_authenticate(self.proposer)
        self.assertEqual(self.client.post(f'/offers/{offer_id}/agree_mou/').status_code, 200)
        self.client.force_authenticate(self.recipient)
        response = self.client.post(f'/offers/{offer_id}/shipping/', {'tracking_number': 'R1'}, format='json')
        self.assertEqual(response.status_code, 400)

        response = self.client.post(f'/offers/{offer_id}/agree_mou/')
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(response.data['recipient_mou_agreed_at'])
        response = self.client.post(f'/offers/{offer_id}/shipping/', {'tracking_number': 'R1'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['recipient_tracking_number'], 'R1')

    def test_mou_agreement_is_per_party_and_idempotent(self):
        offer_id = self.create_offer().data['id']
        response = self.client.post(f'/offers/{offer_id}/agree_mou/')
        self.assertEqual(response.status_code, 200)
        agreed_at = response.data['proposer_mou_agreed_at']
        self.assertIsNotNone(agreed_at)
        self.assertIsNone(response.data['recipient_mou_agreed_at'])
        again = self.client.post(f'/offers/{offer_id}/agree_mou/')
        self.assertEqual(again.data['proposer_mou_agreed_at'], agreed_at)

        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.post(f'/offers/{offer_id}/agree_mou/').status_code, 404)

    def test_mou_cannot_be_agreed_after_the_offer_is_closed(self):
        offer_id = self.create_offer().data['id']
        self.client.post(f'/offers/{offer_id}/cancel/')
        response = self.client.post(f'/offers/{offer_id}/agree_mou/')
        self.assertEqual(response.status_code, 400)
        self.assertIsNone(BarterOffer.objects.get(pk=offer_id).proposer_mou_agreed_at)
