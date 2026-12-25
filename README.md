# Weesil

### Evidence-Linked Accounts Payable Controls for Indian Businesses

Weesil is an AI-powered accounts payable platform designed to streamline invoice reconciliation and financial verification.

It brings invoices, purchase orders and goods-receipt notes into a unified review workflow, combining deterministic financial controls, document intelligence, policy-aware RAG and LLM-powered explanations.

The platform helps finance teams identify discrepancies, understand supporting evidence and make informed approval decisions while keeping financial authority with authorized humans.

---

## Product Overview

### Weesil Dashboard

![Weesil Dashboard](docs/assets/dashboard.png)

### Invoice Review Workspace

![Weesil Workflow](docs/assets/workflow.png)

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

Weesil follows a modular monolith architecture with a separate background document-processing worker.

```mermaid
flowchart TB
    USER[Finance User / Approver]
    DNS[DNS and HTTPS Domain]

    subgraph AWS["AWS Cloud"]
        subgraph VPC["Amazon VPC"]
            subgraph PUBLIC["Public Subnets"]
                ALB["Application Load Balancer<br/>HTTPS Listener"]
                ACM["AWS Certificate Manager<br/>TLS Certificate"]
                NAT["NAT Gateway"]
            end

            subgraph PRIVATE["Private ECS Subnets"]
                subgraph ECS["Amazon ECS - Fargate"]
                    WEB["Web Service<br/>Next.js Frontend"]
                    API["API Service<br/>FastAPI Backend"]
                    WORKER["Background Worker<br/>Python"]
                end

                QUEUE["Amazon SQS<br/>Document Processing Queue"]
                MAP["AWS Cloud Map<br/>Internal Service Discovery"]
            end

            subgraph DATABASE["Isolated Database Subnets"]
                RDS[("Amazon RDS<br/>PostgreSQL + pgvector")]
            end
        end

        S3[("Amazon S3<br/>Private Document Storage")]
        COGNITO["Amazon Cognito<br/>User Authentication"]
        ECR["Amazon ECR<br/>Container Images"]
        SECRETS["AWS Secrets Manager<br/>API Keys and DB Credentials"]
        KMS["AWS KMS<br/>Encryption Keys"]
        IAM["AWS IAM<br/>Task and Execution Roles"]
        SG["Security Groups<br/>Network Access Control"]
        CW["Amazon CloudWatch<br/>Logs, Metrics and Alarms"]
    end

    subgraph APPLICATION["Weesil Application Workflow"]
        OCR["Document Extraction<br/>OCR Processing"]
        VALIDATE["Deterministic Financial Validation"]
        MATCH["Three-Way Matching<br/>Invoice + PO + GRN"]
        FINDINGS["Structured Financial Findings"]
        PII["Microsoft Presidio<br/>PII Detection and Redaction"]
        RAG["Policy-Aware RAG<br/>Tenant-Scoped Retrieval"]
        LLM["LLM Explanation<br/>LangChain"]
        GRAPH["LangGraph<br/>Workflow Orchestration"]
        REVIEW["Human Approval Workflow"]
        AUDIT["Audit Records"]
    end

    subgraph EXTERNAL["External AI and OCR Providers"]
        OCRSPACE["OCR.space / Amazon Textract"]
        OPENAI["OpenAI API<br/>LLM and Embeddings"]
    end

    USER --> DNS
    DNS --> ALB
    ACM --> ALB

    ALB --> WEB
    ALB --> API

    WEB --> API
    WEB --> COGNITO
    API --> COGNITO

    API --> S3
    API --> QUEUE
    QUEUE --> WORKER

    WORKER --> OCR
    OCR --> OCRSPACE
    OCRSPACE --> OCR

    OCR --> RDS
    API --> RDS
    WORKER --> RDS

    API --> VALIDATE
    VALIDATE --> MATCH
    MATCH --> FINDINGS

    FINDINGS --> GRAPH
    GRAPH --> PII
    PII --> RAG
    RAG --> RDS
    RAG --> LLM
    LLM --> OPENAI
    OPENAI --> LLM
    LLM --> REVIEW

    REVIEW --> API
    REVIEW --> AUDIT
    AUDIT --> RDS

    ECR -.-> WEB
    ECR -.-> API
    ECR -.-> WORKER

    MAP -.-> API
    API -.-> MAP

    SECRETS -.-> API
    SECRETS -.-> WORKER
    IAM -.-> ECS
    SG -.-> VPC
    KMS -.-> S3
    KMS -.-> RDS
    KMS -.-> SECRETS

    NAT -.-> EXTERNAL

    API -.-> CW
    WEB -.-> CW
    WORKER -.-> CW
    ALB -.-> CW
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
cd Weesil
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

Weesil includes an optional Terraform setup for AWS: VPC, ECS Fargate, ECR, ALB, RDS PostgreSQL, S3, SQS, Cognito, KMS, Secrets Manager and CloudWatch.

### Prerequisites

- Terraform 1.9+
- AWS CLI configured with a profile for a disposable development account
- Docker, `jq` and Python 3
- An issued ACM certificate and the HTTPS origin for the web app

### Configure and validate

```bash
cd infra/terraform
cp demo.tfvars.example demo.auto.tfvars
# Edit non-secret settings in demo.auto.tfvars
terraform init
terraform fmt -check -recursive
terraform validate
```

Do not commit Terraform state, `*.tfvars`, credentials or API keys. Configure AWS credentials through your local AWS CLI profile. Use a remote, encrypted state backend before team or production use.

### Deploy

From the repository root:

```bash
./scripts/aws-demo.sh deploy
```

The script checks the AWS account and region, displays Terraform plans and requires confirmation before provisioning. It builds and pushes the application images, configures provider secrets in AWS Secrets Manager when needed, enables the services and runs database migrations.

Review each plan and expected AWS costs before confirming. The default OCR.space provider is intended for synthetic demo documents; AWS Textract can be selected in the Terraform configuration.

### Destroy the demo environment

```bash
./scripts/aws-demo.sh destroy
```

The script requires you to type the exact deletion confirmation. Teardown permanently deletes uploaded S3 document versions; the demo RDS configuration skips a final snapshot by default. Export anything you need first, then verify that no billable resources or retained snapshots remain in AWS.

**Cost warning:** AWS resources created by this setup are billable. The deployment is intended for evaluation, not production capacity. Never put secret values in Terraform variables, `.tfvars` files or command-line arguments.

See the [Terraform AWS deployment guide](infra/terraform/README.md) for configuration details, provider options, outputs, IAM requirements and manual teardown instructions.

---

## Current Scope

- India-focused INR and GST invoice verification.
- One invoice matched against one purchase order with associated GRN evidence.
- Tenant-scoped policy retrieval.
- One human approval stage.
- Configurable OCR, LLM and embedding providers.

ERP integrations and automated payment execution are outside the current scope.

---

## Author

**Zaki Ansari**

- [GitHub](https://github.com/zakiansari07-art)
