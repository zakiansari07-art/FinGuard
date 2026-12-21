output "aws_region" {
  description = "AWS region selected for this environment."
  value       = var.aws_region
}

output "vpc_id" {
  description = "VPC containing the application and database subnets."
  value       = aws_vpc.main.id
}

output "document_bucket_name" {
  description = "Private S3 bucket used for source documents."
  value       = aws_s3_bucket.documents.bucket
}

output "document_queue_url" {
  description = "SQS document processing queue URL."
  value       = aws_sqs_queue.documents.url
}

output "document_dead_letter_queue_url" {
  description = "SQS dead-letter queue URL for failed document jobs."
  value       = aws_sqs_queue.dead_letter.url
}

output "database_endpoint" {
  description = "Private RDS endpoint. The database is not publicly accessible."
  value       = aws_db_instance.main.address
}

output "database_port" {
  description = "RDS PostgreSQL port."
  value       = aws_db_instance.main.port
}

output "database_master_secret_arn" {
  description = "RDS-managed secret ARN for the generated database master credentials."
  value       = aws_db_instance.main.master_user_secret[0].secret_arn
}

output "cognito_user_pool_id" {
  description = "Cognito user pool ID for production authentication."
  value       = aws_cognito_user_pool.main.id
}

output "cognito_user_pool_client_id" {
  description = "Public Cognito app client ID. This is an identifier, not a secret."
  value       = aws_cognito_user_pool_client.web.id
}

output "web_ecr_repository_url" {
  description = "ECR repository URL for the web container."
  value       = aws_ecr_repository.web.repository_url
}

output "backend_ecr_repository_url" {
  description = "ECR repository URL shared by API and worker containers."
  value       = aws_ecr_repository.backend.repository_url
}

output "ecs_cluster_name" {
  description = "ECS cluster used by the application services and migration task."
  value       = aws_ecs_cluster.main.name
}

output "api_task_definition_arn" {
  description = "API task definition used for one-off database migrations."
  value       = aws_ecs_task_definition.api.arn
}

output "application_subnet_ids" {
  description = "Private application subnets used by ECS tasks."
  value       = aws_subnet.application[*].id
}

output "api_task_security_group_id" {
  description = "Security group allowing the API task and one-off migrations to reach RDS."
  value       = aws_security_group.api.id
}


output "load_balancer_dns_name" {
  description = "Public ALB DNS name."
  value       = aws_lb.main.dns_name
}

output "kms_key_arn" {
  description = "Customer-managed KMS key ARN for application encryption."
  value       = aws_kms_key.application.arn
}

output "openai_secret_arn" {
  description = "Secrets Manager secret ARN for an optional OpenAI API key."
  value       = try(aws_secretsmanager_secret.openai[0].arn, null)
}

output "ocr_space_secret_arn" {
  description = "Secrets Manager secret ARN for the optional OCR.space API key."
  value       = try(aws_secretsmanager_secret.ocr_space[0].arn, null)
}
