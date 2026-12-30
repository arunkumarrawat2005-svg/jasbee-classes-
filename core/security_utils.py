"""
Shared security helpers: client IP resolution, path confinement, sensitive-data
redaction, spreadsheet/XML export sanitization, and strict image upload checks.
"""

import os
import re
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from django.conf import settings
from django.core.exceptions import ValidationError

ALLOWED_IMAGE_EXTENSIONS = ["jpg", "jpeg", "png", "webp"]
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_IMAGE_DIMENSION = 4096

_SENSITIVE_KV_RE = re.compile(
    r"(?i)\b([a-z0-9_]*(?:password|passwd|pwd|secret|secret_key|token|"
    r"api_key|authorization|sessionid|csrfmiddlewaretoken|encryption_key))"
    r"(\s*[:=]\s*)(['\"]?)([^'\"\s,;]+)\3"
)
_EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-])([A-Za-z0-9._%+-]*)(@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
_SPREADSHEET_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def get_client_ip(request):
    """
    Returns client IP address without blindly trusting spoofable headers.
    Honors X-Forwarded-For ONLY when REMOTE_ADDR is explicitly listed in
    settings.TRUSTED_PROXY_IPS.
    """
    if request is None:
        return "unknown"
    remote_addr = (request.META.get("REMOTE_ADDR") or "").strip()
    trusted = set(getattr(settings, "TRUSTED_PROXY_IPS", []) or [])
    if remote_addr and remote_addr in trusted:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            first_ip = forwarded.split(",")[0].strip()
            if first_ip:
                return first_ip
    return remote_addr or "unknown"


def is_path_within(candidate, base_dir):
    """
    Returns True strictly if canonical resolved `candidate` resides inside
    canonical resolved `base_dir` (prevents `..` and symlink traversal).
    """
    try:
        resolved_base = Path(base_dir).resolve(strict=False)
        resolved_target = Path(candidate).resolve(strict=False)
        return resolved_target.is_relative_to(resolved_base)
    except (OSError, ValueError):
        return False


def safe_attachment_filename(name, default="download"):
    """Sanitizes a filename for use in HTTP Content-Disposition headers."""
    base = os.path.basename(str(name or ""))
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    return cleaned[:120] or default


def sanitize_spreadsheet_cell(value):
    """
    Neutralizes CSV/Excel formula injection (CWE-1236) by prefixing strings
    that begin with formula triggers (=, +, -, @, tab, CR) with a single quote.
    Non-string values (int, float, Decimal, date) are returned untouched.
    """
    if value is None or not isinstance(value, str):
        return value
    stripped_leading = value.lstrip(" ")
    if value.startswith(_SPREADSHEET_FORMULA_PREFIXES) or stripped_leading.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def safe_xml_text(value):
    """Escapes dynamic text before embedding into ReportLab Paragraph markup."""
    if value is None:
        return ""
    return xml_escape(str(value), entities={"\"": "&quot;", "'": "&#x27;"})


def mask_email(value):
    """Masks an email address for logs while retaining minimal diagnostic context."""
    def _repl(match):
        first, rest, domain = match.group(1), match.group(2), match.group(3)
        return f"{first}{'*' * min(len(rest), 4)}{domain}"
    return _EMAIL_RE.sub(_repl, str(value))


def redact_sensitive_text(text):
    """Redacts secrets, passwords, tokens, and email addresses from text/log lines."""
    if text is None:
        return ""
    s = str(text)
    s = _SENSITIVE_KV_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}[REDACTED]", s)
    s = mask_email(s)
    return s


def validate_image_size(file):
    if file.size > MAX_IMAGE_SIZE_BYTES:
        raise ValidationError("Image must be smaller than 5 MB.")


def validate_image_file(file):
    """
    Strict server-side validation for uploaded raster images:
    - Enforces file size <= 5 MB
    - Verifies actual decoded image content via Pillow (not just extension/MIME)
    - Rejects SVG, HTML, executables, and non-allowlisted formats
    - Enforces maximum pixel dimensions to prevent image decompression bombs
    """
    if file is None:
        return
    validate_image_size(file)

    ext = os.path.splitext(getattr(file, "name", "") or "")[1].lstrip(".").lower()
    if ext and ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError(
            f"Unsupported image format '.{ext}'. Allowed formats: {', '.join(ALLOWED_IMAGE_EXTENSIONS)}."
        )

    try:
        from PIL import Image
    except ImportError as exc:
        raise ValidationError("Image validation library (Pillow) is unavailable.") from exc

    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_DIMENSION * MAX_IMAGE_DIMENSION

    pos = None
    try:
        if hasattr(file, "tell"):
            pos = file.tell()
        if hasattr(file, "seek"):
            file.seek(0)
        with Image.open(file) as img:
            fmt = (img.format or "").upper()
            if fmt not in ALLOWED_IMAGE_FORMATS:
                raise ValidationError(
                    f"Invalid image content type '{fmt or 'unknown'}'. Allowed: JPG, PNG, WEBP."
                )
            width, height = img.size
            if width <= 0 or height <= 0 or width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
                raise ValidationError(
                    f"Image dimensions ({width}x{height}) exceed maximum allowed ({MAX_IMAGE_DIMENSION}x{MAX_IMAGE_DIMENSION})."
                )
            img.verify()
    except ValidationError:
        raise
    except Image.DecompressionBombError as exc:
        raise ValidationError("Image is too large or appears malformed (decompression bomb rejected).") from exc
    except Exception as exc:
        raise ValidationError("Uploaded file is not a valid image.") from exc
    finally:
        if pos is not None and hasattr(file, "seek"):
            try:
                file.seek(pos)
            except Exception:
                pass
