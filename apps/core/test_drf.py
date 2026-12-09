from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from .models import Review


class ReviewAPITests(APITestCase):
    def test_review_permissions_and_likes(self):
        user = get_user_model().objects.create_user(username="author", password="test-password")
        other = get_user_model().objects.create_user(username="other", password="test-password")
        self.client.force_authenticate(user)
        response = self.client.post("/api/v1/core/reviews/", {"content": "A useful application"}, format="json")
        self.assertEqual(response.status_code, 201)
        pk = response.data["id"]
        self.assertEqual(self.client.post("/api/v1/core/reviews/", {"content": "Another review"}, format="json").status_code, 400)
        self.client.force_authenticate(other)
        self.assertFalse(self.client.get(f"/api/v1/core/reviews/{pk}/").data["liked"])
        self.client.put(f"/api/v1/core/reviews/{pk}/like/")
        self.assertTrue(self.client.get(f"/api/v1/core/reviews/{pk}/").data["liked"])
        self.client.delete(f"/api/v1/core/reviews/{pk}/like/")
        self.assertFalse(self.client.get(f"/api/v1/core/reviews/{pk}/").data["liked"])
        self.client.force_authenticate(user)
        self.assertEqual(self.client.put(f"/api/v1/core/reviews/{pk}/like/").status_code, 403)
        self.client.force_authenticate(other)
        self.assertEqual(self.client.patch(f"/api/v1/core/reviews/{pk}/", {"content": "Changed review"}, format="json").status_code, 403)
        response = self.client.put(f"/api/v1/core/reviews/{pk}/like/")
        self.assertEqual(response.data["like_count"], 1)
        self.assertEqual(Review.objects.get(pk=pk).content, "A useful application")


class MediaServingTests(APITestCase):
    """PWS berjalan dengan DEBUG=False; foto produk tetap harus terlayani."""

    def test_media_files_are_served_without_debug(self):
        from pathlib import Path

        from django.conf import settings

        self.assertFalse(settings.DEBUG)
        root = Path(settings.MEDIA_ROOT)
        root_existed = root.exists()
        folder = root / 'test-serving'
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / 'probe.txt'
        target.write_bytes(b'ok')
        try:
            response = self.client.get('/media/test-serving/probe.txt')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(b''.join(response.streaming_content), b'ok')
            self.assertEqual(self.client.get('/media/test-serving/missing.txt').status_code, 404)
        finally:
            target.unlink(missing_ok=True)
            folder.rmdir()
            if not root_existed:
                root.rmdir()
