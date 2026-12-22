import json
from io import BytesIO
from typing import Any
from uuid import uuid4

import httpx
import pytest
from finguard.ocr.normalize import normalize_ocr
from finguard.ocr.provider import (
    MockTextractAdapter,
    OCRProviderError,
    OCRSpaceAdapter,
    TextractAdapter,
    get_ocr_provider,
)
from pypdf import PdfWriter


@pytest.mark.parametrize(
    ("fixture", "document_type", "document_number"),
    [
        ("invoice", "invoice", "INV-2026-1042"),
        ("purchase_order", "purchase_order", "PO-7781"),
        ("grn", "goods_receipt", "GRN-2026-332"),
    ],
)
def test_mock_textract_normalizes_supported_document_types(
    fixture: str, document_type: str, document_number: str
) -> None:
    result = MockTextractAdapter(fixture).detect_text("private", "object-key", uuid4())
    data, confidence = normalize_ocr(result)

    assert data["document_type"] == document_type
    assert data["document_number"] == document_number
    assert confidence["document_number"] is not None
    assert result.raw_output["Blocks"]
    assert len(json.loads(data["line_items"] or "[]")) == 2


def test_invoice_extracts_vendor_gstin_amounts_and_field_confidence() -> None:
    result = MockTextractAdapter("invoice").detect_text("private", "object-key", uuid4())
    data, confidence = normalize_ocr(result)

    assert data["vendor_name"] == "MAHARASHTRA INDUSTRIAL SUPPLIES PVT LTD"
    assert data["vendor_gstin"] == "27ABCDE1234F1Z5"
    assert data["document_date"] == "18/12/2026"
    assert data["purchase_order_number"] == "PO-7781"
    assert data["currency"] == "INR"
    assert data["subtotal"] == "10000.00"
    assert data["tax_amount"] == "1800.00"
    assert data["cgst_amount"] == "900.00"
    assert data["sgst_amount"] == "900.00"
    assert data["igst_amount"] is None
    assert data["cess_amount"] is None
    assert data["total_amount"] == "11800.00"
    assert confidence["total_amount"] == 98.3


@pytest.mark.parametrize(
    ("fixture", "line_description", "quantity_field", "quantity"),
    [
        ("purchase_order", "Industrial supplies", "quantity", "1"),
        ("grn", "Industrial supplies", "received_quantity", "1"),
    ],
)
def test_procurement_ocr_extracts_verifiable_line_fields(
    fixture: str, line_description: str, quantity_field: str, quantity: str
) -> None:
    result = MockTextractAdapter(fixture).detect_text("private", "object-key", uuid4())
    data, confidence = normalize_ocr(result)

    assert data["line_description"] == line_description
    assert data[quantity_field] == quantity
    assert confidence[quantity_field] is not None
    if fixture == "purchase_order":
        assert data["unit_price"] == "10000.00"


def test_incomplete_ocr_keeps_missing_values_and_confidence_explicit() -> None:
    result = MockTextractAdapter("incomplete").detect_text("private", "object-key", uuid4())
    data, confidence = normalize_ocr(result)

    assert data["document_number"] == "INV-PARTIAL-1"
    assert data["vendor_name"] is None
    assert data["vendor_gstin"] is None
    assert data["subtotal"] is None
    assert confidence["vendor_name"] is None
    assert confidence["subtotal"] is None


def test_mock_provider_failure_is_typed_and_visible() -> None:
    with pytest.raises(OCRProviderError, match="mock_ocr_failure"):
        MockTextractAdapter("failure").detect_text("private", "object-key", uuid4())


class FakeTextractClient:
    def __init__(self) -> None:
        self.start_params: dict[str, object] = {}
        self.responses = [
            {"JobStatus": "IN_PROGRESS"},
            {
                "JobStatus": "SUCCEEDED",
                "Blocks": [{"BlockType": "LINE", "Text": "TAX INVOICE", "Confidence": 97.0}],
                "NextToken": "page-2",
            },
            {
                "JobStatus": "SUCCEEDED",
                "Blocks": [{"BlockType": "LINE", "Text": "Invoice No: T-1", "Confidence": 91.0}],
            },
        ]

    def start_document_text_detection(self, **kwargs: object) -> dict[str, str]:
        self.start_params = kwargs
        return {"JobId": "textract-job-1"}

    def get_document_text_detection(self, **_kwargs: object) -> dict[str, object]:
        return self.responses.pop(0)


class FakeTextractTableClient:
    def __init__(self) -> None:
        self.start_params: dict[str, object] = {}

    def start_document_analysis(self, **kwargs: object) -> dict[str, str]:
        self.start_params = kwargs
        return {"JobId": "table-job-1"}

    def get_document_analysis(self, **_kwargs: object) -> dict[str, object]:
        blocks: list[dict[str, object]] = []
        relationships: list[str] = []
        for row_index, row in enumerate(
            [["Description", "Quantity"], ["Bolts", "10"], ["Nuts", "20"]], start=1
        ):
            for column_index, value in enumerate(row, start=1):
                cell_id = f"cell-{row_index}-{column_index}"
                word_id = f"word-{row_index}-{column_index}"
                relationships.append(cell_id)
                blocks.extend(
                    [
                        {
                            "BlockType": "CELL",
                            "Id": cell_id,
                            "RowIndex": row_index,
                            "ColumnIndex": column_index,
                            "Confidence": 97.0,
                            "Relationships": [{"Type": "CHILD", "Ids": [word_id]}],
                        },
                        {"BlockType": "WORD", "Id": word_id, "Text": value},
                    ]
                )
        blocks.insert(
            0,
            {
                "BlockType": "TABLE",
                "Id": "table-1",
                "Relationships": [{"Type": "CHILD", "Ids": relationships}],
            },
        )
        blocks.append({"BlockType": "LINE", "Text": "PURCHASE ORDER", "Confidence": 99.0})
        return {"JobStatus": "SUCCEEDED", "Blocks": blocks}


def test_textract_adapter_polls_and_collects_all_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeTextractClient()
    monkeypatch.setattr("finguard.ocr.provider.time.sleep", lambda _: None)
    run_id = uuid4()
    result = TextractAdapter(fake, poll_interval_seconds=0.001, timeout_seconds=1).detect_text(
        "private-bucket", "tenant/doc.pdf", run_id
    )

    assert fake.start_params["DocumentLocation"] == {
        "S3Object": {"Bucket": "private-bucket", "Name": "tenant/doc.pdf"}
    }
    assert fake.start_params["ClientRequestToken"] == run_id.hex
    assert [line.text for line in result.lines] == ["TAX INVOICE", "Invoice No: T-1"]
    assert len(result.raw_output["Blocks"]) == 2


def test_textract_job_failure_is_recoverable() -> None:
    class FailedTextractClient:
        def start_document_text_detection(self, **_kwargs: object) -> dict[str, str]:
            return {"JobId": "failed-job"}

        def get_document_text_detection(self, **_kwargs: object) -> dict[str, str]:
            return {"JobStatus": "FAILED"}

    with pytest.raises(OCRProviderError, match="textract_job_failed"):
        TextractAdapter(FailedTextractClient(), timeout_seconds=1).detect_text(
            "private", "object-key", uuid4()
        )


def test_textract_table_analysis_returns_multiple_rows() -> None:
    fake = FakeTextractTableClient()
    result = TextractAdapter(fake, timeout_seconds=1).detect_text(
        "private", "object-key", uuid4(), "purchase_order"
    )
    data, _ = normalize_ocr(result)

    assert fake.start_params["FeatureTypes"] == ["TABLES"]
    assert [row["description"] for row in json.loads(data["line_items"] or "[]")] == [
        "Bolts",
        "Nuts",
    ]


def test_ocr_space_adapter_parses_markdown_tables_and_normalizes_multiple_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    pdf = BytesIO()
    writer.write(pdf)
    monkeypatch.setattr(
        "finguard.ocr.provider.storage.read_document_bytes", lambda _key: pdf.getvalue()
    )
    response = httpx.Response(
        200,
        request=httpx.Request("POST", OCRSpaceAdapter.endpoint),
        json={
            "IsErroredOnProcessing": False,
            "ParsedResults": [
                {
                    "ParsedText": (
                        "PURCHASE ORDER\nPO No: PO-22\n"
                        "| Item Description | Ordered Quantity | Unit Price | Amount |\n"
                        "| --- | --- | --- | --- |\n"
                        "| Bolts | 10 | 2.00 | 20.00 |\n| Nuts | 20 | 1.00 | 20.00 |"
                    )
                }
            ],
        },
    )
    request: dict[str, Any] = {}

    def post(*args: Any, **kwargs: Any) -> httpx.Response:
        request.update(kwargs)
        return response

    monkeypatch.setattr(httpx, "post", post)

    result = OCRSpaceAdapter("test-secret").detect_text("bucket", "object-key", uuid4())
    normalized, confidence = normalize_ocr(result)

    assert result.provider == "ocr_space"
    assert request["headers"] == {"apikey": "test-secret"}
    assert request["data"]["OCREngine"] == "3"
    assert normalized["document_number"] == "PO-22"
    assert confidence["document_number"] is None
    assert [item["description"] for item in json.loads(normalized["line_items"] or "[]")] == [
        "Bolts",
        "Nuts",
    ]


def test_ocr_space_rejects_files_over_free_limit_before_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "finguard.ocr.provider.storage.read_document_bytes", lambda _key: b"x" * 1_000_001
    )
    monkeypatch.setattr(httpx, "post", lambda *_args, **_kwargs: pytest.fail("unexpected API call"))

    with pytest.raises(OCRProviderError, match="ocr_space_file_too_large"):
        OCRSpaceAdapter("test-secret").detect_text("bucket", "object-key", uuid4())


def test_ocr_space_rejects_pdf_over_three_pages_before_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    writer = PdfWriter()
    for _ in range(4):
        writer.add_blank_page(width=72, height=72)
    pdf = BytesIO()
    writer.write(pdf)
    monkeypatch.setattr(
        "finguard.ocr.provider.storage.read_document_bytes", lambda _key: pdf.getvalue()
    )
    monkeypatch.setattr(httpx, "post", lambda *_args, **_kwargs: pytest.fail("unexpected API call"))

    with pytest.raises(OCRProviderError, match="ocr_space_page_limit_exceeded"):
        OCRSpaceAdapter("test-secret").detect_text("bucket", "object-key", uuid4())


@pytest.mark.parametrize(
    ("status", "expected_failure"),
    [(429, "ocr_space_rate_limited"), (503, "ocr_space_response_invalid")],
)
def test_ocr_space_http_failures_are_typed(
    monkeypatch: pytest.MonkeyPatch, status: int, expected_failure: str
) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    pdf = BytesIO()
    writer.write(pdf)
    monkeypatch.setattr(
        "finguard.ocr.provider.storage.read_document_bytes", lambda _key: pdf.getvalue()
    )
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *_args, **_kwargs: httpx.Response(
            status, request=httpx.Request("POST", OCRSpaceAdapter.endpoint)
        ),
    )

    with pytest.raises(OCRProviderError, match=expected_failure):
        OCRSpaceAdapter("test-secret").detect_text("bucket", "object-key", uuid4())


def test_ocr_space_api_error_is_typed_without_exposing_service_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    pdf = BytesIO()
    writer.write(pdf)
    monkeypatch.setattr(
        "finguard.ocr.provider.storage.read_document_bytes", lambda _key: pdf.getvalue()
    )
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *_args, **_kwargs: httpx.Response(
            200,
            request=httpx.Request("POST", OCRSpaceAdapter.endpoint),
            json={"IsErroredOnProcessing": True, "ErrorMessage": ["daily quota exceeded"]},
        ),
    )

    with pytest.raises(OCRProviderError, match="ocr_space_rate_limited"):
        OCRSpaceAdapter("test-secret").detect_text("bucket", "object-key", uuid4())


def test_ocr_space_timeout_is_recoverable(monkeypatch: pytest.MonkeyPatch) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    pdf = BytesIO()
    writer.write(pdf)
    monkeypatch.setattr(
        "finguard.ocr.provider.storage.read_document_bytes", lambda _key: pdf.getvalue()
    )

    def timeout(*_args: Any, **_kwargs: Any) -> None:
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr(httpx, "post", timeout)
    with pytest.raises(OCRProviderError, match="ocr_space_timeout"):
        OCRSpaceAdapter("test-secret").detect_text("bucket", "object-key", uuid4())


def test_configured_ocr_space_provider_is_selected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "finguard.ocr.provider.get_settings",
        lambda: type("Settings", (), {"ocr_provider": "ocr_space", "ocr_space_api_key": "key"})(),
    )

    assert isinstance(get_ocr_provider(), OCRSpaceAdapter)
