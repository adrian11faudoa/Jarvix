#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════
# JARVIX — AWS Deploy Script
# One-command deployment to AWS
#
# Usage:
#   ./aws/scripts/deploy.sh                          # Deploy to prod
#   ./aws/scripts/deploy.sh --env dev                # Deploy to dev
#   ./aws/scripts/deploy.sh --env prod --skip-tf     # Skip Terraform
#   ./aws/scripts/deploy.sh --env prod --only-app    # ECS only, skip EC2/Ollama
#   ./aws/scripts/deploy.sh --rollback               # Roll back ECS to last stable
#
# Prerequisites:
#   - AWS CLI configured (aws configure)
#   - Terraform 1.6+
#   - Docker
#   - jq
# ══════════════════════════════════════════════════════════════

set -euo pipefail

# ── Config ────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
TERRAFORM_DIR="$PROJECT_ROOT/aws/terraform"

# Defaults
ENV="production"
SKIP_TF=false
SKIP_BUILD=false
ONLY_APP=false
ROLLBACK=false
AWS_REGION="${AWS_REGION:-us-east-1}"
PROFILE="${AWS_PROFILE:-default}"

# Colors
RED='\033[0;31m'; GREEN='\033[0;32m'; CYAN='\033[0;36m'
YELLOW='\033[1;33m'; BOLD='\033[1m'; NC='\033[0m'

info()    { echo -e "${CYAN}[INFO]${NC} $*"; }
success() { echo -e "${GREEN}[✓]${NC} $*"; }
warn()    { echo -e "${YELLOW}[!]${NC} $*"; }
error()   { echo -e "${RED}[✗]${NC} $*" >&2; exit 1; }
header()  { echo -e "\n${BOLD}══ $* ══${NC}\n"; }

# ── Parse Args ────────────────────────────────
while [[ $# -gt 0 ]]; do
  case $1 in
    --env)          ENV="$2"; shift 2 ;;
    --skip-tf)      SKIP_TF=true; shift ;;
    --skip-build)   SKIP_BUILD=true; shift ;;
    --only-app)     ONLY_APP=true; shift ;;
    --rollback)     ROLLBACK=true; shift ;;
    --region)       AWS_REGION="$2"; shift 2 ;;
    --profile)      PROFILE="$2"; shift 2 ;;
    -h|--help)
      echo "Usage: $0 [--env dev|production] [--skip-tf] [--only-app] [--rollback]"
      exit 0 ;;
    *) error "Unknown arg: $1" ;;
  esac
done

export AWS_DEFAULT_REGION="$AWS_REGION"
export AWS_PROFILE="$PROFILE"

# ── Derive names from environment ────────────
NAME_PREFIX="jarvix-${ENV}"
CLUSTER="${NAME_PREFIX}-cluster"
SERVICE="${NAME_PREFIX}-service"
ECR_APP_REPO="${NAME_PREFIX}-app"
ECR_OLLAMA_REPO="${NAME_PREFIX}-ollama"
TFVARS_FILE="$TERRAFORM_DIR/environments/${ENV}/${ENV}.tfvars"

# ── Prerequisite checks ───────────────────────
header "Checking Prerequisites"

command -v aws    >/dev/null || error "AWS CLI not installed"
command -v docker >/dev/null || error "Docker not installed"
command -v jq     >/dev/null || error "jq not installed"

# Check AWS auth
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text 2>/dev/null) \
  || error "AWS credentials not configured. Run: aws configure"
success "AWS account: $ACCOUNT_ID (region: $AWS_REGION)"

ECR_REGISTRY="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"

# ── Rollback mode ────────────────────────────
if $ROLLBACK; then
  header "Rolling Back ECS Service"
  PREV_TASK=$(aws ecs describe-services \
    --cluster "$CLUSTER" --services "$SERVICE" \
    --query 'services[0].deployments[-1].taskDefinition' \
    --output text)
  info "Rolling back to: $PREV_TASK"
  aws ecs update-service \
    --cluster "$CLUSTER" \
    --service "$SERVICE" \
    --task-definition "$PREV_TASK" \
    --force-new-deployment > /dev/null
  success "Rollback initiated"
  exit 0
fi

# ── Terraform infrastructure ──────────────────
if ! $SKIP_TF; then
  header "Terraform Infrastructure ($ENV)"

  command -v terraform >/dev/null || error "Terraform not installed (https://terraform.io)"

  [[ -f "$TFVARS_FILE" ]] || error "tfvars not found: $TFVARS_FILE"

  cd "$TERRAFORM_DIR"

  info "Initializing Terraform..."
  terraform init -upgrade -reconfigure

  info "Planning..."
  terraform plan -var-file="$TFVARS_FILE" -out=tfplan

  echo ""
  read -p "Apply infrastructure changes? (yes/no): " CONFIRM
  [[ "$CONFIRM" == "yes" ]] || { warn "Skipping Terraform apply"; }

  if [[ "$CONFIRM" == "yes" ]]; then
    terraform apply tfplan
    success "Infrastructure applied"
  fi

  cd "$PROJECT_ROOT"
fi

# ── Get ECR registry ──────────────────────────
header "Container Build & Push"

# Login to ECR
info "Authenticating with ECR..."
aws ecr get-login-password --region "$AWS_REGION" | \
  docker login --username AWS --password-stdin "$ECR_REGISTRY"
success "ECR authenticated"

GIT_SHA=$(git rev-parse --short HEAD 2>/dev/null || echo "local")
APP_IMAGE="${ECR_REGISTRY}/${ECR_APP_REPO}:${GIT_SHA}"
APP_IMAGE_LATEST="${ECR_REGISTRY}/${ECR_APP_REPO}:latest"
OLLAMA_IMAGE="${ECR_REGISTRY}/${ECR_OLLAMA_REPO}:latest"

if ! $SKIP_BUILD; then
  # ── Build JARVIX App ────────────────────────
  info "Building JARVIX app image..."
  docker build \
    -f "$PROJECT_ROOT/docker/Dockerfile" \
    -t "$APP_IMAGE" \
    -t "$APP_IMAGE_LATEST" \
    --build-arg BUILD_ENV="$ENV" \
    --build-arg GIT_SHA="$GIT_SHA" \
    --label "git.sha=$GIT_SHA" \
    --label "environment=$ENV" \
    "$PROJECT_ROOT"
  success "JARVIX image built: $GIT_SHA"

  info "Pushing JARVIX image to ECR..."
  docker push "$APP_IMAGE"
  docker push "$APP_IMAGE_LATEST"
  success "JARVIX image pushed"

  # ── Build Ollama image ───────────────────────
  if ! $ONLY_APP; then
    info "Building Ollama image..."
    docker build \
      -f "$PROJECT_ROOT/docker/Dockerfile.ollama" \
      -t "$OLLAMA_IMAGE" \
      "$PROJECT_ROOT"

    info "Pushing Ollama image..."
    docker push "$OLLAMA_IMAGE"
    success "Ollama image pushed"
  fi
fi

# ── Run DB migrations ─────────────────────────
header "Database Migrations"

info "Running migrations via ECS task..."
TASK_DEF=$(aws ecs describe-task-definition \
  --task-definition "${NAME_PREFIX}-app" \
  --query 'taskDefinition.taskDefinitionArn' \
  --output text 2>/dev/null || echo "")

if [[ -n "$TASK_DEF" ]]; then
  SUBNET=$(aws ecs describe-services \
    --cluster "$CLUSTER" --services "$SERVICE" \
    --query 'services[0].networkConfiguration.awsvpcConfiguration.subnets[0]' \
    --output text 2>/dev/null || echo "")

  SG=$(aws ecs describe-services \
    --cluster "$CLUSTER" --services "$SERVICE" \
    --query 'services[0].networkConfiguration.awsvpcConfiguration.securityGroups[0]' \
    --output text 2>/dev/null || echo "")

  if [[ -n "$SUBNET" && -n "$SG" ]]; then
    MIGRATION_TASK=$(aws ecs run-task \
      --cluster "$CLUSTER" \
      --task-definition "$TASK_DEF" \
      --launch-type FARGATE \
      --overrides '{"containerOverrides":[{"name":"jarvix","command":["python","-m","alembic","upgrade","head"]}]}' \
      --network-configuration "awsvpcConfiguration={subnets=[$SUBNET],securityGroups=[$SG]}" \
      --query 'tasks[0].taskArn' \
      --output text)

    info "Migration task: $MIGRATION_TASK"
    aws ecs wait tasks-stopped --cluster "$CLUSTER" --tasks "$MIGRATION_TASK"
    EXIT_CODE=$(aws ecs describe-tasks \
      --cluster "$CLUSTER" --tasks "$MIGRATION_TASK" \
      --query 'tasks[0].containers[0].exitCode' \
      --output text)
    [[ "$EXIT_CODE" == "0" ]] && success "Migrations complete" || warn "Migration exit code: $EXIT_CODE"
  fi
else
  warn "No existing task definition — migrations skipped (first deploy)"
fi

# ── Deploy to ECS ────────────────────────────
header "ECS Deployment"

# Update task definition image
info "Updating ECS task definition..."
CURRENT_TASK_DEF=$(aws ecs describe-task-definition \
  --task-definition "${NAME_PREFIX}-app" \
  --query 'taskDefinition' 2>/dev/null)

if [[ -n "$CURRENT_TASK_DEF" ]]; then
  # Update image in task definition
  NEW_TASK_DEF=$(echo "$CURRENT_TASK_DEF" | \
    jq --arg IMAGE "$APP_IMAGE" \
    '.containerDefinitions[0].image = $IMAGE | del(.taskDefinitionArn,.revision,.status,.requiresAttributes,.compatibilities,.registeredAt,.registeredBy)')

  NEW_TASK_ARN=$(aws ecs register-task-definition \
    --cli-input-json "$NEW_TASK_DEF" \
    --query 'taskDefinition.taskDefinitionArn' \
    --output text)
  success "New task definition: $NEW_TASK_ARN"

  # Deploy
  info "Deploying to ECS service..."
  aws ecs update-service \
    --cluster "$CLUSTER" \
    --service "$SERVICE" \
    --task-definition "$NEW_TASK_ARN" \
    --force-new-deployment \
    --deployment-configuration "minimumHealthyPercent=50,maximumPercent=200" \
    > /dev/null

  info "Waiting for service stability (up to 10 min)..."
  aws ecs wait services-stable \
    --cluster "$CLUSTER" \
    --services "$SERVICE" \
    && success "ECS deployment stable" \
    || warn "Timeout waiting — check ECS console"
else
  warn "ECS service not yet deployed — Terraform must run first"
fi

# ── Update Ollama EC2 ─────────────────────────
if ! $ONLY_APP; then
  header "Ollama EC2 Update"

  INSTANCE_ID=$(aws ec2 describe-instances \
    --filters \
      "Name=tag:Name,Values=${NAME_PREFIX}-ollama-gpu" \
      "Name=instance-state-name,Values=running" \
    --query 'Reservations[0].Instances[0].InstanceId' \
    --output text 2>/dev/null || echo "")

  if [[ -n "$INSTANCE_ID" && "$INSTANCE_ID" != "None" ]]; then
    info "Found Ollama instance: $INSTANCE_ID"

    # Restart Ollama container with new image via SSM
    CMD="aws ecr get-login-password --region $AWS_REGION | docker login --username AWS --password-stdin $ECR_REGISTRY && \
         docker pull $OLLAMA_IMAGE && \
         docker stop ollama 2>/dev/null || true && \
         docker rm ollama 2>/dev/null || true && \
         docker run -d --name ollama --restart unless-stopped --gpus all -p 11434:11434 \
           -v /mnt/ollama-models:/root/.ollama \
           -e OLLAMA_HOST=0.0.0.0 -e OLLAMA_KEEP_ALIVE=24h \
           $OLLAMA_IMAGE && \
         echo 'Ollama restarted'"

    SSM_CMD_ID=$(aws ssm send-command \
      --instance-ids "$INSTANCE_ID" \
      --document-name "AWS-RunShellScript" \
      --parameters "commands=[\"$CMD\"]" \
      --query 'Command.CommandId' \
      --output text)

    info "SSM command sent: $SSM_CMD_ID"
    sleep 10
    SSM_STATUS=$(aws ssm get-command-invocation \
      --command-id "$SSM_CMD_ID" \
      --instance-id "$INSTANCE_ID" \
      --query 'Status' --output text 2>/dev/null || echo "InProgress")
    success "Ollama update: $SSM_STATUS"
  else
    warn "Ollama EC2 instance not found (may be first deploy)"
  fi
fi

# ── Deploy frontend to S3 ─────────────────────
header "Frontend Deployment"

S3_FRONTEND=$(aws s3api list-buckets \
  --query "Buckets[?contains(Name,'${NAME_PREFIX}-frontend')].Name" \
  --output text 2>/dev/null || echo "")

if [[ -n "$S3_FRONTEND" ]]; then
  info "Uploading frontend to s3://$S3_FRONTEND ..."
  aws s3 sync "$PROJECT_ROOT/frontend/" "s3://$S3_FRONTEND/" \
    --delete \
    --exclude "*.html"

  aws s3 cp "$PROJECT_ROOT/frontend/index.html" "s3://$S3_FRONTEND/index.html" \
    --cache-control "no-cache, no-store, must-revalidate"

  # Invalidate CloudFront
  CF_ID=$(aws cloudfront list-distributions \
    --query "DistributionList.Items[?contains(Origins.Items[0].DomainName,'$S3_FRONTEND')].Id" \
    --output text 2>/dev/null || echo "")

  if [[ -n "$CF_ID" ]]; then
    aws cloudfront create-invalidation \
      --distribution-id "$CF_ID" \
      --paths "/*" > /dev/null
    success "CloudFront cache invalidated"
  fi
  success "Frontend deployed to S3"
else
  warn "Frontend S3 bucket not found"
fi

# ── Summary ───────────────────────────────────
header "Deployment Complete"

CF_DOMAIN=$(aws cloudfront list-distributions \
  --query "DistributionList.Items[0].DomainName" \
  --output text 2>/dev/null || echo "")

echo -e "${GREEN}✅ JARVIX deployed successfully!${NC}"
echo ""
echo "  Environment:  $ENV"
echo "  Image:        $GIT_SHA"
echo "  ECS Cluster:  $CLUSTER"
if [[ -n "$CF_DOMAIN" ]]; then
  echo "  URL:          https://$CF_DOMAIN"
fi
echo ""
echo "  Useful commands:"
echo "    View logs:  aws logs tail /ecs/$NAME_PREFIX/app --follow"
echo "    ECS exec:   aws ecs execute-command --cluster $CLUSTER --service $SERVICE --command /bin/bash --interactive"
echo ""
