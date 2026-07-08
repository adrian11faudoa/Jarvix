# ══════════════════════════════════════════════════════════════
# JARVIX — AWS Infrastructure (Terraform)
# Complete production deployment on AWS
#
# Architecture:
#   CloudFront → ALB → ECS Fargate (JARVIX app)
#                    → EC2 G-series  (Ollama GPU)
#   RDS PostgreSQL
#   ElastiCache Redis
#   ECS-backed ChromaDB
#   S3 (documents, screenshots, models)
#   Cognito (auth)
#   Secrets Manager
#   CloudWatch (logs + metrics)
# ══════════════════════════════════════════════════════════════

terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.40"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # Remote state — update bucket/key for your account
  backend "s3" {
    bucket         = "jarvix-terraform-state"
    key            = "prod/terraform.tfstate"
    region         = "us-east-1"
    encrypt        = true
    dynamodb_table = "jarvix-terraform-locks"
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "JARVIX"
      Environment = var.environment
      ManagedBy   = "Terraform"
    }
  }
}

# ── Random suffix for globally unique names ──────────────────
resource "random_id" "suffix" {
  byte_length = 4
}

locals {
  name_prefix = "jarvix-${var.environment}"
  suffix      = random_id.suffix.hex
}

# ── Networking ────────────────────────────────────────────────
module "networking" {
  source = "./modules/networking"

  name_prefix        = local.name_prefix
  vpc_cidr           = var.vpc_cidr
  availability_zones = var.availability_zones
  environment        = var.environment
}

# ── S3 Buckets ────────────────────────────────────────────────
module "s3" {
  source = "./modules/s3"

  name_prefix  = local.name_prefix
  suffix       = local.suffix
  environment  = var.environment
  force_destroy = var.environment != "production"
}

# ── RDS PostgreSQL ────────────────────────────────────────────
module "rds" {
  source = "./modules/rds"

  name_prefix         = local.name_prefix
  vpc_id              = module.networking.vpc_id
  db_subnet_group     = module.networking.db_subnet_group_name
  security_group_ids  = [module.networking.rds_sg_id]
  db_name             = "jarvix"
  db_username         = var.db_username
  instance_class      = var.rds_instance_class
  allocated_storage   = var.rds_storage_gb
  environment         = var.environment
}

# ── ElastiCache Redis ─────────────────────────────────────────
module "redis" {
  source = "./modules/redis"

  name_prefix        = local.name_prefix
  vpc_id             = module.networking.vpc_id
  subnet_group_name  = module.networking.cache_subnet_group_name
  security_group_ids = [module.networking.redis_sg_id]
  node_type          = var.redis_node_type
  environment        = var.environment
}

# ── Cognito User Pool ─────────────────────────────────────────
module "cognito" {
  source = "./modules/cognito"

  name_prefix    = local.name_prefix
  app_domain     = var.app_domain
  environment    = var.environment
  callback_urls  = ["https://${var.app_domain}/callback", "http://localhost:8765/callback"]
  logout_urls    = ["https://${var.app_domain}", "http://localhost:8765"]
}

# ── ECR — Container Registry ──────────────────────────────────
resource "aws_ecr_repository" "jarvix" {
  name                 = "${local.name_prefix}-app"
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_repository" "ollama" {
  name                 = "${local.name_prefix}-ollama"
  image_tag_mutability = "MUTABLE"
}

# ── Secrets Manager ───────────────────────────────────────────
resource "aws_secretsmanager_secret" "db_password" {
  name                    = "${local.name_prefix}/db-password"
  recovery_window_in_days = var.environment == "production" ? 7 : 0
}

resource "aws_secretsmanager_secret_version" "db_password" {
  secret_id     = aws_secretsmanager_secret.db_password.id
  secret_string = module.rds.db_password
}

resource "aws_secretsmanager_secret" "app_secrets" {
  name                    = "${local.name_prefix}/app-secrets"
  recovery_window_in_days = var.environment == "production" ? 7 : 0
}

resource "aws_secretsmanager_secret_version" "app_secrets" {
  secret_id = aws_secretsmanager_secret.app_secrets.id
  secret_string = jsonencode({
    SECRET_KEY        = var.app_secret_key
    OPENAI_API_KEY    = var.openai_api_key
    ANTHROPIC_API_KEY = var.anthropic_api_key
  })
}

# ── ECS Cluster ───────────────────────────────────────────────
resource "aws_ecs_cluster" "main" {
  name = "${local.name_prefix}-cluster"

  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

resource "aws_ecs_cluster_capacity_providers" "main" {
  cluster_name       = aws_ecs_cluster.main.name
  capacity_providers = ["FARGATE", "FARGATE_SPOT"]

  default_capacity_provider_strategy {
    base              = 1
    weight            = 100
    capacity_provider = "FARGATE"
  }
}

# ── ECS — JARVIX App (Fargate) ────────────────────────────────
module "ecs" {
  source = "./modules/ecs"

  name_prefix            = local.name_prefix
  cluster_id             = aws_ecs_cluster.main.id
  vpc_id                 = module.networking.vpc_id
  private_subnet_ids     = module.networking.private_subnet_ids
  public_subnet_ids      = module.networking.public_subnet_ids
  security_group_ids     = [module.networking.ecs_sg_id]
  ecr_image_url          = "${aws_ecr_repository.jarvix.repository_url}:latest"
  task_cpu               = var.ecs_task_cpu
  task_memory            = var.ecs_task_memory
  desired_count          = var.ecs_desired_count
  certificate_arn        = var.acm_certificate_arn

  environment_vars = {
    ENVIRONMENT              = var.environment
    HOST                     = "0.0.0.0"
    PORT                     = "8765"
    DATABASE_URL             = "postgresql+asyncpg://${var.db_username}:${module.rds.db_password}@${module.rds.endpoint}:5432/jarvix"
    REDIS_URL                = "redis://${module.redis.endpoint}:6379/0"
    OLLAMA_BASE_URL          = "http://${module.ec2_ollama.private_ip}:11434"
    S3_BUCKET_DOCUMENTS      = module.s3.bucket_documents
    S3_BUCKET_SCREENSHOTS    = module.s3.bucket_screenshots
    S3_BUCKET_MODELS         = module.s3.bucket_models
    USE_S3                   = "true"
    AWS_REGION               = var.aws_region
    COGNITO_USER_POOL_ID     = module.cognito.user_pool_id
    COGNITO_CLIENT_ID        = module.cognito.client_id
    COGNITO_REGION           = var.aws_region
    AUTH_ENABLED             = var.enable_auth ? "true" : "false"
    USE_SECRETS_MANAGER      = "true"
    SECRETS_MANAGER_PREFIX   = local.name_prefix
    CORS_ORIGINS             = "https://${var.app_domain}"
    CLOUDFRONT_DOMAIN        = var.app_domain
    WHISPER_MODEL            = var.whisper_model
    WHISPER_DEVICE           = "cpu"
  }

  secrets = {
    SECRET_KEY = aws_secretsmanager_secret.app_secrets.arn
  }

  log_group_name = aws_cloudwatch_log_group.app.name
}

# ── EC2 — Ollama GPU Instance ─────────────────────────────────
module "ec2_ollama" {
  source = "./modules/ec2"

  name_prefix       = local.name_prefix
  vpc_id            = module.networking.vpc_id
  subnet_id         = module.networking.private_subnet_ids[0]
  security_group_id = module.networking.ollama_sg_id
  instance_type     = var.ollama_instance_type  # e.g. g4dn.xlarge
  ecr_image_url     = "${aws_ecr_repository.ollama.repository_url}:latest"
  s3_models_bucket  = module.s3.bucket_models
  aws_region        = var.aws_region
  models_to_pull    = var.ollama_models
  key_name          = var.ec2_key_name
  environment       = var.environment
}

# ── CloudFront ────────────────────────────────────────────────
resource "aws_cloudfront_distribution" "main" {
  enabled             = true
  is_ipv6_enabled     = true
  default_root_object = "index.html"
  aliases             = var.app_domain != "" ? [var.app_domain] : []
  price_class         = "PriceClass_100"

  # ALB origin (API + WS)
  origin {
    domain_name = module.ecs.alb_dns_name
    origin_id   = "ALB"

    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "https-only"
      origin_ssl_protocols   = ["TLSv1.2"]
    }
  }

  # S3 origin (static assets)
  origin {
    domain_name = module.s3.bucket_frontend_regional_domain
    origin_id   = "S3Frontend"

    s3_origin_config {
      origin_access_identity = aws_cloudfront_origin_access_identity.frontend.cloudfront_access_identity_path
    }
  }

  # API paths → ALB
  ordered_cache_behavior {
    path_pattern           = "/api/*"
    target_origin_id       = "ALB"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT"]
    cached_methods         = ["GET", "HEAD"]
    compress               = true

    forwarded_values {
      query_string = true
      headers      = ["Authorization", "Accept", "Content-Type"]
      cookies { forward = "all" }
    }

    min_ttl     = 0
    default_ttl = 0
    max_ttl     = 0
  }

  # WebSocket paths → ALB
  ordered_cache_behavior {
    path_pattern           = "/ws/*"
    target_origin_id       = "ALB"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT"]
    cached_methods         = ["GET", "HEAD"]

    forwarded_values {
      query_string = true
      headers      = ["*"]
      cookies { forward = "all" }
    }

    min_ttl     = 0
    default_ttl = 0
    max_ttl     = 0
  }

  # Default → S3 static
  default_cache_behavior {
    target_origin_id       = "S3Frontend"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    compress               = true

    forwarded_values {
      query_string = false
      cookies { forward = "none" }
    }

    min_ttl     = 0
    default_ttl = 86400
    max_ttl     = 31536000
  }

  # SPA — 404 → index.html
  custom_error_response {
    error_code            = 404
    response_code         = 200
    response_page_path    = "/index.html"
    error_caching_min_ttl = 10
  }

  restrictions {
    geo_restriction { restriction_type = "none" }
  }

  viewer_certificate {
    acm_certificate_arn      = var.acm_certificate_arn != "" ? var.acm_certificate_arn : null
    cloudfront_default_certificate = var.acm_certificate_arn == ""
    ssl_support_method       = var.acm_certificate_arn != "" ? "sni-only" : null
    minimum_protocol_version = var.acm_certificate_arn != "" ? "TLSv1.2_2021" : null
  }
}

resource "aws_cloudfront_origin_access_identity" "frontend" {
  comment = "JARVIX frontend S3 access"
}

# ── CloudWatch Logs ───────────────────────────────────────────
resource "aws_cloudwatch_log_group" "app" {
  name              = "/ecs/${local.name_prefix}/app"
  retention_in_days = var.environment == "production" ? 30 : 7
}

resource "aws_cloudwatch_log_group" "ollama" {
  name              = "/ec2/${local.name_prefix}/ollama"
  retention_in_days = 7
}

# ── Outputs ───────────────────────────────────────────────────
output "cloudfront_url" {
  value       = "https://${aws_cloudfront_distribution.main.domain_name}"
  description = "JARVIX URL (use this to access the app)"
}

output "app_domain" {
  value = var.app_domain != "" ? "https://${var.app_domain}" : null
}

output "alb_dns" {
  value       = module.ecs.alb_dns_name
  description = "Application Load Balancer DNS"
}

output "ollama_private_ip" {
  value       = module.ec2_ollama.private_ip
  description = "Ollama GPU instance private IP"
}

output "rds_endpoint" {
  value       = module.rds.endpoint
  description = "RDS PostgreSQL endpoint"
}

output "ecr_app_url" {
  value       = aws_ecr_repository.jarvix.repository_url
  description = "Push JARVIX image here"
}

output "ecr_ollama_url" {
  value       = aws_ecr_repository.ollama.repository_url
  description = "Push Ollama image here"
}

output "cognito_user_pool_id" {
  value = module.cognito.user_pool_id
}

output "cognito_client_id" {
  value = module.cognito.client_id
}
