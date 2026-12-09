from rest_framework import serializers

from .models import Review


class ReviewSerializer(serializers.ModelSerializer):
    author = serializers.ReadOnlyField(source="author.username")
    like_count = serializers.IntegerField(source="likes.count", read_only=True)
    content = serializers.CharField(min_length=10, max_length=1000, trim_whitespace=True)
    liked = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = ("id", "author", "content", "like_count", "liked", "created_at", "updated_at")
        read_only_fields = ("id", "author", "like_count", "liked", "created_at", "updated_at")

    def get_liked(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return False
        return any(like.user_id == user.pk for like in obj.likes.all())
