from django.contrib import admin

# Register your models here.
from django.contrib import admin

from .models import SalesRecord, UploadedDataset


@admin.register(UploadedDataset)
class UploadedDatasetAdmin(admin.ModelAdmin):
    list_display = ("file_name", "status", "row_count", "uploaded_at")
    list_filter = ("status",)
    search_fields = ("file_name",)


@admin.register(SalesRecord)
class SalesRecordAdmin(admin.ModelAdmin):
    list_display = ("order_id", "date", "product", "category", "quantity", "revenue")
    list_filter = ("category", "region", "dataset")
    search_fields = ("order_id", "product", "category", "customer_id")
