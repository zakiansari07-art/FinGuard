terraform {
  required_version = ">= 1.9.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = local.common_tags
  }
}

data "aws_availability_zones" "available" {
  state = "available"
}

data "aws_caller_identity" "current" {}

locals {
  name               = "${var.project_name}-${var.environment}"
  availability_zones = slice(data.aws_availability_zones.available.names, 0, var.availability_zone_count)
  bucket_name        = var.document_bucket_name != "" ? var.document_bucket_name : "${local.name}-${data.aws_caller_identity.current.account_id}-${var.aws_region}"
  api_dns_name       = "api.${local.name}.internal"
  common_tags = merge(
    {
      Application = "FinGuard"
      Environment = var.environment
      ManagedBy   = "Terraform"
    },
    var.tags,
  )
}
