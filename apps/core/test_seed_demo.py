from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from apps.marketplace.models import Product


class SeedDemoTests(TestCase):
    def test_creates_accounts_and_products_and_is_idempotent(self):
        for _ in range(2):
            call_command("seed_demo", stdout=StringIO())
        User = get_user_model()
        self.assertEqual(User.objects.filter(email__endswith="@example.com").count(), 3)
        user = User.objects.get(email="penguji1@example.com")
        self.assertTrue(user.check_password("Sirkula-Uji-2026"))
        self.assertEqual(Product.objects.count(), 50)
        self.assertEqual(Product.objects.filter(seller=user).count(), 10)
        self.assertTrue(user.profile.full_name)
