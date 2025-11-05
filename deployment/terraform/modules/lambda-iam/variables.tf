# Variables for Lambda IAM module

variable "project_name" {
  description = "Project name for resource naming"
  type        = string
}

variable "environment" {
  description = "Environment name (e.g., dev, staging, production)"
  type        = string
}

variable "vpc_id" {
  description = "VPC ID for security group"
  type        = string
}

variable "efs_arn" {
  description = "ARN of the EFS file system"
  type        = string
}

variable "efs_security_group_id" {
  description = "Security group ID of the EFS mount targets"
  type        = string
}
