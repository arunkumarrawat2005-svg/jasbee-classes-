"""
Historical log inspection & sanitization utility.

Reports categories of sensitive data detected (counts only — NEVER displays
raw emails, phones, secrets, or student PII). In --apply mode, writes a redacted
copy to --output while preserving the original log file untouched.
"""

import os
import re
import stat
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from core.security_utils import redact_sensitive_text

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_SECRET_RE = re.compile(
    r"(?i)\b[a-z0-9_]*(?:password|passwd|pwd|secret|token|api_key|authorization|sessionid|encryption_key)\s*[:=]\s*[^\s,;]+"
)
_PHONE_RE = re.compile(r"\b(?:\+91[-\s]?)?[6-9]\d{9}\b")
_NAME_FIELD_RE = re.compile(r"\bname='[^']*'")


class Command(BaseCommand):
    help = "Inspects logs for sensitive data categories (counts only) and optionally writes a redacted copy."

    def add_arguments(self, parser):
        parser.add_argument("--input", required=True, help="Path to source log file.")
        parser.add_argument("--output", default="", help="Destination path for redacted copy (never overwrites input).")
        parser.add_argument("--apply", action="store_true", help="Write redacted copy (default is --dry-run analysis).")

    def handle(self, *args, **options):
        src = Path(options["input"]).resolve()
        if not src.is_file():
            raise CommandError(f"Input log file does not exist: {src}")

        out_raw = (options["output"] or "").strip()
        apply_changes = options["apply"]

        lines = src.read_text(encoding="utf-8", errors="replace").splitlines()
        email_hits = secret_hits = phone_hits = name_hits = 0
        redacted_lines = []

        for line in lines:
            email_hits += len(_EMAIL_RE.findall(line))
            secret_hits += len(_SECRET_RE.findall(line))
            phone_hits += len(_PHONE_RE.findall(line))
            name_hits += len(_NAME_FIELD_RE.findall(line))

            clean = redact_sensitive_text(line)
            clean = _PHONE_RE.sub("[PHONE_REDACTED]", clean)
            clean = _NAME_FIELD_RE.sub("name='[REDACTED]'", clean)
            redacted_lines.append(clean)

        self.stdout.write("=== Historical Log Inspection (COUNTS ONLY — NO RAW VALUES) ===")
        self.stdout.write(f"File: {src.name} ({len(lines)} lines)")
        self.stdout.write(f"  Email occurrences     : {email_hits}")
        self.stdout.write(f"  Secret/token kv pairs : {secret_hits}")
        self.stdout.write(f"  Phone-like patterns   : {phone_hits}")
        self.stdout.write(f"  Raw name='...' fields : {name_hits}")

        if not apply_changes:
            self.stdout.write("Mode: DRY-RUN (no file written; original preserved).")
            return

        if not out_raw:
            raise CommandError("--output is required when --apply is specified.")
        dst = Path(out_raw).resolve()
        if dst == src:
            raise CommandError("Output path must differ from input path to preserve original evidence.")
        if dst.exists():
            raise CommandError(f"Output file already exists (overwrite forbidden): {dst}")

        os.makedirs(dst.parent, mode=0o700, exist_ok=True)
        dst.write_text("\n".join(redacted_lines) + "\n", encoding="utf-8")
        if os.name != "nt":
            os.chmod(dst, stat.S_IRUSR | stat.S_IWUSR)
        self.stdout.write(self.style.SUCCESS(f"Redacted copy written to {dst.name}. Original preserved intact."))
