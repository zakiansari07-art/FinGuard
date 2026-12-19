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

The following steps are documentation only and require explicit approval before execution:

1. Review variable values, provider permissions, the Terraform plan, and estimated cost. Choose a unique environment name and appropriate region. Obtain an issued ACM certificate in that region and set `acm_certificate_arn` before enabling services.
2. Bootstrap networking, data, identity, IAM, ECR, and the ECS cluster with the default `deploy_services = false`. Review the plan before applying.
3. Build and push the web image to `web_ecr_repository_url` using `apps/web/Dockerfile`; build the backend image from `packages/backend/Dockerfile` and push it to `backend_ecr_repository_url`. Use the configured immutable image tag for both. Build for the target Fargate architecture.
4. Apply again with `deploy_services = true` and the certificate ARN to add the ALB listeners and start the web, API, and worker services. The web image receives its internal API target at build time through `API_PROXY_TARGET`.
5. Run Alembic migrations from a controlled one-off task/job using the private database endpoint before directing users to the application. Verify Cognito issuer/client settings and `/health` and `/ready` through an approved operational path.

The database master password is generated and retained by RDS in its managed Secrets Manager secret; Terraform outputs its ARN, not its value. The current task configuration uses that managed credential for initial app connectivity. Before production use, create a dedicated least-privilege application database role and inject its credential separately. If OpenAI is enabled, populate the created OpenAI secret out of band with an `OPENAI_API_KEY` key/value and confirm the selected model/provider settings. Never pass secret values via `-var`, tfvars, or command-line arguments.

## Outputs and operations

`terraform output` provides the VPC, bucket, queues, private DB endpoint and managed-secret ARN, Cognito IDs, ECR URLs, KMS key, optional ALB DNS name, and optional OpenAI secret ARN. Outputs do not reveal credential values. Treat state and output files as sensitive operational data even when individual values are identifiers.

One NAT gateway is used to limit demo cost; it is a single-AZ egress dependency. NAT processing/hours, the ALB, RDS, running Fargate tasks, CloudWatch ingestion/retention, storage, and KMS requests are the primary cost drivers. Use AWS Pricing Calculator with the selected region, task counts, database settings, traffic and retention values before deploying. The default small RDS/Fargate sizes are for evaluation, not a production capacity recommendation.

## Teardown

After exporting any data that must be retained, scale ECS services down or set `deploy_services = false` and apply the reviewed change. Then review a destroy plan and run `terraform destroy` only after explicit approval. If RDS deletion protection was enabled, disable it in configuration and apply first. Preserve an RDS final snapshot if data may be needed; the demo default skips it. For a disposable S3 bucket, set `force_destroy_document_bucket = true` only when intentionally deleting all object versions. Verify in the AWS console that resources are gone and check for retained snapshots, log groups, ECR images, KMS keys pending deletion, and other billable resources.

Terraform may retain resources intentionally when deletion protection, non-empty S3 data, or final-snapshot settings require it. Do not remove the state file as a substitute for destroy.
