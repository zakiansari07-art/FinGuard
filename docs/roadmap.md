# FinGuard --- Development Roadmap

## Project objective

Build a portfolio-quality, locally runnable Accounts Payable compliance
and reconciliation copilot for Indian SMEs. Demonstrate clean Python
engineering, practical AI orchestration, AWS integration, security,
testing and clear technical documentation.

**Deployment approach:** Local-first using Docker Compose and
LocalStack. AWS deployment is optional and must not remain running.
Never provision AWS resources without explicit user approval.

## Working rules

-   Complete one milestone at a time.
-   Read `AGENTS.md` and `docs/PROJECT_STATUS.md` before starting.
-   Explain the plan before making changes.
-   Stay within the approved milestone scope.
-   Add or update tests with each feature.
-   Run relevant tests and quality checks before marking a milestone
    complete.
-   Update `docs/PROJECT_STATUS.md` with implementation, tests,
    decisions, limitations and next action.
-   Stop after each milestone and wait for user approval.
-   Do not silently change agreed architecture or expand scope.

------------------------------------------------------------------------

## Milestone 1 --- Architecture and technical design

**Goal:** Agree on a practical MVP design before coding.

Deliverables: - System architecture and data-flow diagram. - Repository
structure and component responsibilities. - Database entities and
relationships. - API module boundaries. - Local development architecture
and AWS service mapping. - Security, PII handling and prompt-injection
strategy. - Testing strategy and key architectural trade-offs.

Acceptance criteria: - Architecture supports the complete invoice
workflow. - Local and AWS implementations share business logic. - No
unnecessary microservices or infrastructure. - User reviews and approves
the design.

**Gate:** No application code before approval.

## Milestone 2 --- Project foundation

**Goal:** Create a reproducible development environment.

Deliverables: - Repository structure for frontend, backend, worker,
infrastructure, tests and docs. - Docker Compose for application
dependencies. - FastAPI application entry point and configuration. -
PostgreSQL + pgvector connection. - Health/readiness endpoints. -
Logging, error handling and test configuration. - Initial GitHub Actions
checks.

Acceptance criteria: - A developer can start the foundation using
documented commands. - Database connectivity and migrations work. -
Linting, type checks and initial tests pass. - No secrets are committed.

## Milestone 3 --- Database and case management

**Goal:** Establish the core business data model.

Deliverables: - SQLAlchemy models and Alembic migrations. - Tenant,
user, vendor, invoice case and document records. - Basic case creation
and retrieval APIs. - Database constraints, indexes and transaction
boundaries.

Acceptance criteria: - Migrations work from an empty database. - CRUD
tests pass. - Tenant ownership is enforced in application queries. -
Invalid relationships and duplicate records are handled safely.

## Milestone 4 --- Authentication and authorization

**Goal:** Protect application and tenant data.

Deliverables: - Development authentication for local use. - Production
Cognito JWT verification adapter. - User, tenant membership and role
handling. - Backend authorization dependencies. - Tests for
unauthenticated, unauthorized and cross-tenant access.

Acceptance criteria: - Protected endpoints reject invalid credentials. -
Authorization is enforced by the backend, not only the frontend. -
Cross-tenant access tests fail safely. - Local authentication is clearly
separated from production Cognito configuration.

## Milestone 5 --- Document management and background jobs

**Goal:** Upload and process documents reliably.

Deliverables: - Private document storage adapter using Boto3. -
LocalStack S3 configuration and production S3 configuration. - Upload
validation and document metadata. - SQS adapter using Boto3, LocalStack
locally and AWS in production. - Worker process, retries, idempotency
and dead-letter handling. - Document status tracking.

Acceptance criteria: - Documents can be uploaded, retrieved and deleted
through the application. - LocalStack and AWS use the same service
implementation where APIs are compatible. - Queue messages contain
identifiers and object keys, not document bytes. - Duplicate messages do
not cause duplicate processing. - Invalid files are rejected safely.

## Milestone 6 --- OCR and information extraction

**Goal:** Extract structured information from invoice, PO and GRN
documents.

Deliverables: - OCR provider interface. - Mock OCR adapter with
realistic fixtures. - OCR.space adapter for the AWS showcase and an
optional Amazon Textract adapter. - Normalised extraction schemas. -
Extraction run records and confidence values. - Analyst correction
support, preserving original OCR output.

Acceptance criteria: - Sample documents produce structured extraction
results. - Missing or uncertain fields are clearly represented. - OCR
failures are recoverable and visible. - Tests cover normal, incomplete
and failed extraction.

## Milestone 7 --- Deterministic validation

**Goal:** Implement reliable invoice checks without relying on an LLM.

Deliverables: - Required-field and vendor checks. - Structural GSTIN
validation. - Invoice arithmetic and tax calculations using `Decimal`. -
Duplicate invoice detection. - Configurable, versioned reconciliation
tolerances. - Structured validation findings and statuses.

Acceptance criteria: - Business rules are deterministic and
unit-tested. - Applicable CGST, SGST, IGST and cess cases are handled. -
Rounding and boundary cases are tested. - GSTIN format validation is not
represented as live registration verification. - Findings retain enough
information to explain the result.

## Milestone 8 --- PO and GRN reconciliation

**Goal:** Compare invoice details with procurement and receipt evidence.

Deliverables: - PO and PO-line records. - GRN and GRN-line records. -
Invoice-to-PO matching. - Quantity, price and amount comparison. -
Missing or incomplete evidence findings.

Initial scope: - One invoice against one PO. - Support relevant
multiple-GRN scenarios where practical. - Design for future multiple-PO
support without implementing it now.

Acceptance criteria: - Quantity and price discrepancies are detected. -
Partial receipts are represented correctly. - Missing GRN is treated as
incomplete evidence, not proof of fraud or non-delivery. - Matching
results are reproducible and tested.

## Milestone 9 --- PII protection and policy RAG

**Goal:** Protect sensitive information and retrieve relevant internal
policies.

Deliverables: - Microsoft Presidio Analyzer and Anonymizer
integration. - Configurable recognition for Indian PII: PAN, Aadhaar,
bank account numbers, phone numbers, email addresses and personal
addresses. - Explicit preservation rules for business-critical fields
such as GSTIN, invoice numbers and financial amounts when needed. -
Separate original and anonymised content. - Policy ingestion, chunking,
metadata and embeddings. - pgvector retrieval with tenant, version and
effective-date filters.

Acceptance criteria: - Original documents remain unchanged in private
storage. - Unnecessary PII is redacted before LLM transmission. -
Detection, anonymisation and false-positive tests exist. - Policy
retrieval returns authorised, relevant and traceable evidence. - RAG is
evidence retrieval, not an authority for overriding business rules.

## Milestone 10 --- LangGraph workflow and report generation

**Goal:** Orchestrate invoice analysis and generate evidence-based
findings.

Deliverables: - One typed, stateful LangGraph workflow. - Integration
with extraction, validation, reconciliation and policy retrieval. -
OpenAI provider configuration and structured output schemas. -
Restricted tool access. - Prompt-injection controls for documents, OCR
text, RAG content and user notes. - Run metadata, errors and workflow
status.

Acceptance criteria: - The workflow uses deterministic findings as its
source of business truth. - LLM output is schema-validated and linked to
supporting evidence. - The LLM cannot approve invoices, alter vendor
bank details, change permissions or execute arbitrary code/SQL. -
Malicious document instructions are treated as untrusted data. -
Failures do not silently produce successful reports.

## Milestone 11 --- Human approval and audit

**Goal:** Make human review mandatory and preserve decision history.

Deliverables: - Review and correction APIs. - One approval stage. -
Approve/reject decisions with reason and user identity. - Append-only
audit events. - Re-analysis and re-approval when relevant invoice
evidence changes. - Restricted exception handling for blocking findings,
if included in the approved MVP design.

Acceptance criteria: - Every invoice requires a human decision. -
Self-approval is prohibited where applicable. - Approval is tied to the
exact analysis version. - Changes and decisions are traceable. - No
payment execution capability exists.

## Milestone 12 --- Frontend integration

**Goal:** Deliver a usable end-to-end product interface.

Deliverables: - Login and dashboard. - Invoice case creation and
document upload. - Processing status and extracted-field review. -
Validation and reconciliation findings. - Evidence and policy
references. - Human approval interface. - Audit history and error
states.

Acceptance criteria: - A user can complete the supported workflow
through the UI. - Backend authorization remains authoritative. -
Loading, empty, validation and failure states are handled. - The
interface uses realistic synthetic demo documents.

## Milestone 13 --- Testing and hardening

**Goal:** Demonstrate reliability and security.

Deliverables: - Unit, integration, security and end-to-end tests. -
LocalStack S3/SQS integration tests. - PostgreSQL integration tests. -
Prompt-injection and PII-redaction tests. - Tenant-isolation and
authorization tests. - Retry, duplicate-message and failure-recovery
tests. - GitHub Actions quality and test pipeline. - Evaluation dataset
and documented results.

Acceptance criteria: - Critical business workflows have automated
tests. - Tests are repeatable locally and in CI. - Failures are
investigated rather than hidden or skipped without explanation. -
Evaluation results state the dataset, methodology and limitations. -
Local emulation limitations are documented.

## Milestone 14 --- Terraform and optional AWS deployment

**Goal:** Describe and validate a practical AWS deployment without
keeping it running.

Deliverables: - Terraform for required networking, IAM, Cognito, S3,
SQS/DLQ, RDS, ECR, ECS, ALB, KMS, Secrets Manager and CloudWatch
resources. - Least-privilege task roles and security groups. -
Environment-specific configuration. - Deployment and teardown
documentation. - Validation using Terraform formatting, validation and
supported local integration tests.

Acceptance criteria: - Terraform is reviewable and does not contain
secrets. - Infrastructure choices match the application architecture. -
Costs and teardown steps are documented. - No resources are provisioned
without explicit approval. - Any real AWS validation is temporary and
recorded honestly.

## Milestone 15 --- Portfolio documentation and demonstration

**Goal:** Make the project easy for recruiters and engineers to
understand and evaluate.

Deliverables: - Improve UI readability and space usage using the provided
screenshots as visual guidance. - Clear GitHub README. - Architecture and workflow
diagrams. - Database and API documentation. - Security and PII-handling
documentation. - Local setup and testing instructions. - AWS
architecture and optional deployment guide. - Synthetic sample documents
and screenshots. - Product demonstration video. - Technical architecture
walkthrough video. - Known limitations and future improvements.

Acceptance criteria: - A new developer can run the project locally using
the README. - The demo shows a complete workflow, including a
discrepancy and human decision. - Documentation distinguishes
implemented features from planned features. - No credentials or real
personal/financial data are published.

------------------------------------------------------------------------

## Definition of done

FinGuard is ready for portfolio presentation when: - The supported
workflow runs locally end to end. - Core validation and reconciliation
are deterministic and tested. - PII redaction and prompt-injection
controls are demonstrated. - Human approval and audit history work. -
AWS integrations and Terraform are documented and testable. - CI runs
relevant quality and test checks. - README, diagrams, sample data,
screenshots and videos are complete. - No AWS infrastructure is left
running continuously.
