from django.conf import settings
from django.shortcuts import redirect, resolve_url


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
            return redirect(f"{login_url}?next={path}")

        return self.get_response(request)
