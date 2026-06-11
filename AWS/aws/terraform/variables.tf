# ══════════════════════════════════════════════
# JARVIX Terraform Variables
# ══════════════════════════════════════════════

variable "aws_region" {
  description = "AWS region to deploy in"
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Deployment environment (development | staging | production)"
  type        = string
  default     = "production"
  validation {
    condition     = contains(["development", "staging", "production"], var.environment)
    error_message = "Must be development, staging, or production."
  }
}

variable "app_domain" {
  description = "Custom domain for JARVIX (e.g. jarvix.yourdomain.com). Leave blank to use CloudFront domain."
  type        = string
  default     = ""
}

variable "acm_certificate_arn" {
  description = "ACM certificate ARN for HTTPS. Required if app_domain is set. Must be in us-east-1 for CloudFront."
  type        = string
  default     = ""
}

# ── Networking ────────────────────────────────
variable "vpc_cidr" {
  description = "VPC CIDR block"
  type        = string
  default     = "10.0.0.0/16"
}

variable "availability_zones" {
  description = "Availability zones to use"
  type        = list(string)
  default     = ["us-east-1a", "us-east-1b"]
}

# ── Database ──────────────────────────────────
variable "db_username" {
  description = "RDS PostgreSQL master username"
  type        = string
  default     = "jarvix_admin"
}

variable "rds_instance_class" {
  description = "RDS instance class"
  type        = string
  default     = "db.t3.medium"  # ~$60/mo. Use db.t3.small for dev ($30/mo)
}

variable "rds_storage_gb" {
  description = "RDS allocated storage in GB"
  type        = number
  default     = 20
}

# ── Cache ─────────────────────────────────────
variable "redis_node_type" {
  description = "ElastiCache Redis node type"
  type        = string
  default     = "cache.t3.micro"  # ~$15/mo
}

# ── ECS (JARVIX App) ──────────────────────────
variable "ecs_task_cpu" {
  description = "ECS Fargate task CPU units (1024 = 1 vCPU)"
  type        = number
  default     = 1024
}

variable "ecs_task_memory" {
  description = "ECS Fargate task memory in MB"
  type        = number
  default     = 2048
}

variable "ecs_desired_count" {
  description = "Number of ECS task replicas"
  type        = number
  default     = 1  # Scale up for production
}

# ── EC2 Ollama GPU ────────────────────────────
variable "ollama_instance_type" {
  description = <<-EOT
    EC2 instance type for Ollama. GPU instances recommended:
      g4dn.xlarge  — NVIDIA T4  16GB VRAM  (~$0.526/hr)  ← Good balance
      g4dn.2xlarge — NVIDIA T4  16GB VRAM  (~$0.752/hr)
      g5.xlarge    — NVIDIA A10G 24GB VRAM (~$1.006/hr)  ← Best performance
      p3.2xlarge   — NVIDIA V100 16GB VRAM (~$3.06/hr)   ← Overkill
    CPU-only (no GPU, slow but cheap):
      c5.2xlarge   — 8 vCPU 16GB RAM       (~$0.34/hr)
  EOT
  type        = string
  default     = "g4dn.xlarge"
}

variable "ec2_key_name" {
  description = "EC2 key pair name for SSH access to Ollama instance (optional)"
  type        = string
  default     = ""
}

variable "ollama_models" {
  description = "Ollama models to pull on EC2 startup"
  type        = list(string)
  default     = ["llama3", "nomic-embed-text"]
}

# ── Auth ──────────────────────────────────────
variable "enable_auth" {
  description = "Enable Cognito authentication"
  type        = bool
  default     = false  # Set true in production
}

# ── Secrets ───────────────────────────────────
variable "app_secret_key" {
  description = "Application secret key for JWT signing"
  type        = string
  sensitive   = true
  default     = ""  # Will be auto-generated if empty
}

variable "openai_api_key" {
  description = "OpenAI API key (optional, for online features)"
  type        = string
  sensitive   = true
  default     = ""
}

variable "anthropic_api_key" {
  description = "Anthropic API key (optional)"
  type        = string
  sensitive   = true
  default     = ""
}

# ── Voice ─────────────────────────────────────
variable "whisper_model" {
  description = "Whisper STT model size: tiny|base|small|medium|large"
  type        = string
  default     = "base"
}
