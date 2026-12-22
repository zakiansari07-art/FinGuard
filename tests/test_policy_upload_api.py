from io import BytesIO

import pytest
from docx import Document as WordDocument
from finguard.models import Membership


def test_admin_can_upload_pdf_for_preview_without_creating_policy(
    client, tenant, user, db_session, monkeypatch
):
    membership = db_session.get(Membership, (tenant.id, user.id))
    membership.role = "admin"
    db_session.flush()
    stored: list[tuple[str, bytes, str]] = []

    class Page:
        def extract_text(self):
            return "Payment terms: invoices are due within thirty days."

    class Reader:
        pages = [Page()]

        def __init__(self, _content):
            pass

    monkeypatch.setattr("finguard.policies.documents.PdfReader", Reader)
    monkeypatch.setattr(
        "finguard.api.privacy.store_private_bytes",
        lambda key, content, media: stored.append((key, content, media)),
    )
    response = client.post(
        f"/api/v1/tenants/{tenant.id}/policies/upload-preview",
        files={"file": ("payment-policy.pdf", b"%PDF-1.7 example", "application/pdf")},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["content"] == "Payment terms: invoices are due within thirty days."
    assert result["filename"] == "payment-policy.pdf"
    assert result["source_object_key"].startswith(f"tenants/{tenant.id}/policy-sources/{user.id}/")
    assert stored[0][1].startswith(b"%PDF-")


def test_admin_can_preview_docx_paragraphs_and_table_rows(
    client, tenant, user, db_session, monkeypatch
):
    db_session.get(Membership, (tenant.id, user.id)).role = "admin"
    db_session.flush()
    document = WordDocument()
    document.add_heading("Supplier payment policy", level=1)
    document.add_paragraph("Verify the purchase order before payment.")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Control"
    table.cell(0, 1).text = "Required evidence"
    file = BytesIO()
    document.save(file)
    monkeypatch.setattr("finguard.api.privacy.store_private_bytes", lambda *_args: None)

    response = client.post(
        f"/api/v1/tenants/{tenant.id}/policies/upload-preview",
        files={
            "file": (
                "supplier-policy.docx",
                file.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["content"] == (
        "Supplier payment policy\n\nVerify the purchase order before payment."
        "\n\nControl | Required evidence"
    )


def test_policy_preview_rejects_pdf_without_embedded_text_without_storage(
    client, tenant, user, db_session, monkeypatch
):
    db_session.get(Membership, (tenant.id, user.id)).role = "admin"
    db_session.flush()

    class Page:
        def extract_text(self):
            return None

    class Reader:
        pages = [Page()]

        def __init__(self, _content):
            pass

    monkeypatch.setattr("finguard.policies.documents.PdfReader", Reader)
    monkeypatch.setattr(
        "finguard.api.privacy.store_private_bytes",
        lambda *_args: pytest.fail("document must not be stored without text"),
    )
    response = client.post(
        f"/api/v1/tenants/{tenant.id}/policies/upload-preview",
        files={"file": ("scanned-policy.pdf", b"%PDF-1.7 example", "application/pdf")},
    )

    assert response.status_code == 422
    assert "searchable PDF" in response.json()["detail"]


def test_non_admin_cannot_upload_policy(client, tenant):
    response = client.post(
        f"/api/v1/tenants/{tenant.id}/policies/upload-preview",
        files={"file": ("policy.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert response.status_code == 403


def test_policy_upload_rejects_wrong_type(client, tenant, user, db_session):
    db_session.get(Membership, (tenant.id, user.id)).role = "admin"
    db_session.flush()
    response = client.post(
        f"/api/v1/tenants/{tenant.id}/policies/upload-preview",
        files={"file": ("policy.txt", b"plain text", "text/plain")},
    )
    assert response.status_code == 415
