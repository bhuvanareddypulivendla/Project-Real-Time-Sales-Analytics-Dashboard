"""Pandas-based cleaning and aggregation services."""

import logging
from decimal import Decimal
from pathlib import Path
from typing import Iterable

import pandas as pd
import pdfplumber
from django.db import transaction

from sales.models import SalesRecord, UploadedDataset

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = [
    "order_id",
    "date",
    "product",
    "category",
    "quantity",
    "unit_price",
]


class DatasetValidationError(ValueError):
    """Raised when an uploaded dataset cannot be cleaned or validated."""


def read_sales_file(file_path: str | Path) -> pd.DataFrame:
    """Read CSV, XLSX, or PDF table content into a pandas DataFrame."""
    path = Path(file_path)
    suffix = path.suffix.lower()

    try:
        if suffix == ".csv":
            return pd.read_csv(path)
        if suffix == ".xlsx":
            return pd.read_excel(path, engine="openpyxl")
        if suffix == ".pdf":
            tables = []
            with pdfplumber.open(path) as document:
                for page in document.pages:
                    for table in page.extract_tables():
                        if not table:
                            continue
                        rows = [
                            ["" if value is None else str(value).strip() for value in row]
                            for row in table
                            if any(value not in (None, "") for value in row)
                        ]
                        if len(rows) >= 2:
                            headers = [
                                str(value).strip().lower().replace(" ", "_")
                                for value in rows[0]
                            ]
                            extracted = pd.DataFrame(rows[1:], columns=headers)
                            repeated = extracted.apply(
                                lambda row: all(
                                    str(row.iloc[index]).strip().lower().replace(" ", "_")
                                    == str(headers[index]).lower()
                                    for index in range(len(headers))
                                ),
                                axis=1,
                            )
                            tables.append(extracted.loc[~repeated])

            if not tables:
                raise DatasetValidationError(
                    "No readable tables found. Scanned PDFs are not supported."
                )
            result = pd.concat(tables, ignore_index=True)
            result.columns = [
                str(column).strip().lower().replace(" ", "_")
                for column in result.columns
            ]
            return result
        raise DatasetValidationError("Unsupported file type. Use CSV, XLSX, or PDF.")
    except DatasetValidationError:
        raise
    except Exception as exc:
        logger.exception("Failed to read sales file %s", path)
        raise DatasetValidationError(f"Unable to read the file: {exc}") from exc


def clean_sales_dataframe(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Validate and clean uploaded sales data."""
    if dataframe.empty:
        raise DatasetValidationError("The uploaded file contains no data rows.")

    dataframe = dataframe.copy()
    dataframe.columns = [
        str(column).strip().lower().replace(" ", "_")
        for column in dataframe.columns
    ]
    missing = [column for column in REQUIRED_COLUMNS if column not in dataframe.columns]
    if missing:
        raise DatasetValidationError(
            "Missing required columns: " + ", ".join(sorted(missing))
        )

    dataframe = dataframe.drop_duplicates()

    optional_columns = ["region", "customer_id", "discount"]
    for column in optional_columns:
        if column not in dataframe.columns:
            dataframe[column] = ""
        if column == "discount":
            dataframe[column] = pd.to_numeric(dataframe[column], errors="coerce").fillna(0)
        else:
            dataframe[column] = dataframe[column].fillna("").astype(str).str.strip()

    dataframe["order_id"] = dataframe["order_id"].fillna("").astype(str).str.strip()
    dataframe["product"] = dataframe["product"].fillna("Unknown").astype(str).str.strip()
    dataframe["category"] = dataframe["category"].fillna("Unknown").astype(str).str.strip()
    dataframe["date"] = pd.to_datetime(
        dataframe["date"].astype(str).str.strip(),
        errors="coerce",
    )
    dataframe["quantity"] = pd.to_numeric(
        dataframe["quantity"].astype(str).str.replace(",", "", regex=False),
        errors="coerce",
    )
    dataframe["unit_price"] = pd.to_numeric(
        dataframe["unit_price"].astype(str).str.replace("$", "", regex=False).str.replace(",", "", regex=False),
        errors="coerce",
    )
    if "discount" in dataframe.columns:
        dataframe["discount"] = pd.to_numeric(
            dataframe["discount"].astype(str).str.replace("$", "", regex=False).str.replace(",", "", regex=False),
            errors="coerce",
        ).fillna(0)

    before_rows = len(dataframe)
    dataframe = dataframe.dropna(
        subset=["order_id", "date", "product", "category", "quantity", "unit_price"]
    )
    dataframe = dataframe[
        (dataframe["order_id"] != "")
        & (dataframe["quantity"] >= 0)
        & (dataframe["unit_price"] >= 0)
    ].copy()

    dataframe["quantity"] = dataframe["quantity"].round().astype(int)
    dataframe["discount"] = dataframe["discount"].clip(lower=0)
    dataframe["revenue"] = (
        dataframe["quantity"] * dataframe["unit_price"] - dataframe["discount"]
    ).clip(lower=0)

    if len(dataframe) == 0:
        raise DatasetValidationError(
            f"No valid rows remain after cleaning ({before_rows} rows received)."
        )

    return dataframe


def save_dataset(dataset: UploadedDataset, dataframe: pd.DataFrame) -> int:
    """Save cleaned rows to SalesRecord in a single transaction."""
    dataset.status = UploadedDataset.Status.PROCESSING
    dataset.error_message = ""
    dataset.save(update_fields=["status", "error_message"])

    records: list[SalesRecord] = []
    for row in dataframe.itertuples(index=False):
        records.append(
            SalesRecord(
                dataset=dataset,
                order_id=str(row.order_id),
                date=pd.Timestamp(row.date).date(),
                product=str(row.product),
                category=str(row.category),
                quantity=int(row.quantity),
                unit_price=Decimal(str(round(float(row.unit_price), 2))),
                region=str(row.region) if pd.notna(row.region) else "",
                customer_id=str(row.customer_id) if pd.notna(row.customer_id) else "",
                discount=Decimal(str(round(float(row.discount), 2))),
                revenue=Decimal(str(round(float(row.revenue), 2))),
            )
        )

    try:
        with transaction.atomic():
            SalesRecord.objects.bulk_create(records, batch_size=1000)
            dataset.row_count = len(records)
            dataset.status = UploadedDataset.Status.COMPLETED
            dataset.save(update_fields=["row_count", "status"])
    except Exception:
        dataset.status = UploadedDataset.Status.FAILED
        dataset.error_message = "A database error occurred while saving cleaned rows."
        dataset.save(update_fields=["status", "error_message"])
        logger.exception("Failed to save dataset %s", dataset.pk)
        raise

    return len(records)


def get_sales_dataframe(dataset_ids: Iterable[int] | None = None) -> pd.DataFrame:
    """Convert selected SalesRecord rows into a pandas DataFrame."""
    queryset = SalesRecord.objects.all()
    if dataset_ids:
        queryset = queryset.filter(dataset_id__in=list(dataset_ids))

    columns = [
        "order_id",
        "date",
        "product",
        "category",
        "quantity",
        "unit_price",
        "region",
        "customer_id",
        "discount",
        "revenue",
    ]
    dataframe = pd.DataFrame.from_records(queryset.values(*columns), columns=columns)

    if dataframe.empty:
        return dataframe

    dataframe["date"] = pd.to_datetime(dataframe["date"])
    dataframe["quantity"] = pd.to_numeric(dataframe["quantity"], errors="coerce").fillna(0)
    dataframe["revenue"] = pd.to_numeric(dataframe["revenue"], errors="coerce").fillna(0)
    return dataframe
