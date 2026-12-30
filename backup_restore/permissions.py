from functools import wraps

from django.contrib.auth.mixins import UserPassesTestMixin
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import render


def superuser_required(view_func):
    """Decorator: only authenticated Django superusers may access this view."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not request.user.is_superuser:
            return render(request, "403.html", status=403)
        return view_func(request, *args, **kwargs)

    return _wrapped


class SuperuserRequiredMixin(UserPassesTestMixin):
    """Class-based-view equivalent of superuser_required."""

    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.is_superuser

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return redirect_to_login(self.request.get_full_path())
        return render(self.request, "403.html", status=403)
