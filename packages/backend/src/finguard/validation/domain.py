"""Provider-independent deterministic invoice validation rules."""

import re
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from typing import Literal

GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]Z[A-Z0-9]$", re.IGNORECASE)


@dataclass(frozen=True)
class Tolerance:
    absolute: Decimal = Decimal("0.01")
    percentage: Decimal = Decimal("0")

    def limit(self, base: Decimal) -> Decimal:
        return max(self.absolute, abs(base) * self.percentage)


@dataclass(frozen=True)
class Finding:
    code: str
    severity: Literal["error", "warning", "info"]
    field: str | None
    message: str
    evidence: dict[str, str | None]


@dataclass(frozen=True)
class Outcome:
    status: Literal["passed", "review", "failed", "not_applicable"]
    findings: tuple[Finding, ...]


def _amount(data: dict[str, object], field: str, findings: list[Finding]) -> Decimal | None:
    value = data.get(field)
    if value is None or value == "":
        return None
    try:
        amount = Decimal(str(value).replace(",", "").replace("₹", "").replace("INR", "").strip())
    except (InvalidOperation, ValueError):
        amount = Decimal("NaN")
    if not amount.is_finite() or amount < 0:
        findings.append(
            Finding(
                "INVALID_AMOUNT",
                "error",
                field,
                "Amount must be a finite non-negative number.",
                {"value": str(value)},
            )
        )
        return None
    return amount


def validate_invoice(
    data: dict[str, object],
    *,
    vendor: dict[str, str | None] | None,
    duplicate: bool,
    tolerance: Tolerance,
) -> Outcome:
    findings: list[Finding] = []
    kind = str(data.get("document_type") or "").casefold()
    if kind in {"purchase_order", "goods_receipt"}:
        return Outcome(
            "not_applicable",
            (
                Finding(
                    "DOCUMENT_NOT_INVOICE",
                    "info",
                    "document_type",
                    "M7 invoice checks do not apply to this document type.",
                    {"document_type": kind},
                ),
            ),
        )
    if kind != "invoice":
        findings.append(
            Finding(
                "DOCUMENT_TYPE_UNKNOWN",
                "error",
                "document_type",
                "Document type is missing or is not an invoice.",
                {"document_type": kind or None},
            )
        )

    for field in (
        "document_number",
        "document_date",
        "vendor_name",
        "vendor_gstin",
        "currency",
        "subtotal",
        "total_amount",
    ):
        if data.get(field) is None or str(data.get(field)).strip() == "":
            findings.append(
                Finding(
                    "REQUIRED_FIELD_MISSING",
                    "error",
                    field,
                    f"Required invoice field {field} is missing.",
                    {"value": None},
                )
            )
    gstin = str(data.get("vendor_gstin") or "").strip().upper()
    if gstin and not GSTIN_RE.fullmatch(gstin):
        findings.append(
            Finding(
                "GSTIN_FORMAT_INVALID",
                "error",
                "vendor_gstin",
                "GSTIN structure is invalid; registration status is not checked.",
                {"value": gstin},
            )
        )
    if data.get("currency") and str(data["currency"]).upper() != "INR":
        findings.append(
            Finding(
                "CURRENCY_UNSUPPORTED",
                "error",
                "currency",
                "M7 validation supports INR invoices only.",
                {"value": str(data["currency"])},
            )
        )
    if vendor is None:
        findings.append(
            Finding(
                "VENDOR_NOT_FOUND",
                "error",
                "vendor_gstin",
                "No tenant vendor matches the invoice vendor.",
                {"gstin": gstin or None},
            )
        )
    elif vendor_gstin := vendor.get("gstin"):
        if gstin and vendor_gstin.upper() != gstin:
            findings.append(
                Finding(
                    "VENDOR_GSTIN_MISMATCH",
                    "error",
                    "vendor_gstin",
                    "Invoice GSTIN does not match the case vendor.",
                    {"expected": vendor_gstin, "observed": gstin},
                )
            )
    vendor_name = vendor.get("name") if vendor is not None else None
    if vendor_name:
        if (
            data.get("vendor_name")
            and vendor_name.strip().casefold() != str(data["vendor_name"]).strip().casefold()
        ):
            findings.append(
                Finding(
                    "VENDOR_NAME_MISMATCH",
                    "warning",
                    "vendor_name",
                    "Invoice vendor name differs from the vendor master.",
                    {"expected": vendor_name, "observed": str(data["vendor_name"])},
                )
            )
    if duplicate:
        findings.append(
            Finding(
                "DUPLICATE_INVOICE",
                "error",
                "document_number",
                "Another tenant invoice has the same vendor GSTIN and invoice number.",
                {"gstin": gstin or None, "document_number": str(data.get("document_number") or "")},
            )
        )

    subtotal = _amount(data, "subtotal", findings)
    total = _amount(data, "total_amount", findings)
    aggregate = _amount(data, "tax_amount", findings)
    components = {
        f: _amount(data, f, findings)
        for f in ("cgst_amount", "sgst_amount", "igst_amount", "cess_amount")
    }
    cgst, sgst, igst, cess = (
        components[f] for f in ("cgst_amount", "sgst_amount", "igst_amount", "cess_amount")
    )
    has_components = any(v is not None for v in components.values())
    if (cgst is None) != (sgst is None) and (cgst is not None or sgst is not None):
        findings.append(
            Finding(
                "GST_SPLIT_INCOMPLETE",
                "error",
                "cgst_amount",
                "CGST and SGST must both be present when either is supplied.",
                {
                    "cgst": str(cgst) if cgst is not None else None,
                    "sgst": str(sgst) if sgst is not None else None,
                },
            )
        )
    if igst is not None and any(v is not None and v != 0 for v in (cgst, sgst)):
        findings.append(
            Finding(
                "GST_COMPONENTS_INCOMPATIBLE",
                "error",
                "igst_amount",
                "IGST cannot be combined with positive CGST or SGST.",
                {"cgst": str(cgst), "sgst": str(sgst), "igst": str(igst)},
            )
        )
    component_sum = sum((v for v in components.values() if v is not None), Decimal("0"))
    tax = component_sum if has_components else aggregate
    limit = tolerance.limit(subtotal or Decimal("0"))
    if has_components and aggregate is not None and abs(component_sum - aggregate) > limit:
        findings.append(
            Finding(
                "TAX_COMPONENTS_MISMATCH",
                "error",
                "tax_amount",
                "Tax total differs from the sum of GST components.",
                {
                    "aggregate": str(aggregate),
                    "components": str(component_sum),
                    "tolerance": str(limit),
                },
            )
        )
    if subtotal is not None and total is not None and tax is not None:
        expected = subtotal + tax
        delta = abs(expected - total)
        limit = tolerance.limit(expected)
        if delta > limit:
            findings.append(
                Finding(
                    "TOTAL_MISMATCH",
                    "error",
                    "total_amount",
                    "Subtotal plus tax differs from invoice total beyond the configured tolerance.",
                    {
                        "subtotal": str(subtotal),
                        "tax": str(tax),
                        "expected": str(expected),
                        "observed": str(total),
                        "delta": str(delta),
                        "tolerance": str(limit),
                    },
                )
            )
    elif subtotal is not None and total is not None and not has_components:
        delta = abs(subtotal - total)
        limit = tolerance.limit(subtotal)
        if delta > limit:
            findings.append(
                Finding(
                    "TAX_AMOUNT_MISSING",
                    "warning",
                    "tax_amount",
                    "Tax is missing; subtotal and total differ.",
                    {"subtotal": str(subtotal), "total": str(total)},
                )
            )

    status: Literal["passed", "review", "failed", "not_applicable"]
    status = (
        "failed"
        if any(f.severity == "error" for f in findings)
        else "review"
        if findings
        else "passed"
    )
    return Outcome(status, tuple(findings))


def outcome_dict(outcome: Outcome) -> dict[str, object]:
    return {"status": outcome.status, "findings": [asdict(item) for item in outcome.findings]}
