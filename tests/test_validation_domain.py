from decimal import Decimal

import pytest
from finguard.validation.domain import Tolerance, validate_invoice

GSTIN = "27ABCDE1234F1Z5"
VENDOR = {"name": "Acme Supplies", "gstin": GSTIN}
BASE = {
    "document_type": "invoice",
    "document_number": "INV-1",
    "document_date": "2026-01-01",
    "vendor_name": "Acme Supplies",
    "vendor_gstin": GSTIN,
    "currency": "INR",
    "subtotal": "100.00",
    "tax_amount": "18.00",
    "total_amount": "118.00",
}
TOLERANCE = Tolerance(Decimal("0.01"), Decimal("0"))


def test_valid_invoice_passes_and_rounding_boundary_is_inclusive() -> None:
    result = validate_invoice(
        {**BASE, "total_amount": "118.01"}, vendor=VENDOR, duplicate=False, tolerance=TOLERANCE
    )
    assert result.status == "passed"


def test_total_outside_tolerance_fails_with_explanation() -> None:
    result = validate_invoice(
        {**BASE, "total_amount": "118.02"}, vendor=VENDOR, duplicate=False, tolerance=TOLERANCE
    )
    finding = next(item for item in result.findings if item.code == "TOTAL_MISMATCH")
    assert result.status == "failed"
    assert finding.evidence == {
        "subtotal": "100.00",
        "tax": "18.00",
        "expected": "118.00",
        "observed": "118.02",
        "delta": "0.02",
        "tolerance": "0.01",
    }


@pytest.mark.parametrize(
    ("components", "expected"),
    [
        ({"cgst_amount": "9.00", "sgst_amount": "9.00"}, "passed"),
        ({"igst_amount": "18.00"}, "passed"),
        ({"igst_amount": "17.00", "cess_amount": "1.00"}, "passed"),
    ],
)
def test_gst_components(components: dict[str, str], expected: str) -> None:
    result = validate_invoice(
        {**BASE, "tax_amount": "18.00", **components},
        vendor=VENDOR,
        duplicate=False,
        tolerance=TOLERANCE,
    )
    assert result.status == expected


def test_gst_split_mismatch_duplicate_and_bad_gstin_are_findings() -> None:
    data = {**BASE, "vendor_gstin": "invalid", "cgst_amount": "18.00"}
    result = validate_invoice(data, vendor=VENDOR, duplicate=True, tolerance=TOLERANCE)
    codes = {finding.code for finding in result.findings}
    assert {
        "GSTIN_FORMAT_INVALID",
        "GST_SPLIT_INCOMPLETE",
        "DUPLICATE_INVOICE",
        "VENDOR_GSTIN_MISMATCH",
    } <= codes


def test_po_and_missing_required_field_are_handled() -> None:
    assert (
        validate_invoice(
            {"document_type": "purchase_order"}, vendor=None, duplicate=False, tolerance=TOLERANCE
        ).status
        == "not_applicable"
    )
    result = validate_invoice(
        {**BASE, "document_number": None}, vendor=VENDOR, duplicate=False, tolerance=TOLERANCE
    )
    assert any(
        f.code == "REQUIRED_FIELD_MISSING" and f.field == "document_number" for f in result.findings
    )
