# VPC Outputs
output "vpc_id" {
  description = "VPC ID"
  value       = module.vpc.vpc_id
}

output "private_subnet_ids" {
  description = "Private subnet IDs"
  value       = module.vpc.private_subnet_ids
}

# Lambda Outputs
output "api_gateway_url" {
  description = "API Gateway URL to access the application"
  value       = module.lambda.api_gateway_url
}

output "web_lambda_function_name" {
  description = "Web Lambda function name"
  value       = module.lambda.web_function_name
}

output "sync_lambda_function_name" {
  description = "Sync Lambda function name"
  value       = module.lambda.sync_function_name
}

output "web_lambda_arn" {
  description = "Web Lambda function ARN"
  value       = module.lambda.web_function_arn
}

output "sync_lambda_arn" {
  description = "Sync Lambda function ARN"
  value       = module.lambda.sync_function_arn
}

# ECR Outputs
output "ecr_repository_url" {
  description = "ECR repository URL for pushing container images"
  value       = module.lambda.ecr_repository_url
}

# EFS Outputs
output "efs_file_system_id" {
  description = "EFS file system ID"
  value       = module.efs.file_system_id
}

output "efs_access_point_id" {
  description = "EFS access point ID"
  value       = module.efs.access_point_id
}

output "efs_backup_vault" {
  description = "AWS Backup vault name for EFS backups"
  value       = module.efs.backup_vault_name
}

output "efs_backup_plan_id" {
  description = "AWS Backup plan ID"
  value       = module.efs.backup_plan_id
}

# IAM Outputs
output "lambda_execution_role_arn" {
  description = "ARN of the Lambda execution role"
  value       = module.lambda_iam.lambda_execution_role_arn
}

# CloudWatch Outputs
output "web_log_group" {
  description = "CloudWatch log group name for web Lambda"
  value       = "/aws/lambda/${var.project_name}-${var.environment}-web"
}

output "sync_log_group" {
  description = "CloudWatch log group name for sync Lambda"
  value       = "/aws/lambda/${var.project_name}-${var.environment}-sync"
}

# Deployment Instructions
output "deployment_instructions" {
  description = "Instructions to build and deploy Lambda container images"
  value       = <<-EOT
    # Build and push Lambda container images

    ## 1. Build the web Lambda image
    docker build -f Dockerfile.lambda -t ${var.project_name}-web:latest ../..

    ## 2. Build the sync Lambda image (uses same Dockerfile)
    docker build -f Dockerfile.lambda -t ${var.project_name}-sync:latest ../..

    ## 3. Login to ECR
    aws ecr get-login-password --region ${var.aws_region} | docker login --username AWS --password-stdin ${module.lambda.ecr_repository_url}

    ## 4. Tag images
    docker tag ${var.project_name}-web:latest ${module.lambda.ecr_repository_url}:web-latest
    docker tag ${var.project_name}-sync:latest ${module.lambda.ecr_repository_url}:sync-latest

    ## 5. Push images
    docker push ${module.lambda.ecr_repository_url}:web-latest
    docker push ${module.lambda.ecr_repository_url}:sync-latest

    ## 6. Update Lambda functions
    aws lambda update-function-code \
      --function-name ${module.lambda.web_function_name} \
      --image-uri ${module.lambda.ecr_repository_url}:web-latest \
      --region ${var.aws_region}

    aws lambda update-function-code \
      --function-name ${module.lambda.sync_function_name} \
      --image-uri ${module.lambda.ecr_repository_url}:sync-latest \
      --region ${var.aws_region}
  EOT
}

output "access_instructions" {
  description = "Instructions to access and monitor the application"
  value       = <<-EOT
    Application URL: ${module.lambda.api_gateway_url}

    View web Lambda logs:
      aws logs tail /aws/lambda/${var.project_name}-${var.environment}-web --follow --region ${var.aws_region}

    View sync Lambda logs:
      aws logs tail /aws/lambda/${var.project_name}-${var.environment}-sync --follow --region ${var.aws_region}

    Invoke sync Lambda manually:
      aws lambda invoke \
        --function-name ${module.lambda.sync_function_name} \
        --payload '{"source":"aws.events","detail-type":"Scheduled Event"}' \
        --region ${var.aws_region} \
        response.json
  EOT
}

output "cost_estimate" {
  description = "Estimated monthly costs for Lambda deployment"
  value       = <<-EOT
    Lambda-based deployment estimated monthly costs:

    Fixed costs:
    - API Gateway: ~$1/month (low traffic)
    - EFS: ~$0.30/GB-month (storage only)
    - VPC Endpoints: ~$7/month (Inspector + Logs + ECR)

    Variable costs (usage-dependent):
    - Lambda invocations: ~$0.20/1M requests
    - Lambda compute: First 400,000 GB-seconds free/month
    - CloudWatch Logs: ~$0.50/GB ingested

    Estimated total: $2-8/month for low-traffic usage
    (vs. ~$102/month for ECS Fargate deployment)

    Cost savings: 92-98% reduction
  EOT
}
