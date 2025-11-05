# Outputs for Lambda module

output "web_function_name" {
  description = "Name of the web Lambda function"
  value       = aws_lambda_function.web.function_name
}

output "web_function_arn" {
  description = "ARN of the web Lambda function"
  value       = aws_lambda_function.web.arn
}

output "sync_function_name" {
  description = "Name of the sync Lambda function"
  value       = aws_lambda_function.sync.function_name
}

output "sync_function_arn" {
  description = "ARN of the sync Lambda function"
  value       = aws_lambda_function.sync.arn
}

output "api_gateway_url" {
  description = "URL of the API Gateway endpoint"
  value       = aws_apigatewayv2_stage.main.invoke_url
}

output "api_gateway_id" {
  description = "ID of the API Gateway"
  value       = aws_apigatewayv2_api.main.id
}

output "ecr_repository_url" {
  description = "URL of the ECR repository"
  value       = aws_ecr_repository.main.repository_url
}

output "ecr_repository_name" {
  description = "Name of the ECR repository"
  value       = aws_ecr_repository.main.name
}

output "eventbridge_rule_arn" {
  description = "ARN of the EventBridge rule for Inspector findings"
  value       = aws_cloudwatch_event_rule.inspector_findings.arn
}

output "custom_domain_name" {
  description = "Custom domain name for API Gateway (if configured)"
  value       = var.custom_domain_name != "" ? aws_apigatewayv2_domain_name.main[0].domain_name : ""
}
