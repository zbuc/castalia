# VPC Endpoint Cost Monitoring Module Variables

variable "project_name" {
  description = "Project name for resource naming"
  type        = string
}

variable "environment" {
  description = "Environment (dev, staging, prod)"
  type        = string
}

variable "enable_cost_monitoring" {
  description = "Enable CloudWatch cost monitoring for VPC endpoints"
  type        = bool
  default     = true
}

variable "alert_email" {
  description = "Email address to receive cost alert notifications. Leave empty to skip email subscription."
  type        = string
  default     = ""
}

variable "vpc_endpoint_ids" {
  description = "Map of VPC endpoint names to IDs for monitoring (e.g., {inspector = 'vpce-123...', cloudwatch = 'vpce-456...'})"
  type        = map(string)
  default     = {}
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

variable "create_dashboard" {
  description = "Create CloudWatch dashboard for VPC endpoint costs visualization"
  type        = bool
  default     = true
}
