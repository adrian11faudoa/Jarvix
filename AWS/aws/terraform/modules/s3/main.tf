# ══════════════════════════════════════════════
# JARVIX — S3 Buckets Module
# ══════════════════════════════════════════════

variable "name_prefix" {}
variable "suffix" {}
variable "environment" {}
variable "force_destroy" { default = false }

locals {
  bucket_documents  = "${var.name_prefix}-documents-${var.suffix}"
  bucket_screenshots = "${var.name_prefix}-screenshots-${var.suffix}"
  bucket_models     = "${var.name_prefix}-models-${var.suffix}"
  bucket_frontend   = "${var.name_prefix}-frontend-${var.suffix}"
}

# ── Documents bucket ──────────────────────────
resource "aws_s3_bucket" "documents" {
  bucket        = local.bucket_documents
  force_destroy = var.force_destroy
  tags          = { Name = local.bucket_documents, Purpose = "documents" }
}

resource "aws_s3_bucket_versioning" "documents" {
  bucket = aws_s3_bucket.documents.id
  versioning_configuration { status = "Enabled" }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "documents" {
  bucket = aws_s3_bucket.documents.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "documents" {
  bucket = aws_s3_bucket.documents.id
  rule {
    id     = "expire-old"
    status = "Enabled"
    expiration { days = 365 }
  }
}

# ── Screenshots bucket ────────────────────────
resource "aws_s3_bucket" "screenshots" {
  bucket        = local.bucket_screenshots
  force_destroy = var.force_destroy
  tags          = { Name = local.bucket_screenshots, Purpose = "screenshots" }
}

resource "aws_s3_bucket_lifecycle_configuration" "screenshots" {
  bucket = aws_s3_bucket.screenshots.id
  rule {
    id     = "expire-30d"
    status = "Enabled"
    expiration { days = 30 }
  }
}

# ── Models bucket (Ollama model cache) ────────
resource "aws_s3_bucket" "models" {
  bucket        = local.bucket_models
  force_destroy = var.force_destroy
  tags          = { Name = local.bucket_models, Purpose = "ai-models" }
}

resource "aws_s3_bucket_versioning" "models" {
  bucket = aws_s3_bucket.models.id
  versioning_configuration { status = "Enabled" }
}

# ── Frontend static bucket ────────────────────
resource "aws_s3_bucket" "frontend" {
  bucket        = local.bucket_frontend
  force_destroy = var.force_destroy
  tags          = { Name = local.bucket_frontend, Purpose = "frontend" }
}

resource "aws_s3_bucket_website_configuration" "frontend" {
  bucket = aws_s3_bucket.frontend.id
  index_document { suffix = "index.html" }
  error_document  { key    = "index.html" }
}

# Block all public access (CloudFront uses OAI)
resource "aws_s3_bucket_public_access_block" "frontend" {
  bucket                  = aws_s3_bucket.frontend.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# ── Outputs ───────────────────────────────────
output "bucket_documents"               { value = aws_s3_bucket.documents.id }
output "bucket_screenshots"             { value = aws_s3_bucket.screenshots.id }
output "bucket_models"                  { value = aws_s3_bucket.models.id }
output "bucket_frontend"                { value = aws_s3_bucket.frontend.id }
output "bucket_frontend_regional_domain"{ value = aws_s3_bucket.frontend.bucket_regional_domain_name }
output "bucket_documents_arn"           { value = aws_s3_bucket.documents.arn }
