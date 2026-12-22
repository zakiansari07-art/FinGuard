# FinGuard

### Evidence-linked accounts payable controls for Indian businesses

FinGuard is a portfolio project exploring how AI can support invoice review without owning financial decisions. It brings purchase orders, goods receipts, and invoices into one review workflow, runs deterministic checks, retrieves relevant company policy, and gives an authorized person the final decision.

The design goal is traceability: a reviewer can see what the system extracted, what rule found a discrepancy, which policy excerpts informed the explanation, and who recorded the outcome.

## Product preview


![FinGuard product screenshot placeholder](docs/assets/dashboard.png)

<!-- Optional: replace the image above with ![FinGuard invoice review](docs/assets/finguard-review.png) -->
## Review Workflow
<!-- Replace the demo placeholder with a short recording made using synthetic data. -->
[FinGuard workflow demo showing procurement documents moving through extraction review, deterministic checks, policy retrieval, an authorized human decision, and an audit trail in a clean desktop workspace](https://youtu.be/h8i2SZ0vabs)

## What it does

- **Process procurement evidence:** Upload a PO, GRN, and invoice as they arrive. Extracted fields and multi-row line items can be reviewed and corrected before use.
- **Run deterministic controls:** Check GSTIN structure, arithmetic, duplicates, invoice-to-PO quantities and prices, and cumulative receipts. These rules determine findings; the LLM does not.
- **Explain findings with policy context:** Ingest DOCX and searchable PDF policies, review extracted text, approve a version, then retrieve effective tenant-scoped excerpts for each finding.
- **Keep humans in control:** Authorized approvers record a reasoned decision. FinGuard does not automatically approve invoices or execute payments.
- **Preserve an audit trail:** Keep extraction corrections, validation and reconciliation snapshots, analysis runs, membership changes, and human decisions traceable.

## Technology stack

| Area | Technologies |
| --- | --- |
| Web application | Next.js 16, React 19, TypeScript, Tailwind CSS |
| API | Python 3.12+, FastAPI, Pydantic, SQLAlchemy 2, Alembic |
| Database and vector search | PostgreSQL, pgvector |
| Background processing | Python worker, Amazon SQS (LocalStack locally) |
| OCR and document parsing | OCR.space Engine 3 or optional Amazon Textract; `python-docx` and `pypdf` for policy text |
| AI workflow and retrieval | LangGraph, LangChain text splitters, configurable OpenAI or mock embeddings/LLM |
| Privacy | Microsoft Presidio Analyzer and Anonymizer |
| Authentication and authorization | Amazon Cognito in AWS, JWT verification, tenant-scoped API roles |
| File storage | Private Amazon S3 (LocalStack locally), short-lived presigned URLs |
| AWS infrastructure | Terraform, ECS Fargate, ECR, ALB, RDS, S3, SQS, KMS, Secrets Manager, CloudWatch |
| Local development and checks | Docker Compose, LocalStack, pytest, Ruff, mypy, ESLint, TypeScript |

## Workflow

```mermaid
flowchart LR
  PO[Purchase order] --> V[Review extracted fields and rows]
  GRN[Goods receipt] --> V
  INV[Invoice] --> V
  V --> CHECK[Deterministic validation and reconciliation]
  CHECK --> RAG[Retrieve approved tenant policies]
  RAG --> LLM[LLM explains findings]
  LLM --> HUMAN[Authorized human decision]
  HUMAN --> AUDIT[Append-only audit history]
```

## Architecture

FinGuard is a modular monolith with a separate document worker. The same application adapters can use local services or AWS through configuration.

```mermaid
flowchart TB
  Browser[Next.js workspace] -->|HTTPS / REST| API[FastAPI API]
  Browser -->|Short-lived signed URL| S3[(Private object storage)]
  API --> DB[(PostgreSQL + pgvector)]
  API --> S3
  API --> Queue[SQS-compatible queue]
  Queue --> Worker[Python worker]
  Worker --> S3
  Worker --> OCR[OCR provider]
  Worker --> DB
  API --> PII[Presidio redaction]
  API --> RAG[Finding-aware policy retrieval]
  RAG --> DB
  API --> LLM[Structured report provider]
  API --> IAM[JWT authentication and tenant RBAC]
  API --> Audit[Approval and audit records]
```

| Local development | Optional AWS deployment |
| --- | --- |
| Docker Compose | ECS Fargate and ECR |
| PostgreSQL with pgvector | RDS PostgreSQL with pgvector |
| LocalStack S3 and SQS | Private S3 and SQS with DLQ |
| Local-compatible authentication | Amazon Cognito JWT authentication |
| Mock OCR, embeddings, and report generation | OCR.space or optional Textract; configured embedding and LLM providers |

### Engineering safeguards

- Tenant membership and role checks are enforced by the API, not trusted to the browser.
- Original documents remain in private storage. Presidio redacts relevant text before LLM use; raw OCR and user notes are treated as untrusted input.
- RAG only retrieves approved, effective policy versions for the current tenant. Policy text supports explanations; it does not override deterministic findings.
- Structured report evidence is checked against the finding and policy excerpts supplied to the model. Invalid citations fail closed.
- Analysis cannot approve invoices, change payment details, or initiate payments.

## Run locally

Requirements: Docker Desktop with Compose.

```sh
cp .env.example .env   # optional; defaults use local mock providers
docker compose up --build -d
docker compose exec api alembic upgrade head
```

Open [http://localhost:3000](http://localhost:3000). The API is at [http://localhost:8000](http://localhost:8000), with health and readiness checks at `/health` and `/ready`.

The local sign-in screen accepts an existing tenant UUID and user UUID. Seed a demo identity once:

```sh
docker compose exec db psql -U finguard -d finguard -c "INSERT INTO tenants (id, name, slug) VALUES ('00000000-0000-4000-8000-000000000001', 'Demo Company', 'demo') ON CONFLICT (slug) DO NOTHING"
docker compose exec db psql -U finguard -d finguard -c "INSERT INTO users (id, email, display_name) VALUES ('00000000-0000-4000-8000-000000000002', 'developer@example.test', 'Local Developer') ON CONFLICT (id) DO NOTHING"
docker compose exec db psql -U finguard -d finguard -c "INSERT INTO memberships (tenant_id, user_id, role) VALUES ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000002', 'admin') ON CONFLICT (tenant_id, user_id) DO UPDATE SET role = 'admin'"
```

Local mock OCR uses a deterministic fixture and does not inspect uploaded file bytes. Select the fixture with `MOCK_TEXTRACT_FIXTURE` (`invoice`, `purchase_order`, `grn`, or `incomplete`).

By default, local OCR, embeddings, and report generation are mocked. To exercise external providers, configure the relevant variables in `.env` (for example `OCR_PROVIDER`, `OCR_SPACE_API_KEY`, `LLM_PROVIDER`, `OPENAI_API_KEY`, and embedding-provider settings). Use synthetic documents with OCR.space; it is a third-party processor with free-tier limits. See `.env.example` for available settings.

Stop the stack with `docker compose down`. Add `-v` only when you intend to delete local database data.

## Test and quality checks

Run the backend suite with PostgreSQL and LocalStack available:

```sh
source .venv/bin/activate
ruff check .
mypy packages/backend/src
pytest
```

Frontend checks can run in Docker:

```sh
docker compose run --rm --no-deps web sh -c 'npm run lint && npm run typecheck && npm run build'
```

The tests cover tenant authorization, document lifecycle, OCR normalization, deterministic validation and reconciliation, policy retrieval, evidence verification, and human approval. External OCR, LLM, and AWS calls are mocked in automated tests.

## AWS demo infrastructure

Terraform and [`scripts/aws-demo.sh`](scripts/aws-demo.sh) provide an optional disposable AWS path covering networking, ALB, ECS, ECR, RDS, S3, SQS, Cognito, KMS, Secrets Manager, IAM, and CloudWatch. The script can build/push images, run migrations, deploy services, and guide teardown. Review [the AWS deployment guide](infra/terraform/README.md) for credentials, ACM/DNS, secrets, cost considerations, and cleanup.

AWS deployment is opt-in and may create billable resources. Review every Terraform plan before applying and follow the destroy procedure after evaluation. The repository does not maintain a persistent AWS environment; live AWS behavior depends on account configuration and must be verified in the target account.

## Project notes

- [Architecture and API boundaries](docs/ARCHITECTURE.md)
- [Roadmap](docs/roadmap.md)
- [Current implementation status](docs/PROJECT_STATUS.md)
- [Synthetic PII evaluation](docs/EVALUATION.md)

**Current scope:** India-focused INR/GST invoice review, one invoice matched against one PO with associated GRN evidence, tenant-scoped policy RAG, and one human approval stage. ERP integration and payment execution are out of scope.
