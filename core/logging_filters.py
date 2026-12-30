import logging

from .security_utils import redact_sensitive_text


class SensitiveDataFilter(logging.Filter):
    """Redacts passwords, tokens, secret keys, and email addresses from log output."""

    def filter(self, record):
        try:
            formatted = record.getMessage()
            redacted = redact_sensitive_text(formatted)
            if redacted != formatted:
                record.msg = redacted
                record.args = ()
        except Exception:
            # Never break logging due to filter formatting issues.
            pass
        return True
