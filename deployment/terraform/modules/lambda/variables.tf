# Variables for Lambda module

variable "project_name" {
  description = "Project name for resource naming"
  type        = string
}

variable "environment" {
  description = "Environment name (e.g., dev, staging, production)"
  type        = string
}

# Lambda Configuration
variable "web_memory_size" {
  description = "Memory allocation for web Lambda function (MB)"
  type        = number
  default     = 1024
}

variable "web_timeout" {
  description = "Timeout for web Lambda function (seconds)"
  type        = number
  default     = 30
}

variable "sync_memory_size" {
  description = "Memory allocation for sync Lambda function (MB)"
  type        = number
  default     = 512
}

variable "sync_timeout" {
  description = "Timeout for sync Lambda function (seconds)"
  type        = number
  default     = 60
}

variable "web_image_uri" {
  description = "Docker image URI for web Lambda function"
  type        = string
  default     = ""
}

variable "sync_image_uri" {
  description = "Docker image URI for sync Lambda function"
  type        = string
  default     = ""
}

variable "flask_debug" {
  description = "Enable Flask debug mode (should be false for production)"
  type        = bool
  default     = false
}

# Network Configuration
variable "private_subnet_ids" {
  description = "List of private subnet IDs for Lambda VPC configuration"
  type        = list(string)
}

variable "lambda_security_group_id" {
  description = "Security group ID for Lambda functions"
  type        = string
}

# EFS Configuration
variable "efs_access_point_arn" {
  description = "ARN of EFS access point for Lambda"
  type        = string
}

variable "efs_mount_target_ids" {
  description = "EFS mount target IDs (ensures mount targets are ready before Lambda)"
  type        = list(string)
}

# IAM Configuration
variable "lambda_execution_role_arn" {
  description = "ARN of IAM role for Lambda execution"
  type        = string
}

# API Gateway Configuration
variable "cors_allow_origins" {
  description = "List of allowed origins for CORS"
  type        = list(string)
  default     = ["*"]
}

variable "custom_domain_name" {
  description = "Custom domain name for API Gateway (optional)"
  type        = string
  default     = ""
}

variable "certificate_arn" {
  description = "ACM certificate ARN for custom domain (required if custom_domain_name is set)"
  type        = string
  default     = ""
}

# CloudWatch Configuration
variable "log_retention_days" {
  description = "CloudWatch Logs retention in days"
  type        = number
  default     = 30
}

# Inspector Sync Configuration
variable "sync_days_back" {
  description = "Number of days of Inspector findings to sync"
  type        = number
  default     = 30
}

variable "push_suppressions" {
  description = "Whether to push triage decisions back to Inspector as suppressions"
  type        = bool
  default     = false
}

variable "inspector_severity_filter" {
  description = "List of severity levels to filter Inspector findings (empty = all)"
  type        = list(string)
  default     = [] # All severities by default
}

# EventBridge Configuration
variable "enable_scheduled_sync" {
  description = "Enable scheduled full sync in addition to event-driven sync"
  type        = bool
  default     = false
}

variable "sync_schedule_expression" {
  description = "Schedule expression for periodic sync (e.g., 'rate(6 hours)' or 'cron(0 */6 * * ? *)')"
  type        = string
  default     = "rate(6 hours)"
}
