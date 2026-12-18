import re
from decimal import Decimal, InvalidOperation

from finguard.ocr.provider import OCRResult, TextLine

GSTIN_PATTERN = re.compile(r"\b\d{2}[A-Z0-9]{13}\b", re.IGNORECASE)
MONEY_PATTERN = re.compile(r"(?:INR|₹)?\s*([\d,]+(?:\.\d{1,2})?)", re.IGNORECASE)


def _line_for(lines: list[TextLine], pattern: str) -> TextLine | None:
    expression = re.compile(pattern, re.IGNORECASE)
    return next((line for line in lines if expression.search(line.text)), None)


def _capture(line: TextLine | None, pattern: str) -> tuple[str | None, float | None]:
    if line is None:
        return None, None
    match = re.search(pattern, line.text, re.IGNORECASE)
    return (match.group(1).strip(), line.confidence) if match else (None, None)


def _money(line: TextLine | None) -> tuple[str | None, float | None]:
    if line is None:
        return None, None
    match = MONEY_PATTERN.search(line.text)
    if match is None:
        return None, line.confidence
    try:
        amount = Decimal(match.group(1).replace(",", ""))
    except InvalidOperation:
        return None, line.confidence
    return f"{amount:.2f}", line.confidence


def normalize_ocr(result: OCRResult) -> tuple[dict[str, str | None], dict[str, float | None]]:
    lines = result.lines
    document_type: str | None = None
    type_line: TextLine | None = None
    for kind, pattern in (
        ("invoice", r"\b(invoice|tax invoice)\b"),
        ("goods_receipt", r"\b(goods receipt note|grn)\b"),
        ("purchase_order", r"\b(purchase order|po)\b"),
    ):
        type_line = _line_for(lines, pattern)
        if type_line:
            document_type = kind
            break

    if document_type == "invoice":
        number_line = _line_for(lines, r"\binvoice\s*(no|number|#)\b")
        number_pattern = r"invoice\s*(?:no|number|#)\s*[:#-]?\s*(.+)$"
        date_line = _line_for(lines, r"\binvoice\s*date\b")
        date_pattern = r"invoice\s*date\s*[:#-]?\s*(.+)$"
    elif document_type == "purchase_order":
        number_line = _line_for(lines, r"\b(po|purchase order)\s*(no|number|#)\b")
        number_pattern = r"(?:purchase order|po)\s*(?:no|number|#)\s*[:#-]?\s*(.+)$"
        date_line = _line_for(lines, r"\b(po|purchase order)\s*date\b")
        date_pattern = r"(?:purchase order|po)\s*date\s*[:#-]?\s*(.+)$"
    elif document_type == "goods_receipt":
        number_line = _line_for(lines, r"\b(grn|goods receipt note)\s*(no|number|#)\b")
        number_pattern = r"(?:grn|goods receipt note)\s*(?:no|number|#)\s*[:#-]?\s*(.+)$"
        date_line = _line_for(lines, r"\b(grn|goods receipt note)\s*date\b")
        date_pattern = r"(?:grn|goods receipt note)\s*date\s*[:#-]?\s*(.+)$"
    else:
        number_line = None
        number_pattern = r"$^"
        date_line = None
        date_pattern = r"$^"

    document_number, number_confidence = _capture(number_line, number_pattern)
    document_date, date_confidence = _capture(date_line, date_pattern)
    gstin_line = next((line for line in lines if GSTIN_PATTERN.search(line.text)), None)
    gstin_match = GSTIN_PATTERN.search(gstin_line.text) if gstin_line else None
    vendor_name_line = next(
        (
            line
            for line in lines
            if not re.search(
                r"(invoice|purchase order|goods receipt|grn|gstin|\bdate\b|\bno\b|subtotal|"
                r"total|cgst|sgst|igst|cess)",
                line.text,
                re.IGNORECASE,
            )
            and len(line.text.strip()) > 3
        ),
        None,
    )
    purchase_order_line = _line_for(lines, r"\b(purchase order|po)\s*(no|number|#)\b")
    purchase_order_number, po_confidence = _capture(
        purchase_order_line, r"(?:purchase order|po)\s*(?:no|number|#)\s*[:#-]?\s*(.+)$"
    )
    subtotal_line = _line_for(lines, r"\b(subtotal|taxable value)\b")
    total_line = _line_for(lines, r"\b(grand total|total amount|total payable|invoice total)\b")
    subtotal, subtotal_confidence = _money(subtotal_line)
    total_amount, total_confidence = _money(total_line)

    tax_lines = [
        line
        for line in lines
        if re.search(r"\b(cgst|sgst|igst|cess|tax amount)\b", line.text, re.IGNORECASE)
    ]
    tax_values = [_money(line)[0] for line in tax_lines]
    if tax_values and all(value is not None for value in tax_values):
        tax_amount = f"{sum((Decimal(value) for value in tax_values if value), Decimal('0')):.2f}"
        tax_confidence: float | None = min(line.confidence for line in tax_lines)
    else:
        tax_amount = None
        tax_confidence = None

    tax_components: dict[str, str | None] = {}
    component_confidence: dict[str, float | None] = {}
    for field, label in (
        ("cgst_amount", "cgst"),
        ("sgst_amount", "sgst"),
        ("igst_amount", "igst"),
        ("cess_amount", "cess"),
    ):
        line = _line_for(lines, rf"\b{label}\b")
        tax_components[field], component_confidence[field] = _money(line)

    currency_line = next(
        (line for line in lines if re.search(r"\bINR\b|₹", line.text, re.IGNORECASE)), None
    )
    data = {
        "document_type": document_type,
        "document_number": document_number,
        "document_date": document_date,
        "vendor_name": vendor_name_line.text.strip() if vendor_name_line else None,
        "vendor_gstin": gstin_match.group(0).upper() if gstin_match else None,
        "purchase_order_number": purchase_order_number,
        "currency": "INR" if currency_line else None,
        "subtotal": subtotal,
        "tax_amount": tax_amount,
        "total_amount": total_amount,
        **tax_components,
    }
    confidence: dict[str, float | None] = {
        "document_type": type_line.confidence if type_line else None,
        "document_number": number_confidence,
        "document_date": date_confidence,
        "vendor_name": vendor_name_line.confidence if vendor_name_line else None,
        "vendor_gstin": gstin_line.confidence if gstin_line else None,
        "purchase_order_number": po_confidence,
        "currency": currency_line.confidence if currency_line else None,
        "subtotal": subtotal_confidence,
        "tax_amount": tax_confidence,
        "total_amount": total_confidence,
        **component_confidence,
    }
    return data, confidence
