from datetime import date, timedelta
from types import SimpleNamespace
from uuid import uuid4

from finguard.models import Membership, PolicyChunk, PolicyDocument, Tenant, User
from finguard.policies.embeddings import MockEmbeddingProvider
from finguard.workflow.graph import build_report_workflow
from finguard.workflow.reporting import FindingExplanation, ReportDraft
from finguard.workflow.retrieval import retrieve_policy_evidence


class FakeEmbeddingProvider:
    name = "test"
    model = "test-model"

    def __init__(self) -> None:
        self.queries: list[str] = []

    def embed(self, text: str) -> list[float]:
        return self.embed_many([text])[0]

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        self.queries = texts
        return [[1.0] for _ in texts]


class FakeResult:
    def __init__(self, rows: list[tuple[object, object, float]]) -> None:
        self.rows = rows

    def all(self) -> list[tuple[object, object, float]]:
        return self.rows


class FakeSession:
    def __init__(self, rows: list[list[tuple[object, object, float]]]) -> None:
        self.rows = rows
        self.statements = []

    def execute(self, statement):
        self.statements.append(statement)
        return FakeResult(self.rows.pop(0))


def _row(policy_id, chunk_index: int, distance: float):
    policy = SimpleNamespace(
        id=policy_id,
        policy_key="invoice-controls",
        version=1,
        title="Invoice controls",
        source_reference="Finance Manual",
        effective_from=date.today(),
        effective_until=None,
    )
    chunk = SimpleNamespace(chunk_index=chunk_index, chunk_text=f"Policy clause {chunk_index}")
    return policy, chunk, distance


def test_retrieval_batches_safe_finding_queries_and_deduplicates_evidence(monkeypatch) -> None:
    provider = FakeEmbeddingProvider()
    monkeypatch.setattr("finguard.workflow.retrieval.get_embedding_provider", lambda: provider)
    shared_policy = uuid4()
    session = FakeSession(
        [
            [_row(shared_policy, 0, 0.1), _row(shared_policy, 1, 0.2)],
            [_row(shared_policy, 0, 0.05), _row(shared_policy, 2, 0.3)],
        ]
    )
    findings = [
        {
            "id": "finding-a",
            "code": "UNIT_PRICE_MISMATCH",
            "field": "unit_price",
            "message": "Invoice unit price differs from purchase order beyond tolerance.",
            "evidence": {"observed": "999999.00", "vendor_name": "Private Supplier"},
        },
        {
            "id": "finding-b",
            "code": "GRN_MISSING",
            "field": None,
            "message": "No GRN is recorded; this is incomplete evidence.",
            "evidence": {"vendor_name": "Private Supplier"},
        },
    ]

    evidence, evidence_by_finding = retrieve_policy_evidence(session, uuid4(), findings)

    assert len(provider.queries) == 2
    assert "unit price mismatch" in provider.queries[0].lower()
    assert "999999.00" not in " ".join(provider.queries)
    assert "Private Supplier" not in " ".join(provider.queries)
    assert len(evidence) == 3
    shared_id = f"policy:{shared_policy}:v1:c0"
    assert evidence_by_finding == {
        "finding-a": [shared_id, f"policy:{shared_policy}:v1:c1"],
        "finding-b": [shared_id, f"policy:{shared_policy}:v1:c2"],
    }
    statement = str(session.statements[0])
    assert "policy_documents.tenant_id" in statement
    assert "policy_documents.status" in statement
    assert "policy_documents.effective_from" in statement
    assert "policy_documents.effective_until" in statement


def test_retrieval_caps_report_evidence_at_ten(monkeypatch) -> None:
    provider = FakeEmbeddingProvider()
    monkeypatch.setattr("finguard.workflow.retrieval.get_embedding_provider", lambda: provider)
    findings = [{"id": f"finding-{index}", "code": "TEST", "message": "test"} for index in range(6)]
    session = FakeSession([[_row(uuid4(), 0, 0.1), _row(uuid4(), 1, 0.2)] for _ in range(6)])

    evidence, evidence_by_finding = retrieve_policy_evidence(session, uuid4(), findings)

    assert len(evidence) == 10
    evidence_ids = {str(item["id"]) for item in evidence}
    assert all(set(ids) <= evidence_ids for ids in evidence_by_finding.values())


def test_database_retrieval_excludes_other_tenant_draft_future_and_other_model(
    db_session, tenant, user, monkeypatch
):
    provider = MockEmbeddingProvider("retrieval-test", dimensions=1536)
    monkeypatch.setattr("finguard.workflow.retrieval.get_embedding_provider", lambda: provider)
    other_tenant = Tenant(name="Other company", slug=f"other-{uuid4()}")
    other_user = User(email=f"{uuid4()}@example.test")
    db_session.add_all([other_tenant, other_user])
    db_session.flush()
    db_session.add(Membership(tenant_id=other_tenant.id, user_id=other_user.id, role="admin"))
    db_session.flush()

    def add_policy(policy_tenant, creator, *, status="approved", effective_from=None, model=None):
        policy = PolicyDocument(
            tenant_id=policy_tenant.id,
            policy_key=f"policy-{uuid4()}",
            version=1,
            title=f"{status} policy {model or provider.model}",
            status=status,
            effective_from=effective_from or date.today(),
            content_sha256="a" * 64,
            embedding_provider=provider.name,
            embedding_model=model or provider.model,
            created_by_id=creator.id,
        )
        db_session.add(policy)
        db_session.flush()
        db_session.add(
            PolicyChunk(
                tenant_id=policy_tenant.id,
                policy_document_id=policy.id,
                chunk_index=0,
                chunk_text="Duplicate invoice controls require vendor and invoice checks.",
                embedding=provider.embed(
                    "Duplicate invoice controls require vendor and invoice checks."
                ),
            )
        )
        return policy

    allowed = add_policy(tenant, user)
    add_policy(tenant, user, status="draft")
    add_policy(tenant, user, effective_from=date.today() + timedelta(days=1))
    add_policy(tenant, user, model="old-embedding")
    add_policy(other_tenant, other_user)

    evidence, evidence_by_finding = retrieve_policy_evidence(
        db_session,
        tenant.id,
        [
            {
                "id": "duplicate-finding",
                "code": "DUPLICATE_INVOICE",
                "field": "document_number",
                "message": "Another tenant invoice has the same vendor and invoice number.",
            }
        ],
    )

    assert [item["policy_id"] for item in evidence] == [str(allowed.id)]
    assert evidence_by_finding["duplicate-finding"] == [f"policy:{allowed.id}:v1:c0"]


def test_report_rejects_policy_evidence_from_another_finding(monkeypatch) -> None:
    evidence = [
        {"id": "policy:one", "text": "Unit price policy."},
        {"id": "policy:two", "text": "Receipt policy."},
    ]
    monkeypatch.setattr(
        "finguard.workflow.graph.retrieve_policy_evidence",
        lambda *_args: (evidence, {"finding-a": ["policy:one"], "finding-b": ["policy:two"]}),
    )

    class CrossCitingGenerator:
        provider = "test"
        model = "test-model"

        def generate(self, _context):
            return ReportDraft(
                summary="Review policy evidence.",
                summary_evidence_ids=["finding-a", "policy:one"],
                explanations=[
                    FindingExplanation(
                        finding_id="finding-a",
                        explanation="Review this discrepancy.",
                        policy_evidence_ids=["policy:two"],
                    )
                ],
            )

    workflow = build_report_workflow(FakeSession([]), CrossCitingGenerator())
    state = workflow.invoke(
        {
            "tenant_id": str(uuid4()),
            "context": {"findings": [{"id": "finding-a", "code": "UNIT_PRICE_MISMATCH"}]},
            "finding_ids": ["finding-a"],
        }
    )

    assert state["failure_code"] == "report_evidence_unverified"


def test_report_summary_citations_are_derived_from_findings(monkeypatch) -> None:
    monkeypatch.setattr("finguard.workflow.graph.retrieve_policy_evidence", lambda *_args: ([], {}))

    class MissingSummaryCitations:
        provider = "test"
        model = "test-model"

        def generate(self, _context):
            return ReportDraft(
                summary="Review the deterministic finding.",
                summary_evidence_ids=[],
                explanations=[
                    FindingExplanation(finding_id="finding-a", explanation="Review this.")
                ],
            )

    state = build_report_workflow(FakeSession([]), MissingSummaryCitations()).invoke(
        {
            "tenant_id": str(uuid4()),
            "context": {"findings": [{"id": "finding-a", "code": "GSTIN_INVALID"}]},
            "finding_ids": ["finding-a"],
        }
    )
    assert state["status"] == "completed"
    assert state["report"]["summary_evidence_ids"] == ["finding-a"]
