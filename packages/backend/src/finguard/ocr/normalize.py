import json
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


def _decimal_text(value: str) -> str | None:
    cleaned = re.sub(r"[^\d.,-]", "", value).replace(",", "")
    try:
        return f"{Decimal(cleaned):.2f}" if cleaned else None
    except InvalidOperation:
        return None


def _table_line_items(
    result: OCRResult, document_type: str | None
) -> tuple[list[dict[str, str | None]], float | None]:
    items: list[dict[str, str | None]] = []
    confidences: list[float] = []
    for table in result.tables:
        if not table:
            continue
        headers = [re.sub(r"[^a-z0-9]", "", cell.text.lower()) for cell in table[0]]
        description_column = next(
            (
                index
                for index, value in enumerate(headers)
                if any(
                    label in value for label in ("description", "particular", "item", "material")
                )
            ),
            None,
        )
        quantity_labels = (
            (
                "receivedquantity",
                "acceptedquantity",
                "quantityreceived",
                "qtyreceived",
                "quantity",
                "qty",
            )
            if document_type == "goods_receipt"
            else ("orderedquantity", "quantity", "qty")
        )
        quantity_column = next(
            (
                index
                for index, value in enumerate(headers)
                if any(label in value for label in quantity_labels)
            ),
            None,
        )
        unit_price_column = next(
            (
                index
                for index, value in enumerate(headers)
                if any(label in value for label in ("unitprice", "rate", "priceperunit"))
            ),
            None,
        )
        amount_column = next(
            (
                index
                for index, value in enumerate(headers)
                if any(
                    label in value
                    for label in ("amount", "linevalue", "totalvalue", "taxablevalue")
                )
            ),
            None,
        )
        if description_column is None or quantity_column is None:
            continue
        for row in table[1:]:
            if max(description_column, quantity_column) >= len(row):
                continue
            description = row[description_column].text.strip()
            quantity = _decimal_text(row[quantity_column].text)
            if (
                not description
                or not quantity
                or description.lower() in {"total", "subtotal", "grand total"}
            ):
                continue
            unit_price = (
                _decimal_text(row[unit_price_column].text)
                if unit_price_column is not None and unit_price_column < len(row)
                else None
            )
            amount = (
                _decimal_text(row[amount_column].text)
                if amount_column is not None and amount_column < len(row)
                else None
            )
            if amount is None and unit_price is not None and document_type != "goods_receipt":
                amount = f"{Decimal(quantity) * Decimal(unit_price):.2f}"
            items.append(
                {
                    "description": description,
                    "quantity": quantity,
                    "unit_price": unit_price,
                    "amount": amount,
                }
            )
            confidences.extend(
                cell.confidence
                for index in (description_column, quantity_column)
                for cell in [row[index]]
                if index < len(row) and cell.confidence is not None
            )
    confidence = sum(confidences) / len(confidences) if confidences else None
    return items, confidence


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
        tax_confidences = [line.confidence for line in tax_lines if line.confidence is not None]
        tax_confidence: float | None = min(tax_confidences) if tax_confidences else None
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
    description_line = _line_for(lines, r"\b(line item|item description|item)\b")
    quantity_line = _line_for(lines, r"\b(quantity|qty|received quantity)\b")
    quantity, quantity_confidence = _capture(
        quantity_line, r"(?:received\s+)?(?:quantity|qty)\s*[:#-]?\s*([\d,.]+)"
    )
    unit_price_line = _line_for(lines, r"\b(unit price|rate)\b")
    unit_price, unit_price_confidence = _money(unit_price_line)
    receipt_supplier_line = _line_for(lines, r"^supplier\s*:")
    supplier_name = (
        _capture(receipt_supplier_line, r"^supplier\s*:\s*(.+)$")[0]
        if receipt_supplier_line
        else vendor_name_line.text.strip()
        if vendor_name_line
        else None
    )
    line_items, line_items_confidence = _table_line_items(result, document_type)
    if not line_items and description_line and quantity:
        line_items = [
            {
                "description": _capture(
                    description_line, r"(?:line item|item description|item)\s*[:#-]?\s*(.+)$"
                )[0],
                "quantity": quantity,
                "unit_price": unit_price,
                "amount": None,
            }
        ]
        line_confidences = [
            confidence
            for confidence in (description_line.confidence, quantity_confidence)
            if confidence is not None
        ]
        line_items_confidence = min(line_confidences) if line_confidences else None
    data = {
        "document_type": document_type,
        "document_number": document_number,
        "document_date": document_date,
        "vendor_name": supplier_name,
        "vendor_gstin": gstin_match.group(0).upper() if gstin_match else None,
        "purchase_order_number": purchase_order_number,
        "currency": "INR" if currency_line else None,
        "subtotal": subtotal,
        "tax_amount": tax_amount,
        "total_amount": total_amount,
        "line_description": _capture(
            description_line, r"(?:line item|item description|item)\s*[:#-]?\s*(.+)$"
        )[0],
        "quantity": quantity,
        "unit_price": unit_price,
        "received_quantity": quantity if document_type == "goods_receipt" else None,
        "line_items": json.dumps(line_items),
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
        "line_description": description_line.confidence if description_line else None,
        "quantity": quantity_confidence,
        "unit_price": unit_price_confidence,
        "received_quantity": quantity_confidence if document_type == "goods_receipt" else None,
        "line_items": line_items_confidence,
        **component_confidence,
    }
    return data, confidence
