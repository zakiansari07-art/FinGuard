variable "project_name" {
  description = "Short lowercase prefix for resources."
  type        = string
  default     = "finguard"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,15}$", var.project_name))
    error_message = "project_name must be 2-16 lowercase letters, digits, or hyphens and start with a letter."
  }
}

variable "environment" {
  description = "Isolated environment name used in resource names and tags."
  type        = string
  default     = "demo"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,15}$", var.environment))
    error_message = "environment must be 2-16 lowercase letters, digits, or hyphens and start with a letter."
  }
}

variable "aws_region" {
  description = "AWS region for all resources. ACM certificates must be in this region."
  type        = string
  default     = "ap-south-1"
}

variable "availability_zone_count" {
  description = "Number of Availability Zones for public, application-private, and isolated database subnets."
  type        = number
  default     = 2

  validation {
    condition     = var.availability_zone_count >= 2 && var.availability_zone_count <= 3
    error_message = "Use two or three Availability Zones."
  }
}

variable "vpc_cidr" {
  description = "IPv4 CIDR for the VPC."
  type        = string
  default     = "10.80.0.0/16"
}

variable "acm_certificate_arn" {
  description = "Issued ACM certificate ARN for the HTTPS ALB listener; required when deploying ECS services."
  type        = string
  default     = ""

  validation {
    condition     = !var.deploy_services || can(regex("^arn:aws[a-zA-Z-]*:acm:", var.acm_certificate_arn))
    error_message = "Provide an issued ACM certificate ARN when deploy_services is true."
  }
}

variable "web_origin" {
  description = "Exact HTTPS origin of the deployed web application, used to scope browser uploads to S3."
  type        = string
  default     = ""

  validation {
    condition     = var.web_origin == "" || can(regex("^https://[A-Za-z0-9.-]+(:[0-9]{1,5})?$", var.web_origin))
    error_message = "web_origin must be an HTTPS origin without a path, such as https://finguard.example.com."
  }
}

variable "deploy_services" {
  description = "Create the ALB listeners and run the three ECS services after images have been pushed to ECR."
  type        = bool
  default     = false

  validation {
    condition     = !var.deploy_services || var.web_origin != ""
    error_message = "Set web_origin to the exact HTTPS application origin so browsers can upload documents to S3."
  }
}

variable "container_image_tag" {
  description = "Immutable tag already pushed to both the web and backend ECR repositories."
  type        = string
  default     = "m14-demo"
}

variable "document_bucket_name" {
  description = "Optional globally unique S3 bucket name. If empty, an account/region-qualified name is generated."
  type        = string
  default     = ""
}

variable "force_destroy_document_bucket" {
  description = "Allow Terraform to delete a non-empty, versioned document bucket. Keep false for data preservation."
  type        = bool
  default     = false
}

variable "postgres_engine_version" {
  description = "RDS PostgreSQL engine version; a major version selects the current supported minor in that family."
  type        = string
  default     = "16"
}

variable "database_instance_class" {
  description = "RDS instance size. db.t4g.micro is for a low-traffic demonstration only."
  type        = string
  default     = "db.t4g.micro"
}

variable "database_storage_gib" {
  description = "Initial encrypted gp3 database storage in GiB."
  type        = number
  default     = 20
}

variable "database_max_storage_gib" {
  description = "Maximum RDS storage autoscaling limit in GiB."
  type        = number
  default     = 100
}

variable "database_multi_az" {
  description = "Enable a standby database instance for availability at additional cost."
  type        = bool
  default     = false
}

variable "database_backup_retention_days" {
  description = "Automated RDS backup retention in days."
  type        = number
  default     = 1
}

variable "database_deletion_protection" {
  description = "Prevent accidental RDS instance deletion. Disable explicitly before teardown when enabled."
  type        = bool
  default     = false
}

variable "skip_final_snapshot_on_destroy" {
  description = "Skip the final RDS snapshot on destroy; true is convenient for disposable demos but deletes database data."
  type        = bool
  default     = true
}

variable "web_cpu" {
  description = "Fargate CPU units for the Next.js service."
  type        = number
  default     = 256
}

variable "web_memory" {
  description = "Fargate memory in MiB for the Next.js service."
  type        = number
  default     = 512
}

variable "api_cpu" {
  description = "Fargate CPU units for the API service."
  type        = number
  default     = 512
}

variable "api_memory" {
  description = "Fargate memory in MiB for the API service."
  type        = number
  default     = 1024
}

variable "worker_cpu" {
  description = "Fargate CPU units for the document worker."
  type        = number
  default     = 512
}

variable "worker_memory" {
  description = "Fargate memory in MiB for the document worker."
  type        = number
  default     = 1024
}

variable "ocr_provider" {
  description = "OCR provider for the AWS demo. OCR.space is intended for synthetic demo documents only."
  type        = string
  default     = "ocr_space"

  validation {
    condition     = contains(["ocr_space", "textract", "mock"], var.ocr_provider)
    error_message = "ocr_provider must be ocr_space, textract, or mock."
  }
}

variable "llm_provider" {
  description = "Report generator provider. OpenAI requires a value in the created Secrets Manager secret before task launch."
  type        = string
  default     = "mock"

  validation {
    condition     = contains(["mock", "openai"], var.llm_provider)
    error_message = "llm_provider must be mock or openai."
  }
}

variable "embedding_provider" {
  description = "Policy embedding provider. OpenAI requires a value in the created Secrets Manager secret before task launch."
  type        = string
  default     = "mock"

  validation {
    condition     = contains(["mock", "openai"], var.embedding_provider)
    error_message = "embedding_provider must be mock or openai."
  }
}

variable "embedding_model" {
  description = "Embedding model; the current database schema requires 1536 dimensions."
  type        = string
  default     = "text-embedding-3-small"
}

variable "llm_model" {
  description = "Structured report generation model."
  type        = string
  default     = "gpt-4o-mini"
}

variable "log_retention_days" {
  description = "CloudWatch log group retention."
  type        = number
  default     = 30
}

variable "alarm_notification_topic_arn" {
  description = "Optional SNS topic ARN for CloudWatch alarm notifications."
  type        = string
  default     = ""
}

variable "tags" {
  description = "Additional resource tags."
  type        = map(string)
  default     = {}
}
