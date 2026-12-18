from decimal import Decimal

from finguard.reconciliation.domain import Line, OrderLine, ReceiptLine, reconcile

ORDER = OrderLine(
    id="line-1",
    line_number=1,
    item_code="SKU-1",
    description="Industrial bolts",
    quantity=Decimal("10"),
    unit_price=Decimal("25.00"),
    amount=Decimal("250.00"),
)


def invoice(quantity: str = "5", price: str = "25.00", amount: str = "125.00") -> Line:
    return Line(1, "Industrial bolts", Decimal(quantity), Decimal(price), Decimal(amount), "SKU-1")


def test_quantity_price_amount_match_with_partial_receipt_and_multiple_grns() -> None:
    result = reconcile(
        [invoice()],
        [ORDER],
        [ReceiptLine("line-1", Decimal("2")), ReceiptLine("line-1", Decimal("3"))],
        has_goods_receipts=True,
        absolute_tolerance=Decimal("0.01"),
        percentage_tolerance=Decimal("0"),
    )
    assert result.status == "review"
    partial = next(item for item in result.findings if item.code == "PARTIAL_RECEIPT")
    assert partial.evidence["received"] == "5"
    assert not any(item.code == "INVOICE_EXCEEDS_RECEIPT" for item in result.findings)


def test_price_quantity_and_amount_discrepancies_are_detected() -> None:
    result = reconcile(
        [invoice("11", "26.00", "286.00")],
        [ORDER],
        [ReceiptLine("line-1", Decimal("8"))],
        has_goods_receipts=True,
        absolute_tolerance=Decimal("0.01"),
        percentage_tolerance=Decimal("0"),
    )
    codes = {item.code for item in result.findings}
    assert result.status == "discrepancy"
    assert {
        "QUANTITY_EXCEEDS_PO",
        "UNIT_PRICE_MISMATCH",
        "LINE_AMOUNT_MISMATCH",
        "INVOICE_EXCEEDS_RECEIPT",
    } <= codes


def test_missing_grn_is_incomplete_evidence_not_fraud_finding() -> None:
    result = reconcile(
        [invoice()],
        [ORDER],
        [],
        has_goods_receipts=False,
        absolute_tolerance=Decimal("0.01"),
        percentage_tolerance=Decimal("0"),
    )
    assert result.status == "incomplete"
    finding = next(item for item in result.findings if item.code == "GRN_MISSING")
    assert "not proof of non-delivery" in finding.message
    assert all("fraud" not in item.code.lower() for item in result.findings)


def test_price_tolerance_boundary_is_inclusive() -> None:
    result = reconcile(
        [invoice(price="25.01", amount="125.05")],
        [ORDER],
        [],
        has_goods_receipts=False,
        absolute_tolerance=Decimal("0.01"),
        percentage_tolerance=Decimal("0"),
    )
    assert "UNIT_PRICE_MISMATCH" not in {item.code for item in result.findings}
