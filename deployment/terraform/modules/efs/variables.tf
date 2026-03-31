variable "project_name" {
  description = "Project name for resource naming"
  type        = string
}

variable "environment" {
  description = "Environment name"
  type        = string
}

variable "vpc_id" {
  description = "VPC ID"
  type        = string
}

variable "private_subnet_ids" {
  description = "List of private subnet IDs for EFS mount targets"
  type        = list(string)
}

variable "lambda_security_group_id" {
  description = "Security group ID of Lambda functions"
  type        = string
}

variable "enable_backups" {
  description = "Enable AWS Backup for EFS"
  type        = bool
  default     = true
}

variable "backup_retention_days" {
  description = "Number of days to retain EFS backups"
  type        = number
  default     = 35
}
