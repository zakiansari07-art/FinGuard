from fastapi.testclient import TestClient
from finguard.models import Document, ExtractionRun, InvoiceCase, Tenant, Vendor
from sqlalchemy.orm import Session


def test_po_multiple_grns_and_reconciliation_are_saved(
    client: TestClient, db_session: Session, tenant: Tenant
) -> None:
    vendor = Vendor(tenant_id=tenant.id, name="Acme Supplies", gstin="27ABCDE1234F1Z5")
    db_session.add(vendor)
    db_session.flush()
    case = InvoiceCase(tenant_id=tenant.id, vendor_id=vendor.id)
    db_session.add(case)
    db_session.flush()
    document = Document(
        tenant_id=tenant.id, case_id=case.id, filename="invoice.pdf", byte_size=12, status="stored"
    )
    db_session.add(document)
    db_session.flush()
    extraction = ExtractionRun(
        tenant_id=tenant.id,
        document_id=document.id,
        run_number=1,
        provider="mock_textract",
        status="succeeded",
        normalized_data={"document_type": "invoice", "purchase_order_number": "PO-77"},
    )
    db_session.add(extraction)
    db_session.flush()
    base = f"/api/v1/tenants/{tenant.id}"

    order_response = client.post(
        f"{base}/purchase-orders",
        json={
            "number": "PO-77",
            "vendor_id": str(vendor.id),
            "lines": [
                {
                    "line_number": 1,
                    "item_code": "SKU-1",
                    "description": "Industrial bolts",
                    "quantity": "10",
                    "unit_price": "25.00",
                    "amount": "250.00",
                }
            ],
        },
    )
    assert order_response.status_code == 201, order_response.text
    order = order_response.json()
    line_id = order["lines"][0]["id"]
    repeated_order = client.post(
        f"{base}/purchase-orders",
        json={
            "number": "PO-77",
            "vendor_id": str(vendor.id),
            "lines": [
                {
                    "line_number": 1,
                    "item_code": "SKU-1",
                    "description": "Industrial bolts",
                    "quantity": "10",
                    "unit_price": "25.00",
                    "amount": "250.00",
                }
            ],
        },
    )
    assert repeated_order.status_code == 201
    assert repeated_order.json()["id"] == order["id"]
    duplicate_order = client.post(
        f"{base}/purchase-orders",
        json={
            "number": "po-77",
            "vendor_id": str(vendor.id),
            "lines": [
                {
                    "line_number": 1,
                    "description": "Industrial bolts",
                    "quantity": "10",
                    "unit_price": "25.00",
                    "amount": "250.00",
                }
            ],
        },
    )
    assert duplicate_order.status_code == 409
    for number, quantity in (("GRN-1", "2"), ("GRN-2", "3")):
        receipt = client.post(
            f"{base}/purchase-orders/{order['id']}/goods-receipts",
            json={
                "number": number,
                "lines": [{"purchase_order_line_id": line_id, "received_quantity": quantity}],
            },
        )
        assert receipt.status_code == 201, receipt.text
        if number == "GRN-1":
            repeated_receipt = client.post(
                f"{base}/purchase-orders/{order['id']}/goods-receipts",
                json={
                    "number": number,
                    "lines": [{"purchase_order_line_id": line_id, "received_quantity": quantity}],
                },
            )
            assert repeated_receipt.status_code == 201
            assert repeated_receipt.json()["id"] == receipt.json()["id"]

    response = client.post(
        f"{base}/documents/{document.id}/reconcile",
        json={
            "invoice_lines": [
                {
                    "line_number": 1,
                    "item_code": "SKU-1",
                    "description": "Industrial bolts",
                    "quantity": "5",
                    "unit_price": "25.00",
                    "amount": "125.00",
                }
            ],
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "review"
    assert {finding["code"] for finding in response.json()["findings"]} == {
        "QUANTITY_BELOW_PO",
        "PARTIAL_RECEIPT",
    }
    assert len(response.json()["evidence_snapshot"]["receipt_lines"]) == 2
    history = client.get(f"{base}/documents/{document.id}/reconciliations")
    assert history.status_code == 200
    assert history.json()[0]["id"] == response.json()["id"]


def test_reconciliation_endpoints_require_authentication(
    anonymous_client: TestClient, tenant: Tenant
) -> None:
    assert anonymous_client.get(f"/api/v1/tenants/{tenant.id}/purchase-orders").status_code == 401


def test_verified_purchase_order_can_link_supplier_to_case(
    client: TestClient, db_session: Session, tenant: Tenant
) -> None:
    vendor = Vendor(tenant_id=tenant.id, name="New Supplier")
    case = InvoiceCase(tenant_id=tenant.id)
    db_session.add_all([vendor, case])
    db_session.flush()
    response = client.post(
        f"/api/v1/tenants/{tenant.id}/purchase-orders",
        json={
            "number": "PO-CASE-1",
            "vendor_id": str(vendor.id),
            "case_id": str(case.id),
            "lines": [
                {
                    "line_number": 1,
                    "description": "Materials",
                    "quantity": "2",
                    "unit_price": "5.00",
                    "amount": "10.00",
                }
            ],
        },
    )

    assert response.status_code == 201, response.text
    db_session.refresh(case)
    assert case.vendor_id == vendor.id


def test_purchase_orders_are_tenant_scoped(client: TestClient) -> None:
    from uuid import uuid4

    response = client.get(f"/api/v1/tenants/{uuid4()}/purchase-orders")
    assert response.status_code == 403
