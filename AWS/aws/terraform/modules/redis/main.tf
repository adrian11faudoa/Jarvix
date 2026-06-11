# ══════════════════════════════════════════════
# JARVIX — ElastiCache Redis Module
# ══════════════════════════════════════════════

variable "name_prefix" {}
variable "vpc_id" {}
variable "subnet_group_name" {}
variable "security_group_ids" {}
variable "node_type" {}
variable "environment" {}

resource "aws_elasticache_replication_group" "main" {
  replication_group_id = "${var.name_prefix}-redis"
  description          = "JARVIX Redis cache"

  node_type            = var.node_type
  num_cache_clusters   = var.environment == "production" ? 2 : 1
  port                 = 6379
  engine_version       = "7.1"
  parameter_group_name = "default.redis7"

  subnet_group_name  = var.subnet_group_name
  security_group_ids = var.security_group_ids

  at_rest_encryption_enabled = true
  transit_encryption_enabled = false  # Set true + update REDIS_URL to rediss:// for prod

  automatic_failover_enabled = var.environment == "production"
  multi_az_enabled           = var.environment == "production"

  maintenance_window       = "sun:05:00-sun:06:00"
  snapshot_retention_limit = var.environment == "production" ? 1 : 0

  tags = { Name = "${var.name_prefix}-redis" }
}

output "endpoint" { value = aws_elasticache_replication_group.main.primary_endpoint_address }
output "port"     { value = 6379 }
output "url"      { value = "redis://${aws_elasticache_replication_group.main.primary_endpoint_address}:6379/0" }
