#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TF_DIR="$ROOT_DIR/infra/terraform"
TFVARS="$TF_DIR/demo.auto.tfvars"
PLAN_FILE="$TF_DIR/.aws-demo.tfplan"

usage() {
  cat <<'EOF'
Usage: scripts/aws-demo.sh <deploy|destroy>

Uses infra/terraform/demo.auto.tfvars and the currently selected AWS CLI
credentials/profile. Deploy builds and pushes both images, applies ECS,
runs database migrations, and prints the application load balancer address.
Destroy shows the full Terraform plan and requires typing the account and
environment name before deleting resources and uploaded documents.
EOF
}

require_command() {
  command -v "$1" >/dev/null 2>&1 || {
    printf 'Required command not found: %s\n' "$1" >&2
    exit 1
  }
}

tf() {
  terraform -chdir="$TF_DIR" "$@"
}

confirm_plan() {
  local prompt="$1"
  tf show "$PLAN_FILE"
  printf '\n%s\n' "$prompt"
  read -r answer
  [[ "$answer" == "yes" ]] || {
    printf 'Cancelled. No resources changed by this plan.\n'
    exit 1
  }
  tf apply "$PLAN_FILE"
}

setup() {
  for command_name in terraform aws docker jq python3; do
    require_command "$command_name"
  done
  [[ -f "$TFVARS" ]] || {
    printf 'Create %s from demo.tfvars.example and configure it first.\n' "$TFVARS" >&2
    exit 1
  }
  tf init -input=false
  REGION="$(tf console -var-file="$TFVARS" <<< 'var.aws_region' | tr -d '"')"
  ENVIRONMENT="$(tf console -var-file="$TFVARS" <<< 'var.environment' | tr -d '"')"
  PROJECT_NAME="$(tf console -var-file="$TFVARS" <<< 'var.project_name' | tr -d '"')"
  WEB_ORIGIN="$(tf console -var-file="$TFVARS" <<< 'var.web_origin' | tr -d '"')"
  OCR_PROVIDER="$(tf console -var-file="$TFVARS" <<< 'var.ocr_provider' | tr -d '"')"
  LLM_PROVIDER="$(tf console -var-file="$TFVARS" <<< 'var.llm_provider' | tr -d '"')"
  EMBEDDING_PROVIDER="$(tf console -var-file="$TFVARS" <<< 'var.embedding_provider' | tr -d '"')"
  ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text --region "$REGION")"
  printf 'AWS account: %s | region: %s | environment: %s\n' "$ACCOUNT_ID" "$REGION" "$ENVIRONMENT"
}

configure_ocr_space_secret() {
  [[ "$OCR_PROVIDER" == "ocr_space" ]] || return

  if ! tf state list | grep -Fxq 'aws_secretsmanager_secret.ocr_space'; then
    tf plan -input=false -var-file="$TFVARS" -target=aws_secretsmanager_secret.ocr_space -out="$PLAN_FILE"
    confirm_plan "Type yes to create the OCR.space API-key secret (its value is entered next):"
  fi

  local secret_arn version_count api_key secret_file
  secret_arn="$(tf output -raw ocr_space_secret_arn)"
  version_count="$(aws secretsmanager list-secret-version-ids --secret-id "$secret_arn" \
    --region "$REGION" --query 'length(Versions[?contains(VersionStages, `AWSCURRENT`)])' --output text)"
  [[ "$version_count" != "0" ]] && return

  printf 'Enter the OCR.space API key (input hidden): '
  read -r -s api_key
  printf '\n'
  [[ -n "$api_key" ]] || {
    printf 'An OCR.space API key is required by the selected provider.\n' >&2
    exit 1
  }
  secret_file="$(mktemp)"
  chmod 600 "$secret_file"
  trap 'rm -f "$secret_file"' RETURN
  printf '%s' "$api_key" > "$secret_file"
  unset api_key
  aws secretsmanager put-secret-value --secret-id "$secret_arn" --secret-string "file://$secret_file" \
    --region "$REGION" >/dev/null
  rm -f "$secret_file"
  trap - RETURN
}

configure_openai_secret() {
  [[ "$LLM_PROVIDER" == "openai" || "$EMBEDDING_PROVIDER" == "openai" ]] || return

  if ! tf state list | grep -Fxq 'aws_secretsmanager_secret.openai'; then
    tf plan -input=false -var-file="$TFVARS" -target=aws_secretsmanager_secret.openai -out="$PLAN_FILE"
    confirm_plan "Type yes to create the OpenAI API-key secret (its value is entered next):"
  fi

  local secret_arn version_count api_key secret_file
  secret_arn="$(tf output -raw openai_secret_arn)"
  version_count="$(aws secretsmanager list-secret-version-ids --secret-id "$secret_arn" \
    --region "$REGION" --query 'length(Versions[?contains(VersionStages, `AWSCURRENT`)])' --output text)"
  [[ "$version_count" != "0" ]] && return

  printf 'Enter the OpenAI API key (input hidden): '
  read -r -s api_key
  printf '\n'
  [[ -n "$api_key" ]] || {
    printf 'An OpenAI API key is required by the selected provider.\n' >&2
    exit 1
  }
  secret_file="$(mktemp)"
  chmod 600 "$secret_file"
  trap 'rm -f "$secret_file"' RETURN
  printf '%s' "$api_key" | python3 -c 'import json, sys; print(json.dumps({"OPENAI_API_KEY": sys.stdin.read()}))' > "$secret_file"
  unset api_key
  aws secretsmanager put-secret-value --secret-id "$secret_arn" --secret-string "file://$secret_file" \
    --region "$REGION" >/dev/null
  rm -f "$secret_file"
  trap - RETURN
}

deploy() {
  setup
  [[ -n "$WEB_ORIGIN" ]] || {
    printf 'Set web_origin = "https://your-app-hostname" in %s before deploying.\n' "$TFVARS" >&2
    exit 1
  }
  local image_tag
  image_tag="m$(date -u +%Y%m%d%H%M%S)-$(git -C "$ROOT_DIR" rev-parse --short HEAD)"

  # On the first run, create networking, data, identity, and ECR before
  # pushing images. Terraform can exit successfully with an empty value
  # when a named output is absent, so check the output keys explicitly.
  if ! tf output -json | jq -e '
    .web_ecr_repository_url.value != null and .web_ecr_repository_url.value != "" and
    .backend_ecr_repository_url.value != null and .backend_ecr_repository_url.value != "" and
    .cognito_user_pool_id.value != null and .cognito_user_pool_id.value != "" and
    .cognito_user_pool_client_id.value != null and .cognito_user_pool_client_id.value != ""
  ' >/dev/null; then
    tf plan -input=false -var-file="$TFVARS" -var='deploy_services=false' -var="container_image_tag=$image_tag" -out="$PLAN_FILE"
    confirm_plan "Type yes to create the AWS foundation (this starts billable resources):"
  fi

  configure_ocr_space_secret
  configure_openai_secret

  local web_repository backend_repository pool_id client_id api_dns_name
  web_repository="$(tf output -raw web_ecr_repository_url)"
  backend_repository="$(tf output -raw backend_ecr_repository_url)"
  [[ -n "$web_repository" && -n "$backend_repository" ]] || {
    printf 'Terraform foundation outputs are missing. Complete the foundation plan/apply before building images.\n' >&2
    exit 1
  }
  pool_id="$(tf output -raw cognito_user_pool_id)"
  client_id="$(tf output -raw cognito_user_pool_client_id)"
  api_dns_name="api.${PROJECT_NAME}-${ENVIRONMENT}.internal"

  aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "${web_repository%%/*}"
  docker build --platform linux/amd64 -f "$ROOT_DIR/packages/backend/Dockerfile" -t "$backend_repository:$image_tag" "$ROOT_DIR"
  docker build --platform linux/amd64 -f "$ROOT_DIR/apps/web/Dockerfile" \
    --build-arg API_PROXY_TARGET="http://$api_dns_name:8000" \
    --build-arg NEXT_PUBLIC_COGNITO_USER_POOL_ID="$pool_id" \
    --build-arg NEXT_PUBLIC_COGNITO_CLIENT_ID="$client_id" \
    -t "$web_repository:$image_tag" "$ROOT_DIR"
  docker push "$backend_repository:$image_tag"
  docker push "$web_repository:$image_tag"

  tf plan -input=false -var-file="$TFVARS" -var='deploy_services=true' -var="container_image_tag=$image_tag" -out="$PLAN_FILE"
  confirm_plan "Type yes to enable the public load balancer and start the ECS services:"

  local cluster task_definition security_group subnets network task_arn exit_code
  cluster="$(tf output -raw ecs_cluster_name)"
  task_definition="$(tf output -raw api_task_definition_arn)"
  security_group="$(tf output -raw api_task_security_group_id)"
  subnets="$(tf output -json application_subnet_ids)"
  network="$(jq -cn --argjson subnets "$subnets" --arg sg "$security_group" '{awsvpcConfiguration:{subnets:$subnets,securityGroups:[$sg],assignPublicIp:"DISABLED"}}')"

  printf 'Running database migrations in a one-off private ECS task...\n'
  task_arn="$(aws ecs run-task --region "$REGION" --cluster "$cluster" --task-definition "$task_definition" \
    --launch-type FARGATE --network-configuration "$network" \
    --overrides '{"containerOverrides":[{"name":"api","command":["alembic","upgrade","head"]}]}' \
    --query 'tasks[0].taskArn' --output text)"
  [[ -n "$task_arn" && "$task_arn" != "None" ]] || {
    printf 'Migration task did not start. Inspect ECS service events and CloudWatch logs.\n' >&2
    exit 1
  }
  aws ecs wait tasks-stopped --region "$REGION" --cluster "$cluster" --tasks "$task_arn"
  exit_code="$(aws ecs describe-tasks --region "$REGION" --cluster "$cluster" --tasks "$task_arn" --query 'tasks[0].containers[0].exitCode' --output text)"
  [[ "$exit_code" == "0" ]] || {
    printf 'Database migration failed (container exit code: %s). Inspect the API CloudWatch log group.\n' "$exit_code" >&2
    exit 1
  }

  printf '\nDeployment is up. Load balancer DNS: %s\n' "$(tf output -raw load_balancer_dns_name)"
  printf 'Use the hostname covered by your ACM certificate and pointed at this load balancer.\n'
}

destroy() {
  setup
  local resource_prefix expected_confirmation
  resource_prefix="$PROJECT_NAME-$ENVIRONMENT"
  expected_confirmation="DELETE $ACCOUNT_ID $resource_prefix"

  # The AWS provider only honors force_destroy during deletion after a
  # successful apply has recorded it in state. Applying it only on a
  # destroy plan is insufficient for a versioned bucket.
  tf plan -input=false -var-file="$TFVARS" -var='force_destroy_document_bucket=true' \
    -target=aws_s3_bucket.documents -out="$PLAN_FILE"
  confirm_plan "Type yes to record force deletion for the demo bucket before destroy. Its stored objects will be permanently removed:"

  tf plan -destroy -input=false -var-file="$TFVARS" -var='force_destroy_document_bucket=true' -out="$PLAN_FILE"
  tf show "$PLAN_FILE"
  printf '\nThis permanently deletes the listed AWS resources, including every version of uploaded documents in the S3 bucket.\n'
  printf 'To continue, type exactly: %s\n' "$expected_confirmation"
  read -r answer
  [[ "$answer" == "$expected_confirmation" ]] || {
    printf 'Cancelled. No resources were destroyed.\n'
    exit 1
  }
  tf apply "$PLAN_FILE"
  rm -f "$PLAN_FILE"
  printf 'Terraform destroy completed. Check AWS for retained backups or resources outside Terraform state.\n'
}

case "${1:-}" in
  deploy) deploy ;;
  destroy) destroy ;;
  -h|--help|help) usage ;;
  *) usage >&2; exit 2 ;;
esac
