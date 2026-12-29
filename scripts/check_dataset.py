#!/usr/bin/env python3
"""Validate every ground-truth invoice against its expected exception set."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.models import Invoice
from app.reference import load_processed_invoices, load_purchase_orders, load_suppliers
from app.validation import validate_invoice

GROUND_TRUTH = ROOT / "data" / "ground_truth"


def main() -> int:
    suppliers = load_suppliers()
    purchase_orders = load_purchase_orders()
    processed = load_processed_invoices()
    failures = 0
    for path in sorted(GROUND_TRUTH.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        invoice = Invoice.model_validate(payload["expected"])
        result = validate_invoice(invoice, suppliers, purchase_orders, processed)
        actual = {item.code.value for item in result.exceptions}
        expected = set(payload["expected_exceptions"])
        status = "PASS" if actual == expected else "FAIL"
        if status == "FAIL":
            failures += 1
        print(f"{status} {path.stem}: expected={sorted(expected)} actual={sorted(actual)}")
    print(f"\n{len(list(GROUND_TRUTH.glob('*.json')))} invoices checked, {failures} failure(s).")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
