import datetime

from django.conf import settings
from django.core.mail import EmailMessage
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core.models import ReportLog
from core.reports import build_report_summary, payments_to_excel
from core.models import Payment


class Command(BaseCommand):
    """
    Emails a payment-collection summary to the configured recipients.
    Configure recipients via REPORT_RECIPIENTS in .env (comma-separated
    emails). Schedule with cron, one line per period:

        0 20 * * *   .../manage.py send_payment_reports --period DAILY
        0 20 * * 0   .../manage.py send_payment_reports --period WEEKLY
        0 20 1 * *   .../manage.py send_payment_reports --period MONTHLY
    """

    help = "Email a payment collections report to the configured recipients."

    def add_arguments(self, parser):
        parser.add_argument(
            "--period", choices=["DAILY", "WEEKLY", "MONTHLY", "MANUAL"], default="MANUAL",
        )

    def handle(self, *args, **options):
        period = options["period"]
        recipients = [r.strip() for r in settings.REPORT_RECIPIENTS if r.strip()]
        if not recipients:
            raise CommandError(
                "No report recipients configured — set REPORT_RECIPIENTS in your .env file "
                "(comma-separated email addresses)."
            )

        today = timezone.now().date()
        if period == "DAILY":
            start = end = today
        elif period == "WEEKLY":
            start = today - datetime.timedelta(days=7)
            end = today
        elif period == "MONTHLY":
            start = today.replace(day=1)
            end = today
        else:  # MANUAL — all time
            start = end = None

        summary = build_report_summary(start, end)
        payments = Payment.objects.select_related("student").order_by("-payment_date")
        if start and end:
            payments = payments.filter(payment_date__gte=start, payment_date__lte=end)

        subject = f"[{settings.SITE_NAME}] {period.title()} payment report"
        body = self._build_body(period, summary)

        email = EmailMessage(subject, body, settings.DEFAULT_FROM_EMAIL, recipients)
        email.attach(
            f"jasbee_report_{period.lower()}.xlsx", payments_to_excel(payments, period.lower()),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

        try:
            email.send(fail_silently=False)
        except Exception as exc:
            ReportLog.objects.create(
                period=period, recipients=", ".join(recipients),
                status=ReportLog.FAILED, error_message=str(exc)[:255],
            )
            self.stderr.write(self.style.ERROR(f"Failed to send report: {exc}"))
            return

        ReportLog.objects.create(period=period, recipients=", ".join(recipients), status=ReportLog.SENT)
        self.stdout.write(self.style.SUCCESS(f"Report emailed to {', '.join(recipients)}."))

    def _build_body(self, period, summary):
        return (
            f"Payment report ({period.title()})\n"
            f"Range: {summary['start'] or 'all time'} to {summary['end'] or 'today'}\n\n"
            f"Total Collected: ₹{summary['total_collected']}\n"
            f"Payments Recorded: {summary['payment_count']}\n"
            f"Fully Paid Students: {summary['fully_paid_count']}\n"
            f"Students With Dues (Partial/Pending): {summary['due_count']}\n"
            f"Total Outstanding: ₹{summary['total_outstanding']}\n\n"
            f"Due Cancelled (Waived) — Students: {summary['due_cancelled_count']}, "
            f"Amount: ₹{summary['total_waived']}\n\n"
            f"Full payment detail attached as Excel.\n\n"
            f"— {settings.SITE_NAME}"
        )
