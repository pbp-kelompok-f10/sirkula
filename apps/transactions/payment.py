from django.utils import timezone


def mark_order_paid(order):
    """Tandai pesanan lunas tanpa gateway pembayaran.

    Sirkula tidak memakai payment gateway: pembayaran dianggap berhasil saat
    checkout. Pesanan yang gagal tidak dilunasi ulang.
    """
    if order.payment_status in {"PAID", "FAILED"}:
        return order
    order.payment_status = "PAID"
    order.paid_at = order.paid_at or timezone.now()
    order.payment_transaction_id = order.payment_transaction_id or f"SIM-{order.order_number}"
    order.save(update_fields=["payment_status", "paid_at", "payment_transaction_id"])
    return order


def restock_order_products(order):
    """Pesanan dibatalkan: produknya bisa dibeli lagi."""
    from apps.marketplace.models import Product

    Product.objects.filter(
        pk__in=order.items.values("product_id")
    ).update(is_available=True)
