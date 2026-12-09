"""Isi ulang data demo PWS setelah rebuild: `python manage.py seed_demo`."""
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import Profile
from apps.accounts.forms import generate_internal_username

# (email, nama lengkap, lokasi, jumlah produk)
ACCOUNTS = (
    ("sirkula.demo@example.com", "Toko Sirkula", "Depok", 30),
    ("penguji1@example.com", "Penguji Satu", "Depok", 10),
    ("penguji2@example.com", "Penguji Dua", "Jakarta Selatan", 10),
)
DEFAULT_PASSWORD = "Sirkula-Uji-2026"


class Command(BaseCommand):
    help = "Buat akun demo, produk marketplace dan kategori wardrobe. Aman dijalankan berulang."

    def add_arguments(self, parser):
        parser.add_argument("--password", default=DEFAULT_PASSWORD, help="Password akun demo.")

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        for email, full_name, location, count in ACCOUNTS:
            user = User.objects.filter(email__iexact=email).first()
            if user is None:
                user = User.objects.create_user(
                    username=generate_internal_username(full_name),
                    first_name=full_name, email=email, password=options["password"],
                )
            else:
                user.set_password(options["password"])
                user.is_active = True
                user.save(update_fields=["password", "is_active"])
            profile, _ = Profile.objects.get_or_create(user=user)
            profile.display_name = profile.display_name or full_name
            profile.full_name = profile.full_name or full_name
            profile.location = profile.location or location
            profile.save()
            call_command("seed_marketplace_products", seller=user.username, count=count, stdout=self.stdout)
            self.stdout.write(f"Akun {email} siap (@{user.username}).")
        call_command("seed_wardrobe_categories", stdout=self.stdout)
        self.stdout.write(self.style.SUCCESS(
            f"Seed demo selesai. Password semua akun demo: {options['password']}"
        ))
