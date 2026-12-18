resource "aws_db_subnet_group" "main" {
  name       = "${local.name}-database"
  subnet_ids = aws_subnet.database[*].id
  tags       = { Name = "${local.name}-database" }
}

resource "aws_db_parameter_group" "main" {
  name   = "${local.name}-postgres16"
  family = "postgres16"
  parameter {
    name  = "rds.force_ssl"
    value = "1"
  }
  tags = { Name = "${local.name}-postgres" }
}

resource "aws_db_instance" "main" {
  identifier                          = "${local.name}-postgres"
  engine                              = "postgres"
  engine_version                      = var.postgres_engine_version
  instance_class                      = var.database_instance_class
  allocated_storage                   = var.database_storage_gib
  max_allocated_storage               = var.database_max_storage_gib
  storage_type                        = "gp3"
  storage_encrypted                   = true
  kms_key_id                          = aws_kms_key.application.arn
  db_name                             = "finguard"
  username                            = "finguard_admin"
  manage_master_user_password         = true
  master_user_secret_kms_key_id       = aws_kms_key.application.arn
  port                                = 5432
  db_subnet_group_name                = aws_db_subnet_group.main.name
  parameter_group_name                = aws_db_parameter_group.main.name
  vpc_security_group_ids              = [aws_security_group.database.id]
  publicly_accessible                 = false
  multi_az                            = var.database_multi_az
  backup_retention_period             = var.database_backup_retention_days
  copy_tags_to_snapshot               = true
  deletion_protection                 = var.database_deletion_protection
  skip_final_snapshot                 = var.skip_final_snapshot_on_destroy
  final_snapshot_identifier           = var.skip_final_snapshot_on_destroy ? null : "${local.name}-final"
  auto_minor_version_upgrade          = true
  enabled_cloudwatch_logs_exports     = ["postgresql", "upgrade"]
  performance_insights_enabled        = false
  apply_immediately                   = false
  tags                                = { Name = "${local.name}-postgres" }
}
