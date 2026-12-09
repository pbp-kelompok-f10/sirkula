"""Lightweight CORS middleware for /api/ endpoints (used by Flutter Web)."""

import re

from django.conf import settings
from django.http import HttpResponse

_LOCALHOST_ORIGIN_RE = re.compile(r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$")
_ALLOWED_METHODS = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
_ALLOWED_HEADERS = "Authorization, Content-Type, Accept"


def _is_allowed_origin(origin: str) -> bool:
    if not origin:
        return False
    allowed = getattr(settings, "CORS_ALLOWED_ORIGINS", ()) or ()
    if origin in allowed:
        return True
    if getattr(settings, "CORS_ALLOW_LOCALHOST", False) and _LOCALHOST_ORIGIN_RE.match(origin):
        return True
    return False


class ApiCorsMiddleware:
    """Attach CORS headers on /api/ responses for allowed Flutter Web origins."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = request.headers.get("Origin", "").strip()
        is_api = request.path.startswith("/api/")

        if is_api and request.method == "OPTIONS" and _is_allowed_origin(origin):
            response = HttpResponse(status=204)
            self._apply_headers(response, origin)
            return response

        response = self.get_response(request)
        if is_api and _is_allowed_origin(origin):
            self._apply_headers(response, origin)
        return response

    @staticmethod
    def _apply_headers(response, origin: str) -> None:
        response["Access-Control-Allow-Origin"] = origin
        response["Access-Control-Allow-Methods"] = _ALLOWED_METHODS
        response["Access-Control-Allow-Headers"] = _ALLOWED_HEADERS
        response["Access-Control-Max-Age"] = "86400"
        vary = response.get("Vary", "")
        if "Origin" not in vary:
            response["Vary"] = f"{vary}, Origin" if vary else "Origin"
