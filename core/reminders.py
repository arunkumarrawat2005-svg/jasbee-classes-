import datetime
import logging
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from .models import (
    FeeCycle, ReminderConfiguration, ReminderHistory, ReminderRule,
    Student, SystemSetting, add_one_cycle, compute_cycle_dates
)

logger = logging.getLogger("core")


def ensure_student_cycles(student, target_date=None):
    """
    Ensures that active fee cycles exist for the student up to target_date (defaults to today).
    Creates any missing cycles sequentially using admission date and cycle length rules.
    Carries forward the fee_amount from the previous cycle or student.default_monthly_fee.
    Returns the count of newly created cycles.
    """
    if target_date is None:
        target_date = timezone.now().date()

    if not student.is_active:
        return 0

    created_count = 0
    while True:
        last_cycle = student.fee_cycles.filter(is_deleted=False).order_by("-cycle_start").first()
        if last_cycle:
            # If the last cycle end date is already in the future, we are current.
            if last_cycle.cycle_end >= target_date:
                break
            next_start = add_one_cycle(last_cycle.cycle_start, student.custom_cycle_days)
            carried_fee = last_cycle.fee_amount
        else:
            next_start = student.joined_date or target_date
            carried_fee = student.default_monthly_fee

        if next_start > target_date:
            break

        if FeeCycle.objects.filter(student=student, cycle_start=next_start).exists():
            break

        _, next_end = compute_cycle_dates(next_start, student.custom_cycle_days)
        FeeCycle.objects.create(
            student=student,
            cycle_start=next_start,
            cycle_end=next_end,
            fee_amount=carried_fee,
            reminder_enabled=True,
        )
        created_count += 1

    return created_count


def render_reminder_template(template_str, context):
    """
    Substitutes placeholder variables in message templates.
    """
    rendered = template_str or ""
    for key, val in context.items():
        placeholder = f"{{{{{key}}}}}"
        rendered = rendered.replace(placeholder, str(val))
    return rendered


def process_all_reminders(dry_run=False, force=False):
    """
    Evaluates and dispatches fee reminders for all active students based on configured rules.
    Automated stop condition: If cycle due_amount <= 0, no reminders are sent.
    Missing email handling: Logged as SKIPPED without failing or crashing.
    """
    config = ReminderConfiguration.get_solo()
    if not config.auto_reminders_enabled and not force:
        return {
            "status": "disabled",
            "message": "Automatic reminders are currently disabled in Settings.",
            "sent": 0, "failed": 0, "skipped": 0, "new_cycles": 0,
        }

    sys_setting = SystemSetting.get_solo()
    institute_name = config.sender_name or sys_setting.institute_name or "Jasbee Classes"
    today = timezone.now().date()

    enabled_rules = list(ReminderRule.objects.filter(is_enabled=True).order_by("order", "days_offset"))

    stats = {
        "new_cycles": 0,
        "sent": 0,
        "failed": 0,
        "skipped": 0,
        "no_email": 0,
        "details": [],
    }

    active_students = Student.objects.filter(is_active=True).prefetch_related("fee_cycles", "reminder_histories")

    for student in active_students:
        new_cycles = ensure_student_cycles(student, today)
        stats["new_cycles"] += new_cycles

        open_cycles = [c for c in student.fee_cycles_qs() if c.due_amount() > 0 and c.reminder_enabled]

        for cycle in open_cycles:
            # Automatic stop condition:
            if cycle.due_amount() <= 0:
                continue

            for rule in enabled_rules:
                target_date = rule.target_date_for_cycle(cycle)

                # Check if this rule applies today or is overdue within rule offset window
                if target_date != today and not (rule.trigger_type == ReminderRule.AFTER_DUE and target_date <= today and (today - target_date).days <= 3):
                    continue

                # Check if we already logged a reminder for this rule + cycle
                already_recorded = ReminderHistory.objects.filter(
                    fee_cycle=cycle,
                    rule=rule,
                    status__in=[ReminderHistory.SENT, ReminderHistory.SCHEDULED],
                ).exists()

                if already_recorded:
                    continue

                due_amount = cycle.due_amount()
                template_context = {
                    "student_name": student.name,
                    "student_id": student.student_id,
                    "fee_amount": f"{cycle.fee_amount:.2f}",
                    "paid_amount": f"{cycle.paid_amount():.2f}",
                    "due_amount": f"{due_amount:.2f}",
                    "due_date": cycle.cycle_end.strftime("%d %b %Y"),
                    "cycle_start": cycle.cycle_start.strftime("%d %b %Y"),
                    "cycle_end": cycle.cycle_end.strftime("%d %b %Y"),
                    "institute_name": institute_name,
                }

                message_body = render_reminder_template(rule.message_template, template_context)
                subject = f"[{institute_name}] {rule.name} — Fee Due (₹{due_amount})"

                if not student.email:
                    if not dry_run:
                        ReminderHistory.objects.create(
                            student=student,
                            fee_cycle=cycle,
                            rule=rule,
                            channel="EMAIL",
                            recipient="N/A",
                            status=ReminderHistory.SKIPPED,
                            amount_due_at_send=due_amount,
                            error_message="No email address on file",
                            message_content=message_body,
                        )
                    stats["no_email"] += 1
                    stats["skipped"] += 1
                    stats["details"].append(f"Skipped {student.name} (no email)")
                    continue

                if dry_run:
                    stats["sent"] += 1
                    stats["details"].append(f"[Dry-run] Would email {student.email} ({student.name}) for rule '{rule.name}'")
                    continue

                sender_email = config.sender_email or getattr(settings, "DEFAULT_FROM_EMAIL", "no-reply@jasbeeclasses.local")
                try:
                    send_mail(
                        subject,
                        message_body,
                        sender_email,
                        [student.email],
                        fail_silently=False,
                    )
                    ReminderHistory.objects.create(
                        student=student,
                        fee_cycle=cycle,
                        rule=rule,
                        channel="EMAIL",
                        recipient=student.email,
                        status=ReminderHistory.SENT,
                        sent_time=timezone.now(),
                        amount_due_at_send=due_amount,
                        message_content=message_body,
                    )
                    stats["sent"] += 1
                    stats["details"].append(f"Emailed {student.email} ({student.name})")
                except Exception as exc:
                    logger.exception("Failed to send reminder email to %s", student.email)
                    ReminderHistory.objects.create(
                        student=student,
                        fee_cycle=cycle,
                        rule=rule,
                        channel="EMAIL",
                        recipient=student.email,
                        status=ReminderHistory.FAILED,
                        amount_due_at_send=due_amount,
                        error_message=str(exc)[:500],
                        message_content=message_body,
                    )
                    stats["failed"] += 1
                    stats["details"].append(f"Failed to email {student.email}: {exc}")

    if not dry_run:
        config.last_run_at = timezone.now()
        config.save(update_fields=["last_run_at"])

    return stats
