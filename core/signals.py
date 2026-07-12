"""
Audit logging for security-relevant events. Everything here is a signal
receiver — purely observational side effects, none of it changes any
model's behavior, save/delete logic, or return values. Logs go through
the existing 'core' logger (see LOGGING in settings.py), which writes to
logs/jasbee.log.

We deliberately log identifiers (user, student ID, amounts) but never
passwords, tokens, or other secrets.
"""

import logging

from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

logger = logging.getLogger("core")


def _client_ip(request):
    if request is None:
        return "unknown"
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


@receiver(user_logged_in)
def log_login(sender, request, user, **kwargs):
    logger.info("LOGIN success user=%s ip=%s", user.get_username(), _client_ip(request))


@receiver(user_logged_out)
def log_logout(sender, request, user, **kwargs):
    username = user.get_username() if user else "unknown"
    logger.info("LOGOUT user=%s ip=%s", username, _client_ip(request))


@receiver(user_login_failed)
def log_login_failed(sender, credentials, request=None, **kwargs):
    username = credentials.get("username", "unknown")
    logger.warning("LOGIN failed username=%s ip=%s", username, _client_ip(request))


def _connect_auth_password_logging():
    """
    Django has no built-in "password changed" signal, so we compare the
    hash before and after save on the User model itself.
    """
    from django.contrib.auth import get_user_model
    from django.db.models.signals import pre_save

    User = get_user_model()
    _previous_hashes = {}

    @receiver(pre_save, sender=User, weak=False, dispatch_uid="audit_user_pre_save")
    def capture_old_password(sender, instance, **kwargs):
        if instance.pk:
            try:
                _previous_hashes[instance.pk] = User.objects.get(pk=instance.pk).password
            except User.DoesNotExist:
                pass

    @receiver(post_save, sender=User, weak=False, dispatch_uid="audit_user_post_save")
    def log_password_change(sender, instance, created, **kwargs):
        if created:
            logger.info("USER account created username=%s", instance.get_username())
            return
        old_hash = _previous_hashes.pop(instance.pk, None)
        if old_hash is not None and old_hash != instance.password:
            logger.warning("PASSWORD changed username=%s", instance.get_username())


def _connect_crud_logging():
    """
    Wired up from CoreConfig.ready() rather than at import time, since
    models must be fully loaded first.
    """
    from .models import Payment, ReminderLog, Student

    @receiver(post_save, sender=Student, weak=False, dispatch_uid="audit_student_save")
    def log_student_save(sender, instance, created, **kwargs):
        action = "created" if created else "updated"
        logger.info(
            "STUDENT %s id=%s name=%r is_active=%s total_fee=%s",
            action, instance.student_id, instance.name, instance.is_active, instance.total_fee,
        )

    @receiver(post_delete, sender=Student, weak=False, dispatch_uid="audit_student_delete")
    def log_student_delete(sender, instance, **kwargs):
        logger.warning("STUDENT deleted id=%s name=%r", instance.student_id, instance.name)

    @receiver(post_save, sender=Payment, weak=False, dispatch_uid="audit_payment_save")
    def log_payment_save(sender, instance, created, **kwargs):
        action = "recorded" if created else "updated"
        logger.info(
            "PAYMENT %s id=%s student=%s amount=%s method=%s",
            action, instance.pk, instance.student.student_id, instance.amount, instance.method,
        )

    @receiver(post_delete, sender=Payment, weak=False, dispatch_uid="audit_payment_delete")
    def log_payment_delete(sender, instance, **kwargs):
        logger.warning(
            "PAYMENT deleted id=%s student=%s amount=%s",
            instance.pk, instance.student.student_id, instance.amount,
        )

    @receiver(post_save, sender=ReminderLog, weak=False, dispatch_uid="audit_reminder_save")
    def log_reminder_save(sender, instance, created, **kwargs):
        if created:
            logger.info(
                "REMINDER sent student=%s amount_due=%s email=%s",
                instance.student.student_id, instance.amount_due_at_send, instance.email_to,
            )

    try:
        from seating.models import SeatAssignment

        @receiver(post_save, sender=SeatAssignment, weak=False, dispatch_uid="audit_seat_save")
        def log_seat_assign(sender, instance, created, **kwargs):
            if created:
                logger.info(
                    "SEAT assigned seat=%s student=%s",
                    instance.seat.seat_number, instance.student.student_id,
                )

        @receiver(post_delete, sender=SeatAssignment, weak=False, dispatch_uid="audit_seat_delete")
        def log_seat_unassign(sender, instance, **kwargs):
            logger.info(
                "SEAT freed seat=%s student=%s",
                instance.seat.seat_number, instance.student.student_id,
            )
    except Exception:
        # seating app not installed/migrated yet — skip without breaking startup
        pass
