import uuid
from decimal import Decimal
from django.db import models
from django.core.validators import MinValueValidator
from common.models import TimeStampedSoftDeleteModel, get_unix_timestamp


def get_current_timestamp():
    """Backward-compatible helper used by historical migrations."""
    return get_unix_timestamp()

class ProductCategory(TimeStampedSoftDeleteModel):
    """Product category model for organizing products."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255, unique=True)
    description = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = "Product Categories"

    def __str__(self):
        return self.name


class Product(TimeStampedSoftDeleteModel):
    """Product model with full CRUD capabilities."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    description = models.TextField()
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))]
    )
    category = models.ForeignKey(
        ProductCategory,
        on_delete=models.PROTECT,
        related_name='products'
    )
    stock = models.IntegerField(
        default=0,
        validators=[MinValueValidator(0)],
        help_text="Total number of units available in stock"
    )
    is_available = models.BooleanField(
        default=True,
        help_text="Whether the product is available for purchase"
    )

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['category']),
            models.Index(fields=['is_available']),
            models.Index(fields=['-created_at']),
        ]

    def __str__(self):
        return self.name
