"""
Protected media serving view.

Ensures student photos and other uploaded files under MEDIA_ROOT cannot be
accessed anonymously, cannot be traversed via `..` or symlinks, and are served
with safe headers (`nosniff`, `private` Cache-Control).
"""

import mimetypes
import os
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponseForbidden

from .security_utils import is_path_within

_ALLOWED_MEDIA_PREFIXES = ("student_photos/", "branding/")
_ALLOWED_PUBLIC_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def serve_protected_media(request, rel_path):
    normalized = (rel_path or "").replace("\\", "/").lstrip("/")
    if not normalized or ".." in normalized.split("/") or "\x00" in normalized:
        raise Http404("File not found.")

    if not normalized.startswith(_ALLOWED_MEDIA_PREFIXES):
        raise Http404("File not found.")

    # Student photos and all non-branding uploads require authenticated staff access.
    is_branding = normalized.startswith("branding/")
    if not is_branding:
        if not (request.user.is_authenticated and request.user.is_staff):
            return HttpResponseForbidden("Authentication required to access this file.")
    else:
        ext = os.path.splitext(normalized)[1].lower()
        if ext not in _ALLOWED_PUBLIC_EXTENSIONS:
            raise Http404("File not found.")

    media_root = Path(settings.MEDIA_ROOT).resolve()
    target = (media_root / normalized).resolve()
    if not is_path_within(target, media_root) or not target.is_file():
        raise Http404("File not found.")

    content_type, _ = mimetypes.guess_type(str(target))
    if not content_type or not content_type.startswith("image/"):
        raise Http404("File not found.")

    response = FileResponse(open(target, "rb"), content_type=content_type)
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "public, max-age=3600" if is_branding else "private, max-age=300"
    return response
