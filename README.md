# FinGuard — AI Accounts Payable Compliance Platform

FinGuard is a production-minded accounts payable compliance and reconciliation platform for Indian SMEs. It combines deterministic GST and invoice checks, PO/GRN matching, PII-aware AI explanations, tenant-scoped policy retrieval, and mandatory human approval with an auditable decision trail. It is built as a deployable cloud architecture and can also be exercised end to end using Docker Compose and LocalStack. No live AWS deployment is maintained by this project.

The supported local workflow covers tenant-scoped invoice cases, private document upload, OCR extraction, analyst corrections, deterministic validation, PO/GRN reconciliation, policy-backed analysis, separate human approval, and audit history. Local defaults use mock OCR, embeddings, and analysis; mock OCR uses a fixed fixture rather than reading the uploaded PDF. OpenAI embeddings and analysis are optional. AWS deployment is optional and documented in [infra/terraform/README.md](infra/terraform/README.md); Terraform creates no resources unless an operator runs apply.

## Product demo

<!-- Replace the placeholder below with a short, synthetic-data-only workflow recording. -->
![FinGuard product demo GIF placeholder](docs/assets/finguard-demo-placeholder.svg)

The GIF will demonstrate upload, extraction review, discrepancy checks, evidence-linked analysis, and the separate human decision.

## Architecture

### High-level architecture

```mermaid
flowchart LR
  U[AP users and approvers] -->|HTTPS| ALB[Application Load Balancer]
  ALB --> WEB[Next.js web app]
  WEB --> API[FastAPI modular monolith]
  AUTH[Amazon Cognito] -. identity tokens .-> WEB
  API --> DB[(RDS PostgreSQL and pgvector)]
  API --> S3[(Private S3 document and policy files)]
  API --> Q[SQS document queue and DLQ]
  Q --> WORKER[Python document worker]
  WORKER --> S3
  WORKER --> OCR[OCR.space or optional Textract]
  WORKER --> DB
  API --> PII[Presidio redaction]
  API --> RAG[Tenant-scoped policy retrieval]
  RAG --> DB
  API --> LLM[Optional LLM provider]
  API --> AUDIT[Human approval and audit trail]
  subgraph AWS boundary
    ALB
    WEB
    API
    DB
    S3
    Q
    WORKER
    TEX
    AUTH
    KMS[AWS KMS and Secrets Manager]
    CW[CloudWatch]
  end
  KMS -. encrypts .-> DB
  KMS -. encrypts .-> S3
  CW -. logs and alarms .-> API
```

### Low-level request and document flow

```mermaid
sequenceDiagram
  actor User as AP user
  participant Web as Next.js
  participant Cognito as Cognito
  participant API as FastAPI
  participant DB as PostgreSQL / pgvector
  participant S3 as Private S3
  participant Queue as SQS
  participant Worker as Document worker
  participant OCR as OCR.space API
  participant LLM as Optional LLM

  User->>Web: Sign in and select or create workspace
  Web->>Cognito: Authenticate credentials
  Cognito-->>Web: Access token
  Web->>API: Request workspace data with token
  API->>API: Verify token and tenant membership / role
  API->>DB: Read tenant-scoped records
  DB-->>Web: Workspace response

  User->>Web: Upload PO, GRN, or invoice
  Web->>API: Request upload target and document metadata
  API->>DB: Save pending document
  API-->>Web: Short-lived presigned S3 URL
  Web->>S3: PUT file bytes (origin-scoped CORS)
  Web->>API: Complete upload
  API->>S3: Validate object metadata and signature
  API->>Queue: Enqueue tenant/document IDs and object key
  Queue->>Worker: Deliver processing job
  Worker->>S3: Read private original
  Worker->>OCR: Submit synthetic document for OCR/table extraction
  OCR-->>Worker: OCR text and Markdown tables
  Worker->>DB: Save immutable OCR and normalized fields
  User->>Web: Review and correct extracted fields / rows
  Web->>API: Save corrections and run checks
  API->>DB: Persist validation and PO/GRN reconciliation evidence
  API->>API: Redact relevant PII with Presidio
  API->>DB: Retrieve approved tenant policy chunks
  API->>LLM: Send structured findings and redacted context
  LLM-->>API: Evidence-linked explanation
  API->>DB: Save analysis and append-only audit events
  User->>Web: Separate authorized human approval or rejection
  Web->>API: Submit decision with reason
  API->>DB: Enforce approver role and persist decision
```

## AWS deployment

An optional Terraform configuration describes the AWS deployment: VPC subnets and routing, ALB, ECS Fargate, ECR, RDS PostgreSQL, private S3, SQS with a dead-letter queue, Cognito, KMS, Secrets Manager, IAM, and CloudWatch. ECS services default to disabled, and Terraform does not create resources until an operator explicitly reviews and applies a plan. No AWS resources have been provisioned or live-tested for this repository.

For a disposable evaluation environment:

1. Review [the Terraform deployment guide](infra/terraform/README.md), requirements, costs, secret handling, and teardown steps.
2. Configure an AWS CLI profile for a disposable account and copy `infra/terraform/demo.tfvars.example` to an ignored local `.auto.tfvars` file.
3. From `infra/terraform`, run `terraform init`, `terraform fmt -check -recursive`, and `terraform validate` to prepare and verify the configuration. These commands do not deploy infrastructure.
4. Only if you explicitly choose to deploy, review `terraform plan` and its costs before applying. Build and push the web/backend images to the created ECR repositories, then enable services with an issued regional ACM certificate as described in the guide.

For a guided build, deploy, database migration, and teardown flow, use [`scripts/aws-demo.sh`](scripts/aws-demo.sh). It shows Terraform plans before applying and requires an exact account/environment confirmation before destroy. See the [deployment guide](infra/terraform/README.md) for prerequisites, costs, secret setup, and data deletion behavior. The script has not been run against live AWS.
5. Follow the documented teardown procedure after evaluation and verify that resources and billable artifacts are removed.

The included defaults are for evaluation, not a production capacity or security sign-off. Production use requires account-specific review, a remote encrypted Terraform state backend, least-privilege application database credentials, operational monitoring, and live AWS validation.

## Start locally

1. Copy `.env.example` to `.env` if you need to override the local defaults.
2. Start dependencies and the web/API foundation with Docker Compose:

   ```sh
   docker compose up --build
   ```

3. Check the API at <http://localhost:8000/health>, readiness at <http://localhost:8000/ready>, and the web app at <http://localhost:3000>.
4. Apply database migrations from the backend container:

   ```sh
   docker compose exec api alembic upgrade head
   ```

LocalStack exposes S3/SQS-compatible APIs at <http://localhost:4566>. Its startup script creates a private bucket and a document queue with a three-receive dead-letter policy. The API and worker use the same Boto3 code against LocalStack or AWS by changing endpoint configuration. No cloud resources are created. Stop the local stack with `docker compose down`; add `-v` only when you intend to remove local database data.

## Case management API

Create a local tenant record before using tenant-scoped case/vendor routes:

```sh
docker compose exec db psql -U finguard -d finguard -c "INSERT INTO tenants (id, name, slug) VALUES ('00000000-0000-4000-8000-000000000001', 'Demo Company', 'demo') ON CONFLICT (slug) DO NOTHING"
```

For local development, create a user and grant tenant membership:

```sh
docker compose exec db psql -U finguard -d finguard -c "INSERT INTO users (id, email, display_name) VALUES ('00000000-0000-4000-8000-000000000002', 'developer@example.test', 'Local Developer') ON CONFLICT (id) DO NOTHING"
docker compose exec db psql -U finguard -d finguard -c "INSERT INTO memberships (tenant_id, user_id, role) VALUES ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000002', 'admin') ON CONFLICT (tenant_id, user_id) DO UPDATE SET role = 'admin'"
```

Create a vendor and case using the returned tenant ID:

```sh
curl -X POST http://localhost:8000/api/v1/tenants/00000000-0000-4000-8000-000000000001/vendors \
  -H 'Authorization: Bearer local:00000000-0000-4000-8000-000000000002' \
  -H 'Content-Type: application/json' \
  -d '{"name":"Example Supplier","gstin":"27ABCDE1234F1Z5"}'
curl -X POST http://localhost:8000/api/v1/tenants/00000000-0000-4000-8000-000000000001/cases \
  -H 'Authorization: Bearer local:00000000-0000-4000-8000-000000000002' \
  -H 'Content-Type: application/json' \
  -d '{"vendor_id":"<vendor-id-from-first-response>"}'
```

## Document uploads

Run migrations before using the API. Create an upload target with the case ID, then PUT the file bytes to the returned URL using the returned `Content-Type` header. Complete the upload to validate its size, content type, and file signature; the worker stores it, runs OCR, and saves normalized extraction data with field confidence. Supported files are PDF, JPEG, and PNG up to 20 MiB. Download URLs are short-lived and private.

```sh
curl -X POST http://localhost:8000/api/v1/tenants/<tenant-id>/cases/<case-id>/documents \
  -H 'Authorization: Bearer local:<user-id>' -H 'Content-Type: application/json' \
  -d '{"filename":"invoice.pdf","media_type":"application/pdf","byte_size":1234}'
curl -X POST http://localhost:8000/api/v1/tenants/<tenant-id>/documents/<document-id>/complete \
  -H 'Authorization: Bearer local:<user-id>'
```

Use the target's `upload_url` for the HTTP PUT, set its `required_headers`, then retrieve the document from `/api/v1/tenants/<tenant-id>/documents/<document-id>` to obtain a download URL. List case documents at `/api/v1/tenants/<tenant-id>/cases/<case-id>/documents`; delete with HTTP DELETE on the document URL. Admins and members can upload/delete; approvers have read-only access. Queue payloads contain tenant/document IDs and the opaque object key only. Repeated jobs are safe; after three failed receives, the worker marks the document failed from the DLQ.

Read extraction runs at `/api/v1/tenants/<tenant-id>/documents/<document-id>/extractions`. Each run keeps provider OCR output immutable and exposes normalized fields, confidence, line items, and analyst corrections. Admins and members can correct a field through `/extractions/<run-id>/corrections/<field-name>` and retry a failed extraction through `/extractions/retry`; corrections are stored as separate history and do not overwrite OCR evidence. Local development uses deterministic mock fixtures with multiple invoice, PO and GRN rows. Set `OCR_PROVIDER=mock` and choose `MOCK_TEXTRACT_FIXTURE=invoice`, `purchase_order`, `grn`, or `incomplete`. For a local live OCR.space test, set `OCR_PROVIDER=ocr_space` and `OCR_SPACE_API_KEY` in `.env`; use only synthetic demo documents. The AWS demo defaults to OCR.space (`ocr_provider = "ocr_space"`), which sends document contents to an external service. The free API limits files to 1 MB, PDFs to 3 pages, and usage to 500 requests per day per IP; Engine 3 table output has a separate 1,000-conversion monthly quota. Oversized documents fail extraction without an automatic fallback. Select `ocr_provider = "textract"` to use Amazon Textract instead. Textract IAM permissions are granted only for that selection.

Local tokens are accepted only when `APP_ENV=local`. For production, set `APP_ENV=production`, `COGNITO_ISSUER_URL`, and `COGNITO_CLIENT_ID`; API users must be provisioned with their Cognito subject and tenant membership before they can access data.

## Frontend invoice workflow

Start the local stack with `docker compose up --build`, then open [http://localhost:3000](http://localhost:3000). The browser UI accepts the UUID of an already provisioned local tenant and user; it does not create identities. The API validates the local bearer credential and tenant membership on every request. In this MVP, production Cognito login is not wired into the browser.

From the dashboard, create a procurement case when the PO is available. Upload and verify the PO, upload the GRN when goods arrive and match its extracted rows to PO lines, then upload the invoice. OCR.space/mock OCR provides extracted line items for review; users can edit, add, remove, and match rows before saving or reconciling. Run deterministic validation and reconciliation, generate evidence-linked analysis, then submit a reasoned approval or rejection from an authorized approver. Missing receipt evidence remains an incomplete match, not proof of non-delivery; no payment action is available.

Download the synthetic one-page example at [http://localhost:3000/demo-invoice.pdf](http://localhost:3000/demo-invoice.pdf). The local mock OCR adapter uses its configured fixture rather than reading uploaded bytes, so the example document demonstrates the upload and source-review interface but does not determine local OCR output. The default fixture values are documented in the worker adapter. Uploaded files remain private in S3/LocalStack; the UI obtains a short-lived source URL when opening a document.

The web container proxies `/api/*` through Next.js to the API service. `API_PROXY_TARGET` defaults to `http://api:8000` in Compose and can be overridden when running the web app outside Docker.

## Backend checks

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
ruff check .
mypy packages/backend/src
pytest
```

The suite uses PostgreSQL. Start PostgreSQL and LocalStack first; the LocalStack init script creates the bucket and queues. To run the full backend suite, including the S3/SQS lifecycle test, inside the Docker network:

```sh
docker compose up -d db localstack
docker compose run --rm \
  -v "$PWD/tests:/tests" \
  -e LOCALSTACK_ENDPOINT_URL=http://localstack:4566 \
  -e S3_PRESIGN_ENDPOINT_URL=http://localstack:4566 \
  -e RUN_LOCALSTACK_INTEGRATION=1 \
  api sh -lc "python -m pip install -e '.[dev]' && alembic upgrade head && python -m pytest -q /tests"
```

GitHub Actions runs this suite with LocalStack enabled and fails if LocalStack does not become ready. The synthetic PII evaluation data and its methodology are documented in [docs/EVALUATION.md](docs/EVALUATION.md).

The backend implements foundation, tenant case management, authentication/authorization, document storage/jobs, OCR/extraction, deterministic validation, reconciliation, PII protection/policy retrieval, analysis and human approval. The frontend provides the local invoice workflow described above.

Deterministic invoice validation is available after a successful extraction. Admins can create immutable tenant tolerance versions with `POST /api/v1/tenants/{tenant_id}/validation-policies`; members can run `POST /api/v1/tenants/{tenant_id}/documents/{document_id}/validate` and authorized tenant users can retrieve saved findings. The initial built-in tolerance is INR 0.01 absolute and 0 percent. GSTIN checks validate structure only, not live registration. PO/GRN matching is planned for Milestone 8.

Purchase orders and receipt evidence can be entered through the tenant-scoped `/api/v1/tenants/{tenant_id}/purchase-orders` and `/purchase-orders/{order_id}/goods-receipts` APIs. Reconcile an extracted invoice with `POST /documents/{document_id}/reconcile`, providing the verified invoice line items. The saved run captures invoice, PO, receipt, and tolerance evidence. Partial or missing receipt records are reported as incomplete evidence; missing GRNs are not treated as proof of non-delivery.

OCR processing stores Presidio-anonymized text separately from immutable raw OCR. Read the redacted version using `GET /api/v1/tenants/{tenant_id}/documents/{document_id}/anonymized-content`. Policy uploads accept DOCX and searchable PDF; `python-docx` extracts Word paragraphs and tables, and `pypdf` extracts embedded PDF text. Policy files do not use OCR, so scanned PDFs and legacy `.doc` files fail with a clear message. LangChain's `RecursiveCharacterTextSplitter` creates 1,200-character chunks with 150-character overlap; existing mock/OpenAI embeddings and pgvector index them. Create a policy version with `POST /policies`; it remains a draft until an admin approves it with `POST /policies/{policy_id}/approve`. `POST /policies/search` returns only currently effective approved policies for the authenticated tenant, with source and version metadata. Presidio patterns reduce PII exposure but do not guarantee complete removal.

Generate a human-review report after extraction, validation, reconciliation and redaction are complete with `POST /api/v1/tenants/{tenant_id}/documents/{document_id}/analysis`; retrieve runs at the same path with GET. Retrieval builds one generic query per deterministic finding from its code, field and fixed message, batches the embeddings, and retrieves up to two approved, effective chunks per finding from the same tenant. It excludes raw invoice values and user notes, deduplicates shared chunks, and supplies at most ten excerpts to the report workflow. Explanations can cite only policy evidence retrieved for that finding. The local default uses a deterministic mock generator. To use OpenAI structured output, set `LLM_PROVIDER=openai`, `LLM_MODEL` and `OPENAI_API_KEY`. Reports retain run metadata and policy references. Documents, OCR, policy text and notes are treated as untrusted data. This endpoint never approves invoices or executes payments.

Review the current decision gate with `GET /api/v1/tenants/{tenant_id}/documents/{document_id}/review`. Approvers record a final decision using `POST /api/v1/tenants/{tenant_id}/documents/{document_id}/analysis/{analysis_run_id}/decision` with `{"decision":"approve","reason":"..."}` or `reject`; an analysis can receive only one decision, and its requester/case creator cannot approve it. Read append-only history at `/api/v1/tenants/{tenant_id}/documents/{document_id}/audit-events`. A later extraction correction, validation/reconciliation run, or analysis makes the previous decision non-current and requires fresh analysis and approval. No endpoint executes payment.
