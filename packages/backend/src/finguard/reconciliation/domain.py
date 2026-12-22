"""Deterministic invoice-to-purchase-order and receipt reconciliation."""

from dataclasses import asdict, dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Literal


@dataclass(frozen=True)
class Line:
    line_number: int
    description: str
    quantity: Decimal
    unit_price: Decimal
    amount: Decimal
    item_code: str | None = None


@dataclass(frozen=True)
class OrderLine:
    id: str
    line_number: int
    description: str
    quantity: Decimal
    unit_price: Decimal
    amount: Decimal
    item_code: str | None = None


@dataclass(frozen=True)
class ReceiptLine:
    purchase_order_line_id: str
    quantity: Decimal


@dataclass(frozen=True)
class Finding:
    code: str
    severity: Literal["error", "warning", "info"]
    message: str
    evidence: dict[str, str | None]


@dataclass(frozen=True)
class Result:
    status: Literal["matched", "review", "discrepancy", "incomplete"]
    findings: tuple[Finding, ...]


def _matches(invoice: Line, order: OrderLine) -> bool:
    if invoice.item_code and order.item_code:
        return invoice.item_code.strip().casefold() == order.item_code.strip().casefold()

    def normalize(value: str) -> str:
        return " ".join(value.casefold().replace("×", "x").split())

    return normalize(invoice.description) == normalize(order.description)


def reconcile(
    invoice_lines: list[Line],
    order_lines: list[OrderLine],
    receipt_lines: list[ReceiptLine],
    *,
    has_goods_receipts: bool,
    purchase_order_found: bool = True,
    absolute_tolerance: Decimal,
    percentage_tolerance: Decimal,
) -> Result:
    findings: list[Finding] = []
    if not purchase_order_found:
        findings.append(
            Finding(
                "PO_MISSING",
                "warning",
                "No matching purchase order was found; reconciliation is incomplete.",
                {},
            )
        )
        return Result("incomplete", tuple(findings))
    if not invoice_lines:
        findings.append(
            Finding(
                "INVOICE_LINES_MISSING",
                "warning",
                "Invoice line details are required for quantity and price comparison.",
                {},
            )
        )
    if not order_lines:
        findings.append(
            Finding("PO_LINES_MISSING", "error", "The linked purchase order has no line items.", {})
        )
    if not has_goods_receipts:
        findings.append(
            Finding(
                "GRN_MISSING",
                "warning",
                "No GRN is recorded; this is incomplete evidence, not proof of non-delivery.",
                {},
            )
        )

    receipt_totals: dict[str, Decimal] = {}
    for receipt in receipt_lines:
        receipt_totals[receipt.purchase_order_line_id] = (
            receipt_totals.get(receipt.purchase_order_line_id, Decimal("0")) + receipt.quantity
        )

    remaining = list(order_lines)
    for invoice in invoice_lines:
        candidates = [line for line in remaining if _matches(invoice, line)]
        if not candidates:
            findings.append(
                Finding(
                    "INVOICE_ITEM_NOT_IN_PO",
                    "error",
                    "Invoice item does not match any remaining PO line.",
                    {
                        "line_number": str(invoice.line_number),
                        "description": invoice.description,
                        "item_code": invoice.item_code,
                    },
                )
            )
            continue
        if len(candidates) > 1:
            findings.append(
                Finding(
                    "PO_ITEM_MATCH_AMBIGUOUS",
                    "warning",
                    "Invoice item matches multiple PO lines; add an item code to disambiguate.",
                    {"line_number": str(invoice.line_number), "description": invoice.description},
                )
            )
            continue
        order = candidates[0]
        remaining.remove(order)
        if invoice.quantity > order.quantity:
            findings.append(
                Finding(
                    "QUANTITY_EXCEEDS_PO",
                    "error",
                    "Invoice quantity exceeds the ordered quantity.",
                    {
                        "line_number": str(invoice.line_number),
                        "ordered": str(order.quantity),
                        "invoiced": str(invoice.quantity),
                    },
                )
            )
        elif invoice.quantity < order.quantity:
            findings.append(
                Finding(
                    "QUANTITY_BELOW_PO",
                    "info",
                    "Invoice bills less quantity than ordered; partial billing can be valid.",
                    {
                        "line_number": str(invoice.line_number),
                        "ordered": str(order.quantity),
                        "invoiced": str(invoice.quantity),
                    },
                )
            )
        price_delta = abs(invoice.unit_price - order.unit_price)
        price_limit = max(absolute_tolerance, abs(order.unit_price) * percentage_tolerance)
        if price_delta > price_limit:
            findings.append(
                Finding(
                    "UNIT_PRICE_MISMATCH",
                    "error",
                    "Invoice unit price differs from the purchase order beyond tolerance.",
                    {
                        "line_number": str(invoice.line_number),
                        "po_unit_price": str(order.unit_price),
                        "invoice_unit_price": str(invoice.unit_price),
                        "delta": str(price_delta),
                        "tolerance": str(price_limit),
                    },
                )
            )
        expected = (invoice.quantity * order.unit_price).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        limit = max(absolute_tolerance, abs(expected) * percentage_tolerance)
        delta = abs(invoice.amount - expected)
        if delta > limit:
            findings.append(
                Finding(
                    "LINE_AMOUNT_MISMATCH",
                    "error",
                    "Invoice line amount differs from quantity times PO price beyond tolerance.",
                    {
                        "line_number": str(invoice.line_number),
                        "expected": str(expected),
                        "observed": str(invoice.amount),
                        "delta": str(delta),
                        "tolerance": str(limit),
                    },
                )
            )
        received = receipt_totals.get(order.id, Decimal("0"))
        if has_goods_receipts and invoice.quantity > received:
            findings.append(
                Finding(
                    "INVOICE_EXCEEDS_RECEIPT",
                    "warning",
                    "Invoiced quantity exceeds recorded receipts; evidence may be partial.",
                    {
                        "line_number": str(invoice.line_number),
                        "received": str(received),
                        "invoiced": str(invoice.quantity),
                    },
                )
            )

    for order in order_lines:
        if has_goods_receipts:
            received = receipt_totals.get(order.id, Decimal("0"))
            if received < order.quantity:
                findings.append(
                    Finding(
                        "PARTIAL_RECEIPT",
                        "warning",
                        "Recorded receipts cover only part of the PO quantity.",
                        {
                            "po_line_id": order.id,
                            "ordered": str(order.quantity),
                            "received": str(received),
                            "outstanding": str(order.quantity - received),
                        },
                    )
                )
            elif received > order.quantity:
                findings.append(
                    Finding(
                        "RECEIPT_EXCEEDS_PO",
                        "error",
                        "Recorded receipt quantity exceeds the PO quantity.",
                        {
                            "po_line_id": order.id,
                            "ordered": str(order.quantity),
                            "received": str(received),
                        },
                    )
                )

    if any(item.severity == "error" for item in findings):
        status: Literal["matched", "review", "discrepancy", "incomplete"] = "discrepancy"
    elif any(
        item.code in {"GRN_MISSING", "INVOICE_LINES_MISSING", "PO_LINES_MISSING"}
        for item in findings
    ):
        status = "incomplete"
    elif findings:
        status = "review"
    else:
        status = "matched"
    return Result(status, tuple(findings))


def parse_line(value: dict[str, object]) -> Line:
    def decimal_field(name: str) -> Decimal:
        try:
            amount = Decimal(str(value[name]))
        except (InvalidOperation, KeyError, ValueError) as exc:
            raise ValueError(f"Invalid {name}") from exc
        if not amount.is_finite() or amount < 0:
            raise ValueError(f"Invalid {name}")
        return amount

    description = str(value.get("description", "")).strip()
    if not description:
        raise ValueError("Invalid description")
    quantity = decimal_field("quantity")
    if quantity <= 0:
        raise ValueError("Invalid quantity")
    return Line(
        line_number=int(str(value["line_number"])),
        description=description,
        quantity=quantity,
        unit_price=decimal_field("unit_price"),
        amount=decimal_field("amount"),
        item_code=str(value["item_code"]).strip() if value.get("item_code") else None,
    )


def result_dict(result: Result) -> dict[str, object]:
    return {"status": result.status, "findings": [asdict(row) for row in result.findings]}
