from django.db import models

# Create your models here.
"""Database models for uploaded datasets and cleaned sales records."""

from django.db import models
from django.conf import settings
from django.utils import timezone


class UploadedDataset(models.Model):
    """Metadata and processing status for an uploaded sales file."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    file = models.FileField(upload_to="uploads/%Y/%m/")
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="uploaded_datasets",
        null=True,
        blank=True,
    )
    file_name = models.CharField(max_length=255)
    uploaded_at = models.DateTimeField(default=timezone.now)
    row_count = models.PositiveIntegerField(default=0)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    error_message = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self) -> str:
        return f"{self.file_name} ({self.status})"

    @property
    def file_type(self) -> str:
        """Return a friendly label for the uploaded file extension."""
        suffix = (self.file_name.rsplit(".", 1)[-1] if "." in self.file_name else "").lower()
        return {"csv": "CSV", "xlsx": "Excel", "pdf": "PDF"}.get(suffix, "Other")


class SalesRecord(models.Model):
    """A cleaned, normalized row from an uploaded sales dataset."""

    dataset = models.ForeignKey(
        UploadedDataset,
        on_delete=models.CASCADE,
        related_name="sales_records",
    )
    order_id = models.CharField(max_length=100)
    date = models.DateField(db_index=True)
    product = models.CharField(max_length=255)
    category = models.CharField(max_length=255)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    region = models.CharField(max_length=255, blank=True, default="")
    customer_id = models.CharField(max_length=100, blank=True, default="")
    discount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
    )
    revenue = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        db_index=True,
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-date", "-created_at"]
        indexes = [
            models.Index(fields=["dataset", "date"]),
            models.Index(fields=["category", "product"]),
        ]

    def __str__(self) -> str:
        return f"{self.order_id}: {self.product}"
