"""Insert synthetic sales rows to demonstrate real-time dashboard updates."""

import random
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from sales.models import SalesRecord, UploadedDataset


class Command(BaseCommand):
    help = "Simulates incoming sales rows for dashboard polling."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=1)
        parser.add_argument("--dataset-id", type=int, default=None)

    def handle(self, *args, **options):
        count = max(1, options["count"])
        dataset_id = options["dataset_id"]

        if dataset_id:
            dataset = UploadedDataset.objects.filter(pk=dataset_id).first()
            if not dataset:
                raise self.style.ERROR(f"Dataset {dataset_id} does not exist")
        else:
            dataset = UploadedDataset.objects.filter(
                status=UploadedDataset.Status.COMPLETED
            ).first()
            if not dataset:
                dataset = UploadedDataset.objects.create(
                    file_name="simulated_sales.csv",
                    row_count=0,
                    status=UploadedDataset.Status.COMPLETED,
                )

        products = [
            ("Laptop", "Electronics"),
            ("Phone", "Electronics"),
            ("Desk", "Furniture"),
            ("Chair", "Furniture"),
            ("Headphones", "Accessories"),
            ("Keyboard", "Accessories"),
        ]
        regions = ["North", "South", "East", "West"]
        records = []

        for index in range(count):
            product, category = random.choice(products)
            quantity = random.randint(1, 5)
            unit_price = Decimal(str(random.randint(50, 1800)))
            discount = Decimal(str(random.randint(0, 80)))
            revenue = max(Decimal("0"), quantity * unit_price - discount)
            records.append(
                SalesRecord(
                    dataset=dataset,
                    order_id=f"SIM-{timezone.now().strftime('%Y%m%d%H%M%S')}-{index}",
                    date=(timezone.now() - timedelta(days=random.randint(0, 30))).date(),
                    product=product,
                    category=category,
                    quantity=quantity,
                    unit_price=unit_price,
                    region=random.choice(regions),
                    customer_id=f"C-{random.randint(1000, 9999)}",
                    discount=discount,
                    revenue=revenue,
                )
            )

        SalesRecord.objects.bulk_create(records)
        dataset.row_count = dataset.sales_records.count()
        dataset.save(update_fields=["row_count"])
        self.stdout.write(self.style.SUCCESS(
            f"Inserted {count} simulated sales row(s) into dataset {dataset.pk}"
        ))
