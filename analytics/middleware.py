import ipaddress
import logging

from django.conf import settings

from analytics.models import SiteVisit

logger = logging.getLogger(__name__)

EXCLUDED_PREFIXES = (
    "/admin/",
    "/static/",
    "/media/",
    settings.TEST_MEDIA_URL,
)


class TrafficAnalyticsMiddleware:
    """
    Persist one SiteVisit row per non-admin/static/media request.

    Session-authenticated users are available on ``request.user`` after
    AuthenticationMiddleware. Because DRF's JWT authentication is lazy and runs
    inside the view, a Bearer token is also decoded here so authenticated API
    traffic can be attributed to its user. Analytics failures must never take
    down the actual request, so all persistence exceptions are logged and
    swallowed.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not self._should_track(request):
            return self.get_response(request)

        try:
            return self.get_response(request)
        finally:
            self._record_visit(request)

    def _should_track(self, request):
        path = request.path_info or "/"
        return not path.startswith(EXCLUDED_PREFIXES)

    def _record_visit(self, request):
        try:
            SiteVisit.objects.create(
                ip_address=self._get_client_ip(request),
                user=self._get_user(request),
                path=(request.path or "/")[:500],
                method=(request.method or "GET")[:10],
                user_agent=(request.META.get("HTTP_USER_AGENT") or "")[:4000],
            )
        except Exception:
            logger.exception("Unable to persist site visit for %s", request.path)

    def _get_client_ip(self, request):
        forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")
        candidate = forwarded_for.split(",")[0].strip() if forwarded_for else ""
        if not candidate:
            candidate = (request.META.get("REMOTE_ADDR") or "").strip()
        if not candidate:
            return None
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            return None

    def _get_user(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            return user

        authorization = request.META.get("HTTP_AUTHORIZATION", "")
        if not authorization.startswith("Bearer "):
            return None

        raw_token = authorization.split(" ", 1)[1].strip()
        if not raw_token:
            return None

        try:
            from rest_framework_simplejwt.authentication import JWTAuthentication
            from rest_framework_simplejwt.exceptions import AuthenticationFailed, InvalidToken

            authenticator = JWTAuthentication()
            validated_token = authenticator.get_validated_token(raw_token)
            return authenticator.get_user(validated_token)
        except (InvalidToken, AuthenticationFailed, KeyError, ValueError):
            return None
        except Exception:
            logger.exception("Unable to resolve JWT user for analytics")
            return None
