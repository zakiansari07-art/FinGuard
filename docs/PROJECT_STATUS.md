# FinGuard — Project Status

**Overall status:** Milestone 15 in progress
**Current milestone:** 15 — Portfolio documentation and demonstration (in progress)
**Last updated:** 2026-12-19

## Project objective

Build a portfolio-quality, locally runnable Accounts Payable compliance and reconciliation copilot for Indian SMEs. Demonstrate clean engineering, AI orchestration, AWS integration, security, testing and documentation without maintaining a live AWS deployment.

## Milestone tracking

| # | Milestone | Status |
| --- | --- | --- |
| 1 | Architecture and technical design | Complete |
| 2 | Project foundation | Complete |
| 3 | Database and case management | Complete |
| 4 | Authentication and authorization | Complete |
| 5 | Document management and background jobs | Complete |
| 6 | OCR and information extraction | Complete |
| 7 | Deterministic validation | Complete |
| 8 | PO and GRN reconciliation | Complete |
| 9 | PII protection and policy RAG | Complete |
| 10 | LangGraph workflow and report generation | Complete |
| 11 | Human approval and audit | Complete |
| 12 | Frontend integration | Complete |
| 13 | Testing and hardening | Complete |
| 14 | Terraform and optional AWS deployment | Complete |
| 15 | Portfolio documentation and demonstration | In progress |

## Completed milestone: 1 — Architecture and technical design

**Status:** Complete; user approved on 2026-12-18.  
**Design:** [docs/ARCHITECTURE.md](ARCHITECTURE.md)

## Completed milestone: 2 — Project foundation

**Status:** Complete; user approved Milestone 3 on 2026-12-18.

### Deliverables

- [x] Repository structure for web, API, shared backend, worker, infrastructure, tests and docs
- [x] Docker Compose for API/web, PostgreSQL + pgvector, and LocalStack S3/SQS
- [x] FastAPI process entrypoint and Pydantic-backed environment configuration
- [x] PostgreSQL engine/readiness probe and initial Alembic migration setup
- [x] Liveness/readiness endpoints, JSON logging, sanitized error responses
- [x] Initial health tests and GitHub Actions lint/type/test jobs
- [x] Local setup and test commands documented

### Acceptance criteria

- [x] Developer can start the stack with documented Docker Compose commands (API, web, PostgreSQL and LocalStack containers running)
- [x] Database connectivity and migrations verified against PostgreSQL (`/ready` passed; `alembic upgrade head` succeeded)
- [x] Initial API tests pass (3 passed)
- [x] Ruff and mypy checks pass
- [x] Frontend lint and TypeScript checks pass
- [x] No secrets committed; `.env` is ignored and `.env.example` contains local-only defaults

**Files/components changed:** `.gitignore`, `.env.example`, `README.md`, `pyproject.toml`, `docker-compose.yml`, `alembic.ini`, `packages/backend/`, `services/api/`, `services/worker/`, `infra/terraform/`, `apps/web/`, `tests/test_health.py`, `.github/workflows/ci.yml`.  
**Checks run:** `pytest -q` — 3 passed; `ruff check packages/backend/src services/api` — passed; `mypy packages/backend/src services/api` — passed; `npm run lint` and `npm run typecheck` in the web container — passed; `docker compose ps` — API, web, PostgreSQL and LocalStack running; `docker compose exec -T api alembic upgrade head` — succeeded; API `/health`, `/api/v1`, `/ready` and web HTTP smoke checks — passed; Python compilation, YAML/JSON parsing and offline migration SQL generation — passed. The host pytest environment emitted an upstream AnyIO deprecation warning.  
**Known limitations:** Migration `0001_foundation` intentionally creates only Alembic version tracking; business tables belong to Milestone 3. The worker package is a placeholder until queue processing in Milestone 5. Ruff/mypy were installed temporarily in the API container for checks and are available in CI through the dev dependency group.  
**Next action:** Milestone 2 approved; completed Milestone 3.

## Completed milestone: 3 — Database and case management

**Status:** Complete; user approved Milestone 4 on 2026-12-18.

### Deliverables

- [x] SQLAlchemy models and Alembic migration for tenants, users, memberships, vendors, invoice cases, and documents
- [x] Tenant-scoped vendor create/list and case create/list/retrieve API endpoints
- [x] Tenant ownership enforced in API queries and composite database foreign keys
- [x] Database constraints and indexes for tenant slugs, case/vendor relationships, GSTIN duplicates, user email uniqueness, and document metadata
- [x] Session dependency and commit/rollback boundaries for write operations
- [x] PostgreSQL-backed CRUD, tenant isolation, duplicate, and invalid relationship tests

### Acceptance criteria

- [x] Migration succeeds from an empty PostgreSQL database
- [x] CRUD tests pass
- [x] Tenant ownership is enforced in application queries
- [x] Invalid relationships and duplicate vendor records are handled safely

**Files/components changed:** `packages/backend/src/finguard/models/`, `packages/backend/src/finguard/schemas/`, `packages/backend/src/finguard/api/case_management.py`, `packages/backend/src/finguard/database.py`, Alembic migration files, `tests/conftest.py`, `tests/test_case_management.py`, `.github/workflows/ci.yml`, `README.md`.  
**Checks run:** `pytest -q` against local PostgreSQL — 7 passed; `ruff check packages/backend/src services/api tests packages/backend/migrations` — passed; `mypy packages/backend/src services/api` — passed; `alembic upgrade head` from an empty temporary PostgreSQL database — passed; `alembic check` — no model/migration differences; Python compilation, YAML parsing, and `git diff --check` — passed. Alembic verification database was removed after the check. One upstream AnyIO deprecation warning remains in the host pytest environment.  
**Decisions:** Case and vendor routes use a tenant ID in the path and enforce tenant filters. Composite foreign keys also prevent cross-tenant vendor/case/document links. Vendor GSTIN values are trimmed by Pydantic and uppercased; structural GSTIN validation remains Milestone 7.  
**Known limitations:** Authentication and membership authorization arrive in Milestone 4; tenant-scoped case/vendor routes are local-development only until then. Document records exist, but upload/storage APIs are Milestone 5.  
**Next action:** Milestone 3 approved; completed Milestone 4.

## Completed milestone: 4 — Authentication and authorization

**Status:** Complete; user approved Milestone 5 on 2026-12-18.

### Deliverables

- [x] Local-only development bearer credentials
- [x] Cognito access-token verification using JWKS, RS256 signature, issuer, expiry, token use and app client ID
- [x] Cognito subject mapping to provisioned users
- [x] Tenant membership roles: admin, member and approver
- [x] Backend membership and role dependencies on tenant-scoped vendor/case endpoints
- [x] Tests for missing/invalid credentials, local-mode boundary, role permissions, Cognito claims/signatures and tenant isolation

### Acceptance criteria

- [x] Protected endpoints reject missing and invalid credentials
- [x] Authorization is enforced by backend dependencies
- [x] Cross-tenant access is rejected safely
- [x] Local authentication cannot be used outside local configuration

**Files/components changed:** `packages/backend/src/finguard/auth.py`, `packages/backend/src/finguard/config.py`, identity models and API guards, Alembic migration `0003_authentication`, `tests/conftest.py`, `tests/test_auth.py`, `tests/test_case_management.py`, `pyproject.toml`, `.env.example`, `docker-compose.yml`, `README.md`, `docs/ARCHITECTURE.md`.

**Checks run:** `pytest -q` against local PostgreSQL — 17 passed; Ruff and mypy — passed; `alembic upgrade head` from an empty temporary PostgreSQL database — passed; `alembic check` — no model/migration differences; API readiness — passed; Python compilation, Compose/CI YAML parsing, and `git diff --check` — passed. The host pytest environment emitted one upstream AnyIO deprecation warning. The temporary migration database was removed.

**Decisions:** Local authentication uses `Bearer local:<user-uuid>` only when `APP_ENV=local`. Cognito access tokens are validated against the configured issuer/client and map through `users.identity_subject`. Admin/member can write; approvers can read tenant case/vendor data and are reserved for approval actions in a later milestone.

**Known limitations:** User identity and tenant membership provisioning is currently an administrative database operation. Offline JWT verification does not detect token revocation before expiry; use short-lived access tokens. No real Cognito user pool or AWS resource was provisioned or tested.

**Next action:** Milestone 4 approved; Milestone 5 completed.

## Completed milestone: 5 — Document management and background jobs

**Status:** Complete; user approved Milestone 6 on 2026-12-18.

### Deliverables

- [x] Boto3 S3 adapter with private object keys, short-lived presigned PUT/GET URLs, internal and externally reachable LocalStack endpoints, and configurable AWS endpoints
- [x] Upload metadata validation for PDF, JPEG, and PNG; safe filenames; 20 MiB default limit; uploaded object size, content type, and signature verification
- [x] Tenant-scoped document create, completion, list, retrieve, and delete endpoints with admin/member write access and approver read access
- [x] Document processing SQS adapter; messages carry tenant/document IDs and opaque object keys only
- [x] Worker with conditional status transition for duplicate safety, SQS retries, and DLQ status handling
- [x] Migration `0004_document_jobs` and document statuses: pending upload, uploaded, queued, stored, failed, and deleted
- [x] LocalStack private bucket, CORS configuration, document queue with three-receive redrive policy, Compose worker service, and CI LocalStack service
- [x] LocalStack document lifecycle integration test and unit tests for validation, authorization, worker idempotency, and DLQ handling

### Acceptance criteria

- [x] Documents upload through a presigned S3 URL, can be retrieved through a short-lived download URL, and can be deleted
- [x] LocalStack and AWS use the same Boto3 adapter code with endpoint/configuration changes
- [x] Queue messages contain identifiers and object keys, not document contents
- [x] Duplicate processing does not transition a stored document again
- [x] Unsupported, oversized, unsafe-name, and signature-mismatched uploads are rejected

**Files/components changed:** `.env.example`, `.github/workflows/ci.yml`, `README.md`, `docker-compose.yml`, `pyproject.toml`, `services/worker/README.md`, `infra/localstack/init/10-finguard.sh`, `packages/backend/migrations/versions/0004_document_jobs.py`, `packages/backend/src/finguard/api/documents.py`, `packages/backend/src/finguard/api/main.py`, `packages/backend/src/finguard/config.py`, `packages/backend/src/finguard/models/case_management.py`, `packages/backend/src/finguard/queue.py`, `packages/backend/src/finguard/schemas/documents.py`, `packages/backend/src/finguard/storage.py`, `packages/backend/src/finguard/worker/main.py`, `tests/test_documents.py`, `tests/test_localstack_documents.py`, and `tests/test_worker.py`.

**Checks run:** Backend suite inside the local API container with LocalStack integration enabled — `25 passed`; Ruff format check and lint — passed; mypy — no issues in 23 source files; `docker compose config --quiet` — passed; `alembic upgrade head` from an empty temporary PostgreSQL database — passed; `alembic check` — no model/migration differences; `git diff --check` — passed; local PostgreSQL, LocalStack, API, web, and worker containers were running. The test client emitted one upstream Starlette/httpx deprecation warning.

**Decisions:** LocalStack uses `S3_ENDPOINT_URL=http://localstack:4566` for service-to-service calls and a separate presign endpoint (`http://localhost:4566` in Compose) so signed URLs can be used by a host browser. Production can omit endpoint URLs and use Boto3’s AWS endpoint resolution. The worker currently verifies that uploaded objects exist and marks them stored; document OCR and content processing remain in Milestone 6.

**Known limitations:** No live AWS resources or Cognito deployment were provisioned or tested. The worker does not inspect or transform document contents in this milestone. The local integration test uses synthetic PDF bytes. The host Python installation lacks the project dependencies, so tests and quality checks were run in the Docker API container.

**Next action:** Milestone 5 approved; Milestone 6 completed.

## Completed milestone: 6 — OCR and information extraction

**Status:** Complete; user approved Milestone 7 on 2026-12-18.

### Deliverables

- [x] Typed OCR provider protocol with realistic invoice, PO, GRN, incomplete, and failure fixtures
- [x] Optional asynchronous Amazon Textract text detection adapter with bounded polling, pagination, and extraction-run idempotency token
- [x] Normalized fields for document type/number/date, vendor name/GSTIN, PO reference, INR currency, subtotal, tax, and total
- [x] Per-field OCR confidence; missing and uncertain values remain `null`
- [x] Tenant-scoped extraction run status, immutable raw OCR payload, normalized output, confidence, and failure code persistence
- [x] Analyst correction API with append-only correction history and an effective-value view that preserves raw OCR and original normalized data
- [x] Failed extraction retry API creating a new run; worker resumes incomplete runs and ignores completed duplicate jobs
- [x] Compose/CI provider configuration; SQS visibility timeout aligned with bounded Textract polling

### Acceptance criteria

- [x] Synthetic sample OCR fixtures produce normalized invoice, PO, and GRN results
- [x] Missing fields and field confidence are explicitly represented
- [x] OCR errors persist as visible failed extraction runs and can be retried; Textract calls use a stable run token
- [x] Analysts can correct extracted fields without changing raw OCR output or original normalized values
- [x] Tests cover successful, incomplete, failed, paginated Textract, correction, retry, tenant authorization, and duplicate processing paths

**Files/components changed:** `.env.example`, `.github/workflows/ci.yml`, `README.md`, `docker-compose.yml`, `docs/PROJECT_STATUS.md`, `infra/localstack/init/10-finguard.sh`, `services/worker/README.md`, migration `packages/backend/migrations/versions/0005_ocr_extraction.py`, `packages/backend/src/finguard/api/extractions.py`, `packages/backend/src/finguard/api/main.py`, `packages/backend/src/finguard/config.py`, `packages/backend/src/finguard/models/__init__.py`, `packages/backend/src/finguard/models/case_management.py`, `packages/backend/src/finguard/models/extraction.py`, `packages/backend/src/finguard/ocr/`, `packages/backend/src/finguard/queue.py`, `packages/backend/src/finguard/schemas/extractions.py`, `packages/backend/src/finguard/worker/main.py`, `tests/test_extractions.py`, `tests/test_ocr.py`, and `tests/test_worker.py`.

**Checks run:** Backend and LocalStack suite — `37 passed`; Ruff format and lint — passed; mypy — no issues in 29 source files; full Alembic migration chain from an empty temporary PostgreSQL database — passed; `alembic check` — no model/migration differences; `docker compose config --quiet` — passed; rebuilt API `/ready` and `/api/v1` endpoints — passed; rebuilt worker started and polled LocalStack successfully; LocalStack queue reports 300-second visibility and redrive after three receives; `git diff --check` — passed. The existing local database was aligned to the finalized correction-order column after an early verification apply, then passed `alembic check`. The test client emitted one upstream Starlette/httpx deprecation warning. The temporary verification database was removed.

**Decisions:** The mock adapter returns selected, deterministic Textract-shaped fixtures; it does not claim to OCR uploaded bytes. Real Textract uses asynchronous S3-based text detection and polls paginated results. Extraction normalization stores monetary values as decimal strings and leaves GSTIN structural validation to Milestone 7. Corrections are separate rows ordered by a database identity column, preserving the original OCR response and normalized values.

**Known limitations:** Real AWS Textract permissions and document processing were not exercised. The mock provider does not analyze the uploaded file contents. OCR output is not sent to an LLM in this milestone; PII redaction remains in Milestone 9. The analyst correction interface is API-only; frontend review is Milestone 12.

**Next action:** Milestone 6 approved; Milestone 7 completed.

## Completed milestone: 7 — Deterministic validation

**Status:** Complete; user approved Milestone 8 on 2026-12-18.

### Deliverables

- [x] Pure Decimal-based deterministic invoice rule engine with required-field, INR, structural GSTIN, vendor master, duplicate, arithmetic and tax checks
- [x] Separate normalized CGST, SGST, IGST and cess fields and confidence values, while retaining aggregate tax
- [x] GST split compatibility and tax-component reconciliation; explainable findings with evidence, severity and status
- [x] Immutable tenant-scoped tolerance policies with increasing versions and admin-only creation; built-in default tolerance of INR 0.01 and 0 percent
- [x] Saved tenant-scoped validation runs with extraction and policy snapshots; validation uses latest analyst corrections
- [x] Tenant-protected APIs to create/list policies, validate documents and retrieve validation history
- [x] Unit and PostgreSQL-backed API tests for GST formats/components, boundaries, arithmetic, saved runs, policy versions, and authorization

### Acceptance criteria

- [x] Deterministic rules are unit-tested; LLM is not involved
- [x] CGST, SGST, IGST and cess scenarios are handled
- [x] Rounding boundary at INR 0.01 and beyond-boundary discrepancy are tested
- [x] GSTIN validation checks structural format only; it does not claim live registration verification
- [x] Findings retain evidence explaining expected/observed amounts and tolerance
- [x] Duplicate invoice detection is tenant-scoped on vendor GSTIN and invoice number

**Files/components changed:** `README.md`, `docs/PROJECT_STATUS.md`, migration `packages/backend/migrations/versions/0006_deterministic_validation.py`, `packages/backend/src/finguard/api/main.py`, `packages/backend/src/finguard/api/validations.py`, `packages/backend/src/finguard/models/__init__.py`, `packages/backend/src/finguard/models/validation.py`, `packages/backend/src/finguard/ocr/normalize.py`, `packages/backend/src/finguard/schemas/extractions.py`, `packages/backend/src/finguard/schemas/validation.py`, `packages/backend/src/finguard/validation/domain.py`, `tests/test_ocr.py`, `tests/test_validation_domain.py`, and `tests/test_validations_api.py`.

**Checks run:** Full backend suite in the local API container — `45 passed, 1 skipped`; Ruff format and lint — passed; mypy — no issues in 33 source files; `alembic upgrade head` — succeeded on local PostgreSQL; `alembic check` — no model/migration differences. One existing Starlette/httpx deprecation warning remains. The skip is the existing optional LocalStack integration test in this invocation.

**Decisions:** The GSTIN check enforces expected component shape only and does not validate registration/checksum. Tolerance is the greater of absolute and percent-of-expected amount, with percentage stored as a fraction (e.g. `0.01` means 1%). Validation applies to invoices only; PO/GRN documents return `not_applicable` until Milestone 8. The default policy is version 0 and is not stored as a mutable tenant row. Runs retain effective corrected input and a policy snapshot so past findings remain explainable.

**Known limitations:** GSTIN state-code and checksum correctness, live registration, and tax-law eligibility are not verified. Duplicate detection depends on successful extracted data in other tenant documents. M7 does not reconcile to PO/GRN, call an LLM, redact PII, approve invoices, or execute payment.

**Next action:** Milestone 7 approved; Milestone 8 completed.

## Completed milestone: 8 — PO and GRN reconciliation

**Status:** Complete; user approved Milestone 9 on 2026-12-18.

### Deliverables

- [x] Tenant-scoped purchase order and PO line records with vendor ownership, number uniqueness, quantity, unit price and amount
- [x] Goods receipt and receipt line records tied to PO lines; multiple GRNs aggregate against ordered quantities
- [x] Tenant-protected APIs to create/list/retrieve POs and create/list their GRNs
- [x] Deterministic invoice-to-PO reconciliation using the extracted PO number and analyst-supplied structured invoice lines
- [x] Findings for missing PO/GRN, ambiguous or unmatched items, quantity, unit price, line amount, over-receipt, invoice over-receipt and partial receipt
- [x] Saved reconciliation runs retain invoice lines, PO/GRN evidence and tolerance snapshot for reproducibility
- [x] Tests cover matching, price/quantity/amount discrepancies, multiple partial receipts, missing GRN semantics, authorization and tenant isolation

### Acceptance criteria

- [x] Quantity and price discrepancies are detected with structured evidence
- [x] Partial receipts aggregate across GRNs and identify outstanding quantity
- [x] Missing GRN is marked incomplete evidence and explicitly does not prove non-delivery
- [x] Matching rules and persisted evidence are reproducible and tested
- [x] Initial one invoice to one PO workflow is supported; multiple POs are not implemented

**Files/components changed:** `README.md`, `docs/PROJECT_STATUS.md`, migration `packages/backend/migrations/versions/0007_po_grn_reconciliation.py`, `packages/backend/src/finguard/api/main.py`, `packages/backend/src/finguard/api/reconciliation.py`, `packages/backend/src/finguard/models/__init__.py`, `packages/backend/src/finguard/models/procurement.py`, `packages/backend/src/finguard/reconciliation/domain.py`, `packages/backend/src/finguard/schemas/reconciliation.py`, `tests/test_reconciliation_api.py`, and `tests/test_reconciliation_domain.py`.

**Checks run:** Full backend suite in the local API container — `52 passed, 1 skipped`; Ruff format and lint — passed; mypy — no issues in 37 source files; M8 Alembic downgrade/upgrade — succeeded; `alembic check` — no model/migration differences; `git diff --check` — passed. One existing Starlette/httpx deprecation warning remains. The skip is the existing optional LocalStack integration test in this invocation.

**Decisions:** PO and GRN structured evidence is entered through tenant-scoped creation APIs; this milestone does not expose edit or delete endpoints. Invoice table extraction is not currently available in the OCR normalizer, so invoice line detail is submitted with the reconciliation request; each run stores a snapshot. Matching uses item code when both sides provide one, otherwise normalized descriptions. Quantity overages are discrepancies; underbilling can be valid partial billing. Price and amount checks use the latest M7 tenant tolerance or the M7 default.

**Known limitations:** OCR does not extract invoice item tables yet; no automatic mapping from source PO/GRN document OCR into these records exists. The initial model allows one linked PO per invoice; multi-PO matching is future scope. No ERP integrations are included.

**Next action:** Milestone 9 approved; completed Milestone 10.

## Completed milestone: 9 — PII protection and policy RAG

**Status:** Complete; Milestone 10 is complete.

### Deliverables

- [x] Microsoft Presidio Analyzer and Anonymizer with configurable Indian PAN, Aadhaar, bank account, phone, email and address recognition
- [x] Separate redacted OCR content persisted without mutating original extraction OCR; fail closed if redaction cannot run
- [x] Explicit preservation of GSTIN, invoice/PO identifiers and financial values where supplied as structured fields
- [x] Tenant-scoped, immutable policy versions with draft/admin-approval lifecycle, effective dates, source metadata, chunking and embeddings
- [x] Configurable local mock/OpenAI embedding provider and pgvector similarity retrieval filtered to approved, currently effective tenant policies
- [x] Detection, false-positive, preservation, retrieval, approval and tenant-isolation tests

### Acceptance criteria

- [x] Original object storage and raw extraction payload remain unchanged; redacted OCR content is stored separately
- [x] Presidio detection/anonymization runs in the document worker before a redacted text artifact is available to later LLM work; failures fail the extraction closed
- [x] Configurable recognition and tests cover PAN, Aadhaar, bank accounts, phone, email and addresses
- [x] GSTIN, invoice/PO identifiers and amounts are preserved when passed as structured business fields; false-positive cases are tested
- [x] Policy content is chunked, versioned, tenant-scoped and embedded into pgvector
- [x] Retrieval filters by tenant, approved status and effective date and returns traceable policy key/version/source
- [x] RAG returns evidence only; it does not change deterministic validation or reconciliation outcomes

**Files/components changed:** `.env.example`, `README.md`, `docker-compose.yml`, `docs/PROJECT_STATUS.md`, `pyproject.toml`, migration `packages/backend/migrations/versions/0008_pii_policy_rag.py`, `packages/backend/src/finguard/api/main.py`, `packages/backend/src/finguard/api/privacy.py`, `packages/backend/src/finguard/config.py`, `packages/backend/src/finguard/models/__init__.py`, `packages/backend/src/finguard/models/privacy_policy.py`, `packages/backend/src/finguard/pii/redaction.py`, `packages/backend/src/finguard/policies/chunking.py`, `packages/backend/src/finguard/policies/embeddings.py`, `packages/backend/src/finguard/schemas/privacy.py`, `packages/backend/src/finguard/worker/main.py`, `tests/test_pii.py`, `tests/test_policies_api.py`, and `tests/test_worker.py`.

**Checks run:** Full backend suite in the local API container — `57 passed, 1 skipped`; Ruff format and lint — passed; mypy — no issues in 43 source files; full Alembic migration chain from an empty temporary PostgreSQL database — passed; `alembic check` on the fresh and local databases — no model/migration differences. The temporary verification database was dropped after the check. The skip is the existing optional LocalStack integration test in this invocation.

**Decisions:** Presidio is configured with regex recognizers and a no-op NLP engine to keep local setup small. Embeddings default to a deterministic local mock; OpenAI is an optional provider selected through settings and was not live-tested. Vector dimensions are fixed at 1536 for this schema. Policy versions are draft until an admin approves them; approved policy content is not editable through these APIs. The local policy search and redaction APIs provide downstream evidence/data for later milestones; no LangGraph or LLM generation was added.

**Known limitations:** Regex-only recognizers do not provide general NER for arbitrary personal names or location/address prose, and Presidio cannot guarantee complete PII removal. Invoice/PO identifiers and financial values are preserved when the worker extracts them; extraction gaps may limit preservation. OpenAI embedding calls were not tested because no key was configured. The LLM workflow does not consume these artifacts until Milestone 10.

**Next action:** Milestone 10 completed; awaiting approval to begin Milestone 11.

## Completed milestone: 10 — LangGraph workflow and report generation

**Status:** Complete; user approved Milestone 11.

### Deliverables

- [x] Typed LangGraph workflow to retrieve approved policies, generate a structured report and verify evidence
- [x] Analysis API reads the latest successful extraction, validation and reconciliation runs plus separately redacted OCR content
- [x] Configurable mock/OpenAI report generators; OpenAI uses schema-constrained structured output and exposes no tools
- [x] Tenant-authorized analysis history and persisted provider, model, prompt version, source-run IDs, policy references, status and safe failure code
- [x] Prompt-injection boundaries for document/OCR excerpts, approved policy text and user notes; notes are redacted before inclusion
- [x] Finding IDs must match deterministic findings; summary and policy citations must use supplied evidence IDs; invalid output fails without a report
- [x] No approval, payment, bank-detail, permission, SQL or code execution capability is exposed

### Acceptance criteria

- [x] Deterministic validation and reconciliation findings remain the source of truth
- [x] Structured report output is validated and evidence-linked at finding and summary level
- [x] Only approved, currently effective, tenant-scoped policies are retrieved as supporting evidence
- [x] Malicious instructions in documents, OCR, policies and notes are treated as untrusted data
- [x] Provider, retrieval, workflow and evidence-verification failures persist as failed runs with no successful report

**Files/components changed:** `.env.example`, `README.md`, `docker-compose.yml`, `pyproject.toml`, migration `packages/backend/migrations/versions/0009_langgraph_reporting.py`, `packages/backend/src/finguard/api/analysis.py`, `packages/backend/src/finguard/api/main.py`, `packages/backend/src/finguard/config.py`, `packages/backend/src/finguard/models/analysis.py`, `packages/backend/src/finguard/models/__init__.py`, `packages/backend/src/finguard/models/procurement.py`, `packages/backend/src/finguard/models/validation.py`, `packages/backend/src/finguard/schemas/analysis.py`, `packages/backend/src/finguard/workflow/graph.py`, `packages/backend/src/finguard/workflow/reporting.py`, `packages/backend/src/finguard/workflow/retrieval.py`, and `tests/test_analysis_api.py`.

**Checks run:** Full backend suite in the local API container — `62 passed, 1 skipped`; Ruff lint — passed; Ruff format check for changed Python files — passed; mypy — no issues in 47 source files; `alembic upgrade head` against an empty temporary PostgreSQL database — passed; `alembic check` — no model/migration differences; `docker compose config --quiet` — passed. The temporary migration database was dropped after verification. The skip is the existing optional LocalStack integration test.

**Decisions:** Workflow is a three-node LangGraph pipeline with no exposed tools. It loads deterministic source runs in the tenant API, retrieves policy evidence inside the workflow, and verifies exact finding coverage plus supported summary/policy references before returning a report. Mock provider is the local default. OpenAI structured outputs use the configured model and a bounded client timeout/retry; live OpenAI calls were not exercised.

**Known limitations:** Analysis currently runs synchronously in the API request after persisting a processing row; a later background-job design may be needed for slow workflows. Presidio and prompt instructions reduce risk but cannot guarantee complete PII removal or prevent all prompt injection. LLM-generated prose remains advisory and requires human review; approval is Milestone 11.

**Next action:** Milestone 10 approved; completed Milestone 11.

## Completed milestone: 11 — Human approval and audit

**Status:** Complete; awaiting approval to begin Milestone 12.

### Deliverables

- [x] Review-status endpoint reports awaiting analysis, failed, pending, approved, rejected or stale/reanalysis-required states
- [x] Approver-only final approve/reject endpoint requires a reason and is tied to a specific completed analysis
- [x] Analysis requester and invoice-case creator cannot approve their own work
- [x] Tenant-scoped append-only audit API records analysis generation, extraction corrections, and approval/rejection actor, reason and source-run IDs
- [x] PostgreSQL triggers prevent audit-event updates, deletes and truncation; a unique database index prevents multiple decisions for one analysis
- [x] Corrections and newer validation, reconciliation or analysis versions make prior approval non-current and require fresh review

### Acceptance criteria

- [x] Each analyzed invoice remains pending until a human decision is recorded; there is no automatic approval path
- [x] Self-approval is rejected and decision access requires the approver role
- [x] Decisions reference the exact analysis and its extraction, validation and reconciliation run IDs
- [x] Analysis, correction and decision history is attributable, tenant-scoped and immutable
- [x] No payment execution capability was introduced

**Files/components changed:** `README.md`, `docs/PROJECT_STATUS.md`, migration files `packages/backend/migrations/versions/0010_human_approval_audit.py`, `0011_audit_event_order.py` and `0012_analysis_version_order.py`, `packages/backend/src/finguard/api/analysis.py`, `packages/backend/src/finguard/api/extractions.py`, `packages/backend/src/finguard/api/main.py`, `packages/backend/src/finguard/api/reviews.py`, `packages/backend/src/finguard/models/analysis.py`, `packages/backend/src/finguard/models/audit.py`, `packages/backend/src/finguard/models/__init__.py`, `packages/backend/src/finguard/schemas/reviews.py`, and `tests/test_reviews_api.py`.

**Checks run:** Full backend suite in the local API container — `64 passed, 1 skipped`; Ruff lint and formatting — passed; mypy — no issues in 50 source files; `alembic upgrade head` across the full chain against an empty temporary PostgreSQL database — passed; `alembic check` — no model/migration differences; `docker compose config --quiet` — passed. The temporary migration database was dropped after verification. The skip is the existing optional LocalStack integration test.

**Decisions:** A final decision is an immutable `invoice_decision` audit event, with a database uniqueness constraint allowing one per analysis. An analysis remains historically recorded after source changes, but the review endpoint marks it stale; the current analysis must then be regenerated and decided separately. Audit events and analysis versions use database identity columns for deterministic ordering when timestamps tie.

**Known limitations:** The approval and audit flow is API-only; the reviewer UI is Milestone 12. Restricted exception handling for blocking findings was not included in the approved MVP scope. No live AWS services were used.

**Next action:** Milestone 11 approved; Milestone 12 completed.

## Decisions and constraints

- Local-first development using Docker Compose and LocalStack.
- No persistent AWS deployment; do not provision cloud resources without explicit approval.
- Modular monolith; no microservices or Kubernetes.
- FastAPI, Next.js, PostgreSQL + pgvector.
- Boto3 for AWS APIs; LocalStack for local S3/SQS integration tests.
- Mock Textract and development authentication locally.
- OpenAI for LLM and independently configurable embeddings.
- One LangGraph workflow; deterministic Python business rules.
- Microsoft Presidio Analyzer and Anonymizer for PII detection/redaction; preserve business-critical fields as required.
- Mandatory human approval; no payment execution.
- Keep original documents private and unchanged; send only necessary redacted content to the LLM.

## Change log

### Milestone 1 approval — 2026-12-18

- User approved the architecture; milestone marked complete.

### Milestone 2 foundation — 2026-12-18

- Added local Compose services, API startup and database readiness, initial migration setup, web starter, CI checks, tests, and developer documentation.
- Verified the running Docker stack, PostgreSQL connectivity and migration, API/web endpoints, Ruff, mypy, frontend lint/type checks, and the API test suite.
- Milestone 2 complete; waiting for user approval before Milestone 3.

### Milestone 3 case management — 2026-12-18

- Added tenant/user/membership/vendor/invoice-case/document data models and PostgreSQL migration.
- Added tenant-scoped vendor and case APIs with duplicate/relationship conflict handling.
- Verified fresh-database migration, migration/model parity, tenant isolation and CRUD behavior.
- Milestone 3 complete; user approved Milestone 4 on 2026-12-18.

### Milestone 4 authentication — 2026-12-18

- Added local-only development credentials and Cognito access-token verification with database-backed tenant roles.
- Protected vendor/case routes and verified authentication, authorization, cross-tenant rejection and JWT validation.
- Milestone 4 complete; user approved Milestone 5.

### Milestone 5 document management — 2026-12-18

- Added private S3 upload/download/delete flows with upload validation and tenant authorization.
- Added SQS job enqueueing, worker status processing, retry/DLQ behavior, and LocalStack/CI setup.
- Verified the document lifecycle against LocalStack, worker idempotency/DLQ handling, the complete backend suite, static checks, and a fresh migration chain.
- Milestone 5 complete; waiting for user approval before Milestone 6.

### Milestone 6 OCR and extraction — 2026-12-18

- Added mock and Amazon Textract OCR providers, structured extraction normalization, confidence values, run persistence, correction history, and retry support.
- Verified the complete backend/LocalStack suite, a fresh migration chain, static checks, and the rebuilt local API/worker configuration.
- Milestone 6 complete; waiting for user approval before Milestone 7.

## Update instructions

After each milestone, record its status/date, completed deliverables, changed files, exact checks and results, decisions, limitations/blockers, and next action. Do not mark a milestone complete unless its acceptance criteria are met. Stop after each milestone and wait for user approval.

### Milestone 7 deterministic validation — 2026-12-18

- Added versioned tenant tolerance policies, saved deterministic findings and invoice validation APIs; checks run against analyst-corrected extraction values.
- Added tax-component extraction and rules for GST arithmetic, vendor alignment, structural GSTIN shape and duplicates.
- Verified the full backend suite, Ruff, mypy and migration/model parity.
- Milestone 7 complete; waiting for explicit approval before Milestone 8.

### Milestone 8 PO and GRN reconciliation — 2026-12-18

- Added tenant-scoped purchase orders, PO lines, multiple goods receipts, and saved reconciliation runs.
- Implemented deterministic matching and structured discrepancy/incomplete-evidence findings.
- Verified targeted reconciliation tests, Ruff, mypy and Alembic migration parity.
- Milestone 8 complete; waiting for explicit approval before Milestone 9.

### Milestone 9 PII protection and policy RAG — 2026-12-18

- Added Presidio redaction in worker processing and separately persisted anonymized OCR text, preserving raw extraction output.
- Added configurable policy embeddings, versioned approval-gated policy ingestion and tenant/effective-date-filtered pgvector retrieval.
- Verified redaction/preservation, RAG authorization/effective filtering, worker integration, all backend tests, static checks and fresh migration chain.
- Milestone 9 complete; waiting for explicit approval before Milestone 10.

### Milestone 12 frontend integration — 2026-12-18

**Status:** Complete; awaiting user approval before Milestone 13.

**Deliverables:**

- [x] Local sign-in for provisioned tenant/user UUIDs, tenant dashboard, supplier/case creation, and secure direct-to-storage invoice upload.
- [x] Processing status, extraction confidence and correction UI; deterministic validation and PO/GRN reconciliation with evidence snapshots.
- [x] Evidence-linked analysis, approved policy citations, analysis history, explicit human decision controls, and append-only audit history.
- [x] Responsive loading, empty, validation, processing, authorization/API error, and failure states; source document preview link.
- [x] Synthetic sample invoice and local API proxy configuration.

**Acceptance criteria:** The UI supports the implemented invoice workflow; all API calls still rely on backend tenant and role authorization; the UI has workflow states and errors; the sample document contains synthetic values.

**Files changed:** `apps/web/src/app/page.tsx`, `apps/web/src/app/workbench.tsx`, `apps/web/src/app/globals.css`, `apps/web/src/app/layout.tsx`, `apps/web/src/lib/finguard.ts`, `apps/web/next.config.mjs`, `apps/web/public/demo-invoice.pdf`, `docker-compose.yml`, `README.md`, and this status file.

**Checks run:** `docker compose exec -T web npm run lint` — passed; `docker compose exec -T web npm run typecheck` — passed; `docker compose exec -T web npm run build` — passed; `docker compose config --quiet` — passed; HTTP smoke checks — app `200`, demo PDF `200`, API proxy `/api/v1` `200`; `git diff --check` — passed.

**Decisions:** Local sign-in stores only the local development identity in browser `sessionStorage`; the API validates identity and permissions for every call. Next.js rewrites `/api/*` through the web server to avoid browser CORS configuration for backend calls. S3 uploads still use the short-lived presigned URL directly. Polling refreshes the dashboard without reloading the selected invoice details or overwriting in-progress corrections.

**Known limitations:** The web login is local development only; production Cognito browser sign-in remains unconfigured. The local OCR mock consumes its configured fixture and does not read uploaded bytes, so the synthetic PDF does not drive extraction output. A full authenticated browser workflow was not smoke-tested because the local database has no provisioned tenant/user rows. No live AWS services were used. Automated end-to-end coverage belongs to Milestone 13.

**Next action:** Milestone 12 approved; Milestone 13 completed.

### Milestone 13 testing and hardening — 2026-12-18

**Status:** Complete; awaiting user approval before Milestone 14.

**Deliverables:**

- [x] Added a PostgreSQL-backed end-to-end test for vendor/case setup, upload validation, worker OCR/redaction, deterministic validation, PO/GRN reconciliation, analysis, a separate approver decision, and audit history.
- [x] Strengthened prompt-injection regression coverage to assert the untrusted note cannot approve an invoice or create a decision event.
- [x] Added three synthetic PII evaluation examples and automated checks for detection, redaction, and preservation of GSTIN, invoice IDs, currency, and amounts; documented method and limits in `docs/EVALUATION.md`.
- [x] CI now fails clearly when LocalStack readiness times out, checks Ruff formatting, audits frontend dependencies, and runs a frontend production build.
- [x] Upgraded the pinned PostCSS development dependency to a patched release after `npm audit` identified a high-severity advisory.
- [x] Documented a repeatable local command for the PostgreSQL and LocalStack integration suite.

**Acceptance criteria:** Critical invoice workflow is automated end-to-end; backend tests run against PostgreSQL and LocalStack in CI; authorization, tenant isolation, PII, prompt injection, idempotency, retry and failure recovery have regression coverage; evaluation dataset includes methodology and limitations; local emulation boundaries are documented.

**Files changed:** `.github/workflows/ci.yml`, `README.md`, `docs/EVALUATION.md`, `docs/PROJECT_STATUS.md`, `apps/web/package.json`, `apps/web/package-lock.json`, `tests/test_analysis_api.py`, `tests/test_evaluation_dataset.py`, `tests/test_invoice_workflow_e2e.py`, and `tests/data/pii_evaluation.jsonl`.

**Checks run:** Backend plus LocalStack integration suite — `68 passed`; `ruff check . /tests` — passed; `ruff format --check . /tests` — passed (134 files); `mypy packages/backend/src services/api` — no issues in 52 source files; empty temporary PostgreSQL database `alembic upgrade head` — passed; `alembic check` — no model/migration differences; frontend clean install plus `npm audit`, lint, typecheck and production build — passed, with 0 reported vulnerabilities; Docker Compose validation, workflow YAML parsing and `git diff --check` — passed.

**Decisions:** The workflow test runs against the real FastAPI routes and worker with PostgreSQL, while mocking only the external object store upload/signature calls. LocalStack remains enabled in CI for the document storage/queue lifecycle test. The evaluation set is intentionally small and synthetic; it is a regression check, not a statistical PII quality benchmark.

**Known limitations:** LocalStack does not validate AWS IAM, Cognito, Textract, networking, or production cloud failures. PII evaluation data is small and cannot establish complete detection or removal. The browser UI is covered by lint/type/build and the core workflow by backend integration tests; no real AWS or OpenAI calls were made.

**Next action:** Stop and wait for explicit approval before starting Milestone 14.

## Completed milestone: 14 — Terraform and optional AWS deployment

**Status:** Implementation and local Terraform validation complete; awaiting user approval before Milestone 15.

### Deliverables

- [x] Terraform defines VPC/subnets/NAT, IAM, Cognito, private encrypted S3, SQS/DLQ, encrypted RDS PostgreSQL, ECR, ECS Fargate, ALB, KMS, Secrets Manager, CloudWatch logs and alarm resources.
- [x] Added outputs for resource identifiers and endpoints without exposing credential values.
- [x] Added `infra/terraform/demo.tfvars.example` with non-secret demo settings.
- [x] Added deployment, image publishing, migration, cost, secret handling and teardown guidance in `infra/terraform/README.md`.
- [x] Fixed invalid numeric syntax in SQS retention and removed a deprecated service discovery setting.

**Checks run:** `terraform fmt -recursive` — passed; `terraform init -backend=false -input=false -upgrade` — passed using AWS provider v6.75.0; `terraform validate` — passed. No AWS plan or apply was run. No cloud resources were provisioned.

**Decisions and limitations:** ECS services remain disabled by default and require an ACM certificate to enable. Documentation warns that app DB credentials should be separated from the RDS master credential before production use. Cost guidance identifies major cost drivers but does not give estimates; use AWS Pricing Calculator for a deployment-specific estimate. No AWS permissions, networking, deployment, or teardown behavior was tested against a live account.

**Next action:** Stop and wait for explicit approval before Milestone 15.

### Milestone 15 — Cognito onboarding and policy administration

**Status:** Feature implementation complete; Milestone 15 remains in progress for remaining portfolio demo deliverables.

- Added Cognito sign-up, email confirmation, SRP sign-in, invitation temporary-password completion, workspace selection, token refresh and sign-out in the browser. Local UUID sign-in remains available when public Cognito configuration is absent.
- Added first-workspace creation for a verified principal, tenant-scoped member listing/invitation/role changes/removal, membership lookup, and a last-admin guard. Cognito is used for invitations; PostgreSQL membership remains the authorization authority. Membership changes create immutable audit rows.
- Added admin PDF/DOCX policy upload and text preview/edit before draft submission. Source files are stored privately; text-based PDFs/DOCX are parsed locally and scanned PDFs use the configured Textract adapter (superseded by the finding-aware RAG update below, which removes OCR from policy ingestion).
- Added Cognito pool settings, least-privilege Cognito/Textract task permissions, parser dependencies, schema migrations, browser settings, and AWS build guidance for public Cognito IDs.
- Extended case processing to start from a PO, then accept a GRN and invoice as they arrive. Uploads carry an explicit document type; OCR extraction is editable, and saving verified procurement fields creates a tenant PO or a GRN linked to the saved PO. Verified PO supplier is linked to the case.

**Checks run:** Earlier Cognito/policy work: migrations through `0014` applied to local PostgreSQL; full backend suite against a clean temporary PostgreSQL database — `77 passed, 1 skipped`; targeted workspace/policy API tests — `10 passed`; Ruff, mypy, and frontend lint/typecheck/build passed. For the PO/GRN workflow follow-up, Ruff check/format and Python compilation passed. API tests could not start because Docker is unavailable in this session and the host virtualenv lacks PyJWT; frontend lint/typecheck could not run because dependencies are absent and `npm ci` failed resolving npm registry DNS. `git diff --check` passed. Migration `0015` was added but could not be applied locally. No live AWS integration was run.

**Known limitations:** Textract table parsing supports common English column headers and the reviewer can edit/add/remove rows or link GRN rows to PO lines when extraction is ambiguous. Textract was not called against a live AWS account. A case can be opened before the supplier is linked; an existing supplier must be selected or matched from extracted name/GSTIN before saving its PO. The first verified signup may create a workspace without business verification or an email-domain allowlist. Tenant role changes are managed in the UI; no Cognito group is used as an authorization source. Policy scanned-PDF extraction currently runs synchronously in the API request. No product/architecture video has been recorded; the README still shows a demo placeholder.

### Multi-line invoice, PO, and GRN extraction follow-up — `codex/multiline-po-grn-ocr`

**Status:** Implemented on a new local branch; no live AWS resources or services used.

- Textract now uses asynchronous `StartDocumentAnalysis` with `TABLES` for invoice, PO, and GRN documents; policy document OCR keeps its text-detection path. IAM allows only the Textract operations needed by the API/worker against the configured Textract service.
- OCR normalization converts common item/quantity/rate/amount table columns into structured line items. Mock fixtures cover two rows each for invoices, POs, and GRNs.
- The review UI displays and edits all extracted rows, supports adding/removing rows, saves line corrections separately from raw OCR, maps GRN lines to PO lines, and creates procurement records from the verified rows. Invoice reconciliation receives all reviewed invoice lines.
- Updated README workflow guidance and added OCR table, multi-row worker, upload, and case-link tests.

**Checks run:** Alembic upgrade from an empty temporary PostgreSQL database through `0015` — passed; targeted OCR/worker/upload/reconciliation tests — `25 passed`; full backend/PostgreSQL/LocalStack suite — `84 passed`; Ruff check — passed; Ruff format check — passed (76 files); mypy — no issues in 54 source files; frontend lint/typecheck/production build — passed; Terraform `fmt -check -recursive` — passed; Python compilation and `git diff --check` — passed. No live AWS Textract call was performed. Temporary test database was removed after checks.

### Guided AWS demo deployment follow-up — `codex/aws-deploy-automation`

**Status:** Implemented as a guarded operator script. The user later ran it in AWS; that apply partially created the foundation and failed on Cognito/SNS invitation config and a Secrets Manager name pending deletion, as detailed below.

- Added `scripts/aws-demo.sh deploy` to initialize and show Terraform plans, bootstrap infrastructure/ECR, build and push uniquely tagged x86_64 images, enable ECS services, run Alembic migrations in private subnets, and print the ALB DNS name.
- Added `scripts/aws-demo.sh destroy` to show the destroy plan, require typing the AWS account and environment, and delete the full versioned demo document bucket only after that confirmation.
- Added Terraform outputs needed by the migration task and documented requirements, ACM/DNS setup, secret injection, billable-resource prompts, and data deletion behavior.

**Checks run:** `bash -n scripts/aws-demo.sh` and `scripts/aws-demo.sh --help` — passed; Terraform format check and `git diff --check` — passed. Terraform validation could not load the locally installed AWS provider plugin (provider process exited before the schema handshake). No live AWS deployment or teardown was run.

**Deployment script fix:** The first run exposed that Terraform returns success with an empty value for a missing named output. The script now checks the JSON output keys before deciding that the infrastructure exists and refuses to continue with empty ECR URLs. The failed attempt had no Terraform state/resources and stopped before any plan was applied. After the fix, `bash -n`, `--help`, the first-deploy bootstrap condition, and `git diff --check` passed.

**Cognito plan fix:** Added the required `{username}` placeholder to the Cognito invitation template alongside `{####}`. `terraform fmt -check identity.tf` passed. Full validation in this environment remains blocked by the local AWS provider plugin failing to start; the user's Terraform plan identified this configuration error before applying any resource.

**Partial AWS apply recovery:** The user-provided apply output shows AWS created the VPC, NAT gateway, RDS instance, ALB, ECS cluster, ECR repositories, S3, queues, KMS and related resources, then failed creating Cognito and the original Secrets Manager name. Added a non-empty Cognito SMS invitation template and changed the OpenAI secret resource name to `openai-api-key-v2` to avoid the existing pending-deletion name. The bootstrap check now requires populated ECR and Cognito outputs, so a rerun should reconcile the partial state before image build. No AWS changes were made by the agent.

**Sign-in/migration diagnosis:** The API logs provided by the user show the Alembic migration task connecting to `127.0.0.1:5432`, while the ECS task receives RDS settings as `DATABASE_HOST`, `DATABASE_NAME`, `DATABASE_USER`, and `DATABASE_PASSWORD`. Updated `packages/backend/migrations/env.py` to use the shared application settings/database URL builder so Alembic and the API connect to the same RDS instance. The workspace API 500 is consistent with the schema migration not having completed. Agent did not change AWS resources.

**Cloud Map apply recovery:** The user-provided Terraform error shows replacement of the API Cloud Map service failed because ECS had registered instances. Removed the `health_check_custom_config` block that forced replacement of the existing service. The existing DNS service remains configured for API discovery; no AWS resource was changed by the agent.

**Sign-in proxy diagnosis:** The user reports the failed `/api/v1/workspaces` request returns 500 and the API log tail is empty. The web image was built with `API_PROXY_TARGET=http://api.finguard.internal:8000`, but this Terraform environment registers the API as `api.finguard-demo.internal` (namespace `${local.name}.internal`). Updated the AWS deploy script to derive the private API DNS name from the project/environment settings and changed the Dockerfile default to the Compose service hostname. A redeploy is needed to rebuild and replace the web image. No AWS changes were made by the agent.

**Upload and layout follow-up:** Added origin-scoped S3 CORS for browser presigned PUT/GET/HEAD, requiring the demo operator to set `web_origin` to the app's exact HTTPS origin. The deploy script now fails early when it is missing. The upload UI reports a storage/network-specific error instead of a generic fetch failure. Adjusted case-document table sizing and wrapping, and gave it more width in the dashboard grid to eliminate the horizontal scrollbar and reduce the stretched appearance. Changes require a Terraform/web rebuild deployment; no AWS resources were changed by the agent.

**Checks run:** `bash -n scripts/aws-demo.sh`, Terraform formatting for `variables.tf` and `storage_queues.tf`, and `git diff --check` — passed. Frontend lint could not run because `apps/web/node_modules` is absent (`eslint: command not found`). No AWS apply or browser upload test was performed.

**Versioned bucket destroy fix:** The user reported S3 `BucketNotEmpty` during teardown. Terraform's AWS provider requires `force_destroy` to be applied successfully and recorded in state before destroy. Updated the teardown script to perform a separately confirmed targeted apply for the bucket, then show and confirm the full destroy plan.

### OCR.space provider integration — `add-ocr-space-support`

**Status:** Implemented; static checks passed, runtime checks blocked by the local environment.

- Added an OCR.space provider that sends document bytes over HTTPS, extracts Engine 3 Markdown tables and normalized text, and returns typed failures for API errors, timeouts, quotas, files over 1 MB, and PDFs over three pages.
- AWS demo selects OCR.space by default for synthetic showcase documents. The API key is stored in Secrets Manager and injected into API/worker tasks. The deploy script provisions the key secret and prompts for its value if no current secret version exists.
- Textract remains selectable. Terraform grants its permissions only when `ocr_provider = "textract"`. Removed the prior in-container OCR engine and restored worker sizing to 0.5 vCPU / 1 GiB.
- Updated provider documentation and retained user correction/verification in the existing review flow. OCR.space confidence values are unavailable and remain blank.

**Files changed:** OCR provider/config/tests, Terraform provider and secret wiring, deployment script, Docker dependency list, `.env.example`, README, roadmap, and this status file.

**Checks and limitations:** `pytest tests/test_ocr.py -q` passed (19 tests); Ruff check/format, Terraform formatting for changed files, `bash -n scripts/aws-demo.sh`, and `git diff --check` passed. The missing project dependencies were installed into the local `.venv`. `docker compose build worker`, `docker compose config --quiet`, and an OCR provider import in the built container passed. `terraform validate` could not load the AWS provider plugin schema. No live OCR.space API call or AWS deployment was run. OCR.space is an external processor and the demo must use synthetic documents only; its free quota and uptime are not guaranteed.

**Next action:** Resolve the local Terraform provider plugin issue, then validate before deploying the demo.

### AWS deployment OpenAI secret prompt

The AWS deploy script now prompts for the OpenAI API key, without echoing it, when either the LLM or embedding provider is set to OpenAI. It creates the existing Terraform-managed secret if needed and writes the `OPENAI_API_KEY` JSON field directly to Secrets Manager without placing the secret value in Terraform state. Deploy guidance documents the prompt. `bash -n scripts/aws-demo.sh`, Ruff, and Terraform formatting checks passed; AWS was not contacted.

### Secrets Manager scheduled-deletion collision fix

**Changes:** OpenAI and OCR.space secret resources now use Terraform `name_prefix` values, which add unique suffixes and avoid name conflicts when a secret from a previous deployment is pending deletion. The AWS deployment guide documents the generated suffix behavior. Existing provider/task wiring continues to use each secret ARN, so no task-definition change is required.

**Checks:** Terraform formatting, deployment script syntax, and `git diff --check` passed. Terraform validation was attempted but could not load the AWS provider schema locally. No live AWS plan or deployment was run.

### Lightweight, finding-aware policy RAG — `improve-rag`

**Status:** Implemented and checked.

- Replaced policy-upload OCR fallback with native `python-docx`/`pypdf` text extraction. DOCX paragraphs and tables are included; scanned PDFs and legacy `.doc` files fail with a searchable-text message before the source is stored.
- Replaced the custom chunker with LangChain `RecursiveCharacterTextSplitter` (1,200-character chunks, 150-character overlap). Only `langchain-text-splitters` was added; existing embedding providers and pgvector remain.
- Analysis batches one safe, finding-specific query per deterministic finding, retrieves two closest approved/effective same-tenant chunks per finding, deduplicates and caps report context at ten excerpts. Report citations are checked against the evidence assigned to each finding.
- No database migration or public API payload change.

**Checks:** Full backend suite against temporary PostgreSQL and LocalStack — `99 passed, 1 skipped`; targeted policy upload/search/retrieval/analysis tests — `17 passed`; isolated chunking/retrieval tests — `5 passed`; Ruff check and format, mypy (`53` source files), Terraform format check for `.tf` files, deployment script syntax, `docker compose config --quiet`, `docker compose build api`, `docker compose build worker`, and `git diff --check` — passed. Recursive Terraform formatting still reports the pre-existing `infra/terraform/demo.auto.tfvars` formatting; Terraform configuration validation was not run. Temporary test services were used; no live AWS, OCR, or LLM calls were made.

**Next action:** Stop after reporting completion; wait for approval before starting another milestone or task.

### Simple responsive workspace UI follow-up — `codex/google-simple-ui`

**Status:** Implemented and checked; no database migration required.

- Added route-backed Dashboard, Cases, Reviews, Admin, and Activity pages. Case and document IDs are carried in case/review URLs so users can refresh or share the current location. Admin navigation and management remain admin-only.
- Simplified the dashboard and case pages, removed repeated case-creation controls and the redundant control-center panel, and kept all workflow actions.
- Applied a Material-inspired blue/white/gray palette. Mobile navigation wraps, sign-out remains reachable, grids and line items collapse at narrow widths, and case tables scroll inside their panel.
- Added an authenticated tenant audit feed that merges document and membership events, returns the latest 100, and does not change audit storage.

**Checks:** Audit API tests — `4 passed`; Ruff check/format, mypy (`53` files), frontend lint/typecheck/production build, production web Docker image build, and `git diff --check` — passed. Browser viewport checks on Dashboard, Cases, Reviews, Admin, and Activity at widths 1440, 1024, 768, and 390 pixels showed no page-level horizontal overflow. Review screens with populated long document data were not available for browser verification; responsive line-item stacking is covered by CSS rules and the frontend build. No AWS changes or live deployment were made.

**Next action:** Stop after reporting this UI follow-up; wait for explicit approval before starting further work.

### Case and document workflow reliability follow-up — `codex/case-document-workflow`

**Status:** Implemented; focused backend and frontend checks passed.

- Added persisted PO/GRN verification time and actor, plus an authorized verification endpoint. Saving verified extraction now persists or reuses the matching PO/GRN, marks its document verified, and refreshes the displayed case status. A later extraction correction clears verification.
- Made identical PO/GRN save retries idempotent, which lets users recover from an earlier UI response that said “saved” without refreshing the evidence list. Conflicting records still return 409.
- The Cases page now displays the case count, lets users expand/collapse each case and open its documents, and provides role-gated delete controls. Case deletion removes private source objects and soft-deletes the case and its documents; document deletion uses the existing soft-delete behavior.
- Added clear OCR.space failure messages and a retry action for transient provider failures, including timeout, network, rate limit, and quota errors.
- Added migration `0016_document_verification`.

**Checks:** Alembic upgrade from an empty temporary PostgreSQL database through `0016` passed; focused document, case, extraction, and reconciliation tests — `19 passed`; Ruff and mypy passed; frontend lint, typecheck, and production build passed; `git diff --check` passed. No live OCR.space or AWS test was run.

**Limitations:** Case deletion removes uploaded files and hides the case/documents while retaining audit/database rows. Current PO/GRN evidence records are tenant-scoped and are not linked to cases, so deleting a case does not delete those PO/GRN records. AWS must run migration `0016` before the new verification endpoint/fields work.

### Reconciliation matching and duplicate receipt safeguard

- Description matching now treats the multiplication sign (`×`) as the equivalent ASCII `x`, preventing equivalent invoice/PO product descriptions from producing false `INVOICE_ITEM_NOT_IN_PO` findings.
- The “Record full receipt” action now confirms that it adds the entire ordered quantity to every PO line and warns users to cancel when a GRN already exists. Reconciliation intentionally totals all GRNs, so recording both an uploaded GRN and a full receipt can double-count quantities.
- The invalid GSTIN finding is still a deterministic structural check; it should be resolved by correcting the invoice/vendor GSTIN, and does not verify registration status.

**Checks:** Reconciliation domain test, Ruff, frontend lint/typecheck/build, and `git diff --check` passed. Existing receipt records for the reported case were not available to inspect, so the exact source of the doubled quantities is unconfirmed.
