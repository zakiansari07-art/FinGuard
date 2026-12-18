# FinGuard architecture

## Goals and safety boundary

FinGuard supports Indian SME accounts payable review: upload invoice, PO and GRN documents; extract data; run deterministic checks and reconciliation; explain findings with approved internal policies; obtain a human decision; and produce an auditable report. The MVP supports INR/GST invoices, vendor manual entry and CSV import, one invoice against one PO, and one approval stage.

Python owns validation and reconciliation. AI explains persisted findings and produces structured reports. AI cannot approve invoices, execute payments, modify bank details or permissions, or run arbitrary SQL/code. No payment execution or automatic approval is in scope.

## System and data flow

Use a modular monolith with separate web, API and worker processes. The API and worker share application and domain packages. PostgreSQL is the system of record, private S3 stores originals and derived artifacts, and SQS carries job identifiers and object keys.

```mermaid
flowchart LR
    U[User] --> W[Next.js web]
    W --> A[FastAPI /api/v1]
    A --> DB[(PostgreSQL + pgvector)]
    A --> S3[(Private S3)]
    A --> Q[SQS]
    Q --> J[Python worker]
    J --> S3
    J --> OCR[Textract adapter]
    J --> D[Deterministic validation and reconciliation]
    D --> DB
    D --> G[LangGraph report workflow]
    G --> P[Authorized policy retrieval]
    G --> DB
    A --> AU[Append-only audit events]
    J --> AU
```

Upload creates a tenant-owned document record and a short-lived private upload target. The worker processes the object idempotently: OCR and extraction, persistence, deterministic checks, then optional AI explanation of the saved results. A human reviews evidence and findings and records the decision through a separate API operation. Failures remain visible as job/document states and do not produce a successful report.

## Components and repository layout

```text
apps/web/                 Next.js, TypeScript and Tailwind UI
services/api/             FastAPI startup, routes and dependency wiring
services/worker/          Queue consumer and job entrypoint
packages/backend/         Python domain, application services, schemas,
                          persistence and infrastructure adapters
infra/terraform/          Optional AWS infrastructure
docs/                     Architecture, roadmap, status and operations docs
docker-compose.yml        Local application and dependency stack
```

Within `packages/backend`, keep domain rules independent of providers. Application services orchestrate use cases; repositories own persistence queries and tenant filters; Pydantic schemas define API/job boundaries; adapters implement database, S3, SQS, OCR, identity, embeddings and LLM access. Add interfaces and dependency injection at replaceable boundaries, without splitting the product into microservices.

## Database entities and relationships

Use UUID identifiers, explicit tenant ownership for business data, foreign keys, database constraints and migrations. Scope repository operations by the authenticated tenant as well as constraining relationships in the database.

```mermaid
erDiagram
    TENANT ||--o{ MEMBERSHIP : has
    USER ||--o{ MEMBERSHIP : joins
    TENANT ||--o{ VENDOR : owns
    TENANT ||--o{ DOCUMENT : owns
    VENDOR ||--o{ INVOICE : issues
    DOCUMENT ||--o| INVOICE : extracted_as
    TENANT ||--o{ PURCHASE_ORDER : owns
    VENDOR ||--o{ PURCHASE_ORDER : receives
    PURCHASE_ORDER ||--o{ GOODS_RECEIPT : fulfilled_by
    INVOICE ||--o{ RECONCILIATION_RUN : analyzed_by
    PURCHASE_ORDER ||--o{ RECONCILIATION_RUN : compared_with
    RECONCILIATION_RUN ||--o{ FINDING : reports
    INVOICE ||--o{ APPROVAL : reviewed_by
    USER ||--o{ APPROVAL : decides
    TENANT ||--o{ POLICY : authorizes
    TENANT ||--o{ AUDIT_EVENT : records
    TENANT ||--o{ JOB : schedules
```

Entities: tenants; users and tenant memberships/roles; vendors; documents; invoice headers and line items; purchase orders and lines; goods receipts and lines; reconciliation runs and findings; approvals; append-only audit events; versioned policies and embeddings; and background jobs. Keep line items and raw extraction payloads structured, with JSON only for payloads that do not need relational querying. Monetary values use fixed precision and explicit currency (INR in the MVP). Tenant-aware uniqueness supports duplicate invoice detection; job idempotency keys prevent duplicate effects. Audit events cannot be updated or deleted through application operations. Initially associate one invoice with one PO; support multiple GRNs against a PO where practical.

## API boundaries

All REST routes are under `/api/v1`; handlers authenticate, validate schemas and delegate to application services. The initial route modules are:

- `vendors`: create, list and CSV import.
- `documents`: initiate upload, inspect processing state, and request authorized document access.
- `invoices`, `purchase_orders`, `goods_receipts`: read case and procurement data.
- `reconciliation`: request/run analysis and retrieve findings and reports.
- `policies`: manage approved policy versions and indexing; retrieval always enforces tenant authorization.
- `approvals`: record approve/reject, actor, timestamp and reason for the analyzed version.
- `audit`: retrieve authorized audit history.

The API returns a document ID and short-lived upload target; document bytes do not pass through the queue. Queue messages carry identifiers/keys, not file contents. Approval is an explicit backend business operation and never invokes payment. The worker and API both write auditable state transitions.

## Local and AWS deployment mapping

| Concern | Local | Optional AWS |
| --- | --- | --- |
| Web/API/worker | Docker Compose processes | ECS Fargate; images in ECR |
| Data | PostgreSQL + pgvector container | RDS PostgreSQL + pgvector |
| Object storage | LocalStack S3 | Private S3, KMS encryption |
| Jobs | LocalStack SQS | SQS and dead-letter queue |
| OCR | Mock Textract adapter | Amazon Textract |
| Identity | Development-only auth | Cognito JWT verification |
| Secrets/keys | Local environment secrets | Secrets Manager and KMS |
| Network/ingress | Compose network | VPC, security groups and ALB |
| Logs/metrics | Container logs | CloudWatch |

Use the same Boto3 S3/SQS adapters locally and in AWS, configured by endpoint and credentials. Keep business logic common across environments. Terraform describes optional deployment only. Do not provision cloud resources without explicit approval; actual AWS permission/network checks are optional and use temporary resources only when separately approved.

## Security, PII and AI controls

- Verify production Cognito JWTs; enforce backend RBAC and tenant scoping on every access path. Local development authentication must not be accepted in production configuration.
- Use local-only `Bearer local:<user-uuid>` credentials in development. In production, verify Cognito access-token signatures, issuer, expiration, token use and app client ID; resolve the Cognito subject to a provisioned user and authorize through database membership roles (`admin`, `member`, `approver`). Approvers are read-only until approval APIs are implemented.
- Keep originals unchanged in private object storage. Apply Presidio Analyzer and Anonymizer to relevant extracted text before LLM transmission; do not send full original documents by default.
- Detect configurable Indian PII recognizers for PAN, Aadhaar, bank account numbers, phone numbers, emails and personal addresses. Preserve GSTIN, invoice identifiers and financial amounts when required for validation/reconciliation. Store/use separate anonymized LLM input; test both detection/redaction and false positives.
- Presidio reduces exposure but does not guarantee complete removal or prevent prompt injection. Treat document text, OCR, policies and user notes as untrusted; delimit and label evidence, apply instruction hierarchy, validate structured outputs, and require evidence references for AI claims.
- RAG returns only approved, versioned, tenant-authorized policies with traceable source metadata. Policy text is evidence, not authority to override deterministic rules.
- Restrict the single typed LangGraph workflow to retrieval and report generation. It has no approval, payment, bank-detail, permission, arbitrary SQL or code execution tools.
- Use least-privilege IAM, private storage, secrets management, structured logs that avoid sensitive payloads, timeouts, bounded retries, idempotent jobs and append-only audit events.

## Testing strategy and trade-offs

- Unit tests mock infrastructure and cover deterministic GST/arithmetic/vendor/duplicate checks, reconciliation tolerances, tenant scoping, PII recognition/anonymization, prompt-injection boundaries and job idempotency.
- API integration tests use HTTPX and PostgreSQL; migration checks start from an empty database.
- LocalStack integration tests exercise the same Boto3 S3/SQS adapters used in AWS.
- Playwright covers the user workflow through mandatory human approval, including failure states.
- CI runs Ruff, mypy, pytest and frontend checks. Cloud-specific deployment/permission checks remain optional.

Trade-offs: keep one deployable backend codebase with a separate worker process to isolate long jobs; use asynchronous processing for documents; keep deterministic checks authoritative and AI explanatory; use LocalStack for compatible S3/SQS APIs while mocking Textract and development identity; make AWS deployment optional to control cost and avoid persistent resources.

## Limits

The MVP does not integrate with ERPs, execute payments, automatically approve invoices, verify GSTIN registration against live government systems, or guarantee perfect OCR/PII detection. These limits must be visible in product behavior and documentation.
