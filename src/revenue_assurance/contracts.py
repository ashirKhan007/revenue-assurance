"""What each source file must look like, checked before anything is loaded."""

import csv
import hashlib
from dataclasses import dataclass
from pathlib import Path


class ContractError(Exception):
    """A source file is missing or its columns are not the agreed ones."""


@dataclass(frozen=True)
class FileContract:
    file_name: str
    table: str
    columns: tuple[str, ...]


CONTRACTS = (
    FileContract(
        "olist_orders_dataset.csv",
        "orders",
        (
            "order_id",
            "customer_id",
            "order_status",
            "order_purchase_timestamp",
            "order_approved_at",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
            "order_estimated_delivery_date",
        ),
    ),
    FileContract(
        "olist_order_items_dataset.csv",
        "order_items",
        (
            "order_id",
            "order_item_id",
            "product_id",
            "seller_id",
            "shipping_limit_date",
            "price",
            "freight_value",
        ),
    ),
    FileContract(
        "olist_order_payments_dataset.csv",
        "order_payments",
        (
            "order_id",
            "payment_sequential",
            "payment_type",
            "payment_installments",
            "payment_value",
        ),
    ),
    FileContract(
        "olist_order_reviews_dataset.csv",
        "order_reviews",
        (
            "review_id",
            "order_id",
            "review_score",
            "review_comment_title",
            "review_comment_message",
            "review_creation_date",
            "review_answer_timestamp",
        ),
    ),
    FileContract(
        "olist_customers_dataset.csv",
        "customers",
        (
            "customer_id",
            "customer_unique_id",
            "customer_zip_code_prefix",
            "customer_city",
            "customer_state",
        ),
    ),
    FileContract(
        "olist_sellers_dataset.csv",
        "sellers",
        ("seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"),
    ),
    FileContract(
        "olist_products_dataset.csv",
        "products",
        (
            "product_id",
            "product_category_name",
            # "lenght" is how the source spells it. Raw keeps the source names.
            "product_name_lenght",
            "product_description_lenght",
            "product_photos_qty",
            "product_weight_g",
            "product_length_cm",
            "product_height_cm",
            "product_width_cm",
        ),
    ),
    FileContract(
        "olist_geolocation_dataset.csv",
        "geolocation",
        (
            "geolocation_zip_code_prefix",
            "geolocation_lat",
            "geolocation_lng",
            "geolocation_city",
            "geolocation_state",
        ),
    ),
    FileContract(
        "product_category_name_translation.csv",
        "category_translation",
        ("product_category_name", "product_category_name_english"),
    ),
)


def check_file(contract: FileContract, data_dir: Path) -> Path:
    path = data_dir / contract.file_name
    if not path.is_file():
        raise ContractError(f"{contract.file_name}: file not found in {data_dir}")
    # utf-8-sig, because one source file starts with a byte order mark.
    with path.open(encoding="utf-8-sig", newline="") as handle:
        header = tuple(next(csv.reader(handle), ()))
    if header != contract.columns:
        missing = [c for c in contract.columns if c not in header]
        extra = [c for c in header if c not in contract.columns]
        detail = f"missing {missing}, unexpected {extra}" if missing or extra else "order changed"
        raise ContractError(f"{contract.file_name}: columns do not match ({detail})")
    return path


def file_sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()
