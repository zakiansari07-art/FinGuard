from uuid import uuid4

import pytest
from finguard.ocr.normalize import normalize_ocr
from finguard.ocr.provider import (
    MockTextractAdapter,
    OCRProviderError,
    TextractAdapter,
)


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
