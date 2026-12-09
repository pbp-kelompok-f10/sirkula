from rest_framework import serializers

from .models import BarterOffer, BarterTransaction


class BarterOfferSerializer(serializers.ModelSerializer):
    offered_product_name = serializers.CharField(source='offered_product.name', read_only=True)
    requested_product_name = serializers.CharField(source='requested_product.name', read_only=True)
    proposer_username = serializers.CharField(source='proposer.username', read_only=True)
    recipient_username = serializers.CharField(source='recipient.username', read_only=True)

    class Meta:
        model = BarterOffer
        fields = '__all__'


class BarterOfferCreateSerializer(serializers.Serializer):
    requested_product = serializers.IntegerField(min_value=1)
    offered_product = serializers.IntegerField(min_value=1)
    message = serializers.CharField(required=False, allow_blank=True)


class TrackingSerializer(serializers.Serializer):
    tracking_number = serializers.CharField(max_length=100, trim_whitespace=True)


class BarterTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = BarterTransaction
        fields = '__all__'
