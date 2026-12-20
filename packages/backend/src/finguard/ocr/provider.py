from __future__ import annotations

import time
from typing import Any, Protocol
from uuid import UUID

import boto3  # type: ignore[import-untyped]
from pydantic import BaseModel, Field

from finguard.config import get_settings


class OCRProviderError(RuntimeError):
    def __init__(self, failure_code: str) -> None:
        super().__init__(failure_code)
        self.failure_code = failure_code


class TextLine(BaseModel):
    text: str = Field(min_length=1)
    confidence: float = Field(ge=0, le=100)


class OCRResult(BaseModel):
    provider: str
    lines: list[TextLine]
    raw_output: dict[str, Any]
    tables: list[list[list[TextLine]]] = Field(default_factory=list)


class OCRProvider(Protocol):
    def detect_text(
        self, bucket: str, object_key: str, run_id: UUID, document_type: str | None = None
    ) -> OCRResult: ...


OCR_FIXTURES: dict[str, list[TextLine]] = {
    "invoice": [
        TextLine(text="MAHARASHTRA INDUSTRIAL SUPPLIES PVT LTD", confidence=99.2),
        TextLine(text="TAX INVOICE", confidence=98.6),
        TextLine(text="GSTIN: 27ABCDE1234F1Z5", confidence=97.8),
        TextLine(text="Invoice No: INV-2026-1042", confidence=98.1),
        TextLine(text="Invoice Date: 18/12/2026", confidence=96.7),
        TextLine(text="Purchase Order No: PO-7781", confidence=95.3),
        TextLine(text="Subtotal: INR 10,000.00", confidence=96.4),
        TextLine(text="CGST: INR 900.00", confidence=94.9),
        TextLine(text="SGST: INR 900.00", confidence=94.6),
        TextLine(text="Total Amount: INR 11,800.00", confidence=98.3),
    ],
    "purchase_order": [
        TextLine(text="MAHARASHTRA INDUSTRIAL SUPPLIES PVT LTD", confidence=98.8),
        TextLine(text="PURCHASE ORDER", confidence=99.0),
        TextLine(text="PO No: PO-7781", confidence=98.7),
        TextLine(text="PO Date: 15/12/2026", confidence=96.2),
        TextLine(text="GSTIN: 27ABCDE1234F1Z5", confidence=96.8),
        TextLine(text="Line item: Industrial supplies", confidence=94.8),
        TextLine(text="Quantity: 1", confidence=95.4),
        TextLine(text="Unit price: INR 10,000.00", confidence=95.2),
        TextLine(text="Grand Total: INR 11,800.00", confidence=97.4),
    ],
    "grn": [
        TextLine(text="GOODS RECEIPT NOTE", confidence=98.9),
        TextLine(text="GRN No: GRN-2026-332", confidence=98.0),
        TextLine(text="GRN Date: 19/12/2026", confidence=96.0),
        TextLine(text="Purchase Order No: PO-7781", confidence=97.3),
        TextLine(text="Supplier: Maharashtra Industrial Supplies Pvt Ltd", confidence=95.0),
        TextLine(text="Item: Industrial supplies", confidence=94.0),
        TextLine(text="Received quantity: 1", confidence=95.0),
    ],
    "incomplete": [
        TextLine(text="TAX INVOICE", confidence=96.0),
        TextLine(text="Invoice No: INV-PARTIAL-1", confidence=91.5),
        TextLine(text="Total Amount: INR 1,250.00", confidence=88.0),
    ],
}

OCR_TABLE_FIXTURES: dict[str, list[list[list[str]]]] = {
    "invoice": [
        [
            ["Description", "Quantity", "Unit Price", "Amount"],
            ["Industrial supplies", "1", "10000.00", "10000.00"],
            ["Freight", "2", "500.00", "1000.00"],
        ]
    ],
    "purchase_order": [
        [
            ["Item Description", "Ordered Quantity", "Unit Price", "Amount"],
            ["Industrial supplies", "1", "10000.00", "10000.00"],
            ["Freight", "2", "500.00", "1000.00"],
        ]
    ],
    "grn": [
        [
            ["Item Description", "Received Quantity"],
            ["Industrial supplies", "1"],
            ["Freight", "2"],
        ]
    ],
}


class MockTextractAdapter:
    provider_name = "mock_textract"

    def __init__(self, fixture: str = "invoice") -> None:
        self.fixture = fixture

    def detect_text(
        self, bucket: str, object_key: str, run_id: UUID, document_type: str | None = None
    ) -> OCRResult:
        del bucket, object_key, run_id
        if self.fixture == "failure":
            raise OCRProviderError("mock_ocr_failure")
        lines = OCR_FIXTURES.get(self.fixture)
        if lines is None:
            raise OCRProviderError("mock_fixture_not_found")
        blocks = [
            {"BlockType": "LINE", "Text": line.text, "Confidence": line.confidence}
            for line in lines
        ]
        tables = [
            [[TextLine(text=cell, confidence=96.0) for cell in row] for row in table]
            for table in OCR_TABLE_FIXTURES.get(self.fixture, [])
        ]
        return OCRResult(
            provider="mock_textract",
            lines=lines,
            raw_output={"Blocks": blocks, "fixture": self.fixture},
            tables=tables,
        )


class TextractAdapter:
    """Asynchronous Amazon Textract text detection against the private S3 object."""

    provider_name = "textract"

    def __init__(
        self,
        client: Any | None = None,
        poll_interval_seconds: float | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        settings = get_settings()
        self.client = client or boto3.client("textract", region_name=settings.aws_region)
        self.poll_interval_seconds = (
            poll_interval_seconds or settings.textract_poll_interval_seconds
        )
        self.timeout_seconds = timeout_seconds or settings.textract_timeout_seconds

    def detect_text(
        self, bucket: str, object_key: str, run_id: UUID, document_type: str | None = None
    ) -> OCRResult:
        business_document = document_type in {"invoice", "purchase_order", "goods_receipt"}
        operation = "analysis" if business_document else "text_detection"
        if business_document:
            start = self.client.start_document_analysis(
                DocumentLocation={"S3Object": {"Bucket": bucket, "Name": object_key}},
                FeatureTypes=["TABLES"],
                ClientRequestToken=run_id.hex,
            )
        else:
            start = self.client.start_document_text_detection(
                DocumentLocation={"S3Object": {"Bucket": bucket, "Name": object_key}},
                ClientRequestToken=run_id.hex,
            )
        job_id = start.get("JobId")
        if not isinstance(job_id, str) or not job_id:
            raise OCRProviderError("textract_job_id_missing")

        deadline = time.monotonic() + self.timeout_seconds
        response: dict[str, Any]
        while True:
            response = self._get_result(operation, job_id)
            job_status = response.get("JobStatus")
            if job_status == "SUCCEEDED":
                break
            if job_status == "FAILED":
                raise OCRProviderError("textract_job_failed")
            if job_status != "IN_PROGRESS":
                raise OCRProviderError("textract_job_status_invalid")
            if time.monotonic() >= deadline:
                raise OCRProviderError("textract_timeout")
            time.sleep(self.poll_interval_seconds)

        blocks = list(response.get("Blocks", []))
        next_token = response.get("NextToken")
        while next_token:
            page = self._get_result(operation, job_id, NextToken=next_token)
            if page.get("JobStatus") != "SUCCEEDED":
                raise OCRProviderError("textract_result_page_failed")
            blocks.extend(page.get("Blocks", []))
            next_token = page.get("NextToken")

        lines = [
            TextLine(text=block["Text"], confidence=float(block.get("Confidence", 0)))
            for block in blocks
            if block.get("BlockType") == "LINE" and isinstance(block.get("Text"), str)
        ]
        tables = self._tables(blocks) if business_document else []
        return OCRResult(
            provider="textract", lines=lines, raw_output={"Blocks": blocks}, tables=tables
        )

    def _get_result(self, operation: str, job_id: str, **kwargs: Any) -> dict[str, Any]:
        if operation == "analysis":
            response: dict[str, Any] = self.client.get_document_analysis(JobId=job_id, **kwargs)
        else:
            response = self.client.get_document_text_detection(JobId=job_id, **kwargs)
        return response

    @staticmethod
    def _tables(blocks: list[dict[str, Any]]) -> list[list[list[TextLine]]]:
        block_map = {block.get("Id"): block for block in blocks if block.get("Id")}
        tables: list[list[list[TextLine]]] = []
        for table in (block for block in blocks if block.get("BlockType") == "TABLE"):
            cells: dict[tuple[int, int], TextLine] = {}
            for relationship in table.get("Relationships", []):
                if relationship.get("Type") != "CHILD":
                    continue
                for child_id in relationship.get("Ids", []):
                    cell = block_map.get(child_id, {})
                    if cell.get("BlockType") != "CELL":
                        continue
                    words = [
                        block_map.get(word_id, {})
                        for child in cell.get("Relationships", [])
                        if child.get("Type") == "CHILD"
                        for word_id in child.get("Ids", [])
                    ]
                    text = " ".join(
                        str(word["Text"])
                        for word in words
                        if word.get("BlockType") == "WORD" and word.get("Text")
                    )
                    cells[(int(cell.get("RowIndex", 0)), int(cell.get("ColumnIndex", 0)))] = (
                        TextLine(text=text or " ", confidence=float(cell.get("Confidence", 0)))
                    )
            if not cells:
                continue
            max_row = max(row for row, _ in cells)
            max_column = max(column for _, column in cells)
            rows = [
                [
                    cells.get((row, column), TextLine(text=" ", confidence=0))
                    for column in range(1, max_column + 1)
                ]
                for row in range(1, max_row + 1)
            ]
            tables.append(rows)
        return tables


def get_ocr_provider() -> OCRProvider:
    settings = get_settings()
    if settings.ocr_provider == "textract":
        return TextractAdapter()
    return MockTextractAdapter(settings.mock_textract_fixture)
