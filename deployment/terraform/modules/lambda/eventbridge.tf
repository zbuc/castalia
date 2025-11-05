# EventBridge configuration for Inspector findings sync

# EventBridge Rule for Inspector Findings
resource "aws_cloudwatch_event_rule" "inspector_findings" {
  name        = "${var.project_name}-${var.environment}-inspector-findings"
  description = "Capture Inspector findings for production resources"

  event_pattern = jsonencode({
    source      = ["aws.inspector2"]
    detail-type = ["Inspector2 Finding"]
    detail = {
      resources = {
        tags = {
          ComplianceEnvironment = ["prod"]
        }
      }
      # Optional: Filter by severity
      severity = var.inspector_severity_filter
    }
  })

  tags = {
    Name = "${var.project_name}-${var.environment}-inspector-rule"
  }
}

# EventBridge Target - Lambda Sync Function
resource "aws_cloudwatch_event_target" "lambda_sync" {
  rule      = aws_cloudwatch_event_rule.inspector_findings.name
  target_id = "CastaliaSync"
  arn       = aws_lambda_function.sync.arn
}

# Lambda permission for EventBridge (Inspector findings)
resource "aws_lambda_permission" "allow_eventbridge_inspector" {
  statement_id  = "AllowExecutionFromEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.sync.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.inspector_findings.arn
}

# Optional: Scheduled sync for full refresh
resource "aws_cloudwatch_event_rule" "scheduled_sync" {
  count = var.enable_scheduled_sync ? 1 : 0

  name        = "${var.project_name}-${var.environment}-scheduled-sync"
  description = "Periodic full sync of Inspector findings"

  # Run every 6 hours by default
  schedule_expression = var.sync_schedule_expression

  tags = {
    Name = "${var.project_name}-${var.environment}-scheduled-sync"
  }
}

# Scheduled sync target
resource "aws_cloudwatch_event_target" "scheduled_sync" {
  count = var.enable_scheduled_sync ? 1 : 0

  rule      = aws_cloudwatch_event_rule.scheduled_sync[0].name
  target_id = "CastaliaScheduledSync"
  arn       = aws_lambda_function.sync.arn
}

# Lambda permission for EventBridge (scheduled sync)
resource "aws_lambda_permission" "allow_eventbridge_scheduled" {
  count = var.enable_scheduled_sync ? 1 : 0

  statement_id  = "AllowExecutionFromEventBridgeSchedule"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.sync.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.scheduled_sync[0].arn
}
