"""Single typed LangGraph workflow for evidence-grounded report explanations."""

from typing import Any, NotRequired, TypedDict, cast
from uuid import UUID

from finguard.workflow.reporting import ReportDraft, ReportGenerationError, ReportGenerator
from finguard.workflow.retrieval import PolicyRetrievalError, retrieve_policy_evidence
from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

PROMPT_VERSION = "2"


class WorkflowState(TypedDict):
    tenant_id: str
    context: dict[str, object]
    finding_ids: list[str]
    policy_evidence: NotRequired[list[dict[str, object]]]
    policy_evidence_by_finding: NotRequired[dict[str, list[str]]]
    report: NotRequired[dict[str, object]]
    status: NotRequired[str]
    failure_code: NotRequired[str | None]


def build_report_workflow(db: Session, generator: ReportGenerator) -> Any:
    def retrieve_node(state: WorkflowState) -> dict[str, object]:
        findings = cast(list[dict[str, object]], state["context"].get("findings", []))
        try:
            evidence, evidence_by_finding = retrieve_policy_evidence(
                db, UUID(state["tenant_id"]), findings
            )
        except PolicyRetrievalError:
            return {"status": "failed", "failure_code": "policy_retrieval_failed"}
        return {
            "policy_evidence": evidence,
            "policy_evidence_by_finding": evidence_by_finding,
        }

    def generate_node(state: WorkflowState) -> dict[str, object]:
        if state.get("status") == "failed":
            return {}
        context = dict(state["context"])
        policy_evidence = state.get("policy_evidence", [])
        evidence_by_id = {str(item["id"]): item for item in policy_evidence}
        context["approved_policy_evidence"] = policy_evidence
        context["approved_policy_evidence_by_finding"] = {
            finding_id: [evidence_by_id[evidence_id] for evidence_id in evidence_ids]
            for finding_id, evidence_ids in state.get("policy_evidence_by_finding", {}).items()
        }
        try:
            draft = generator.generate(context)
        except ReportGenerationError:
            return {"status": "failed", "failure_code": "report_generation_failed"}
        except Exception:
            return {"status": "failed", "failure_code": "report_generation_failed"}
        return {"report": draft.model_dump(mode="json")}

    def verify_node(state: WorkflowState) -> dict[str, object]:
        if state.get("status") == "failed":
            return {}
        report = ReportDraft.model_validate(state.get("report"))
        expected = set(state["finding_ids"])
        actual = [item.finding_id for item in report.explanations]
        policy_ids = {
            str(item["id"])
            for item in state.get("policy_evidence", [])
            if isinstance(item, dict) and item.get("id")
        }
        allowed_summary_ids = expected | policy_ids
        if len(actual) != len(set(actual)) or set(actual) != expected:
            return {"status": "failed", "failure_code": "report_findings_unverified"}
        if not set(report.summary_evidence_ids) <= allowed_summary_ids:
            return {"status": "failed", "failure_code": "report_evidence_unverified"}
        if expected:
            # The summary is grounded in the deterministic findings, not model-chosen IDs.
            state_report = report.model_copy(update={"summary_evidence_ids": sorted(expected)})
        else:
            state_report = report
        evidence_by_finding = state.get("policy_evidence_by_finding", {})
        if any(
            not set(item.policy_evidence_ids) <= set(evidence_by_finding.get(item.finding_id, []))
            for item in report.explanations
        ):
            return {"status": "failed", "failure_code": "report_evidence_unverified"}
        return {
            "report": state_report.model_dump(mode="json"),
            "status": "completed",
            "failure_code": None,
        }

    builder = StateGraph(WorkflowState)
    builder.add_node("retrieve_approved_policies", retrieve_node)
    builder.add_node("generate_structured_report", generate_node)
    builder.add_node("verify_evidence", verify_node)
    builder.add_edge(START, "retrieve_approved_policies")
    builder.add_edge("retrieve_approved_policies", "generate_structured_report")
    builder.add_edge("generate_structured_report", "verify_evidence")
    builder.add_edge("verify_evidence", END)
    return builder.compile()
