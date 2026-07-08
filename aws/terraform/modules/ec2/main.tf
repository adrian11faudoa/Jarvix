# ══════════════════════════════════════════════
# JARVIX EC2 Module — Ollama GPU Instance
# Runs Ollama on NVIDIA GPU (g4dn, g5, p3)
# ══════════════════════════════════════════════

variable "name_prefix" {}
variable "vpc_id" {}
variable "subnet_id" {}
variable "security_group_id" {}
variable "instance_type" {}
variable "ecr_image_url" {}
variable "s3_models_bucket" {}
variable "aws_region" {}
variable "models_to_pull" { type = list(string) }
variable "key_name" { default = "" }
variable "environment" {}

locals {
  is_gpu = can(regex("^(g4dn|g5|p3|p4|g3|g6)", var.instance_type))
  # DLAMI (Deep Learning AMI) — has CUDA, Docker pre-installed
  # Update AMI ID for your region: https://aws.amazon.com/releasenotes/aws-deep-learning-amis/
  ami_gpu = "ami-0c7217cdde317cfec"   # DLAMI GPU PyTorch — us-east-1
  ami_cpu = "ami-0c02fb55956c7d316"   # Amazon Linux 2023 — us-east-1
}

# ── IAM Role ──────────────────────────────────
resource "aws_iam_role" "ollama" {
  name = "${var.name_prefix}-ollama-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
    }]
  })
}

resource "aws_iam_instance_profile" "ollama" {
  name = "${var.name_prefix}-ollama-profile"
  role = aws_iam_role.ollama.name
}

resource "aws_iam_role_policy" "ollama" {
  name = "${var.name_prefix}-ollama-policy"
  role = aws_iam_role.ollama.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      # ECR
      {
        Effect   = "Allow"
        Action   = ["ecr:GetAuthorizationToken", "ecr:BatchGetImage",
                    "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability"]
        Resource = ["*"]
      },
      # S3 (model weights cache)
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject", "s3:ListBucket"]
        Resource = ["arn:aws:s3:::${var.s3_models_bucket}",
                    "arn:aws:s3:::${var.s3_models_bucket}/*"]
      },
      # CloudWatch
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = ["arn:aws:logs:*:*:*"]
      },
      # SSM (for Systems Manager SSH alternative)
      {
        Effect   = "Allow"
        Action   = ["ssm:UpdateInstanceInformation", "ssmmessages:*", "ec2messages:*"]
        Resource = ["*"]
      }
    ]
  })
}

# ── EBS Volume (model storage) ────────────────
resource "aws_ebs_volume" "models" {
  availability_zone = data.aws_subnet.selected.availability_zone
  size              = 100  # 100GB for multiple models
  type              = "gp3"
  iops              = 3000
  encrypted         = true

  tags = { Name = "${var.name_prefix}-ollama-models" }
}

data "aws_subnet" "selected" {
  id = var.subnet_id
}

# ── User Data Script ──────────────────────────
locals {
  models_pull_cmds = join("\n", [
    for model in var.models_to_pull :
    "ollama pull ${model} && echo 'Pulled ${model}' || echo 'Failed ${model}'"
  ])

  user_data = <<-USERDATA
    #!/bin/bash
    set -e
    exec > >(tee /var/log/jarvix-ollama-setup.log) 2>&1
    echo "=== JARVIX Ollama Setup Starting ==="

    # ── System update ──────────────────────────
    yum update -y 2>/dev/null || apt-get update -y 2>/dev/null || true

    # ── Mount EBS volume for models ────────────
    MODEL_DISK=$(lsblk -o NAME,SIZE | grep "100G" | awk '{print "/dev/"$1}' | head -1)
    if [ -n "$MODEL_DISK" ]; then
      if ! blkid $MODEL_DISK; then
        mkfs -t xfs $MODEL_DISK
      fi
      mkdir -p /mnt/ollama-models
      mount $MODEL_DISK /mnt/ollama-models
      echo "$MODEL_DISK /mnt/ollama-models xfs defaults,nofail 0 2" >> /etc/fstab
    fi

    # ── Install Docker ──────────────────────────
    if ! command -v docker &> /dev/null; then
      curl -fsSL https://get.docker.com | sh
      systemctl enable docker
      systemctl start docker
    fi

    # ── Install NVIDIA Container Toolkit ───────
    if ${local.is_gpu} && command -v nvidia-smi &> /dev/null; then
      distribution=$(. /etc/os-release; echo $ID$VERSION_ID)
      curl -s -L https://nvidia.github.io/libnvidia-container/gpgkey | gpg --dearmor > /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
      curl -s -L https://nvidia.github.io/libnvidia-container/$distribution/libnvidia-container.list | \
        sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' > \
        /etc/apt/sources.list.d/nvidia-container-toolkit.list
      apt-get update -y
      apt-get install -y nvidia-container-toolkit
      nvidia-ctk runtime configure --runtime=docker
      systemctl restart docker
      echo "NVIDIA Container Toolkit installed"
    fi

    # ── Authenticate ECR ───────────────────────
    aws ecr get-login-password --region ${var.aws_region} | \
      docker login --username AWS --password-stdin $(echo ${var.ecr_image_url} | cut -d/ -f1)

    # ── Pull Ollama image ──────────────────────
    docker pull ${var.ecr_image_url} || docker pull ollama/ollama:latest

    # ── Run Ollama ─────────────────────────────
    OLLAMA_IMAGE="${var.ecr_image_url}"

    GPU_FLAG=""
    if ${local.is_gpu} && command -v nvidia-smi &> /dev/null; then
      GPU_FLAG="--gpus all"
    fi

    docker run -d \
      --name ollama \
      --restart unless-stopped \
      $GPU_FLAG \
      -p 11434:11434 \
      -v /mnt/ollama-models:/root/.ollama \
      -e OLLAMA_HOST=0.0.0.0 \
      -e OLLAMA_KEEP_ALIVE=24h \
      -e OLLAMA_NUM_PARALLEL=4 \
      --log-driver awslogs \
      --log-opt awslogs-region=${var.aws_region} \
      --log-opt awslogs-group=/ec2/${var.name_prefix}/ollama \
      --log-opt awslogs-create-group=true \
      $OLLAMA_IMAGE

    # ── Wait for Ollama to start ───────────────
    echo "Waiting for Ollama to start..."
    for i in $(seq 1 30); do
      if curl -sf http://localhost:11434/api/tags > /dev/null 2>&1; then
        echo "Ollama is ready!"
        break
      fi
      sleep 5
    done

    # ── Pull models ────────────────────────────
    echo "Pulling AI models..."
    ${local.models_pull_cmds}

    echo "=== JARVIX Ollama Setup Complete ==="
    echo "Ollama endpoint: http://$(hostname -I | awk '{print $1}'):11434"
  USERDATA
}

# ── EC2 Instance ──────────────────────────────
resource "aws_instance" "ollama" {
  ami                    = local.is_gpu ? local.ami_gpu : local.ami_cpu
  instance_type          = var.instance_type
  subnet_id              = var.subnet_id
  vpc_security_group_ids = [var.security_group_id]
  iam_instance_profile   = aws_iam_instance_profile.ollama.name
  key_name               = var.key_name != "" ? var.key_name : null

  user_data = base64encode(local.user_data)

  root_block_device {
    volume_size           = 30
    volume_type           = "gp3"
    encrypted             = true
    delete_on_termination = true
  }

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"  # IMDSv2
    http_put_response_hop_limit = 1
  }

  tags = { Name = "${var.name_prefix}-ollama-gpu" }

  lifecycle {
    ignore_changes = [ami, user_data]
  }
}

# ── Attach EBS volume ─────────────────────────
resource "aws_volume_attachment" "models" {
  device_name  = "/dev/sdf"
  volume_id    = aws_ebs_volume.models.id
  instance_id  = aws_instance.ollama.id
  force_detach = true
}

# ── CloudWatch Agent ──────────────────────────
resource "aws_cloudwatch_metric_alarm" "ollama_cpu" {
  alarm_name          = "${var.name_prefix}-ollama-high-cpu"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  metric_name         = "CPUUtilization"
  namespace           = "AWS/EC2"
  period              = 300
  statistic           = "Average"
  threshold           = 90
  alarm_description   = "Ollama EC2 CPU > 90%"

  dimensions = {
    InstanceId = aws_instance.ollama.id
  }
}

# ── Outputs ───────────────────────────────────
output "instance_id"  { value = aws_instance.ollama.id }
output "private_ip"   { value = aws_instance.ollama.private_ip }
output "public_ip"    { value = aws_instance.ollama.public_ip }
output "ollama_url"   { value = "http://${aws_instance.ollama.private_ip}:11434" }
