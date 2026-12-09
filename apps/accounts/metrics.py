from django.db.models import Q


def successful_transaction_count(user):
    """Hitung transaksi selesai: pesanan thrift (sebagai pembeli atau penjual)
    plus barter yang sudah selesai."""
    from apps.bartering.models import BarterOffer
    from apps.transactions.models import Order

    orders = (
        Order.objects.filter(status=Order.Status.COMPLETED)
        .filter(Q(buyer=user) | Q(items__product__seller=user))
        .distinct()
        .count()
    )
    barters = BarterOffer.objects.filter(
        Q(proposer=user) | Q(recipient=user),
        status=BarterOffer.Status.COMPLETED,
    ).count()
    return orders + barters
