from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .models import ProcessedInvoice, PurchaseOrder, Supplier


DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load_json(filename: str) -> list[dict]:
    path = DATA_DIR / "reference" / filename
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


@lru_cache
def load_suppliers() -> list[Supplier]:
    return [Supplier.model_validate(item) for item in _load_json("suppliers.json")]


@lru_cache
def load_purchase_orders() -> list[PurchaseOrder]:
    return [PurchaseOrder.model_validate(item) for item in _load_json("purchase_orders.json")]


@lru_cache
def load_processed_invoices() -> list[ProcessedInvoice]:
    return [ProcessedInvoice.model_validate(item) for item in _load_json("processed_invoices.json")]
