from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from finguard import queue, storage
from finguard.auth import require_tenant_roles
from finguard.config import get_settings
from finguard.database import get_session
from finguard.models import Document, ExtractionRun, InvoiceCase, Membership
from finguard.schemas.documents import (
    DocumentLocation,
    DocumentRead,
    DocumentUpload,
    UploadTarget,
)

router = APIRouter(prefix="/api/v1/tenants/{tenant_id}", tags=["documents"])
read_tenant = require_tenant_roles("admin", "member", "approver")
write_tenant = require_tenant_roles("admin", "member")
MEDIA_BY_EXTENSION = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}
SIGNATURES = {
    "application/pdf": b"%PDF-",
    "image/jpeg": b"\xff\xd8\xff",
    "image/png": b"\x89PNG\r\n\x1a\n",
}


def _get_document(db: Session, tenant_id: UUID, document_id: UUID) -> Document:
    document = db.scalar(
        select(Document).where(Document.id == document_id, Document.tenant_id == tenant_id)
    )
    if document is None or document.status == "deleted":
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@router.post(
    "/cases/{case_id}/documents",
    response_model=UploadTarget,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(write_tenant)],
)
def create_document_upload(
    tenant_id: UUID,
    case_id: UUID,
    payload: DocumentUpload,
    db: Annotated[Session, Depends(get_session)],
) -> UploadTarget:
    case = db.scalar(
        select(InvoiceCase.id).where(
            InvoiceCase.id == case_id,
            InvoiceCase.tenant_id == tenant_id,
            InvoiceCase.status != "deleted",
        )
    )
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    filename = payload.filename
    media_type = payload.media_type.lower()
    extension = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if (
        any(char in filename for char in ("/", "\\"))
        or any(ord(char) < 32 or ord(char) == 127 for char in filename)
        or MEDIA_BY_EXTENSION.get(extension) != media_type
        or payload.byte_size > get_settings().max_document_size_bytes
    ):
        raise HTTPException(status_code=422, detail="Unsupported or invalid document")

    document_id = uuid4()
    object_key = f"tenants/{tenant_id}/cases/{case_id}/{document_id}"
    document = Document(
        id=document_id,
        tenant_id=tenant_id,
        case_id=case_id,
        filename=filename,
        document_type=payload.document_type,
        media_type=media_type,
        byte_size=payload.byte_size,
        object_key=object_key,
    )
    db.add(document)
    db.commit()
    try:
        upload_url = storage.create_upload_url(object_key, media_type)
    except Exception as exc:
        db.delete(document)
        db.commit()
        raise HTTPException(status_code=503, detail="Document storage is unavailable") from exc
    return UploadTarget(
        document_id=document_id,
        status=document.status,
        upload_url=upload_url,
        required_headers={"Content-Type": media_type},
    )


@router.post(
    "/documents/{document_id}/complete",
    response_model=DocumentRead,
    dependencies=[Depends(write_tenant)],
)
def complete_document_upload(
    tenant_id: UUID,
    document_id: UUID,
    db: Annotated[Session, Depends(get_session)],
) -> Document:
    document = _get_document(db, tenant_id, document_id)
    if document.status in {"queued", "stored"}:
        return document
    if document.status not in {"pending_upload", "uploaded"} or not document.object_key:
        raise HTTPException(status_code=409, detail="Document cannot be completed")
    try:
        metadata = storage.head_document(document.object_key)
        signature = storage.read_signature(document.object_key)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="Uploaded document is unavailable") from exc

    expected = SIGNATURES.get(document.media_type or "")
    if (
        metadata.get("ContentLength") != document.byte_size
        or metadata.get("ContentType") != document.media_type
        or expected is None
        or not signature.startswith(expected)
    ):
        storage.delete_document(document.object_key)
        document.status = "failed"
        document.failure_code = "invalid_upload"
        db.commit()
        raise HTTPException(status_code=422, detail="Uploaded document failed validation")

    document.status = "queued"
    db.commit()
    try:
        queue.enqueue_document(str(tenant_id), str(document.id), document.object_key)
    except Exception as exc:
        document.status = "uploaded"
        db.commit()
        raise HTTPException(
            status_code=503, detail="Document processing queue is unavailable"
        ) from exc
    return document


@router.get(
    "/cases/{case_id}/documents",
    response_model=list[DocumentRead],
    dependencies=[Depends(read_tenant)],
)
def list_case_documents(
    tenant_id: UUID,
    case_id: UUID,
    db: Annotated[Session, Depends(get_session)],
) -> Sequence[Document]:
    return db.scalars(
        select(Document)
        .where(
            Document.tenant_id == tenant_id,
            Document.case_id == case_id,
            Document.status != "deleted",
        )
        .order_by(Document.created_at.desc())
    ).all()


@router.get(
    "/documents/{document_id}",
    response_model=DocumentLocation,
    dependencies=[Depends(read_tenant)],
)
def get_document(
    tenant_id: UUID,
    document_id: UUID,
    db: Annotated[Session, Depends(get_session)],
) -> DocumentLocation:
    document = _get_document(db, tenant_id, document_id)
    if document.status not in {"queued", "stored"} or not document.object_key:
        raise HTTPException(status_code=409, detail="Document is not available for download")
    return DocumentLocation.model_validate(
        {
            **DocumentRead.model_validate(document).model_dump(),
            "download_url": storage.create_download_url(document.object_key),
        }
    )


@router.post(
    "/documents/{document_id}/verify",
    response_model=DocumentRead,
    dependencies=[Depends(write_tenant)],
)
def verify_document(
    tenant_id: UUID,
    document_id: UUID,
    db: Annotated[Session, Depends(get_session)],
    membership: Annotated[Membership, Depends(write_tenant)],
) -> Document:
    document = _get_document(db, tenant_id, document_id)
    if document.document_type == "invoice":
        raise HTTPException(status_code=422, detail="Procurement verification is for POs and GRNs")
    if document.verified_at is not None:
        return document
    latest_extraction = db.scalar(
        select(ExtractionRun.status)
        .where(
            ExtractionRun.tenant_id == tenant_id,
            ExtractionRun.document_id == document_id,
        )
        .order_by(ExtractionRun.run_number.desc())
        .limit(1)
    )
    if document.status != "stored" or latest_extraction != "succeeded":
        raise HTTPException(status_code=409, detail="Complete OCR extraction before verification")
    document.verified_at = datetime.now(UTC)
    document.verified_by_id = membership.user_id
    db.commit()
    db.refresh(document)
    return document


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(write_tenant)],
)
def delete_document(
    tenant_id: UUID,
    document_id: UUID,
    db: Annotated[Session, Depends(get_session)],
) -> None:
    document = _get_document(db, tenant_id, document_id)
    if document.object_key:
        storage.delete_document(document.object_key)
    document.status = "deleted"
    document.failure_code = None
    db.commit()
