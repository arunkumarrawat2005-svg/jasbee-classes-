from django.conf import settings
from django.contrib.auth.backends import ModelBackend
from django.core.cache import cache


class ThrottledModelBackend(ModelBackend):
    """
    Wraps the default auth backend with a simple cache-based lockout:
    after LOGIN_MAX_ATTEMPTS failed logins for a username, further
    attempts are blocked for LOGIN_LOCKOUT_MINUTES.

    This is a lightweight fallback. For a production deployment, swap in
    django-axes for IP-aware throttling and an admin-reviewable log.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username:
            return None

        cache_key = f"login_attempts:{username.lower()}"
        attempts = cache.get(cache_key, 0)

        if attempts >= settings.LOGIN_MAX_ATTEMPTS:
            return None

        user = super().authenticate(request, username=username, password=password, **kwargs)

        if user is None:
            cache.set(cache_key, attempts + 1, timeout=settings.LOGIN_LOCKOUT_MINUTES * 60)
        else:
            cache.delete(cache_key)

        return user
