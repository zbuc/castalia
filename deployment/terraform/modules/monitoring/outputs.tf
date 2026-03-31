# VPC Endpoint Cost Monitoring Module Outputs

output "sns_topic_arn" {
  description = "ARN of the cost alerts SNS topic"
  value       = var.enable_cost_monitoring ? aws_sns_topic.cost_alerts[0].arn : null
}

output "sns_topic_name" {
  description = "Name of the cost alerts SNS topic"
  value       = var.enable_cost_monitoring ? aws_sns_topic.cost_alerts[0].name : null
}

output "alarm_high_data_arn" {
  description = "ARN of the high data transfer alarm"
  value       = var.enable_cost_monitoring ? aws_cloudwatch_metric_alarm.vpc_endpoints_data_high[0].arn : null
}

output "alarm_critical_data_arn" {
  description = "ARN of the critical data transfer alarm"
  value       = var.enable_cost_monitoring ? aws_cloudwatch_metric_alarm.vpc_endpoints_data_critical[0].arn : null
}

output "alarm_monthly_cost_arn" {
  description = "ARN of the estimated monthly cost alarm"
  value       = var.enable_cost_monitoring ? aws_cloudwatch_metric_alarm.estimated_monthly_cost[0].arn : null
}

output "alarm_individual_endpoints" {
  description = "Map of individual endpoint alarm ARNs"
  value       = var.enable_cost_monitoring ? { for k, v in aws_cloudwatch_metric_alarm.vpc_endpoint_individual : k => v.arn } : {}
}

output "dashboard_name" {
  description = "Name of the CloudWatch dashboard (if created)"
  value       = var.enable_cost_monitoring && var.create_dashboard ? aws_cloudwatch_dashboard.vpc_endpoints[0].dashboard_name : null
}
