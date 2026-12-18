"""Policy evidence retrieval for the report workflow."""

from datetime import date
from typing import cast
from uuid import UUID

from finguard.models import PolicyChunk, PolicyDocument
from finguard.policies.embeddings import EmbeddingError, get_embedding_provider
from sqlalchemy import or_, select
from sqlalchemy.orm import Session


class PolicyRetrievalError(RuntimeError):
    pass


def retrieve_policy_evidence(
    db: Session, tenant_id: UUID, query: str, *, limit: int = 3
) -> list[dict[str, object]]:
    provider = get_embedding_provider()
    try:
        vector = provider.embed(query)
    except EmbeddingError as exc:
        raise PolicyRetrievalError("policy_embedding_failed") from exc
    distance = PolicyChunk.embedding.cosine_distance(vector)
    today = date.today()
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
        .limit(limit)
    ).all()
    evidence: list[dict[str, object]] = []
    for row in rows:
        policy = cast(PolicyDocument, row[0])
        chunk = cast(PolicyChunk, row[1])
        evidence_id = f"policy:{policy.id}:v{policy.version}:c{chunk.chunk_index}"
        evidence.append(
            {
                "id": evidence_id,
                "policy_id": str(policy.id),
                "policy_key": policy.policy_key,
                "version": policy.version,
                "title": policy.title,
                "source_reference": policy.source_reference,
                "chunk_index": chunk.chunk_index,
                "text": chunk.chunk_text,
                "effective_from": policy.effective_from.isoformat(),
                "effective_until": policy.effective_until.isoformat()
                if policy.effective_until
                else None,
            }
        )
    return evidence
