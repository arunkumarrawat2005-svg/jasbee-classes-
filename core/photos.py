"""
Student photo lifecycle: generates a thumbnail whenever a photo is saved,
and deletes the old photo/thumbnail files from disk when a photo is
replaced or the student is deleted — so uploads/ doesn't accumulate
orphaned files. Wired up from CoreConfig.ready().
"""

import io
import logging
import re

from django.core.files.base import ContentFile
from django.db.models.signals import post_delete, pre_save
from django.dispatch import receiver

logger = logging.getLogger("core")

THUMBNAIL_SIZE = (200, 200)


def _make_thumbnail(photo_field):
    """Returns a ContentFile of a resized JPEG thumbnail, or None on failure."""
    try:
        from PIL import Image
    except ImportError:  # Pillow not installed — skip thumbnailing, don't crash uploads
        logger.warning("Pillow not available; skipping thumbnail generation.")
        return None

    try:
        photo_field.open("rb")
        photo_field.seek(0)
        image = Image.open(photo_field)
        image = image.convert("RGB")
        image.thumbnail(THUMBNAIL_SIZE)
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=85)
        return ContentFile(buffer.getvalue())
    except Exception:
        logger.exception("Failed to generate student photo thumbnail.")
        return None


def _connect_photo_signals():
    from .models import Student

    @receiver(pre_save, sender=Student, weak=False, dispatch_uid="student_photo_pre_save")
    def handle_photo_change(sender, instance, **kwargs):
        if not instance.pk:
            return  # new student — nothing to replace yet
        try:
            previous = Student.objects.get(pk=instance.pk)
        except Student.DoesNotExist:
            return

        photo_changed = previous.photo and previous.photo != instance.photo
        photo_cleared = previous.photo and not instance.photo

        if photo_changed or photo_cleared:
            previous.photo.delete(save=False)
            if previous.photo_thumbnail:
                previous.photo_thumbnail.delete(save=False)
            if photo_cleared:
                instance.photo_thumbnail = None

        if instance.photo and (photo_changed or not previous.pk):
            thumb = _make_thumbnail(instance.photo)
            if thumb:
                raw_stem = instance.photo.name.split("/")[-1].rsplit(".", 1)[0]
                base_name = re.sub(r"[^A-Za-z0-9_-]", "_", raw_stem)[:60] or "photo"
                instance.photo_thumbnail.save(f"thumb_{base_name}.jpg", thumb, save=False)

    @receiver(pre_save, sender=Student, weak=False, dispatch_uid="student_photo_new_thumb")
    def handle_new_photo_thumbnail(sender, instance, **kwargs):
        # Handles the "new student, first photo" case (no previous row to diff against).
        if instance.pk:
            return
        if instance.photo and not instance.photo_thumbnail:
            thumb = _make_thumbnail(instance.photo)
            if thumb:
                raw_stem = instance.photo.name.split("/")[-1].rsplit(".", 1)[0]
                base_name = re.sub(r"[^A-Za-z0-9_-]", "_", raw_stem)[:60] or "photo"
                instance.photo_thumbnail.save(f"thumb_{base_name}.jpg", thumb, save=False)

    @receiver(post_delete, sender=Student, weak=False, dispatch_uid="student_photo_post_delete")
    def cleanup_photo_files(sender, instance, **kwargs):
        if instance.photo:
            instance.photo.delete(save=False)
        if instance.photo_thumbnail:
            instance.photo_thumbnail.delete(save=False)
