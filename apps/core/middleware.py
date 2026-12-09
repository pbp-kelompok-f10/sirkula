from django.conf import settings

SESSION_HEADER = "X-Session-Id"


class ApiSessionHeaderMiddleware:
    """Carry the Django session in a header for API clients without cookies.

    Browsers do not send the session cookie on cross-site requests (Flutter Web
    on another origin), so the session-based cart would be lost between calls.
    Such clients send the session key in ``X-Session-Id`` and read it back from
    the same response header. Requests that already carry the session cookie
    never receive the header, so the cookie stays unreadable to scripts.
    Must run before ``SessionMiddleware``.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path.startswith("/api/"):
            return self.get_response(request)
        cookie_name = settings.SESSION_COOKIE_NAME
        has_cookie = cookie_name in request.COOKIES
        header_key = request.headers.get(SESSION_HEADER, "").strip()
        if header_key and not has_cookie:
            request.COOKIES[cookie_name] = header_key
        response = self.get_response(request)
        session = getattr(request, "session", None)
        if not has_cookie and session is not None and session.session_key:
            response[SESSION_HEADER] = session.session_key
        return response
