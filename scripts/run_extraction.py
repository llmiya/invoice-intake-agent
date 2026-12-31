#!/usr/bin/env python3
"""Run field extraction over every synthetic invoice PDF and save a JSON report."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import settings  # noqa: E402
from app.extraction import extract_invoice_from_pdf  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--invoices-dir",
        default=str(PROJECT_ROOT / "data" / "invoices"),
        help="Directory containing invoice PDFs (default: data/invoices).",
    )
    parser.add_argument(
        "--output",
        default=str(PROJECT_ROOT / "reports" / "day03_extraction.json"),
        help="Output JSON path (default: reports/day03_extraction.json).",
    )
    args = parser.parse_args()

    invoices_dir = Path(args.invoices_dir)
    pdfs = sorted(invoices_dir.glob("*.pdf"))
    if not pdfs:
        print(f"No PDF files found in {invoices_dir}", file=sys.stderr)
        return 1

    records: list[dict] = []
    failures = 0
    for index, pdf in enumerate(pdfs, start=1):
        started = time.perf_counter()
        record: dict = {
            "invoice_id": pdf.stem,
            "file": f"data/invoices/{pdf.name}",
            "status": "ok",
        }
        try:
            result = extract_invoice_from_pdf(pdf.read_bytes(), pdf.name)
            record["model"] = result.model
            record["extracted"] = result.model_dump(
                mode="json", exclude={"filename", "model", "ocr_engine"}
            )
        except Exception as exc:  # keep going so one bad invoice does not hide the rest
            failures += 1
            record["status"] = "error"
            record["error"] = str(exc) or type(exc).__name__
            record["extracted"] = None
        record["elapsed_seconds"] = round(time.perf_counter() - started, 2)
        records.append(record)
        print(f"[{index}/{len(pdfs)}] {pdf.name}: {record['status']} ({record['elapsed_seconds']}s)")

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    succeeded = len(records) - failures
    print(
        f"Wrote {len(records)} records ({succeeded} ok, {failures} failed) to {output} "
        f"[model={settings.model_name}]"
    )
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
