# ══════════════════════════════════════════════
# JARVIX — RDS PostgreSQL Module
# ══════════════════════════════════════════════

# modules/rds/main.tf
variable "name_prefix" {}
variable "vpc_id" {}
variable "db_subnet_group" {}
variable "security_group_ids" {}
variable "db_name" {}
variable "db_username" {}
variable "instance_class" {}
variable "allocated_storage" {}
variable "environment" {}

resource "random_password" "db" {
  length  = 32
  special = false
}

resource "aws_db_instance" "main" {
  identifier     = "${var.name_prefix}-postgres"
  engine         = "postgres"
  engine_version = "16.1"
  instance_class = var.instance_class

  db_name  = var.db_name
  username = var.db_username
  password = random_password.db.result

  allocated_storage     = var.allocated_storage
  max_allocated_storage = var.allocated_storage * 5  # Auto-scale up to 5x
  storage_type          = "gp3"
  storage_encrypted     = true

  db_subnet_group_name   = var.db_subnet_group
  vpc_security_group_ids = var.security_group_ids

  backup_retention_period   = var.environment == "production" ? 7 : 1
  backup_window             = "03:00-04:00"
  maintenance_window        = "sun:04:00-sun:05:00"
  auto_minor_version_upgrade = true
  deletion_protection       = var.environment == "production"
  skip_final_snapshot       = var.environment != "production"
  final_snapshot_identifier = var.environment == "production" ? "${var.name_prefix}-final-snapshot" : null

  performance_insights_enabled = var.environment == "production"
  monitoring_interval          = var.environment == "production" ? 60 : 0

  tags = { Name = "${var.name_prefix}-postgres" }
}

output "endpoint"    { value = aws_db_instance.main.address }
output "port"        { value = aws_db_instance.main.port }
output "db_password" { value = random_password.db.result; sensitive = true }
output "db_url"      {
  value = "postgresql+asyncpg://${var.db_username}:${random_password.db.result}@${aws_db_instance.main.address}:5432/${var.db_name}"
  sensitive = true
}
