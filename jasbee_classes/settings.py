"""
Django settings for Jasbee Classes — Library / Coaching Management System.
"""

import os
import secrets
import sys
from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# Environment variables (.env file). See .env.example for the full list.
# ---------------------------------------------------------------------------
env = environ.Env(
    DEBUG=(bool, False),
)
environ.Env.read_env(BASE_DIR / ".env")

DEBUG = env.bool("DEBUG", default=False)
_raw_secret_key = env("DJANGO_SECRET_KEY", default="").strip()

_PLACEHOLDER_PATTERNS = (
    "dev-only-insecure-key",
    "change-this",
    "change-me",
    "placeholder",
    "your-",
    "<generate",
    "jasbee-classes-production-secure-key",
    "jasbee-classes-production-local-key",
)

def _is_insecure_secret(key):
    if not key:
        return True
    lower = key.lower()
    if any(p in lower for p in _PLACEHOLDER_PATTERNS):
        return True
    if len(key) < 50:
        return True
    return False

if not DEBUG:
    if _is_insecure_secret(_raw_secret_key):
        raise ImproperlyConfigured(
            "DJANGO_SECRET_KEY is missing, too short (<50 chars), or uses a known "
            "placeholder/weak value. Refusing to start with DEBUG=False. Generate a strong "
            "key with: python -c \"from django.core.management.utils import "
            "get_random_secret_key; print(get_random_secret_key())\""
        )
    SECRET_KEY = _raw_secret_key
else:
    # Development only: use configured key or generate a fresh ephemeral random key
    # (never embed a hardcoded fallback secret string in source code).
    SECRET_KEY = _raw_secret_key or secrets.token_urlsafe(50)

ALLOWED_HOSTS = [h.strip() for h in env.list("ALLOWED_HOSTS", default=["127.0.0.1", "localhost"]) if h.strip()]
if not DEBUG:
    if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:
        raise ImproperlyConfigured(
            "ALLOWED_HOSTS must explicitly list permitted hostnames (no '*' wildcard) when DEBUG=False."
        )

# Reverse proxy / trusted IP handling
TRUSTED_PROXY_IPS = [ip.strip() for ip in env.list("TRUSTED_PROXY_IPS", default=[]) if ip.strip()]
USE_X_FORWARDED_PROTO = env.bool("USE_X_FORWARDED_PROTO", default=False)

CSRF_TRUSTED_ORIGINS = env.list(
    "CSRF_TRUSTED_ORIGINS",
    default=[
        f"https://{host}"
        for host in ALLOWED_HOSTS
        if host not in ("127.0.0.1", "localhost", "*")
    ],
)

# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "core",
    "seating",
    "backup_restore",
    "attendance",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.LoginRequiredMiddleware",  # blocks anonymous access site-wide
    "core.security_headers.SecurityHeadersMiddleware",  # CSP / Permissions-Policy
]

ROOT_URLCONF = "jasbee_classes.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.site_meta",
            ],
        },
    },
]

WSGI_APPLICATION = "jasbee_classes.wsgi.application"

# ---------------------------------------------------------------------------
# Database — explicit configuration; NO silent SQLite fallback in production
# ---------------------------------------------------------------------------
DB_ENGINE_CHOICE = env("DB_ENGINE", default="").strip().lower()
ALLOW_SQLITE_FALLBACK = env.bool("ALLOW_SQLITE_FALLBACK", default=False)

if "test" in sys.argv or os.environ.get("DJANGO_TEST") == "1":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": ":memory:",
        }
    }
elif DB_ENGINE_CHOICE == "sqlite3":
    db_name = env("DB_NAME", default="db.sqlite3")
    if not db_name.endswith(".sqlite3"):
        db_name = "db.sqlite3"
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / db_name,
        }
    }
else:
    mysql_config = {
        "ENGINE": "django.db.backends.mysql",
        "NAME": env("DB_NAME", default="jasbee_classes"),
        "USER": env("DB_USER", default="jasbee_user"),
        "PASSWORD": env("DB_PASSWORD", default=""),
        "HOST": env("DB_HOST", default="127.0.0.1"),
        "PORT": env("DB_PORT", default="3306"),
        "OPTIONS": {
            "charset": "utf8mb4",
            "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
            "connect_timeout": 5,
        },
    }

    if DEBUG and ALLOW_SQLITE_FALLBACK:
        # Explicit opt-in ONLY for local DEBUG=True desktop setups without MySQL.
        use_mysql = False
        try:
            import pymysql
            conn = pymysql.connect(
                host=mysql_config["HOST"],
                port=int(mysql_config["PORT"]),
                user=mysql_config["USER"],
                password=mysql_config["PASSWORD"],
                database=mysql_config["NAME"],
                connect_timeout=2,
            )
            conn.close()
            use_mysql = True
        except Exception:
            use_mysql = False

        if use_mysql:
            DATABASES = {"default": mysql_config}
        else:
            DATABASES = {
                "default": {
                    "ENGINE": "django.db.backends.sqlite3",
                    "NAME": BASE_DIR / "db.sqlite3",
                }
            }
    else:
        # Production (DEBUG=False) and default MySQL mode fail loudly instead of
        # silently switching to a local SQLite database.
        if not DEBUG and not mysql_config["PASSWORD"]:
            raise ImproperlyConfigured(
                "DB_PASSWORD must be configured when DEBUG=False and DB_ENGINE is MySQL."
            )
        DATABASES = {"default": mysql_config}

# ---------------------------------------------------------------------------
# Password validation
# ---------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ---------------------------------------------------------------------------
# Internationalization
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = env("TIME_ZONE", default="Asia/Kolkata")
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static & media files
# ---------------------------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "core" / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        if ("test" in sys.argv or DEBUG)
        else "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}
WHITENOISE_USE_FINDERS = DEBUG
WHITENOISE_AUTOREFRESH = DEBUG

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

BACKUP_ROOT = BASE_DIR / "backups"
EXPORTS_ROOT = BASE_DIR / "exports"

# Backup security controls
BACKUP_ENCRYPTION_KEY = env("BACKUP_ENCRYPTION_KEY", default="").strip()
BACKUP_REQUIRE_ENCRYPTION = env.bool("BACKUP_REQUIRE_ENCRYPTION", default=not DEBUG)
BACKUP_ALLOWED_DIRS = [d.strip() for d in env.list("BACKUP_ALLOWED_DIRS", default=[]) if d.strip()]
BACKUP_MAX_UPLOAD_BYTES = env.int("BACKUP_MAX_UPLOAD_BYTES", default=50 * 1024 * 1024)
BACKUP_MAX_EXTRACTED_BYTES = env.int("BACKUP_MAX_EXTRACTED_BYTES", default=200 * 1024 * 1024)
BACKUP_MAX_ENTRIES = env.int("BACKUP_MAX_ENTRIES", default=1000)

if BACKUP_ENCRYPTION_KEY:
    if BACKUP_ENCRYPTION_KEY == SECRET_KEY:
        raise ImproperlyConfigured("BACKUP_ENCRYPTION_KEY must be distinct from DJANGO_SECRET_KEY.")
    try:
        from cryptography.fernet import Fernet
        Fernet(BACKUP_ENCRYPTION_KEY.encode("utf-8"))
    except Exception as exc:
        raise ImproperlyConfigured(
            "BACKUP_ENCRYPTION_KEY is invalid. Generate a valid Fernet key with: "
            "python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
        ) from exc

# ---------------------------------------------------------------------------
# Cache configuration (shared Redis / DB cache in production; LocMem in dev)
# ---------------------------------------------------------------------------
REDIS_URL = env("REDIS_URL", default="").strip()
CACHE_BACKEND_CHOICE = env("CACHE_BACKEND", default="").strip().lower()
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
            "OPTIONS": {
                "socket_connect_timeout": 2,
                "socket_timeout": 2,
            },
        }
    }
elif CACHE_BACKEND_CHOICE == "database":
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.db.DatabaseCache",
            "LOCATION": env("CACHE_TABLE", default="jasbee_cache"),
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "jasbee-local-cache",
        }
    }

THROTTLE_FAIL_OPEN = env.bool("THROTTLE_FAIL_OPEN", default=False)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Auth / login-only-admin access
# ---------------------------------------------------------------------------
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"

# Paths that do NOT require login (handled by core.middleware.LoginRequiredMiddleware).
# Note: /media/ is NOT exempt — student photos require authenticated staff access.
LOGIN_EXEMPT_PREFIXES = ["/accounts/login/", "/static/"]

# ---------------------------------------------------------------------------
# Session & cookie security
# ---------------------------------------------------------------------------
SESSION_COOKIE_AGE = 60 * 60 * 4          # 4 hours
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"

# In production (DEBUG=False) enforce HTTPS-only cookies & HSTS.
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=not DEBUG)
# Only trust X-Forwarded-Proto when explicitly enabled behind a trusted proxy.
if not DEBUG and USE_X_FORWARDED_PROTO:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
else:
    SECURE_PROXY_SSL_HEADER = None

SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=0 if DEBUG else 31536000)
SECURE_HSTS_INCLUDE_SUBDOMAINS = not DEBUG and SECURE_HSTS_SECONDS > 0
SECURE_HSTS_PRELOAD = not DEBUG and SECURE_HSTS_SECONDS > 0
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

# Upload limits — defense in depth alongside explicit file validators.
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024   # 10 MB total request body
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FIELDS = 200

# ---------------------------------------------------------------------------
# Login throttling (single backend — NO unthrottled fallback!)
# ---------------------------------------------------------------------------
AUTHENTICATION_BACKENDS = [
    "core.backends.ThrottledModelBackend",
]
LOGIN_MAX_ATTEMPTS = env.int("LOGIN_MAX_ATTEMPTS", default=5)
LOGIN_IP_MAX_ATTEMPTS = env.int("LOGIN_IP_MAX_ATTEMPTS", default=20)
LOGIN_LOCKOUT_MINUTES = env.int("LOGIN_LOCKOUT_MINUTES", default=15)

# ---------------------------------------------------------------------------
# Email (used for payment reminders)
# ---------------------------------------------------------------------------
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", default="smtp.gmail.com")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Jasbee Classes <no-reply@example.com>")

# ---------------------------------------------------------------------------
# App-specific settings
# ---------------------------------------------------------------------------
SITE_NAME = "Jasbee Classes"
REMINDER_INTERVAL_DAYS = env.int("REMINDER_INTERVAL_DAYS", default=7)
REPORT_RECIPIENTS = env.list("REPORT_RECIPIENTS", default=[])

# ---------------------------------------------------------------------------
# Logging — keep a redacted audit trail of admin/auth actions
# ---------------------------------------------------------------------------
os.makedirs(BASE_DIR / "logs", exist_ok=True)
LOG_LEVEL = env("LOG_LEVEL", default="INFO")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "redact_sensitive": {
            "()": "core.logging_filters.SensitiveDataFilter",
        },
    },
    "formatters": {
        "standard": {
            "format": "%(asctime)s %(levelname)s %(name)s %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["redact_sensitive"],
            "formatter": "standard",
        },
        "file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": BASE_DIR / "logs" / "jasbee.log",
            "maxBytes": 5 * 1024 * 1024,
            "backupCount": 5,
            "filters": ["redact_sensitive"],
            "formatter": "standard",
            "encoding": "utf-8",
        },
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django.security": {"handlers": ["console", "file"], "level": "WARNING", "propagate": False},
        "core": {"handlers": ["console", "file"], "level": LOG_LEVEL, "propagate": False},
    },
}
