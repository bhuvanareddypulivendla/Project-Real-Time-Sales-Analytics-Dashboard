"""URL routes for the sales application."""

from django.urls import path
from .views import (
    dashboard,
    dashboard_data,
    delete_dataset,
    reprocess_dataset,
    upload_dataset,
)

app_name = "sales"

urlpatterns = [
    path("", dashboard, name="dashboard"),
    path("upload/", upload_dataset, name="upload"),
    path("api/dashboard-data/", dashboard_data, name="dashboard-data"),
    path("dataset/<int:dataset_id>/delete/", delete_dataset, name="delete-dataset"),
    path("dataset/<int:dataset_id>/reprocess/", reprocess_dataset, name="reprocess-dataset"),
]
