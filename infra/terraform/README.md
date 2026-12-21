# Optional AWS deployment

This Terraform configuration describes a disposable FinGuard environment in one AWS account and region. It creates a VPC, public ALB subnets, private ECS subnets, isolated RDS subnets, one NAT gateway, S3/SQS, Cognito, KMS, Secrets Manager, RDS PostgreSQL, ECR repositories, ECS Fargate tasks/services, IAM roles, security groups, CloudWatch logs and an alarm. ECS services are disabled by default. No command in this guide has been run against AWS.

## Prerequisites and safety

- Terraform 1.9 or later, AWS CLI, Docker, and an AWS identity limited to a disposable development account.
- Configure credentials only in your local AWS CLI profile. Never put credentials, API keys, or account secrets in Terraform files or commit them.
- Review every planned resource and cost. **Do not run `terraform apply` unless you explicitly intend to create billable AWS resources.** No infrastructure has been provisioned as part of this repository work.
- Set `force_destroy_document_bucket = true` only for disposable data. S3 versioning is enabled; a non-empty versioned bucket otherwise prevents destroy.

## Configure and validate

From `infra/terraform`:

```sh
cp demo.tfvars.example demo.auto.tfvars
# Edit only non-secret environment settings in demo.auto.tfvars.
terraform init
terraform fmt -check -recursive
terraform validate
```

`terraform init` downloads the AWS provider but does not contact AWS to create resources. Validation may require provider plugins. Do not commit `*.tfvars` or state files; `.gitignore` excludes them. Use a remote, encrypted, access-controlled state backend for a team environment before any real deployment.

## Optional deployment sequence

For a one-command guided deployment, create `demo.auto.tfvars` from the example, configure its values, set `web_origin` to the exact HTTPS origin users open (for example, `https://finguard.example.com`), and set an issued regional ACM certificate ARN. The origin scopes S3 CORS for browser-based presigned uploads. Point a DNS hostname covered by that certificate at the ALB after deployment. The public ALB uses HTTPS and the web service proxies API calls to the private API service.

From the repository root:

```sh
./scripts/aws-demo.sh deploy
```

The script uses the active AWS CLI profile/credentials and then:

1. Checks the selected account and region, initializes Terraform, and shows a plan. On first use it applies only the infrastructure/ECR foundation after you type `yes`.
2. If `ocr_provider = "ocr_space"`, creates the API-key secret if needed and prompts for the key without echoing it. If either `llm_provider` or `embedding_provider` is `openai`, it does the same for the OpenAI API key. Secret names use Terraform-generated unique suffixes so a previous secret awaiting deletion does not block a later deployment. Both values are written directly to Secrets Manager and never enter Terraform state. Builds backend and web images for x86_64, logs in to ECR, and pushes uniquely tagged images. Cognito public IDs and the API's Cloud Map DNS name (for example, `api.finguard-demo.internal`) are passed to the web image at build time.
3. Shows a second plan and waits for another `yes` before enabling the ALB and ECS services.
4. Runs `alembic upgrade head` as a one-off task in private ECS subnets and reports the load balancer DNS name.

The migration task reads the same `DATABASE_URL` or split `DATABASE_HOST`/`DATABASE_NAME`/`DATABASE_USER`/`DATABASE_PASSWORD` settings as the API. If migrations fail, inspect `/finguard/<project-environment>/api` in CloudWatch before retrying; a connection to `127.0.0.1` means an older backend image is still running the migration code.

Requirements: Terraform 1.9+, AWS CLI, Docker, `jq`, Python 3, an AWS profile authorized for the listed Terraform resources and ECR/ECS operations, an issued ACM certificate ARN, and the exact `web_origin` in `demo.auto.tfvars`. S3 allows browser `PUT`/`GET`/`HEAD` only from that origin. This creates billable resources. Review each plan and AWS costs. The default OCR.space provider is intended only for synthetic showcase documents and is limited to 1 MB and three-page PDFs. It has no uptime guarantee; Engine 3 has a separate 1,000-request monthly quota. Select `ocr_provider = "textract"` to use AWS Textract and its conditional IAM grants. If the OpenAI provider is enabled, populate its Terraform-created secret before launching services; never put secret values in tfvars or command-line arguments.

To remove the demo environment:

```sh
./scripts/aws-demo.sh destroy
```

The destroy command first applies `force_destroy_document_bucket = true` to the bucket and then displays a destroy plan, requiring typing `DELETE <account-id> <project-environment>` exactly. The preliminary apply is required so Terraform records the force-delete setting before bucket destruction. It permanently deletes all uploaded document versions. The RDS demo configuration skips a final snapshot by default. Export anything needed first. Inspect AWS afterward for retained backups, snapshots, or resources not tracked by this Terraform state. Do not delete the state file as a substitute for destroy.

The script does not provision anything unless `deploy` is explicitly invoked. It has not been run against a live AWS account; verify IAM permissions, networking, certificate/DNS, image startup and application readiness in the target account.

The database master password is generated and retained by RDS in its managed Secrets Manager secret; Terraform outputs its ARN, not its value. The current task configuration uses that managed credential for initial app connectivity. Before production use, create a dedicated least-privilege application database role and inject its credential separately. The deployment script stores the OpenAI key as an `OPENAI_API_KEY` JSON field when either OpenAI provider is selected. Never pass secret values via `-var`, tfvars, or command-line arguments.

## Outputs and operations

`terraform output` provides the VPC, bucket, queues, private DB endpoint and managed-secret ARN, Cognito IDs, ECR URLs, KMS key, optional ALB DNS name, and optional OpenAI and OCR.space secret ARNs. Outputs do not reveal credential values. Treat state and output files as sensitive operational data even when individual values are identifiers.

One NAT gateway is used to limit demo cost; it is a single-AZ egress dependency. NAT processing/hours, the ALB, RDS, running Fargate tasks, CloudWatch ingestion/retention, storage, and KMS requests are the primary cost drivers. Use AWS Pricing Calculator with the selected region, task counts, database settings, traffic and retention values before deploying. The default small RDS/Fargate sizes are for evaluation, not a production capacity recommendation.

## Teardown

For guided teardown, use `./scripts/aws-demo.sh destroy` as described above. If using Terraform manually, scale ECS services down or set `deploy_services = false` and apply the reviewed change, then review and confirm `terraform destroy`. If RDS deletion protection was enabled, disable it in configuration and apply first. Preserve an RDS final snapshot if data may be needed. For a disposable S3 bucket, set `force_destroy_document_bucket = true` only when intentionally deleting all object versions. Verify in the AWS console that resources are gone and check for retained snapshots, log groups, ECR images, KMS keys pending deletion, and other billable resources.

Terraform may retain resources intentionally when deletion protection, non-empty S3 data, or final-snapshot settings require it. Do not remove the state file as a substitute for destroy.
