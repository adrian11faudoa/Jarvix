# ══════════════════════════════════════════════
# JARVIX — Production Environment
# Copy to prod.tfvars and fill in values
# Deploy: terraform apply -var-file=prod.tfvars
# ══════════════════════════════════════════════

aws_region  = "us-east-1"
environment = "production"

# ── Domain & SSL ──────────────────────────────
# Your domain (must have Route53 hosted zone or set DNS manually)
app_domain = "jarvix.yourdomain.com"

# ACM cert ARN (must be in us-east-1 for CloudFront)
# Create with: aws acm request-certificate --domain-name jarvix.yourdomain.com --validation-method DNS
acm_certificate_arn = "arn:aws:acm:us-east-1:YOUR_ACCOUNT:certificate/YOUR_CERT_ID"

# ── Networking ────────────────────────────────
vpc_cidr           = "10.0.0.0/16"
availability_zones = ["us-east-1a", "us-east-1b"]

# ── Database ──────────────────────────────────
db_username       = "jarvix_admin"
rds_instance_class = "db.t3.medium"  # ~$60/mo
rds_storage_gb    = 50

# ── Cache ─────────────────────────────────────
redis_node_type = "cache.t3.micro"  # ~$15/mo

# ── ECS (JARVIX App) ──────────────────────────
ecs_task_cpu     = 2048   # 2 vCPU
ecs_task_memory  = 4096   # 4 GB
ecs_desired_count = 2     # 2 replicas for HA

# ── EC2 Ollama GPU ────────────────────────────
# g4dn.xlarge = ~$0.526/hr = ~$380/mo (NVIDIA T4, 16GB VRAM)
# g5.xlarge   = ~$1.006/hr = ~$725/mo (NVIDIA A10G, 24GB VRAM) — better for larger models
ollama_instance_type = "g4dn.xlarge"
ec2_key_name         = "your-key-pair-name"  # Leave "" to use SSM Session Manager

# Models to pull on first boot (add/remove as needed)
ollama_models = [
  "llama3",
  "nomic-embed-text",
  "deepseek-coder",
]

# ── Auth ──────────────────────────────────────
enable_auth = true   # Enable Cognito authentication

# ── Voice ─────────────────────────────────────
whisper_model = "base"  # tiny/base/small/medium/large

# ── Secrets (use env vars instead — never commit real values) ──
# Set these via environment variables:
#   export TF_VAR_app_secret_key="your-secret"
#   export TF_VAR_openai_api_key="sk-..."
app_secret_key    = ""  # Set via TF_VAR_app_secret_key
openai_api_key    = ""  # Optional
anthropic_api_key = ""  # Optional
