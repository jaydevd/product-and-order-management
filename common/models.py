from django.db import models
from django.utils import timezone


def get_unix_timestamp() -> int:
    """Return the current UNIX timestamp as an integer."""
    return int(timezone.now().timestamp())


class SoftDeleteQuerySet(models.QuerySet):
    """QuerySet that supports soft-delete operations."""

    def active(self):
        return self.filter(is_deleted=False)

    def deleted(self):
        return self.filter(is_deleted=True)

    def soft_delete(self):
        return self.update(is_deleted=True, updated_at=get_unix_timestamp())


class SoftDeleteManager(models.Manager):
    """Default manager that returns only active records."""

    def get_queryset(self):
        return SoftDeleteQuerySet(self.model, using=self._db).active()


class AllObjectsManager(models.Manager):
    """Manager that returns both active and soft-deleted records."""

    def get_queryset(self):
        return SoftDeleteQuerySet(self.model, using=self._db)


class TimeStampedSoftDeleteModel(models.Model):
    """Abstract base model for UUID/timestamp/soft-delete entities."""

    created_at = models.BigIntegerField(default=get_unix_timestamp, editable=False)
    updated_at = models.BigIntegerField(default=get_unix_timestamp)
    is_deleted = models.BooleanField(default=False)

    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self.pk and not self.created_at:
            self.created_at = get_unix_timestamp()
        self.updated_at = get_unix_timestamp()
        super().save(*args, **kwargs)

    def soft_delete(self, **update_fields):
        self.is_deleted = True
        for field_name, value in update_fields.items():
            setattr(self, field_name, value)
        self.save()
