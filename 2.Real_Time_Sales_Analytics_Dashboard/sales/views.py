from django.shortcuts import render

# Create your views here.
"""Views for dataset uploads and the real-time sales dashboard."""

import hashlib
import logging

import pandas as pd
from django.core.cache import cache
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Max
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .forms import DatasetUploadForm
from .models import SalesRecord, UploadedDataset
from .services import charts
from .services.data_processing import (
    DatasetValidationError,
    clean_sales_dataframe,
    get_sales_dataframe,
    read_sales_file,
    save_dataset,
)

logger = logging.getLogger(__name__)


def _selected_dataset_ids(request):
    """Return selected dataset IDs, or None to represent all datasets."""
    value = request.GET.get("dataset", "all")
    if value == "all":
        return None
    try:
        selected = int(value)
        if UploadedDataset.objects.filter(pk=selected, owner=request.user).exists():
            return [selected]
    except (TypeError, ValueError):
        pass
    return None


def _apply_filters(dataframe, request):
    """Apply dashboard filters to a sales DataFrame."""
    if dataframe.empty:
        return dataframe

    start_date = request.GET.get("start_date", "").strip()
    end_date = request.GET.get("end_date", "").strip()
    category = request.GET.get("category", "").strip()
    product = request.GET.get("product", "").strip()
    region = request.GET.get("region", "").strip()

    try:
        if start_date:
            dataframe = dataframe[dataframe["date"] >= pd.Timestamp(start_date)]
        if end_date:
            dataframe = dataframe[dataframe["date"] <= pd.Timestamp(end_date)]
    except Exception:
        logger.warning("Invalid dashboard date filter")

    if category:
        dataframe = dataframe[dataframe["category"] == category]
    if product:
        dataframe = dataframe[dataframe["product"] == product]
    if region:
        dataframe = dataframe[dataframe["region"] == region]
    return dataframe


def _get_filter_choices(dataset_ids, owner):
    """Get category, product, and region choices for the selected datasets."""
    queryset = SalesRecord.objects.filter(dataset__owner=owner)
    if dataset_ids:
        queryset = queryset.filter(dataset_id__in=dataset_ids)
    return {
        "categories": queryset.exclude(category="").values_list(
            "category", flat=True
        ).distinct().order_by("category"),
        "products": queryset.exclude(product="").values_list(
            "product", flat=True
        ).distinct().order_by("product"),
        "regions": queryset.exclude(region="").values_list(
            "region", flat=True
        ).distinct().order_by("region"),
    }


@require_http_methods(["GET", "POST"])
@login_required
def upload_dataset(request):
    """Upload, validate, clean, and save a sales dataset."""
    form = DatasetUploadForm(request.POST or None, request.FILES or None)

    if request.method == "POST" and form.is_valid():
        dataset = form.save(commit=False)
        dataset.owner = request.user
        dataset.file_name = dataset.file.name.rsplit("/", 1)[-1]
        dataset.status = UploadedDataset.Status.PROCESSING
        dataset.save()

        try:
            dataframe = read_sales_file(dataset.file.path)
            received_rows = len(dataframe)
            duplicate_rows = len(dataframe) - len(dataframe.drop_duplicates())
            dataframe = clean_sales_dataframe(dataframe)
            invalid_rows = max(received_rows - duplicate_rows - len(dataframe), 0)
            row_count = save_dataset(dataset, dataframe)
            dataset.refresh_from_db()
            if dataset.status == UploadedDataset.Status.COMPLETED:
                messages.success(
                    request,
                    f"Upload complete: {row_count} rows saved; "
                    f"{duplicate_rows} duplicate and {invalid_rows} invalid rows dropped.",
                )
                logger.info("Uploaded dataset %s with %s rows", dataset.pk, row_count)
        except DatasetValidationError as exc:
            dataset.status = UploadedDataset.Status.FAILED
            dataset.error_message = str(exc)
            dataset.save(update_fields=["status", "error_message"])
            form.add_error("file", str(exc))
            logger.warning("Dataset validation failed: %s", exc)
        except Exception as exc:
            dataset.status = UploadedDataset.Status.FAILED
            dataset.error_message = "Unexpected error while processing the dataset."
            dataset.save(update_fields=["status", "error_message"])
            form.add_error("file", dataset.error_message)
            logger.exception("Unexpected dataset processing error")

    return render(
        request,
        "sales/upload.html",
        {
            "form": form,
            "datasets": UploadedDataset.objects.filter(owner=request.user),
        },
    )


@login_required
def dashboard(request):
    """Render the initial dashboard shell and filter choices."""
    dataset_ids = _selected_dataset_ids(request)
    choices = _get_filter_choices(dataset_ids, request.user)
    return render(
        request,
        "sales/dashboard.html",
        {
            "datasets": UploadedDataset.objects.filter(
                status=UploadedDataset.Status.COMPLETED,
                owner=request.user,
            ),
            "categories": choices["categories"],
            "products": choices["products"],
            "regions": choices["regions"],
        },
    )


@require_http_methods(["POST"])
@login_required
def delete_dataset(request, dataset_id):
    """Delete an owned dataset and all of its sales records."""
    dataset = UploadedDataset.objects.filter(
        pk=dataset_id,
        owner=request.user,
    ).first()
    if not dataset:
        messages.error(request, "Dataset not found or access denied.")
        return redirect("sales:upload")

    file_name = dataset.file_name
    if dataset.file:
        dataset.file.delete(save=False)
    dataset.delete()
    cache.clear()
    messages.success(request, f'Dataset "{file_name}" and its rows were deleted.')
    return redirect("sales:upload")


@require_http_methods(["POST"])
@login_required
def reprocess_dataset(request, dataset_id):
    """Re-clean and re-save an owned dataset from its original file."""
    dataset = UploadedDataset.objects.filter(
        pk=dataset_id,
        owner=request.user,
    ).first()
    if not dataset:
        messages.error(request, "Dataset not found or access denied.")
        return redirect("sales:upload")

    try:
        dataset.sales_records.all().delete()
        dataframe = read_sales_file(dataset.file.path)
        dataframe = clean_sales_dataframe(dataframe)
        row_count = save_dataset(dataset, dataframe)
        cache.clear()
        messages.success(
            request,
            f'Dataset "{dataset.file_name}" reprocessed successfully: {row_count} rows saved.',
        )
    except DatasetValidationError as exc:
        dataset.status = UploadedDataset.Status.FAILED
        dataset.error_message = str(exc)
        dataset.save(update_fields=["status", "error_message"])
        messages.error(request, str(exc))
    except Exception:
        dataset.status = UploadedDataset.Status.FAILED
        dataset.error_message = "Unexpected error while reprocessing the dataset."
        dataset.save(update_fields=["status", "error_message"])
        messages.error(request, dataset.error_message)
        logger.exception("Failed to reprocess dataset %s", dataset.pk)

    return redirect("sales:upload")


def _dashboard_snapshot(dataset_ids, request):
    """Build a JSON dashboard snapshot, using cached chart images."""
    owner_dataset_ids = list(
        UploadedDataset.objects.filter(owner=request.user).values_list("pk", flat=True)
    )
    if dataset_ids:
        selected_ids = [
            dataset_id for dataset_id in dataset_ids
            if dataset_id in owner_dataset_ids
        ]
    else:
        selected_ids = owner_dataset_ids

    dataframe = get_sales_dataframe(selected_ids)
    dataframe = _apply_filters(dataframe, request)

    source_queryset = SalesRecord.objects.filter(dataset_id__in=selected_ids)
    source_metadata = source_queryset.aggregate(
        row_count=Count("id"),
        last_updated=Max("created_at"),
    )

    if dataframe.empty:
        total_revenue = 0.0
        total_orders = 0
        total_units = 0
        average_order_value = 0.0
        top_product = "-"
        top_category = "-"
    else:
        total_revenue = round(float(dataframe["revenue"].sum()), 2)
        total_orders = int(dataframe["order_id"].nunique())
        total_units = int(dataframe["quantity"].sum())
        average_order_value = (
            round(total_revenue / total_orders, 2) if total_orders else 0.0
        )
        top_product = (
            dataframe.groupby("product")["revenue"].sum().sort_values(ascending=False).index[0]
        )
        top_category = (
            dataframe.groupby("category")["revenue"].sum().sort_values(ascending=False).index[0]
        )

    key_source = "|".join(
        [
            str(sorted(dataset_ids or [])),
            request.GET.get("start_date", ""),
            request.GET.get("end_date", ""),
            request.GET.get("category", ""),
            request.GET.get("product", ""),
            request.GET.get("region", ""),
            request.GET.get("period", "monthly"),
            str(source_metadata["row_count"] or 0),
            str(source_metadata["last_updated"] or ""),
            str(request.user.pk),
        ]
    )
    cache_key = "dashboard:" + hashlib.sha256(key_source.encode("utf-8")).hexdigest()

    charts_payload = cache.get(cache_key)
    if charts_payload is None:
        period = request.GET.get("period", "monthly")
        charts_payload = {
            "top_products": charts.top_products(dataframe),
            "product_revenue_share": charts.product_revenue_share(dataframe),
            "product_units_revenue": charts.product_units_revenue(dataframe),
            "category_revenue": charts.category_revenue(dataframe),
            "category_contribution": charts.category_contribution(dataframe),
            "category_monthly_trend": charts.category_monthly_trend(dataframe),
            "stacked_category_products": charts.stacked_category_products(dataframe),
            "revenue_trend": charts.revenue_trend(dataframe, period),
            "month_over_month_growth": charts.month_over_month_growth(dataframe),
        }
        cache.set(cache_key, charts_payload, timeout=60)

    return {
        "kpis": {
            "total_revenue": total_revenue,
            "total_orders": total_orders,
            "total_units": total_units,
            "average_order_value": average_order_value,
            "top_product": top_product,
            "top_category": top_category,
        },
        "charts": charts_payload,
    }


@login_required
def dashboard_data(request):
    """Return live dashboard KPIs and base64-encoded charts as JSON."""
    dataset_ids = _selected_dataset_ids(request)
    queryset = SalesRecord.objects.filter(dataset__owner=request.user)
    if dataset_ids:
        queryset = queryset.filter(dataset_id__in=dataset_ids)

    metadata = queryset.aggregate(
        row_count=Count("id"),
        last_updated=Max("created_at"),
    )
    payload = _dashboard_snapshot(dataset_ids, request)
    payload["row_count"] = metadata["row_count"] or 0
    payload["last_updated"] = (
        metadata["last_updated"].isoformat() if metadata["last_updated"] else None
    )
    return JsonResponse(payload)
