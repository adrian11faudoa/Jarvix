# ══════════════════════════════════════════════
# JARVIX — Development/Staging Environment
# Cheaper instance sizes for testing
# Deploy: terraform apply -var-file=dev.tfvars
# ══════════════════════════════════════════════

aws_region  = "us-east-1"
environment = "development"

app_domain          = ""   # Use CloudFront default domain
acm_certificate_arn = ""

vpc_cidr           = "10.1.0.0/16"
availability_zones = ["us-east-1a", "us-east-1b"]

# Database — smallest tier
db_username        = "jarvix_dev"
rds_instance_class = "db.t3.micro"  # ~$15/mo
rds_storage_gb     = 20

# Cache — smallest tier
redis_node_type = "cache.t3.micro"  # ~$12/mo

# ECS — minimal
ecs_task_cpu      = 512   # 0.5 vCPU
ecs_task_memory   = 1024  # 1 GB
ecs_desired_count = 1     # Single instance

# EC2 — CPU-only for dev (no GPU cost)
# Use c5.xlarge for CPU-only (slower but ~$0.17/hr)
# Use g4dn.xlarge for GPU (~$0.526/hr)
ollama_instance_type = "c5.xlarge"
ec2_key_name         = ""

ollama_models = ["phi3:mini", "nomic-embed-text"]

enable_auth   = false   # No auth in dev
whisper_model = "tiny"  # Fastest

app_secret_key    = "dev-secret-not-for-production"
openai_api_key    = ""
anthropic_api_key = ""
