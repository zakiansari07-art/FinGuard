# FinGuard --- Agent Instructions

## Objective

Build FinGuard, an AI-powered Accounts Payable compliance and
reconciliation copilot for Indian SMEs. Work as a senior AI engineer and
AWS architect. Keep explanations concise and code production-minded
without overengineering.

Core workflow: invoice/PO/GRN upload → OCR → extraction → validation →
reconciliation → AI findings → mandatory human approval → audit report.

Never automatically approve invoices or execute payments.

## Stack

-   Frontend: Next.js, TypeScript, Tailwind CSS.
-   Backend: Python, FastAPI, Pydantic, SQLAlchemy, Alembic.
-   Data: PostgreSQL + pgvector; S3-compatible storage.
-   Jobs: SQS-compatible queue and Python worker.
-   AI: OpenAI API, configurable embeddings, one LangGraph workflow.
-   PII: Microsoft Presidio Analyzer and Anonymizer.
-   AWS: S3, SQS, Textract, Cognito, RDS, ECS Fargate, ECR, IAM, KMS,
    Secrets Manager, CloudWatch, VPC and ALB.
-   Local/test: Docker Compose, LocalStack, pytest, HTTPX, Playwright.
-   Quality/infra: Ruff, mypy, GitHub Actions, Terraform.

## MVP scope

-   India-focused, INR and GST invoices.
-   Vendor master with manual entry and CSV import.
-   Invoice, PO and GRN processing; initially one invoice against one
    PO.
-   Deterministic GST, arithmetic, vendor and duplicate checks.
-   Configurable reconciliation tolerances.
-   Internal policy RAG.
-   One human approval stage.
-   No ERP integration or payment execution.

## Architecture rules

-   Use a modular monolith, not microservices.
-   REST API version prefix: `/api/v1`.
-   Separate API, application services, domain logic, repositories,
    schemas, database models and infrastructure adapters.
-   Keep business logic independent of AWS and AI providers.
-   Use dependency injection and interfaces only where useful.
-   Keep local and AWS implementations configurable; do not duplicate
    business logic.
-   Use type hints, Pydantic validation, migrations, database
    constraints, transactions, structured logs, consistent errors,
    timeouts, retries and idempotent jobs.
-   Avoid unnecessary abstractions, dependencies, dead code and
    speculative features.

## AWS and local development

-   Run the application locally with Docker Compose.
-   Use LocalStack for S3 and SQS; PostgreSQL + pgvector in a container.
-   Use a mock Textract adapter and lightweight development
    authentication locally.
-   Use Boto3 for AWS integrations. For S3/SQS, reuse the same
    implementation against LocalStack or AWS by changing
    configuration/endpoint.
-   Use mocks for unit tests and LocalStack for AWS API integration
    tests.
-   Do not build separate local/mock/AWS implementations unless
    genuinely required.
-   Validate actual AWS permissions, networking and deployment only
    through optional temporary cloud tests.
-   Provide Terraform for optional AWS deployment. Never provision
    resources without explicit user approval; no persistent live
    deployment.

## PII protection --- Microsoft Presidio

-   Use Presidio Analyzer and Anonymizer in the document-processing path
    before sending relevant content to an LLM.
-   Detect Indian PII where applicable: PAN, Aadhaar, bank account
    numbers, phone numbers, email addresses and personal addresses.
-   Preserve business-critical fields such as GSTIN, invoice numbers and
    financial amounts when needed for validation/reconciliation.
-   Keep original documents unchanged in private storage; maintain
    separate anonymised content for LLM use.
-   Make recognisers configurable and test detection, anonymisation and
    false positives.
-   Do not claim Presidio alone prevents prompt injection or guarantees
    complete PII removal.

## AI, RAG and security

-   Use one typed, stateful LangGraph workflow.
-   Python owns deterministic validation and reconciliation; the LLM
    explains findings and generates structured reports.
-   RAG retrieves approved, tenant-authorised, versioned internal
    policies. RAG does not enforce business rules.
-   Treat documents, OCR text, retrieved content and user notes as
    untrusted.
-   Apply prompt-injection defence in depth, structured output
    validation and evidence checks.
-   Restrict tools. No arbitrary SQL/code execution, approvals,
    payments, bank-detail changes or permission changes.
-   Implement production Cognito JWT verification, backend RBAC, tenant
    isolation, private storage, least-privilege IAM and append-only
    audit events.
-   Do not send complete original documents to OpenAI by default; send
    structured data and only necessary redacted excerpts.
-   Human approval is a separate backend business operation, never an
    LLM action.

## Working method and milestone gates

1.  Before work, read `AGENTS.md`, `docs/ROADMAP.md` and
    `docs/PROJECT_STATUS.md`.
2.  Identify the next incomplete milestone and check its acceptance
    criteria.
3.  Work on exactly one milestone at a time. Do not expand scope.
4.  Before implementation, briefly state the plan, files likely to
    change and tests.
5.  Inspect existing code before editing; preserve established
    conventions.
6.  Add/update tests with each meaningful change. Run relevant tests,
    linting and type checks; fix failures.
7.  Update `docs/PROJECT_STATUS.md` with completed work, changed files,
    commands/results, decisions, limitations and next action.
8.  Update the roadmap only when scope or acceptance criteria genuinely
    change.
9.  Do not silently change agreed architecture. Explain proposed changes
    and request approval.
10. After completing a milestone, report evidence against its acceptance
    criteria and STOP. Wait for explicit user approval before the next
    milestone.
11. Never claim a test, deployment or AWS integration was verified
    unless it was actually run.

## Github Branch

1. create a new github branch for every milestone
## First task

Start with Milestone 1 in `docs/ROADMAP.md`. Produce the architecture,
diagrams, repository structure, database relationships, API boundaries,
local/AWS mapping, security design and testing strategy. Do not write
application code until the user approves the design.
