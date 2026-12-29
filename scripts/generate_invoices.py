#!/usr/bin/env python3
"""Generate 20 deterministic synthetic invoices (PDF + PNG + ground truth).

The dataset is intentionally synthetic. It contains clean and anomalous invoices
for extraction, validation, human-review, and evaluation work.
"""
from __future__ import annotations

import csv
import json
import random
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
INVOICES = DATA / "invoices"
PREVIEWS = DATA / "previews"
GROUND_TRUTH = DATA / "ground_truth"
REFERENCE = DATA / "reference"


@dataclass(frozen=True)
class Supplier:
    key: str
    vendor_id: str | None
    name: str
    address: str
    country: str
    vat_id: str
    currency: str
    tax_rate: Decimal


@dataclass(frozen=True)
class PurchaseOrder:
    po_number: str
    supplier: str
    currency: str
    authorized_amount: Decimal


@dataclass(frozen=True)
class ProcessedInvoice:
    invoice_number: str
    vendor_name: str
    invoice_date: str
    total: Decimal
    status: str


@dataclass
class Invoice:
    invoice_number: str
    vendor: Supplier
    customer_name: str
    invoice_date: date
    due_date: date
    currency: str
    po_number: str | None
    line_items: list[tuple[str, Decimal, Decimal, Decimal]]
    subtotal_override: Decimal | None = None
    tax_override: Decimal | None = None
    total_override: Decimal | None = None
    difficulty_tags: list[str] | None = None
    template: str = "classic"
    accent: tuple[int, int, int] = (24, 58, 92)

    def normal_subtotal(self) -> Decimal:
        return sum((qty * unit for _, qty, unit, _ in self.line_items), Decimal("0"))

    def normal_tax(self) -> Decimal:
        return sum((qty * unit * tax for _, qty, unit, tax in self.line_items), Decimal("0"))

    def shown_subtotal(self) -> Decimal:
        return self.subtotal_override if self.subtotal_override is not None else self.normal_subtotal()

    def shown_tax(self) -> Decimal:
        return self.tax_override if self.tax_override is not None else self.normal_tax()

    def shown_total(self) -> Decimal:
        if self.total_override is not None:
            return self.total_override
        return self.shown_subtotal() + self.shown_tax()

    def expected_exceptions(self) -> list[str]:
        codes: list[str] = []
        if not any(s.name == self.vendor.name for s in MASTER_SUPPLIERS):
            codes.append("VENDOR_NOT_IN_MASTER")
        if abs(self.normal_subtotal() - self.shown_subtotal()) > Decimal("0.01"):
            codes.append("AMOUNT_MISMATCH")
        if abs(self.normal_tax() - self.shown_tax()) > Decimal("0.01"):
            codes.append("TAX_MISMATCH")
        if abs(self.shown_subtotal() + self.shown_tax() - self.shown_total()) > Decimal("0.01"):
            codes.append("TOTAL_MISMATCH")
        if self.due_date < self.invoice_date:
            codes.append("INVALID_DATE")
        if self.po_number is None:
            codes.append("MISSING_PO")
        else:
            po = next((p for p in PURCHASE_ORDERS if p.po_number == self.po_number), None)
            if po is None:
                codes.append("PO_NOT_FOUND")
            else:
                if po.supplier != self.vendor.name:
                    codes.append("PO_SUPPLIER_MISMATCH")
                if po.currency != self.currency:
                    codes.append("PO_CURRENCY_MISMATCH")
                if self.shown_total() > po.authorized_amount + Decimal("0.01"):
                    codes.append("EXCEEDS_PO")
        if any(
            p.invoice_number == self.invoice_number and p.vendor_name == self.vendor.name
            for p in PROCESSED_INVOICES
        ):
            codes.append("DUPLICATE_INVOICE")
        return codes


SUPPLIERS: list[Supplier] = [
    Supplier("northbridge", "V-001", "Northbridge Office Supplies Ltd", "18 Copper Street, Manchester M1 2AB, United Kingdom", "GB", "GB123456789", "GBP", Decimal("0.20")),
    Supplier("brightwell", "V-002", "Brightwell Consulting GmbH", "Friedrichstrasse 88, 10117 Berlin, Germany", "DE", "DE987654321", "EUR", Decimal("0.19")),
    Supplier("maison", "V-003", "Maison Lumiere SAS", "24 Rue de Rivoli, 75004 Paris, France", "FR", "FR12345678901", "EUR", Decimal("0.20")),
    Supplier("castlegate", "V-004", "Castlegate IT Services Ltd", "7 Queen Street, Edinburgh EH2 1JE, United Kingdom", "GB", "GB555444333", "GBP", Decimal("0.20")),
    Supplier("horizon", "V-005", "Horizon Cloud Services Inc", "500 Market Street, San Francisco, CA 94105, USA", "US", "US-EIN-12-3456789", "USD", Decimal("0.00")),
    Supplier("greenline", "V-006", "Greenline Packaging BV", "Havenstraat 12, 3011 Rotterdam, Netherlands", "NL", "NL123456789B01", "EUR", Decimal("0.21")),
    Supplier("terra", None, "Terra Ingredients Ltd", "9 Mill Lane, Leeds LS1 4AB, United Kingdom", "GB", "GB777888999", "GBP", Decimal("0.20")),
]
SUPPLIERS_BY_KEY = {s.key: s for s in SUPPLIERS}
MASTER_SUPPLIERS = [s for s in SUPPLIERS if s.vendor_id is not None]

PURCHASE_ORDERS: list[PurchaseOrder] = [
    PurchaseOrder("PO-2026-001", "Northbridge Office Supplies Ltd", "GBP", Decimal("5000.00")),
    PurchaseOrder("PO-2026-002", "Brightwell Consulting GmbH", "EUR", Decimal("8000.00")),
    PurchaseOrder("PO-2026-003", "Maison Lumiere SAS", "EUR", Decimal("3000.00")),
    PurchaseOrder("PO-2026-004", "Castlegate IT Services Ltd", "GBP", Decimal("12000.00")),
    PurchaseOrder("PO-2026-005", "Horizon Cloud Services Inc", "USD", Decimal("6000.00")),
    PurchaseOrder("PO-2026-006", "Greenline Packaging BV", "EUR", Decimal("4000.00")),
    PurchaseOrder("PO-2026-007", "Northbridge Office Supplies Ltd", "GBP", Decimal("800.00")),
    PurchaseOrder("PO-2026-008", "Brightwell Consulting GmbH", "EUR", Decimal("2500.00")),
    PurchaseOrder("PO-2026-009", "Castlegate IT Services Ltd", "GBP", Decimal("1800.00")),
    PurchaseOrder("PO-2026-010", "Terra Ingredients Ltd", "GBP", Decimal("2200.00")),
]

PROCESSED_INVOICES: list[ProcessedInvoice] = [
    ProcessedInvoice("INV-2026-0001", "Northbridge Office Supplies Ltd", "2026-10-01", Decimal("1200.00"), "approved"),
    ProcessedInvoice("INV-2026-0002", "Brightwell Consulting GmbH", "2026-10-15", Decimal("3200.00"), "paid"),
    ProcessedInvoice("INV-2026-0003", "Maison Lumiere SAS", "2026-11-02", Decimal("864.00"), "exported"),
]


def d(item: tuple[str, str, str, str]) -> tuple[str, Decimal, Decimal, Decimal]:
    return item[0], Decimal(item[1]), Decimal(item[2]), Decimal(item[3])


def build_invoices() -> list[Invoice]:
    nb = SUPPLIERS_BY_KEY["northbridge"]
    bw = SUPPLIERS_BY_KEY["brightwell"]
    ml = SUPPLIERS_BY_KEY["maison"]
    cg = SUPPLIERS_BY_KEY["castlegate"]
    hz = SUPPLIERS_BY_KEY["horizon"]
    gl = SUPPLIERS_BY_KEY["greenline"]
    tr = SUPPLIERS_BY_KEY["terra"]

    invoices: list[Invoice] = [
        Invoice("INV-2026-0101", nb, "Meridian Retail Ltd", date(2026, 11, 18), date(2026, 12, 18), "GBP", "PO-2026-001",
                [d(("Ergonomic office chair", "2", "210.00", "0.20")), d(("Height-adjustable desk", "1", "540.00", "0.20")), d(("Monitor arm", "2", "45.00", "0.20"))],
                difficulty_tags=["clean"], template="classic", accent=(24, 58, 92)),
        Invoice("INV-2026-0102", bw, "Harbour & Finch Ltd", date(2026, 11, 20), date(2026, 12, 20), "EUR", "PO-2026-002",
                [d(("AI workflow discovery workshop", "2", "1800.00", "0.19")), d(("Implementation support", "4", "650.00", "0.19"))],
                difficulty_tags=["clean"], template="modern", accent=(22, 101, 52)),
        Invoice("INV-2026-0103", ml, "Pinecrest Analytics Ltd", date(2026, 11, 24), date(2026, 12, 24), "EUR", "PO-2026-003",
                [d(("Brand strategy workshop", "1", "1200.00", "0.20")), d(("Campaign copywriting", "2", "450.00", "0.20"))],
                difficulty_tags=["clean"], template="minimal", accent=(94, 36, 63)),
        Invoice("INV-2026-0104", cg, "Blue Oak Foods Ltd", date(2026, 11, 26), date(2026, 12, 26), "GBP", "PO-2026-004",
                [d(("Managed IT support - November", "1", "2400.00", "0.20")), d(("Cloud backup", "1", "300.00", "0.20"))],
                difficulty_tags=["clean"], template="classic", accent=(24, 58, 92)),
        Invoice("INV-2026-0105", hz, "Northline Logistics Ltd", date(2026, 11, 28), date(2026, 12, 28), "USD", "PO-2026-005",
                [d(("Cloud platform credits - November", "1", "2200.00", "0.00")), d(("Premium support", "1", "500.00", "0.00"))],
                difficulty_tags=["clean"], template="modern", accent=(70, 50, 120)),
        Invoice("INV-2026-0106", gl, "Fulton & Reed Ltd", date(2026, 11, 30), date(2026, 12, 30), "EUR", "PO-2026-006",
                [d(("Recycled shipping cartons", "500", "0.85", "0.21")), d(("Biodegradable packing tape", "200", "0.12", "0.21"))],
                difficulty_tags=["clean"], template="classic", accent=(33, 91, 70)),
        Invoice("INV-2026-0107", nb, "Meridian Retail Ltd", date(2026, 12, 1), date(2026, 12, 31), "GBP", None,
                [d(("Copier paper A4", "20", "6.50", "0.20")), d(("Toner cartridge", "4", "62.00", "0.20"))],
                difficulty_tags=["missing_po"], template="minimal", accent=(33, 91, 70)),
        Invoice("INV-2026-0002", bw, "Harbour & Finch Ltd", date(2026, 12, 2), date(2027, 1, 2), "EUR", "PO-2026-002",
                [d(("AI workflow discovery workshop", "2", "1600.00", "0.19"))],
                difficulty_tags=["duplicate_invoice"], template="modern", accent=(22, 101, 52)),
        Invoice("INV-2026-0109", tr, "Pinecrest Analytics Ltd", date(2026, 12, 3), date(2027, 1, 3), "GBP", "PO-2026-010",
                [d(("Organic oat flour", "200", "2.50", "0.20")), d(("Sea salt", "50", "1.20", "0.20"))],
                difficulty_tags=["unknown_vendor"], template="classic", accent=(100, 70, 20)),
        Invoice("INV-2026-0110", nb, "Fulton & Reed Ltd", date(2026, 12, 4), date(2027, 1, 4), "GBP", "PO-2026-001",
                [d(("Ergonomic office chair", "2", "180.00", "0.20")), d(("Height-adjustable desk", "1", "420.00", "0.20"))],
                subtotal_override=Decimal("800.00"), tax_override=Decimal("156.00"), total_override=Decimal("956.00"),
                difficulty_tags=["amount_mismatch"], template="minimal", accent=(94, 36, 63)),
        Invoice("INV-2026-0111", bw, "Blue Oak Foods Ltd", date(2026, 12, 5), date(2027, 1, 5), "EUR", "PO-2026-008",
                [d(("Process automation review", "1", "1500.00", "0.19")), d(("Team enablement session", "2", "300.00", "0.19"))],
                subtotal_override=Decimal("2100.00"), tax_override=Decimal("380.00"), total_override=Decimal("2480.00"),
                difficulty_tags=["tax_mismatch"], template="classic", accent=(22, 101, 52)),
        Invoice("INV-2026-0112", ml, "Northline Logistics Ltd", date(2026, 12, 6), date(2027, 1, 6), "EUR", "PO-2026-003",
                [d(("Interior styling consultation", "1", "1000.00", "0.20")), d(("Furniture sourcing", "1", "500.00", "0.20"))],
                subtotal_override=Decimal("1500.00"), tax_override=Decimal("300.00"), total_override=Decimal("1850.00"),
                difficulty_tags=["total_mismatch"], template="modern", accent=(94, 36, 63)),
        Invoice("INV-2026-0113", cg, "Meridian Retail Ltd", date(2026, 12, 7), date(2027, 1, 7), "GBP", "PO-2026-009",
                [d(("Server migration", "1", "1600.00", "0.20")), d(("After-hours support", "1", "400.00", "0.20"))],
                difficulty_tags=["exceeds_po"], template="classic", accent=(24, 58, 92)),
        Invoice("INV-2026-0114", gl, "Harbour & Finch Ltd", date(2026, 12, 8), date(2027, 1, 8), "EUR", "PO-2026-999",
                [d(("Compostable mailers", "400", "0.40", "0.21")), d(("Recycled tape", "100", "0.40", "0.21"))],
                difficulty_tags=["po_not_found"], template="minimal", accent=(33, 91, 70)),
        Invoice("INV-2026-0115", nb, "Pinecrest Analytics Ltd", date(2026, 12, 9), date(2027, 1, 9), "GBP", "PO-2026-002",
                [d(("Mobile pedestal cabinet", "2", "200.00", "0.20")), d(("Desk lamp", "1", "100.00", "0.20"))],
                difficulty_tags=["po_supplier_mismatch", "po_currency_mismatch"], template="classic", accent=(24, 58, 92)),
        Invoice("INV-2026-0116", bw, "Blue Oak Foods Ltd", date(2026, 12, 10), date(2027, 1, 10), "GBP", "PO-2026-002",
                [d(("Data strategy advisory", "2", "500.00", "0.20")), d(("Follow-up review", "1", "200.00", "0.20"))],
                difficulty_tags=["po_currency_mismatch"], template="modern", accent=(22, 101, 52)),
        Invoice("INV-2026-0117", gl, "Fulton & Reed Ltd", date(2026, 12, 20), date(2026, 12, 1), "EUR", "PO-2026-006",
                [d(("Kraft paper bags", "300", "0.30", "0.21")), d(("Twine rolls", "20", "0.85", "0.21"))],
                difficulty_tags=["invalid_date"], template="classic", accent=(33, 91, 70)),
        Invoice("INV-2026-0118", nb, "Northline Logistics Ltd", date(2026, 12, 12), date(2027, 1, 12), "GBP", "PO-2026-007",
                [d(("Conference display stand", "2", "180.00", "0.20")), d(("Brochure printing", "100", "1.50", "0.20"))],
                difficulty_tags=["clean"], template="minimal", accent=(100, 70, 20)),
        Invoice("INV-2026-0119", cg, "Meridian Retail Ltd", date(2026, 12, 13), date(2027, 1, 13), "GBP", "PO-2026-004",
                [d(("Cybersecurity review", "1", "950.00", "0.20")), d(("Endpoint licences", "10", "55.00", "0.20"))],
                difficulty_tags=["clean"], template="classic", accent=(24, 58, 92)),
        Invoice("INV-2026-0120", hz, "Harbour & Finch Ltd", date(2026, 12, 14), date(2027, 1, 14), "USD", "PO-2026-005",
                [d(("Data warehouse storage", "10", "120.00", "0.00")), d(("Query compute", "1", "800.00", "0.00"))],
                difficulty_tags=["clean", "low_quality_scan"], template="modern", accent=(70, 50, 120)),
    ]
    return invoices


def find_font(bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for candidate in candidates:
        path = Path(candidate)
        if path.exists():
            return ImageFont.truetype(str(path), size=1)
    return ImageFont.load_default()


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    base = find_font(bold)
    try:
        return base.font_variant(size=size)
    except Exception:
        return ImageFont.truetype(base.path, size=size) if hasattr(base, "path") else base


def money(value: Decimal, currency: str) -> str:
    symbol = {"GBP": "£", "EUR": "€", "USD": "$"}[currency]
    return f"{symbol}{value:,.2f}"


def fmt_date(value: date) -> str:
    return value.strftime("%d %B %Y")


def wrap(text: str, width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current: list[str] = []
    for word in words:
        candidate = " ".join(current + [word])
        if len(candidate) <= width or not current:
            current.append(word)
        else:
            lines.append(" ".join(current))
            current = [word]
    if current:
        lines.append(" ".join(current))
    return lines


def render_invoice(invoice: Invoice) -> Image.Image:
    width, height = 1240, 1754
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    accent = invoice.accent
    light = tuple(min(255, int(c + (255 - c) * 0.82)) for c in accent)
    dark = (22, 28, 38)
    muted = (86, 96, 110)

    if invoice.template == "modern":
        draw.rectangle((0, 0, 120, height), fill=accent)
        draw.rectangle((120, 0, width, 260), fill=light)
        header_color = accent
    elif invoice.template == "minimal":
        draw.rectangle((0, 0, width, 12), fill=accent)
        header_color = accent
    else:
        draw.rectangle((0, 0, width, 260), fill=accent)
        header_color = "white"

    if invoice.template == "modern":
        title_color = accent
        vendor_color = dark
    elif invoice.template == "classic":
        title_color = "white"
        vendor_color = "white"
    else:
        title_color = accent
        vendor_color = dark

    # Logo mark
    mark_x, mark_y, mark_size = 90, 80, 78
    if invoice.template == "modern":
        mark_x = 160
    draw.rounded_rectangle((mark_x, mark_y, mark_x + mark_size, mark_y + mark_size), radius=14, fill=title_color)
    initials = "".join(word[0] for word in invoice.vendor.name.split()[:2]).upper()
    draw.text((mark_x + mark_size / 2, mark_y + mark_size / 2), initials, font=font(32, True), fill=accent if title_color == "white" else "white", anchor="mm")

    text_x = mark_x + mark_size + 24
    vendor_text_color = vendor_color if invoice.template != "classic" else "white"
    draw.text((text_x, 74), invoice.vendor.name, font=font(38, True), fill=vendor_text_color)
    draw.text((text_x, 132), invoice.vendor.address, font=font(19), fill=vendor_text_color)
    draw.text((text_x, 168), f"VAT: {invoice.vendor.vat_id}  ·  {invoice.vendor.country}", font=font(19), fill=vendor_text_color)

    draw.text((width - 90, 86), "INVOICE", font=font(48, True), fill=title_color, anchor="ra")
    draw.text((width - 90, 162), f"Invoice no. {invoice.invoice_number}", font=font(22, True), fill=title_color, anchor="ra")
    draw.text((width - 90, 200), f"Issued {fmt_date(invoice.invoice_date)}", font=font(20), fill=title_color, anchor="ra")

    y = 310
    meta_left = 90 if invoice.template != "modern" else 170
    meta_right = width - 90

    # Meta boxes
    draw.text((meta_left, y), "BILL TO", font=font(18, True), fill=muted)
    draw.text((meta_left, y + 32), invoice.customer_name, font=font(26, True), fill=dark)
    draw.text((meta_left, y + 78), "Customer address on file", font=font(18), fill=muted)

    draw.text((meta_right, y), "PAYMENT DETAILS", font=font(18, True), fill=muted, anchor="ra")
    draw.text((meta_right, y + 32), f"Due date: {fmt_date(invoice.due_date)}", font=font(20), fill=dark, anchor="ra")
    po_text = invoice.po_number if invoice.po_number is not None else "—"
    draw.text((meta_right, y + 66), f"PO number: {po_text}", font=font(20), fill=dark, anchor="ra")
    draw.text((meta_right, y + 100), f"Currency: {invoice.currency}", font=font(20), fill=dark, anchor="ra")

    # Line item table
    table_top = 500
    col_desc = meta_left
    col_qty = 725
    col_unit = 875
    col_tax = 1005
    col_amount = width - 90
    draw.rectangle((meta_left, table_top - 44, width - 90, table_top), fill=accent)
    header_fill = "white"
    headers = [("DESCRIPTION", col_desc), ("QTY", col_qty), ("UNIT", col_unit), ("TAX", col_tax), ("AMOUNT", col_amount)]
    for label, x in headers:
        anchor = "ra" if label in {"QTY", "UNIT", "TAX", "AMOUNT"} else "la"
        draw.text((x, table_top - 30), label, font=font(16, True), fill=header_fill, anchor=anchor)

    row_y = table_top + 20
    for desc, qty, unit, tax_rate in invoice.line_items:
        lines = wrap(desc, 48)
        for i, line in enumerate(lines):
            draw.text((col_desc, row_y + i * 24), line, font=font(20), fill=dark)
        amount = qty * unit
        draw.text((col_qty, row_y), format(qty, "f"), font=font(20), fill=dark, anchor="ra")
        draw.text((col_unit, row_y), money(unit, invoice.currency), font=font(20), fill=dark, anchor="ra")
        draw.text((col_tax, row_y), f"{int((tax_rate * 100).to_integral_value())}%", font=font(20), fill=dark, anchor="ra")
        draw.text((col_amount, row_y), money(amount, invoice.currency), font=font(20, True), fill=dark, anchor="ra")
        row_y += max(54, 24 * len(lines) + 22)
        draw.line((meta_left, row_y - 12, width - 90, row_y - 12), fill=(222, 226, 232), width=1)

    # Totals
    totals_y = max(row_y + 40, 900)
    label_x = col_amount - 290
    value_x = col_amount
    for label, value, is_total in [
        ("Subtotal", invoice.shown_subtotal(), False),
        ("Tax", invoice.shown_tax(), False),
        ("TOTAL", invoice.shown_total(), True),
    ]:
        if is_total:
            draw.line((label_x, totals_y - 10, value_x, totals_y - 10), fill=accent, width=2)
            draw.text((label_x, totals_y + 8), label, font=font(24, True), fill=accent)
            draw.text((value_x, totals_y + 8), money(value, invoice.currency), font=font(28, True), fill=accent, anchor="ra")
            totals_y += 64
        else:
            draw.text((label_x, totals_y + 8), label, font=font(20), fill=dark)
            draw.text((value_x, totals_y + 8), money(value, invoice.currency), font=font(20), fill=dark, anchor="ra")
            totals_y += 38

    # Notes / footer
    footer_y = max(totals_y + 80, 1320)
    draw.line((meta_left, footer_y - 24, width - 90, footer_y - 24), fill=(222, 226, 232), width=1)
    draw.text((meta_left, footer_y), "Payment terms: Net 30. Please quote the invoice number with your payment.", font=font(18), fill=muted)
    draw.text((meta_left, footer_y + 34), "Questions? finance@" + invoice.vendor.name.lower().replace(" ", "").replace(".", "")[:24] + ".example", font=font(17), fill=muted)
    draw.text((meta_left, height - 74), "Synthetic invoice generated for the Invoice Intake Agent portfolio.", font=font(15), fill=(150, 158, 170))

    if "low_quality_scan" in (invoice.difficulty_tags or []):
        img = img.rotate(-0.7, expand=True, fillcolor="white")
        img = img.filter(ImageFilter.GaussianBlur(0.55))
        # Slightly reduce contrast to mimic a low-quality scan.
        img = Image.blend(img, Image.new("RGB", img.size, "white"), 0.06)
    return img


def write_reference() -> None:
    REFERENCE.mkdir(parents=True, exist_ok=True)
    (REFERENCE / "suppliers.json").write_text(
        json.dumps(
            [
                {"vendor_id": s.vendor_id, "name": s.name, "vat_id": s.vat_id, "country": s.country}
                for s in MASTER_SUPPLIERS
            ],
            indent=2,
        ),
        encoding="utf-8",
    )
    (REFERENCE / "purchase_orders.json").write_text(
        json.dumps(
            [
                {"po_number": p.po_number, "supplier_name": p.supplier, "currency": p.currency, "authorized_amount": str(p.authorized_amount)}
                for p in PURCHASE_ORDERS
            ],
            indent=2,
        ),
        encoding="utf-8",
    )
    (REFERENCE / "processed_invoices.json").write_text(
        json.dumps(
            [
                {"invoice_number": p.invoice_number, "vendor_name": p.vendor_name, "invoice_date": p.invoice_date, "total": str(p.total), "status": p.status}
                for p in PROCESSED_INVOICES
            ],
            indent=2,
        ),
        encoding="utf-8",
    )


def main() -> None:
    for directory in (INVOICES, PREVIEWS, GROUND_TRUTH, REFERENCE, DATA / "uploads"):
        directory.mkdir(parents=True, exist_ok=True)
    # Regeneration is deterministic; clear only generated invoice artifacts.
    for directory in (INVOICES, PREVIEWS, GROUND_TRUTH):
        for existing in directory.glob("*"):
            if existing.is_file():
                existing.unlink()
    write_reference()
    invoices = build_invoices()
    manifest_rows: list[dict[str, str]] = []
    for invoice in invoices:
        image = render_invoice(invoice)
        pdf_path = INVOICES / f"{invoice.invoice_number}.pdf"
        png_path = PREVIEWS / f"{invoice.invoice_number}.png"
        image.save(png_path, "PNG")
        image.save(pdf_path, "PDF", resolution=150.0)
        expected = {
            "invoice_id": invoice.invoice_number,
            "file": f"invoices/{invoice.invoice_number}.pdf",
            "expected": {
                "invoice_number": invoice.invoice_number,
                "vendor_name": invoice.vendor.name,
                "vendor_address": invoice.vendor.address,
                "customer_name": invoice.customer_name,
                "invoice_date": invoice.invoice_date.isoformat(),
                "due_date": invoice.due_date.isoformat(),
                "currency": invoice.currency,
                "po_number": invoice.po_number,
                "line_items": [
                    {"description": desc, "quantity": str(qty), "unit_price": str(unit), "tax_rate": str(tax)}
                    for desc, qty, unit, tax in invoice.line_items
                ],
                "subtotal": str(invoice.shown_subtotal()),
                "tax_amount": str(invoice.shown_tax()),
                "total": str(invoice.shown_total()),
            },
            "expected_exceptions": invoice.expected_exceptions(),
            "difficulty_tags": invoice.difficulty_tags or ["clean"],
        }
        (GROUND_TRUTH / f"{invoice.invoice_number}.json").write_text(json.dumps(expected, indent=2), encoding="utf-8")
        manifest_rows.append(
            {
                "invoice_id": invoice.invoice_number,
                "file": f"invoices/{invoice.invoice_number}.pdf",
                "vendor_name": invoice.vendor.name,
                "currency": invoice.currency,
                "total": str(invoice.shown_total()),
                "po_number": invoice.po_number or "",
                "expected_exceptions": "|".join(invoice.expected_exceptions()),
                "difficulty_tags": "|".join(invoice.difficulty_tags or ["clean"]),
            }
        )
    with (DATA / "manifest.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(manifest_rows[0].keys()))
        writer.writeheader()
        writer.writerows(manifest_rows)
    print(f"Generated {len(invoices)} invoices in {INVOICES}")
    print(f"Ground truth: {len(manifest_rows)} files in {GROUND_TRUTH}")
    print("Exception mix:")
    from collections import Counter

    counter = Counter(code for row in manifest_rows for code in row["expected_exceptions"].split("|") if code)
    for code, count in sorted(counter.items()):
        print(f"  {code}: {count}")


if __name__ == "__main__":
    random.seed(20261229)
    main()
