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
    db: Session, tenant_id: UUID, findings: list[dict[str, object]]
) -> tuple[list[dict[str, object]], dict[str, list[str]]]:
    applicable = [finding for finding in findings if finding.get("code") != "DOCUMENT_NOT_INVOICE"]
    if not applicable:
        return [], {}

    provider = get_embedding_provider()
    finding_ids = [str(finding.get("id", "")) for finding in applicable]
    queries = [
        " ".join(
            part
            for part in (
                str(finding.get("code", "")).replace("_", " ").lower(),
                str(finding.get("field") or "").replace("_", " ").lower(),
                str(finding.get("message", "")),
                "policy",
            )
            if part
        )
        for finding in applicable
    ]
    try:
        vectors = provider.embed_many(queries)
    except EmbeddingError as exc:
        raise PolicyRetrievalError("policy_embedding_failed") from exc
    if len(vectors) != len(applicable):
        raise PolicyRetrievalError("policy_embedding_failed")

    today = date.today()
    candidates: dict[str, tuple[float, dict[str, object]]] = {}
    finding_matches: dict[str, list[tuple[str, float]]] = {}
    for finding_id, vector in zip(finding_ids, vectors, strict=True):
        distance = PolicyChunk.embedding.cosine_distance(vector)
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
                or_(
                    PolicyDocument.effective_until.is_(None),
                    PolicyDocument.effective_until >= today,
                ),
                PolicyDocument.embedding_provider == provider.name,
                PolicyDocument.embedding_model == provider.model,
            )
            .order_by(distance)
            .limit(2)
        ).all()
        matches: list[tuple[str, float]] = []
        for row in rows:
            policy = cast(PolicyDocument, row[0])
            chunk = cast(PolicyChunk, row[1])
            similarity = 1 - float(row[2])
            evidence_id = f"policy:{policy.id}:v{policy.version}:c{chunk.chunk_index}"
            matches.append((evidence_id, similarity))
            if evidence_id not in candidates or similarity > candidates[evidence_id][0]:
                candidates[evidence_id] = (
                    similarity,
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
                    },
                )
        finding_matches[finding_id] = matches

    retained = sorted(candidates.items(), key=lambda item: item[1][0], reverse=True)[:10]
    retained_ids = {evidence_id for evidence_id, _ in retained}
    evidence = [item for _, (_, item) in retained]
    evidence_by_finding = {
        finding_id: [evidence_id for evidence_id, _ in matches if evidence_id in retained_ids]
        for finding_id, matches in finding_matches.items()
    }
    return evidence, evidence_by_finding
