from urllib.parse import quote

from django.conf import settings
from django.shortcuts import redirect, resolve_url
from django.utils.http import url_has_allowed_host_and_scheme


class LoginRequiredMiddleware:
    """
    Locks down every page (except LOGIN_EXEMPT_PREFIXES) behind login.
    This is Jasbee Classes' single source of truth for "only admins can
    access it" — Django's admin app is also only reachable by staff users,
    enforced separately by Django itself via is_staff.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        exempt = any(path.startswith(prefix) for prefix in settings.LOGIN_EXEMPT_PREFIXES)

        if not exempt and not request.user.is_authenticated:
            login_url = resolve_url(settings.LOGIN_URL)
            if url_has_allowed_host_and_scheme(
                path,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                safe_next = quote(path, safe="/")
                return redirect(f"{login_url}?next={safe_next}")
            return redirect(login_url)

        return self.get_response(request)
