variable "aws_region" {
  description = "AWS region to deploy resources"
  type        = string
  default     = "us-east-2"
}

variable "project_name" {
  description = "Project name for resource naming"
  type        = string
  default     = "castalia"
}

variable "environment" {
  description = "Environment name (e.g., dev, staging, production)"
  type        = string
  default     = "production"
}

# VPC Configuration
variable "vpc_cidr" {
  description = "CIDR block for VPC"
  type        = string
  default     = "10.0.0.0/16"
}

variable "availability_zones" {
  description = "List of availability zones"
  type        = list(string)
  default     = ["us-east-2a", "us-east-2b"]
}

variable "private_subnet_cidrs" {
  description = "CIDR blocks for private subnets"
  type        = list(string)
  default     = ["10.0.10.0/24", "10.0.11.0/24"]
}

variable "enable_flow_logs" {
  description = "Enable VPC Flow Logs for security monitoring"
  type        = bool
  default     = false
}

# Lambda Configuration
variable "web_image_uri" {
  description = "Container image URI for web Lambda function (ECR URL)"
  type        = string
  default     = ""
}

variable "sync_image_uri" {
  description = "Container image URI for sync Lambda function (ECR URL)"
  type        = string
  default     = ""
}

variable "web_memory_size" {
  description = "Memory size for web Lambda in MB"
  type        = number
  default     = 2048
}

variable "web_timeout" {
  description = "Timeout for web Lambda in seconds"
  type        = number
  default     = 60
}

variable "sync_memory_size" {
  description = "Memory size for sync Lambda in MB"
  type        = number
  default     = 1024
}

variable "sync_timeout" {
  description = "Timeout for sync Lambda in seconds"
  type        = number
  default     = 300
}

variable "flask_debug" {
  description = "Enable Flask debug mode (WARNING: should be false for production)"
  type        = bool
  default     = false
}

# EventBridge Configuration
variable "enable_eventbridge_sync" {
  description = "Enable EventBridge for real-time Inspector findings sync"
  type        = bool
  default     = true
}

variable "enable_scheduled_sync" {
  description = "Enable scheduled full sync as backup"
  type        = bool
  default     = false
}

variable "scheduled_sync_expression" {
  description = "EventBridge schedule expression for full sync (e.g., 'rate(1 day)')"
  type        = string
  default     = "rate(1 day)"
}

variable "inspector_severity_filter" {
  description = "Inspector severity levels to sync (e.g., ['CRITICAL', 'HIGH'])"
  type        = list(string)
  default     = ["CRITICAL", "HIGH", "MEDIUM"]
}

# Monitoring
variable "log_retention_days" {
  description = "CloudWatch Logs retention in days"
  type        = number
  default     = 30
}

# Cost Monitoring
variable "enable_cost_monitoring" {
  description = "Enable CloudWatch cost monitoring for VPC endpoints"
  type        = bool
  default     = true
}

variable "cost_alert_email" {
  description = "Email address to receive cost alert notifications (leave empty to skip email subscription)"
  type        = string
  default     = ""
}

variable "daily_data_threshold_gb" {
  description = "Daily data transfer threshold in GB for warning alerts (approximate cost: $0.01/GB)"
  type        = number
  default     = 50
}

variable "per_endpoint_threshold_gb" {
  description = "Per-endpoint daily data transfer threshold in GB"
  type        = number
  default     = 20
}

variable "monthly_cost_threshold" {
  description = "Estimated monthly cost threshold in USD for alerts (includes hourly endpoint fees + data transfer)"
  type        = number
  default     = 40
}

variable "create_cost_dashboard" {
  description = "Create CloudWatch dashboard for VPC endpoint costs visualization"
  type        = bool
  default     = true
}

# Backup Configuration
variable "enable_efs_backups" {
  description = "Enable AWS Backup for EFS filesystem"
  type        = bool
  default     = true
}

variable "backup_retention_days" {
  description = "Number of days to retain EFS backups"
  type        = number
  default     = 35
}

# Rule Recommendations
variable "rule_recommendation_min_confidence" {
  description = "Minimum confidence for rule recommendations"
  type        = number
  default     = 0.85
}

variable "rule_recommendation_min_samples" {
  description = "Minimum samples required for rule recommendations"
  type        = number
  default     = 5
}

# Tags
variable "additional_tags" {
  description = "Additional tags to apply to all resources"
  type        = map(string)
  default     = {}
}
