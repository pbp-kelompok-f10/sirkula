"""Google OAuth token verification helpers for DRF account endpoints."""

from dataclasses import dataclass

import httpx
from django.conf import settings

GOOGLE_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
GOOGLE_ACCESS_TOKENINFO_URL = "https://www.googleapis.com/oauth2/v3/tokeninfo"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"
GOOGLE_VALID_ISSUERS = frozenset({"accounts.google.com", "https://accounts.google.com"})
GOOGLE_OAUTH_TIMEOUT_SECONDS = 10.0


class GoogleOAuthError(Exception):
    """Raised when a Google OAuth token cannot be verified."""


class GoogleOAuthConfigurationError(GoogleOAuthError):
    """Raised when Google OAuth client IDs are not configured on the server."""


@dataclass(frozen=True)
class GoogleIdentity:
    email: str
    full_name: str
    subject: str = ""


def _allowed_client_ids() -> set[str]:
    configured = getattr(settings, "GOOGLE_OAUTH_CLIENT_IDS", ()) or ()
    return {cid.strip() for cid in configured if isinstance(cid, str) and cid.strip()}


def _is_verified(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() == "true"
    return False


def _extract_full_name(payload: dict, email: str) -> str:
    name = (payload.get("name") or "").strip()
    if name:
        return name[:120]
    parts = [
        (payload.get("given_name") or "").strip(),
        (payload.get("family_name") or "").strip(),
    ]
    joined = " ".join(part for part in parts if part).strip()
    if joined:
        return joined[:120]
    local_part = email.split("@", 1)[0].strip()
    return (local_part or "Pengguna Sirkula")[:120]


def verify_google_id_token(id_token: str) -> GoogleIdentity:
    """Verify a Google ID token via Google's tokeninfo endpoint."""
    allowed_ids = _allowed_client_ids()
    if not allowed_ids:
        raise GoogleOAuthConfigurationError(
            "Google OAuth belum dikonfigurasi di server."
        )

    token = (id_token or "").strip()
    if not token:
        raise GoogleOAuthError("Token Google tidak valid.")

    try:
        response = httpx.get(
            GOOGLE_TOKENINFO_URL,
            params={"id_token": token},
            timeout=GOOGLE_OAUTH_TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:
        raise GoogleOAuthError(
            "Gagal memverifikasi token Google. Silakan coba lagi."
        ) from exc

    if response.status_code != 200:
        raise GoogleOAuthError("Token Google tidak valid atau sudah kedaluwarsa.")

    try:
        payload = response.json()
    except ValueError as exc:
        raise GoogleOAuthError("Respons verifikasi Google tidak valid.") from exc

    issuer = (payload.get("iss") or "").strip()
    if issuer not in GOOGLE_VALID_ISSUERS:
        raise GoogleOAuthError("Penerbit token Google tidak valid.")

    audience = (payload.get("aud") or "").strip()
    if audience not in allowed_ids:
        raise GoogleOAuthError("Client ID Google tidak diizinkan.")

    email = (payload.get("email") or "").strip().lower()
    if not email or not _is_verified(payload.get("email_verified")):
        raise GoogleOAuthError("Email akun Google belum terverifikasi.")

    return GoogleIdentity(
        email=email,
        full_name=_extract_full_name(payload, email),
        subject=(payload.get("sub") or "").strip(),
    )


def verify_google_access_token(access_token: str) -> GoogleIdentity:
    """Verify a Google OAuth access token and fetch the user's verified profile."""
    allowed_ids = _allowed_client_ids()
    if not allowed_ids:
        raise GoogleOAuthConfigurationError(
            "Google OAuth belum dikonfigurasi di server."
        )

    token = (access_token or "").strip()
    if not token:
        raise GoogleOAuthError("Token Google tidak valid.")

    try:
        tokeninfo_resp = httpx.get(
            GOOGLE_ACCESS_TOKENINFO_URL,
            params={"access_token": token},
            timeout=GOOGLE_OAUTH_TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:
        raise GoogleOAuthError(
            "Gagal memverifikasi token Google. Silakan coba lagi."
        ) from exc

    if tokeninfo_resp.status_code != 200:
        raise GoogleOAuthError("Token Google tidak valid atau sudah kedaluwarsa.")

    try:
        tokeninfo = tokeninfo_resp.json()
    except ValueError as exc:
        raise GoogleOAuthError("Respons verifikasi Google tidak valid.") from exc

    audience = (tokeninfo.get("aud") or tokeninfo.get("azp") or "").strip()
    if audience not in allowed_ids:
        raise GoogleOAuthError("Client ID Google tidak diizinkan.")

    try:
        userinfo_resp = httpx.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {token}"},
            timeout=GOOGLE_OAUTH_TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:
        raise GoogleOAuthError(
            "Gagal mengambil profil Google. Silakan coba lagi."
        ) from exc

    if userinfo_resp.status_code != 200:
        raise GoogleOAuthError("Profil Google tidak dapat diakses.")

    try:
        userinfo = userinfo_resp.json()
    except ValueError as exc:
        raise GoogleOAuthError("Data profil Google tidak valid.") from exc

    email = (userinfo.get("email") or tokeninfo.get("email") or "").strip().lower()
    verified = _is_verified(userinfo.get("email_verified")) or _is_verified(
        tokeninfo.get("email_verified")
    )
    if not email or not verified:
        raise GoogleOAuthError("Email akun Google belum terverifikasi.")

    return GoogleIdentity(
        email=email,
        full_name=_extract_full_name(userinfo, email),
        subject=(userinfo.get("sub") or tokeninfo.get("sub") or "").strip(),
    )
