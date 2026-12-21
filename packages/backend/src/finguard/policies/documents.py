"""Native text extraction for policy upload previews."""

from io import BytesIO

from docx import Document as WordDocument
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader


def extract_policy_text(content: bytes, media_type: str) -> str:
    if media_type == "application/pdf":
        return "\n\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(content)).pages)

    if media_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        document = WordDocument(BytesIO(content))
        blocks: list[str] = []
        for block in document.iter_inner_content():
            if isinstance(block, Paragraph):
                if block.text.strip():
                    blocks.append(block.text.strip())
            elif isinstance(block, Table):
                blocks.extend(
                    " | ".join(cell.text.strip().replace("\n", " ") for cell in row.cells)
                    for row in block.rows
                )
        return "\n\n".join(blocks).strip()

    raise ValueError("Unsupported policy document type")
