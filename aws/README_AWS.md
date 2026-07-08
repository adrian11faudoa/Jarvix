# JARVIX — AWS Deployment Guide

> Deploy JARVIX to AWS with GPU-accelerated Ollama, RDS, ElastiCache, S3, CloudFront, and Cognito auth.

---

## Architecture

```
                        ┌─────────────────────────────────────────┐
Users                   │              AWS Cloud                   │
  │                     │                                          │
  ▼                     │  ┌──────────────┐                        │
CloudFront ─────────────┼─▶│    ALB       │                        │
(CDN + HTTPS)           │  └──────┬───────┘                        │
  │                     │         │                                 │
  ├── /api/* ───────────┼─────────▼──────────────────────────────┐ │
  ├── /ws/*  ───────────┼──  ┌──────────────────────────────────┐ │ │
  └── /* ──────────────▶│    │   ECS Fargate                    │ │ │
       S3 Frontend      │    │   JARVIX App (2 tasks)           │ │ │
                        │    │   FastAPI + WebSocket + SSE      │ │ │
                        │    └────────────┬─────────────────────┘ │ │
                        │                 │                         │ │
          ┌─────────────┼─────────────────┼──────────────────────┐ │ │
          │  Private Subnet               │                       │ │ │
          │                               │                       │ │ │
          │  ┌─────────────┐    ┌─────────▼────────┐             │ │ │
          │  │ EC2 g4dn    │    │  RDS PostgreSQL   │             │ │ │
          │  │ Ollama GPU  │◀───│  (jarvix DB)      │             │ │ │
          │  │ llama3/etc  │    └──────────────────┘             │ │ │
          │  └─────────────┘                                     │ │ │
          │                     ┌──────────────────┐             │ │ │
          │                     │  ElastiCache     │             │ │ │
          │                     │  Redis           │             │ │ │
          │                     └──────────────────┘             │ │ │
          │                     ┌──────────────────┐             │ │ │
          │                     │  ECS ChromaDB    │             │ │ │
          │                     │  (vector store)  │             │ │ │
          │                     └──────────────────┘             │ │ │
          └─────────────────────────────────────────────────────┘ │ │
                        │                                          │ │
          S3 Buckets:    │  ┌─────────┐ ┌──────────┐ ┌─────────┐  │ │
          documents ─────┼─▶│documents│ │screenshot│ │ models  │  │ │
          screenshots    │  └─────────┘ └──────────┘ └─────────┘  │ │
          models         │                                          │ │
                        │  Cognito ──── Secrets Manager            │ │
                        └─────────────────────────────────────────┘ │
                        └─────────────────────────────────────────────┘
```

---

## Cost Estimate

| Component | Instance | Est. Monthly |
|-----------|----------|-------------|
| EC2 Ollama | g4dn.xlarge (GPU) | ~$380 |
| ECS Fargate | 1 vCPU, 2GB × 2 tasks | ~$60 |
| RDS PostgreSQL | db.t3.medium | ~$60 |
| ElastiCache Redis | cache.t3.micro | ~$15 |
| ALB | per hour + requests | ~$20 |
| S3 | 50GB storage + requests | ~$5 |
| CloudFront | 1TB transfer | ~$10 |
| NAT Gateway | data transfer | ~$40 |
| **Total** | | **~$590/mo** |

**Development environment** (CPU only): ~$120/mo

> 💡 **Save money:** Stop the Ollama EC2 when not in use. Use `aws ec2 stop-instances --instance-ids i-xxx`

---

## Prerequisites

```bash
# Required tools
brew install awscli terraform docker jq   # macOS
# or
choco install awscli terraform docker jq  # Windows

# AWS setup
aws configure
# Enter: Access Key ID, Secret Access Key, Region (us-east-1), Output (json)

# Verify
aws sts get-caller-identity
```

---

## Quick Deploy (15 minutes)

### 1. Bootstrap Terraform state backend

```bash
# Create S3 bucket for Terraform state (one-time)
aws s3api create-bucket \
  --bucket jarvix-terraform-state \
  --region us-east-1

aws s3api put-bucket-versioning \
  --bucket jarvix-terraform-state \
  --versioning-configuration Status=Enabled

# Create DynamoDB table for state locking
aws dynamodb create-table \
  --table-name jarvix-terraform-locks \
  --attribute-definitions AttributeName=LockID,AttributeType=S \
  --key-schema AttributeName=LockID,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST \
  --region us-east-1
```

### 2. Configure variables

```bash
# Copy and edit prod vars
cp aws/terraform/environments/prod/prod.tfvars my-prod.tfvars
nano my-prod.tfvars

# Set secrets via environment variables (never in tfvars files)
export TF_VAR_app_secret_key="$(openssl rand -hex 32)"
export TF_VAR_openai_api_key=""     # optional
```

### 3. Deploy infrastructure

```bash
cd aws/terraform
terraform init
terraform apply -var-file="../../my-prod.tfvars"
# Review plan, type 'yes'
```

### 4. Build and deploy the app

```bash
# From project root
chmod +x aws/scripts/deploy.sh
./aws/scripts/deploy.sh --env production
```

### 5. Access JARVIX

```bash
# Get your CloudFront URL
terraform -chdir=aws/terraform output cloudfront_url
# → https://d1234abcd.cloudfront.net
```

---

## Deployment Script

```bash
# Full deploy (Terraform + build + push + ECS update)
./aws/scripts/deploy.sh

# Deploy only the app (skip infrastructure)
./aws/scripts/deploy.sh --skip-tf

# Deploy only app container (skip Ollama update)
./aws/scripts/deploy.sh --skip-tf --only-app

# Roll back to previous version
./aws/scripts/deploy.sh --rollback

# Deploy to dev environment
./aws/scripts/deploy.sh --env dev
```

---

## Docker Compose (local dev with AWS-like stack)

```bash
cd docker

# Start full stack (CPU Ollama)
docker compose up -d

# Start with GPU Ollama (requires NVIDIA Docker)
docker compose --profile gpu up -d

# View logs
docker compose logs -f jarvix

# Access
# App:       http://localhost:8765
# MinIO:     http://localhost:9001 (user: minioadmin / minioadmin)
# ChromaDB:  http://localhost:8000
```

---

## GitHub Actions CI/CD

### Setup secrets in GitHub repository:

```
Settings → Secrets → Actions → New secret

AWS_ACCESS_KEY_ID          = your-access-key
AWS_SECRET_ACCESS_KEY      = your-secret-key
S3_FRONTEND_BUCKET         = jarvix-production-frontend-xxxx
CLOUDFRONT_DISTRIBUTION_ID = EXXXXXXXXXX
```

### Copy workflow file:

```bash
mkdir -p .github/workflows
cp aws/.github-workflows-deploy.yml .github/workflows/deploy.yml
```

**Triggers:**
- Push to `main` → deploys to production
- Push to `develop` → deploys to dev
- Add `[pull-models]` to commit message → also pulls new Ollama models

---

## Environment Variables on AWS

All env vars are set in the ECS task definition by Terraform. Sensitive values come from **AWS Secrets Manager** automatically.

To update a setting without redeploying:

```bash
# Update via Secrets Manager
aws secretsmanager update-secret \
  --secret-id jarvix-production/app-secrets \
  --secret-string '{"SECRET_KEY":"new-value","OPENAI_API_KEY":"sk-..."}'

# Force ECS to pick up new values
aws ecs update-service \
  --cluster jarvix-production-cluster \
  --service jarvix-production-service \
  --force-new-deployment
```

---

## Ollama on EC2 — Model Management

```bash
# SSH via SSM (no key pair needed)
aws ssm start-session --target i-your-instance-id

# Or if you set ec2_key_name:
ssh -i your-key.pem ec2-user@PRIVATE_IP  # via VPN/bastion

# Inside the instance:
docker exec ollama ollama list           # list models
docker exec ollama ollama pull llama3    # pull a model
docker exec ollama ollama pull llava     # vision model
docker logs ollama -f                    # view logs

# Check GPU usage
nvidia-smi
```

### Pull models remotely via SSM:

```bash
aws ssm send-command \
  --instance-ids i-your-instance-id \
  --document-name "AWS-RunShellScript" \
  --parameters 'commands=["docker exec ollama ollama pull deepseek-coder"]'
```

---

## Monitoring

### Setup CloudWatch monitoring:

```bash
python aws/monitoring/setup_monitoring.py
```

### Useful AWS CLI commands:

```bash
# ECS service status
aws ecs describe-services \
  --cluster jarvix-production-cluster \
  --services jarvix-production-service \
  --query 'services[0].{running:runningCount,desired:desiredCount,status:status}'

# Live application logs
aws logs tail /ecs/jarvix-production/app --follow

# RDS metrics
aws cloudwatch get-metric-statistics \
  --namespace AWS/RDS \
  --metric-name CPUUtilization \
  --dimensions Name=DBInstanceIdentifier,Value=jarvix-production-postgres \
  --start-time $(date -u -d '1 hour ago' +%Y-%m-%dT%H:%M:%S) \
  --end-time $(date -u +%Y-%m-%dT%H:%M:%S) \
  --period 300 --statistics Average

# ECS exec (debug running container)
aws ecs execute-command \
  --cluster jarvix-production-cluster \
  --task TASK_ARN \
  --container jarvix \
  --command "/bin/bash" \
  --interactive
```

---

## Scaling

### Manual ECS scaling:

```bash
aws ecs update-service \
  --cluster jarvix-production-cluster \
  --service jarvix-production-service \
  --desired-count 3
```

### Auto-scaling is configured automatically by Terraform:
- Scales out when CPU > 70%
- Scales in after 5 minutes below threshold
- Min: 1 task, Max: 5 tasks

### Upgrade Ollama instance (larger GPU):

```bash
# In prod.tfvars
ollama_instance_type = "g5.xlarge"  # NVIDIA A10G, 24GB VRAM

terraform apply -var-file=my-prod.tfvars -target=module.ec2_ollama
```

---

## Troubleshooting

### ECS tasks failing to start

```bash
# Check stopped task reason
aws ecs describe-tasks \
  --cluster jarvix-production-cluster \
  --tasks $(aws ecs list-tasks --cluster jarvix-production-cluster --query 'taskArns[0]' --output text) \
  --query 'tasks[0].stoppedReason'

# Check logs
aws logs tail /ecs/jarvix-production/app --since 30m
```

### Can't connect to Ollama

```bash
# Check EC2 is running
aws ec2 describe-instances \
  --filters "Name=tag:Name,Values=jarvix-production-ollama-gpu" \
  --query 'Reservations[0].Instances[0].{State:State.Name,IP:PrivateIpAddress}'

# Test from ECS (via ECS exec)
curl http://OLLAMA_PRIVATE_IP:11434/api/tags
```

### Database connection issues

```bash
# Check RDS status
aws rds describe-db-instances \
  --db-instance-identifier jarvix-production-postgres \
  --query 'DBInstances[0].{Status:DBInstanceStatus,Endpoint:Endpoint.Address}'
```

### Destroy everything

```bash
# ⚠️  This deletes ALL infrastructure including the database
cd aws/terraform
terraform destroy -var-file="../../my-prod.tfvars"
```

---

## File Structure

```
aws/
├── terraform/
│   ├── main.tf                    # Root module: all resources wired together
│   ├── variables.tf               # All input variables with descriptions
│   ├── modules/
│   │   ├── networking/main.tf     # VPC, subnets, security groups, NAT
│   │   ├── ecs/main.tf            # ECS Fargate, ALB, auto-scaling, EFS
│   │   ├── ec2/main.tf            # Ollama GPU instance with user data
│   │   ├── rds/main.tf            # PostgreSQL on RDS
│   │   ├── redis/main.tf          # ElastiCache Redis
│   │   ├── s3/main.tf             # Documents, screenshots, models, frontend
│   │   └── cognito/main.tf        # User Pool, App Client, Hosted UI
│   └── environments/
│       ├── prod/prod.tfvars       # Production values
│       └── dev/dev.tfvars         # Development (cheaper) values
│
├── scripts/
│   └── deploy.sh                  # One-command deploy script
│
├── monitoring/
│   └── setup_monitoring.py        # CloudWatch alarms + dashboard
│
└── .github-workflows-deploy.yml   # CI/CD pipeline

docker/
├── Dockerfile                     # Multi-stage JARVIX app image
├── Dockerfile.ollama              # Ollama GPU image
└── docker-compose.yml             # Full local dev stack
```
