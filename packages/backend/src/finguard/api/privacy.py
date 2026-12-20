from datetime import UTC, date, datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Annotated, cast
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from finguard.auth import require_tenant_roles
from finguard.config import get_settings
from finguard.database import get_session
from finguard.models import AnonymizedDocumentContent, Document, PolicyChunk, PolicyDocument
from finguard.models.identity import Membership
from finguard.ocr.provider import get_ocr_provider
from finguard.policies.chunking import chunk_policy
from finguard.policies.embeddings import EmbeddingError, get_embedding_provider
from finguard.schemas.privacy import (
    AnonymizedContentRead,
    PolicyCreate,
    PolicyRead,
    PolicySearchRequest,
    PolicySearchResult,
)
from finguard.storage import store_private_bytes

router = APIRouter(prefix="/api/v1/tenants/{tenant_id}", tags=["privacy-and-policies"])
read_tenant = require_tenant_roles("admin", "member", "approver")
write_tenant = require_tenant_roles("admin", "member")
admin_tenant = require_tenant_roles("admin")


@router.get(
    "/documents/{document_id}/anonymized-content",
    response_model=AnonymizedContentRead,
    dependencies=[Depends(read_tenant)],
)
def get_anonymized_content(
    tenant_id: UUID,
    document_id: UUID,
    db: Annotated[Session, Depends(get_session)],
) -> AnonymizedDocumentContent:
    content = db.scalar(
        select(AnonymizedDocumentContent)
        .join(
            Document,
            (Document.id == AnonymizedDocumentContent.document_id)
            & (Document.tenant_id == AnonymizedDocumentContent.tenant_id),
        )
        .where(
            AnonymizedDocumentContent.tenant_id == tenant_id,
            AnonymizedDocumentContent.document_id == document_id,
            Document.status != "deleted",
        )
        .order_by(AnonymizedDocumentContent.created_at.desc())
        .limit(1)
    )
    if content is None:
        raise HTTPException(status_code=404, detail="Anonymized content not found")
    return content


@router.post("/policies", response_model=PolicyRead, status_code=status.HTTP_201_CREATED)
def create_policy(
    tenant_id: UUID,
    payload: PolicyCreate,
    db: Annotated[Session, Depends(get_session)],
    membership: Annotated[Membership, Depends(write_tenant)],
) -> PolicyDocument:
    if payload.source_object_key:
        expected_prefix = f"tenants/{tenant_id}/policy-sources/{membership.user_id}/"
        if not payload.source_object_key.startswith(expected_prefix):
            raise HTTPException(status_code=422, detail="Policy source upload is invalid")
    if payload.effective_until and payload.effective_until < payload.effective_from:
        raise HTTPException(status_code=422, detail="Policy effective date range is invalid")
    provider = get_embedding_provider()
    chunks = chunk_policy(payload.content)
    try:
        vectors = provider.embed_many(chunks)
    except EmbeddingError as exc:
        raise HTTPException(
            status_code=503, detail="Policy embedding service is unavailable"
        ) from exc
    latest = (
        db.scalar(
            select(func.max(PolicyDocument.version)).where(
                PolicyDocument.tenant_id == tenant_id,
                PolicyDocument.policy_key == payload.policy_key,
            )
        )
        or 0
    )
    policy = PolicyDocument(
        tenant_id=tenant_id,
        policy_key=payload.policy_key,
        version=latest + 1,
        title=payload.title,
        status="draft",
        effective_from=payload.effective_from,
        effective_until=payload.effective_until,
        source_reference=payload.source_reference,
        source_object_key=payload.source_object_key,
        source_filename=payload.source_filename,
        source_media_type=payload.source_media_type,
        content_sha256=sha256(payload.content.encode()).hexdigest(),
        embedding_provider=provider.name,
        embedding_model=provider.model,
        created_by_id=membership.user_id,
    )
    db.add(policy)
    db.flush()
    db.add_all(
        [
            PolicyChunk(
                tenant_id=tenant_id,
                policy_document_id=policy.id,
                chunk_index=index,
                chunk_text=chunk,
                embedding=vector,
            )
            for index, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True))
        ]
    )
    db.commit()
    db.refresh(policy)
    return policy


@router.post("/policies/upload-preview")
async def upload_policy_preview(
    tenant_id: UUID,
    membership: Annotated[Membership, Depends(admin_tenant)],
    file: Annotated[UploadFile, File()],
) -> dict[str, str]:
    settings = get_settings()
    filename = Path(file.filename or "policy").name[:255]
    media_type = file.content_type or ""
    if media_type == "application/pdf" and filename.lower().endswith(".pdf"):
        allowed = "application/pdf"
    elif (
        media_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        and filename.lower().endswith(".docx")
    ):
        allowed = media_type
    else:
        raise HTTPException(status_code=415, detail="Upload a PDF or DOCX policy file")
    content = await file.read(settings.max_document_size_bytes + 1)
    if not content or len(content) > settings.max_document_size_bytes:
        raise HTTPException(
            status_code=413, detail="Policy file is empty or exceeds the 20 MiB limit"
        )
    if (allowed == "application/pdf" and not content.startswith(b"%PDF-")) or (
        allowed.endswith("wordprocessingml.document") and not content.startswith(b"PK\x03\x04")
    ):
        raise HTTPException(status_code=415, detail="File content does not match its declared type")
    object_key = f"tenants/{tenant_id}/policy-sources/{membership.user_id}/{uuid4().hex}/{filename}"
    try:
        if allowed == "application/pdf":
            from pypdf import PdfReader

            text = "\n".join(
                page.extract_text() or "" for page in PdfReader(BytesIO(content)).pages
            ).strip()
        else:
            from docx import Document as WordDocument

            text = "\n".join(
                paragraph.text for paragraph in WordDocument(BytesIO(content)).paragraphs
            ).strip()
    except Exception as exc:
        raise HTTPException(
            status_code=422, detail="The policy document could not be read"
        ) from exc
    try:
        store_private_bytes(object_key, content, allowed)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Policy source storage is unavailable") from exc
    if not text:
        try:
            settings_bucket = settings.s3_bucket
            result = get_ocr_provider().detect_text(settings_bucket, object_key, uuid4())
            text = "\n".join(line.text for line in result.lines).strip()
        except Exception as exc:
            raise HTTPException(
                status_code=422, detail="No text was extracted from this policy document"
            ) from exc
    return {
        "filename": filename,
        "media_type": allowed,
        "source_object_key": object_key,
        "content": text,
    }


@router.get("/policies", response_model=list[PolicyRead], dependencies=[Depends(read_tenant)])
def list_policies(
    tenant_id: UUID, db: Annotated[Session, Depends(get_session)]
) -> list[PolicyDocument]:
    return list(
        db.scalars(
            select(PolicyDocument)
            .where(PolicyDocument.tenant_id == tenant_id)
            .order_by(PolicyDocument.policy_key, PolicyDocument.version.desc())
        ).all()
    )


@router.post("/policies/{policy_id}/approve", response_model=PolicyRead)
def approve_policy(
    tenant_id: UUID,
    policy_id: UUID,
    db: Annotated[Session, Depends(get_session)],
    membership: Annotated[Membership, Depends(admin_tenant)],
) -> PolicyDocument:
    policy = db.scalar(
        select(PolicyDocument).where(
            PolicyDocument.id == policy_id, PolicyDocument.tenant_id == tenant_id
        )
    )
    if policy is None:
        raise HTTPException(status_code=404, detail="Policy not found")
    if policy.status != "draft":
        raise HTTPException(status_code=409, detail="Only draft policies can be approved")
    policy.status = "approved"
    policy.approved_by_id = membership.user_id
    policy.approved_at = datetime.now(UTC)
    db.commit()
    db.refresh(policy)
    return policy


@router.post(
    "/policies/search",
    response_model=list[PolicySearchResult],
    dependencies=[Depends(read_tenant)],
)
def search_policies(
    tenant_id: UUID,
    payload: PolicySearchRequest,
    db: Annotated[Session, Depends(get_session)],
) -> list[PolicySearchResult]:
    provider = get_embedding_provider()
    try:
        query_vector = provider.embed(payload.query)
    except EmbeddingError as exc:
        raise HTTPException(
            status_code=503, detail="Policy embedding service is unavailable"
        ) from exc
    today = date.today()
    distance = PolicyChunk.embedding.cosine_distance(query_vector)
    rows = db.execute(
        select(PolicyDocument, PolicyChunk, distance.label("distance"))
        .join(
            PolicyChunk,
            (PolicyChunk.policy_document_id == PolicyDocument.id)
            & (PolicyChunk.tenant_id == PolicyDocument.tenant_id),
        )
        .where(
            PolicyDocument.tenant_id == tenant_id,
            PolicyChunk.tenant_id == tenant_id,
            PolicyDocument.status == "approved",
            PolicyDocument.effective_from <= today,
            or_(PolicyDocument.effective_until.is_(None), PolicyDocument.effective_until >= today),
            PolicyDocument.embedding_provider == provider.name,
            PolicyDocument.embedding_model == provider.model,
        )
        .order_by(distance)
        .limit(payload.limit)
    ).all()
    results: list[PolicySearchResult] = []
    for row in rows:
        policy = cast(PolicyDocument, row[0])
        chunk = cast(PolicyChunk, row[1])
        distance_value = float(row[2])
        results.append(
            PolicySearchResult(
                policy_id=policy.id,
                policy_key=policy.policy_key,
                version=policy.version,
                title=policy.title,
                source_reference=policy.source_reference,
                effective_from=policy.effective_from,
                effective_until=policy.effective_until,
                chunk_index=chunk.chunk_index,
                text=chunk.chunk_text,
                similarity=1 - distance_value,
            )
        )
    return results
