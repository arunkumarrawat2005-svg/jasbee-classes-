# Security Policy — Jasbee Classes

## Reporting a Vulnerability

If you discover a security vulnerability in Jasbee Classes, **do not open a public GitHub issue**.

Instead, report it privately to the repository maintainer with:
- A clear description of the vulnerability and affected file/endpoint.
- Steps to reproduce (without exploiting real student data).
- Potential impact and suggested remediation (if available).

Please allow reasonable time for investigation and patching before public disclosure.

---

## Secret Management Rules

- **Never commit** `.env`, `.env.*` (except `.env.example`), `backups/`, `exports/`, `logs/`, `media/`, `*.sqlite3`, `*.sql`, `*.zip`, private keys, or certificates.
- Generate a unique, random `DJANGO_SECRET_KEY` (minimum 50 characters) per environment:
  ```bash
  python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
  ```
- Generate a unique Fernet key for encrypted backups at rest:
  ```bash
  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
  ```
- Never embed hardcoded passwords or default admin accounts in source code, scripts, or docs.

---

## Secure Local Development

1. Copy `.env.example` to `.env`.
2. Set `DEBUG=True` and `DB_ENGINE=sqlite3` (or `DB_ENGINE=mysql` with local MySQL credentials).
3. Run `python manage.py migrate` and create your own admin account with `python manage.py createsuperuser`.
4. Never commit real student photos, phone numbers, emails, or database backups into the repository.

---

## Production Deployment Checklist

- Set `DEBUG=False`.
- Set a strong, unique `DJANGO_SECRET_KEY` (≥ 50 chars).
- Set explicit `ALLOWED_HOSTS` (never `*`) and `CSRF_TRUSTED_ORIGINS`.
- Set `DB_ENGINE=mysql`, `ALLOW_SQLITE_FALLBACK=False`, and strong `DB_PASSWORD`.
- Enable `BACKUP_ENCRYPTION_KEY` and configure `BACKUP_ALLOWED_DIRS` only if custom local copy destinations are needed.
- Enable `USE_X_FORWARDED_PROTO=True` and `TRUSTED_PROXY_IPS` **only** behind a trusted TLS-terminating reverse proxy that strips client-supplied forwarding headers.
- Run behind HTTPS with a production WSGI server (`gunicorn` or `waitress`), never `manage.py runserver`.
- Verify deployment settings with `python manage.py check --deploy`.

---

## Incident Response

If a secret, backup archive, log file, or student photo is ever exposed publicly:
1. Rotate all exposed credentials immediately (`DJANGO_SECRET_KEY`, `DB_PASSWORD`, `DB_ROOT_PASSWORD`, SMTP app passwords, admin passwords).
2. Forcibly invalidate **all active** Django sessions (`python manage.py shell -c "from django.contrib.sessions.models import Session; Session.objects.all().delete()"` — note that `clearsessions` only removes expired sessions).
3. Scrub sensitive files from Git history (e.g., `git filter-repo`) only **after** rotating credentials — assume bots/forks already captured exposed copies.
4. Preserve audit logs securely for investigation, then redact/remove sensitive artifacts from public locations.
