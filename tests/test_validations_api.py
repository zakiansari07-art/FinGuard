from fastapi.testclient import TestClient
from finguard.models import (
    Document,
    ExtractionRun,
    InvoiceCase,
    Membership,
    Tenant,
    User,
    ValidationRun,
    Vendor,
)
from sqlalchemy import select
from sqlalchemy.orm import Session


def test_policy_is_admin_created_and_validation_persists_corrected_input(
    client: TestClient, db_session: Session, tenant: Tenant, user: User
) -> None:
    membership = db_session.scalar(
        select(Membership).where(Membership.tenant_id == tenant.id, Membership.user_id == user.id)
    )
    assert membership is not None
    membership.role = "admin"
    vendor = Vendor(tenant_id=tenant.id, name="Acme Supplies", gstin="27ABCDE1234F1Z5")
    db_session.add(vendor)
    db_session.flush()
    case = InvoiceCase(tenant_id=tenant.id, vendor_id=vendor.id)
    db_session.add(case)
    db_session.flush()
    document = Document(
        tenant_id=tenant.id, case_id=case.id, filename="invoice.pdf", byte_size=10, status="stored"
    )
    db_session.add(document)
    db_session.flush()
    run = ExtractionRun(
        tenant_id=tenant.id,
        document_id=document.id,
        run_number=1,
        provider="mock_textract",
        status="succeeded",
        normalized_data={
            "document_type": "invoice",
            "document_number": "INV-1",
            "document_date": "2026-01-01",
            "vendor_name": "Acme Supplies",
            "vendor_gstin": "27ABCDE1234F1Z5",
            "currency": "INR",
            "subtotal": "100.00",
            "tax_amount": "18.00",
            "total_amount": "118.00",
            "cgst_amount": "9.00",
            "sgst_amount": "9.00",
        },
    )
    db_session.add(run)
    db_session.flush()

    first = client.post(
        f"/api/v1/tenants/{tenant.id}/validation-policies",
        json={"absolute_tolerance": "0.05", "percentage_tolerance": "0.01"},
    )
    second = client.post(
        f"/api/v1/tenants/{tenant.id}/validation-policies",
        json={"absolute_tolerance": "0.10", "percentage_tolerance": "0.02"},
    )
    assert first.status_code == second.status_code == 201
    assert (first.json()["version"], second.json()["version"]) == (1, 2)
    result = client.post(f"/api/v1/tenants/{tenant.id}/documents/{document.id}/validate")
    assert result.status_code == 201
    assert result.json()["status"] == "passed"
    assert result.json()["policy_version"] == 2
    assert result.json()["input_snapshot"]["cgst_amount"] == "9.00"
    saved = db_session.scalar(select(ValidationRun).where(ValidationRun.id == result.json()["id"]))
    assert saved is not None and saved.findings == []
    assert (
        client.get(f"/api/v1/tenants/{tenant.id}/documents/{document.id}/validations").json()[0][
            "id"
        ]
        == result.json()["id"]
    )


def test_policy_creation_requires_admin(client: TestClient, tenant: Tenant) -> None:
    response = client.post(
        f"/api/v1/tenants/{tenant.id}/validation-policies",
        json={"absolute_tolerance": "0.01", "percentage_tolerance": "0"},
    )
    assert response.status_code == 403
