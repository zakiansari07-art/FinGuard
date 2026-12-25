# FinGuard

### Evidence-Linked Accounts Payable Controls for Indian Businesses

FinGuard is an AI-powered accounts payable platform designed to streamline invoice reconciliation and financial verification.

It brings invoices, purchase orders and goods-receipt notes into a unified review workflow, combining deterministic financial controls, document intelligence, policy-aware RAG and LLM-powered explanations.

The platform helps finance teams identify discrepancies, understand supporting evidence and make informed approval decisions while keeping financial authority with authorized humans.

> FinGuard supports financial verification and review. It does not automatically approve invoices or execute payments.

<p align="center">
  <a href="https://youtu.be/h8i2SZ0vabs"><strong>Watch Product Demo</strong></a>
</p>

---

## Product Overview

### Invoice Review Workspace

![FinGuard Dashboard](docs/assets/dashboard.png)

## Core Capabilities

### 1. Document Processing and Extraction

- Upload invoices, purchase orders and goods-receipt notes.
- Extract structured fields and multi-row line items.
- Review and correct extracted information before processing.
- Support OCR-based document processing.

### 2. Three-Way Matching and Financial Verification

Reconcile invoices against purchase orders and goods-receipt notes using deterministic business rules.

Validation includes:
- GSTIN structure validation.
- Invoice arithmetic and tax calculations.
- Duplicate invoice detection.
- Invoice-to-PO price and quantity matching.
- Cumulative goods-receipt reconciliation.

### 3. Policy-Aware RAG

- Ingest company policies in DOCX and searchable PDF formats.
- Extract and review policy content.
- Approve policy versions before retrieval.
- Retrieve relevant, effective and tenant-scoped policy excerpts.
- Provide policy context for explaining financial discrepancies.

### 4. LLM-Powered Explanations

LangGraph orchestrates the analysis workflow, while LangChain integrates LLM and retrieval capabilities.

The LLM receives structured findings and relevant policy excerpts to generate explanations.

Financial validation and reconciliation remain deterministic. The LLM does not independently determine whether an invoice should be approved.

### 5. Human-in-the-Loop Approval

- Authorized approvers review financial findings.
- Decisions require human input and supporting reasons.
- Approval outcomes are recorded for traceability.
- No automatic payment execution.

### 6. Auditability and Data Protection

- Traceable document extraction and corrections.
- Validation and reconciliation snapshots.
- Analysis runs and policy versions.
- User membership and approval records.
- Tenant-scoped authorization.
- PII detection and redaction using Microsoft Presidio.

---

## System Architecture

FinGuard follows a modular monolith architecture with a separate background document-processing worker.

```mermaid
flowchart TB
    UI[Next.js Frontend] --> API[FastAPI Backend]

    API --> AUTH[JWT Authentication and RBAC]
    API --> DB[(PostgreSQL + pgvector)]
    API --> S3[Private Object Storage]
    API --> QUEUE[Background Job Queue]

    QUEUE --> WORKER[Python Worker]
    WORKER --> OCR[OCR Processing]
    WORKER --> DB

    API --> VALIDATION[Deterministic Validation]
    API --> RECON[Three-Way Reconciliation]

    VALIDATION --> ANALYSIS[Structured Findings]
    RECON --> ANALYSIS

    ANALYSIS --> PII[Presidio Redaction]
    PII --> RAG[Policy Retrieval]
    RAG --> LLM[LLM Explanation]

    LLM --> REVIEW[Human Approval]
    REVIEW --> AUDIT[Audit Records]
```

### Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS |
| Backend | Python 3.12+, FastAPI, Pydantic |
| Database | PostgreSQL, pgvector |
| ORM and Migrations | SQLAlchemy 2, Alembic |
| AI Orchestration | LangGraph, LangChain |
| LLM and Embeddings | OpenAI, configurable provider interfaces |
| Document Processing | OCR.space, optional Amazon Textract |
| Privacy | Microsoft Presidio |
| Authentication | Amazon Cognito, JWT, tenant-based RBAC |
| Storage | Amazon S3, LocalStack |
| Background Processing | Amazon SQS, Python worker |
| Infrastructure | Terraform, AWS ECS Fargate, ECR, ALB, RDS |
| Monitoring and Security | CloudWatch, KMS, Secrets Manager |
| Testing | Pytest, Ruff, mypy, ESLint, TypeScript |

---

## Engineering Design

**Deterministic financial controls**

Financial validation and reconciliation are implemented using business rules rather than LLM-generated decisions.

**Policy-grounded explanations**

RAG retrieves approved and effective policy versions belonging to the current tenant. Retrieved policy content provides context without overriding deterministic findings.

**PII protection**

Microsoft Presidio detects and redacts relevant sensitive information before it is sent to the LLM.

**Human-controlled decisions**

Only authorized users can record approval decisions. The platform does not execute payments.

**Provider-independent integrations**

OCR, LLM and embedding providers are configurable, allowing local mock implementations and external services to use the same application interfaces.

**Tenant isolation**

API-level authentication and role-based authorization protect tenant-specific documents, policies and financial records.

---

## Run Locally

### Prerequisites

- Git
- Docker Desktop or Docker Engine
- Docker Compose

### 1. Clone the repository

```bash
git clone <repository-url>
cd FinGuard
```

### 2. Configure environment variables

```bash
cp .env.example .env
```

The default configuration uses local mock providers for OCR, embeddings and report generation.

Configure external provider credentials in `.env` when required.

Never commit API keys or secrets.

### 3. Start the application

```bash
docker compose up --build -d
```

### 4. Run database migrations

```bash
docker compose exec api alembic upgrade head
```

### 5. Access the application

| Service | URL |
|---|---|
| Frontend | [http://localhost:3000](http://localhost:3000) |
| Backend API | [http://localhost:8000](http://localhost:8000) |
| Health Check | [http://localhost:8000/health](http://localhost:8000/health) |
| Readiness Check | [http://localhost:8000/ready](http://localhost:8000/ready) |

For local authentication, seed a demo tenant and user using the SQL commands documented in the repository setup instructions.

### 6. Stop the application

```bash
docker compose down
```

Inspect application logs:

```bash
docker compose logs
```

---

## Testing

Backend checks:

```bash
ruff check .
mypy packages/backend/src
pytest
```

Frontend checks:

```bash
docker compose run --rm --no-deps web sh -c 'npm run lint && npm run typecheck && npm run build'
```

Tests cover tenant authorization, document processing, OCR normalization, financial validation, reconciliation, policy retrieval, evidence verification and human approval.

External OCR, LLM and AWS calls are mocked in automated tests.

---

## AWS Deployment

FinGuard includes an optional Terraform-based AWS deployment covering:

- ECS Fargate and ECR.
- Application Load Balancer.
- RDS PostgreSQL.
- Private S3 storage.
- SQS background processing.
- Cognito authentication.
- KMS and Secrets Manager.
- CloudWatch monitoring.

Deployment scripts are available in `scripts/aws-demo.sh`.

Refer to the [AWS deployment guide](infra/terraform/README.md) for infrastructure setup, credentials, deployment and cleanup.

> AWS deployment can create billable resources. Review Terraform plans before applying and destroy demonstration infrastructure when it is no longer needed.

---

## Current Scope

- India-focused INR and GST invoice verification.
- One invoice matched against one purchase order with associated GRN evidence.
- Tenant-scoped policy retrieval.
- One human approval stage.
- Configurable OCR, LLM and embedding providers.

ERP integrations and automated payment execution are outside the current scope.

---

## Documentation

- [Architecture and API Boundaries](docs/ARCHITECTURE.md)
- [Implementation Status](docs/PROJECT_STATUS.md)
- [Evaluation and PII Testing](docs/EVALUATION.md)
- [AWS Deployment Guide](infra/terraform/README.md)

---

## Author

- [GitHub](https://github.com/zakiansari07-art)

