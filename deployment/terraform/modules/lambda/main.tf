# Lambda module for Castalia
# Deploys Flask web app and Inspector sync function

# Data source for current region and account
data "aws_region" "current" {}
data "aws_caller_identity" "current" {}

# ECR Repository for Lambda container images
resource "aws_ecr_repository" "main" {
  name                 = "${var.project_name}-${var.environment}"
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  encryption_configuration {
    encryption_type = "AES256"
  }

  tags = {
    Name = "${var.project_name}-${var.environment}"
  }
}

# ECR Repository Policy to allow Lambda to pull images
resource "aws_ecr_repository_policy" "main" {
  repository = aws_ecr_repository.main.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "LambdaECRImageRetrievalPolicy"
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
        Action = [
          "ecr:BatchGetImage",
          "ecr:GetDownloadUrlForLayer"
        ]
      }
    ]
  })
}

# ECR Lifecycle Policy
resource "aws_ecr_lifecycle_policy" "main" {
  repository = aws_ecr_repository.main.name

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Keep last 10 images"
        selection = {
          tagStatus     = "any"
          countType     = "imageCountMoreThan"
          countNumber   = 10
        }
        action = {
          type = "expire"
        }
      }
    ]
  })
}

# CloudWatch Log Group for Lambda functions
resource "aws_cloudwatch_log_group" "web" {
  name              = "/aws/lambda/${var.project_name}-${var.environment}-web"
  retention_in_days = var.log_retention_days

  tags = {
    Name = "${var.project_name}-${var.environment}-web-logs"
  }
}

resource "aws_cloudwatch_log_group" "sync" {
  name              = "/aws/lambda/${var.project_name}-${var.environment}-sync"
  retention_in_days = var.log_retention_days

  tags = {
    Name = "${var.project_name}-${var.environment}-sync-logs"
  }
}

# Lambda Function for Web App (Flask)
resource "aws_lambda_function" "web" {
  function_name = "${var.project_name}-${var.environment}-web"
  role          = var.lambda_execution_role_arn

  package_type  = "Image"
  image_uri     = var.web_image_uri != "" ? var.web_image_uri : "${aws_ecr_repository.main.repository_url}:latest"

  memory_size = var.web_memory_size
  timeout     = var.web_timeout

  environment {
    variables = {
      DB_PATH   = "/mnt/efs/triage.db"
      FLASK_ENV = var.environment
    }
  }

  file_system_config {
    arn              = var.efs_access_point_arn
    local_mount_path = "/mnt/efs"
  }

  vpc_config {
    subnet_ids         = var.private_subnet_ids
    security_group_ids = [var.lambda_security_group_id]
  }

  # Wait for EFS mount targets
  depends_on = [
    aws_cloudwatch_log_group.web
  ]

  tags = {
    Name = "${var.project_name}-${var.environment}-web"
  }
}

# Lambda Function for Inspector Sync
resource "aws_lambda_function" "sync" {
  function_name = "${var.project_name}-${var.environment}-sync"
  role          = var.lambda_execution_role_arn

  package_type  = "Image"
  image_uri     = var.sync_image_uri != "" ? var.sync_image_uri : "${aws_ecr_repository.main.repository_url}:latest"

  # Override command to use sync handler
  image_config {
    command = ["lambda.sync_handler.lambda_handler"]
  }

  memory_size = var.sync_memory_size
  timeout     = var.sync_timeout

  environment {
    variables = {
      DB_PATH           = "/mnt/efs/triage.db"
      SYNC_DAYS_BACK    = var.sync_days_back
      PUSH_SUPPRESSIONS = var.push_suppressions ? "true" : "false"
    }
  }

  file_system_config {
    arn              = var.efs_access_point_arn
    local_mount_path = "/mnt/efs"
  }

  vpc_config {
    subnet_ids         = var.private_subnet_ids
    security_group_ids = [var.lambda_security_group_id]
  }

  depends_on = [
    aws_cloudwatch_log_group.sync
  ]

  tags = {
    Name = "${var.project_name}-${var.environment}-sync"
  }
}

# Lambda permission for API Gateway
resource "aws_lambda_permission" "api_gateway" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.web.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.main.execution_arn}/*/*"
}

# API Gateway HTTP API
resource "aws_apigatewayv2_api" "main" {
  name          = "${var.project_name}-${var.environment}"
  protocol_type = "HTTP"
  description   = "Castalia vulnerability triage interface"

  cors_configuration {
    allow_origins = var.cors_allow_origins
    allow_methods = ["GET", "POST", "PUT", "DELETE", "OPTIONS"]
    allow_headers = ["*"]
    max_age       = 3600
  }

  tags = {
    Name = "${var.project_name}-${var.environment}-api"
  }
}

# API Gateway Integration with Lambda
resource "aws_apigatewayv2_integration" "lambda_web" {
  api_id = aws_apigatewayv2_api.main.id

  integration_type   = "AWS_PROXY"
  integration_uri    = aws_lambda_function.web.invoke_arn
  integration_method = "POST"
  payload_format_version = "2.0"
}

# API Gateway Route (catch-all)
resource "aws_apigatewayv2_route" "default" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "$default"
  target    = "integrations/${aws_apigatewayv2_integration.lambda_web.id}"
}

# API Gateway Stage
resource "aws_apigatewayv2_stage" "main" {
  api_id      = aws_apigatewayv2_api.main.id
  name        = "$default"
  auto_deploy = true

  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.api_gateway.arn
    format = jsonencode({
      requestId      = "$context.requestId"
      ip             = "$context.identity.sourceIp"
      requestTime    = "$context.requestTime"
      httpMethod     = "$context.httpMethod"
      routeKey       = "$context.routeKey"
      status         = "$context.status"
      protocol       = "$context.protocol"
      responseLength = "$context.responseLength"
    })
  }

  tags = {
    Name = "${var.project_name}-${var.environment}-api-stage"
  }
}

# CloudWatch Log Group for API Gateway
resource "aws_cloudwatch_log_group" "api_gateway" {
  name              = "/aws/apigateway/${var.project_name}-${var.environment}"
  retention_in_days = var.log_retention_days

  tags = {
    Name = "${var.project_name}-${var.environment}-api-logs"
  }
}

# Optional: Custom domain name (requires ACM certificate)
resource "aws_apigatewayv2_domain_name" "main" {
  count = var.custom_domain_name != "" ? 1 : 0

  domain_name = var.custom_domain_name

  domain_name_configuration {
    certificate_arn = var.certificate_arn
    endpoint_type   = "REGIONAL"
    security_policy = "TLS_1_2"
  }

  tags = {
    Name = "${var.project_name}-${var.environment}-domain"
  }
}

# API Gateway domain mapping
resource "aws_apigatewayv2_api_mapping" "main" {
  count = var.custom_domain_name != "" ? 1 : 0

  api_id      = aws_apigatewayv2_api.main.id
  domain_name = aws_apigatewayv2_domain_name.main[0].id
  stage       = aws_apigatewayv2_stage.main.id
}
