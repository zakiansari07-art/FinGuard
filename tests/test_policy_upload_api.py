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

    monkeypatch.setattr("pypdf.PdfReader", Reader)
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
