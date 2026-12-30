import hashlib
import logging

from django.conf import settings
from django.contrib.auth.backends import ModelBackend
from django.core.cache import cache

from .security_utils import get_client_ip

logger = logging.getLogger("django.security")


def _atomic_increment(key, timeout):
    """Increments a cache counter safely without resetting an active TTL."""
    if cache.add(key, 1, timeout=timeout):
        return 1
    try:
        return cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=timeout)
        return 1


def _hash_key_part(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:24]


class ThrottledModelBackend(ModelBackend):
    """
    Sole authentication backend with dual-dimension brute-force protection:
    - Per-(client_ip, username) lockout (prevents targeted guessing AND avoids
      easy remote lockout DoS against legitimate users on other IPs).
    - Per-client_ip lockout (prevents credential stuffing across usernames).

    Fails closed when the cache backend is unreachable in production
    (DEBUG=False and THROTTLE_FAIL_OPEN=False), so a cache outage cannot
    silently disable brute-force protection.

    CRITICAL: Must NOT be followed by an unthrottled ModelBackend in
    AUTHENTICATION_BACKENDS, otherwise returning None would fall through and
    bypass lockout.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username:
            return None

        max_attempts = getattr(settings, "LOGIN_MAX_ATTEMPTS", 5)
        max_ip_attempts = getattr(settings, "LOGIN_IP_MAX_ATTEMPTS", 20)
        timeout = getattr(settings, "LOGIN_LOCKOUT_MINUTES", 15) * 60
        fail_open = settings.DEBUG or getattr(settings, "THROTTLE_FAIL_OPEN", False)

        client_ip = get_client_ip(request)
        ip_hash = _hash_key_part(client_ip)
        user_hash = _hash_key_part(username.strip().lower())

        user_ip_key = f"login_attempts:user_ip:{user_hash}:{ip_hash}"
        ip_key = f"login_attempts:ip:{ip_hash}"

        try:
            user_ip_attempts = cache.get(user_ip_key, 0)
            ip_attempts = cache.get(ip_key, 0)
        except Exception:
            if not fail_open:
                logger.critical(
                    "LOGIN denied (cache backend unavailable; failing closed) ip=%s",
                    client_ip,
                )
                return None
            logger.warning("LOGIN throttle cache unavailable (fail-open active) ip=%s", client_ip)
            user_ip_attempts = 0
            ip_attempts = 0

        if user_ip_attempts >= max_attempts or ip_attempts >= max_ip_attempts:
            logger.warning("LOGIN blocked (throttled) ip=%s", client_ip)
            return None

        user = super().authenticate(request, username=username, password=password, **kwargs)

        try:
            if user is None:
                _atomic_increment(user_ip_key, timeout=timeout)
                _atomic_increment(ip_key, timeout=timeout)
            else:
                cache.delete(user_ip_key)
        except Exception:
            if not fail_open:
                logger.critical(
                    "LOGIN throttle counter update failed (cache unavailable) ip=%s",
                    client_ip,
                )
                return None
            logger.warning("LOGIN throttle counter update failed (fail-open active) ip=%s", client_ip)

        return user
