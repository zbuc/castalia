# CloudWatch Cost Monitoring for VPC Endpoints
#
# This module creates CloudWatch alarms to monitor VPC endpoint data transfer
# and estimated costs, with SNS email notifications.

data "aws_region" "current" {}

# ===== SNS Topic for Cost Alerts =====

resource "aws_sns_topic" "cost_alerts" {
  count = var.enable_cost_monitoring ? 1 : 0

  name              = "${var.project_name}-${var.environment}-cost-alerts"
  display_name      = "Castalia VPC Endpoint Cost Alerts"
  kms_master_key_id = "alias/aws/sns"  # Encrypt notifications

  tags = {
    Name = "${var.project_name}-${var.environment}-cost-alerts"
  }
}

resource "aws_sns_topic_subscription" "cost_alerts_email" {
  count = var.enable_cost_monitoring && var.alert_email != "" ? 1 : 0

  topic_arn = aws_sns_topic.cost_alerts[0].arn
  protocol  = "email"
  endpoint  = var.alert_email
}

# ===== CloudWatch Alarms =====

# Alarm 1: High daily data transfer across all VPC endpoints (Warning level)
resource "aws_cloudwatch_metric_alarm" "vpc_endpoints_data_high" {
  count = var.enable_cost_monitoring ? 1 : 0

  alarm_name          = "${var.project_name}-${var.environment}-vpc-endpoints-data-high"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = "1"
  metric_name         = "BytesProcessed"
  namespace           = "AWS/PrivateLink"
  period              = "86400"  # 1 day in seconds
  statistic           = "Sum"
  threshold           = var.daily_data_threshold_gb * 1073741824  # Convert GB to bytes
  alarm_description   = "VPC endpoint data transfer exceeded ${var.daily_data_threshold_gb}GB/day (~$${var.daily_data_threshold_gb * 0.01}/day)"
  treat_missing_data  = "notBreaching"

  alarm_actions = [aws_sns_topic.cost_alerts[0].arn]

  dimensions = {
    ServiceName = "com.amazonaws.${data.aws_region.current.name}.ec2"
  }

  tags = {
    Name      = "${var.project_name}-${var.environment}-vpc-data-high"
    Severity  = "Warning"
    CostType  = "DataTransfer"
  }
}

# Alarm 2: Critical daily data transfer (Double the warning threshold)
resource "aws_cloudwatch_metric_alarm" "vpc_endpoints_data_critical" {
  count = var.enable_cost_monitoring ? 1 : 0

  alarm_name          = "${var.project_name}-${var.environment}-vpc-endpoints-data-critical"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = "1"
  metric_name         = "BytesProcessed"
  namespace           = "AWS/PrivateLink"
  period              = "86400"  # 1 day
  statistic           = "Sum"
  threshold           = (var.daily_data_threshold_gb * 2) * 1073741824  # 2x warning threshold
  alarm_description   = "CRITICAL: VPC endpoint data transfer exceeded ${var.daily_data_threshold_gb * 2}GB/day (~$${var.daily_data_threshold_gb * 2 * 0.01}/day)"
  treat_missing_data  = "notBreaching"

  alarm_actions = [aws_sns_topic.cost_alerts[0].arn]

  dimensions = {
    ServiceName = "com.amazonaws.${data.aws_region.current.name}.ec2"
  }

  tags = {
    Name      = "${var.project_name}-${var.environment}-vpc-data-critical"
    Severity  = "Critical"
    CostType  = "DataTransfer"
  }
}

# Alarm 3: Individual endpoint monitoring (per endpoint)
resource "aws_cloudwatch_metric_alarm" "vpc_endpoint_individual" {
  for_each = var.enable_cost_monitoring ? var.vpc_endpoint_ids : {}

  alarm_name          = "${var.project_name}-${var.environment}-vpc-endpoint-${each.key}-high-usage"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = "1"
  metric_name         = "BytesProcessed"
  namespace           = "AWS/PrivateLink"
  period              = "86400"  # 1 day
  statistic           = "Sum"
  threshold           = var.per_endpoint_threshold_gb * 1073741824  # Convert GB to bytes
  alarm_description   = "VPC endpoint ${each.key} data transfer exceeded ${var.per_endpoint_threshold_gb}GB/day"
  treat_missing_data  = "notBreaching"

  alarm_actions = [aws_sns_topic.cost_alerts[0].arn]

  dimensions = {
    VpcEndpointId = each.value
  }

  tags = {
    Name         = "${var.project_name}-${var.environment}-${each.key}-high-usage"
    Severity     = "Warning"
    EndpointName = each.key
  }
}

# Alarm 4: Estimated monthly cost
resource "aws_cloudwatch_metric_alarm" "estimated_monthly_cost" {
  count = var.enable_cost_monitoring ? 1 : 0

  alarm_name          = "${var.project_name}-${var.environment}-vpc-endpoints-monthly-cost"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = "1"
  threshold           = var.monthly_cost_threshold
  alarm_description   = "Estimated monthly VPC endpoint cost exceeds $${var.monthly_cost_threshold}"
  treat_missing_data  = "notBreaching"

  alarm_actions = [aws_sns_topic.cost_alerts[0].arn]

  # Calculate estimated monthly cost using metric math
  # Formula: (daily_bytes / 1GB) * $0.01 * 30 days + ($7.20 * num_interface_endpoints)
  metric_query {
    id          = "m1"
    return_data = false

    metric {
      metric_name = "BytesProcessed"
      namespace   = "AWS/PrivateLink"
      period      = "86400"  # 1 day
      stat        = "Sum"

      dimensions = {
        ServiceName = "com.amazonaws.${data.aws_region.current.name}.ec2"
      }
    }
  }

  metric_query {
    id          = "estimated_cost"
    expression  = "((m1 / 1073741824) * 0.01 * 30) + (7.20 * ${length(var.vpc_endpoint_ids)})"
    label       = "Estimated Monthly Cost (USD)"
    return_data = true
  }

  tags = {
    Name     = "${var.project_name}-${var.environment}-monthly-cost"
    Severity = "Warning"
    CostType = "EstimatedTotal"
  }
}

# ===== CloudWatch Dashboard (Optional) =====

resource "aws_cloudwatch_dashboard" "vpc_endpoints" {
  count = var.enable_cost_monitoring && var.create_dashboard ? 1 : 0

  dashboard_name = "${var.project_name}-${var.environment}-vpc-endpoint-costs"

  dashboard_body = jsonencode({
    widgets = [
      # Widget 1: Data Transfer by Endpoint (Last 7 days)
      {
        type = "metric"
        properties = {
          title  = "VPC Endpoint Data Transfer (Last 7 Days)"
          region = data.aws_region.current.name
          period = 86400  # 1 day
          stat   = "Sum"
          metrics = [
            for key, id in var.vpc_endpoint_ids : [
              "AWS/PrivateLink", "BytesProcessed",
              { VpcEndpointId = id, label = key, stat = "Sum" }
            ]
          ]
          yAxis = {
            left = {
              label = "Bytes"
            }
          }
        }
      },
      # Widget 2: Estimated Daily Cost
      {
        type = "metric"
        properties = {
          title  = "Estimated Daily Cost (USD)"
          region = data.aws_region.current.name
          period = 86400
          metrics = [[
            {
              expression = "(m1 / 1073741824) * 0.01"
              label      = "Data Transfer Cost/Day"
              id         = "cost_calc"
            }
          ], [
            "AWS/PrivateLink",
            "BytesProcessed",
            {
              stat    = "Sum"
              id      = "m1"
              visible = false
            }
          ]]
          yAxis = {
            left = {
              label = "Cost (USD)"
            }
          }
        }
      },
      # Widget 3: Monthly Cost Projection
      {
        type = "metric"
        properties = {
          title  = "Projected Monthly Cost (USD)"
          region = data.aws_region.current.name
          period = 86400
          metrics = [[
            {
              expression = "((m1 / 1073741824) * 0.01 * 30) + (7.20 * ${length(var.vpc_endpoint_ids)})"
              label      = "Est. Monthly Cost"
              id         = "monthly_cost"
            }
          ], [
            "AWS/PrivateLink",
            "BytesProcessed",
            {
              stat    = "Sum"
              id      = "m1"
              visible = false
            }
          ]]
          yAxis = {
            left = {
              label = "Cost (USD)"
              min   = 0
            }
          }
          annotations = {
            horizontal = [
              {
                label = "Budget Threshold"
                value = var.monthly_cost_threshold
                color = "#d62728"
              }
            ]
          }
        }
      },
      # Widget 4: Number of Alarms in Alarm State
      {
        type = "metric"
        properties = {
          title  = "Cost Alarms Status"
          region = data.aws_region.current.name
          period = 300
          metrics = [
            ["AWS/CloudWatch", "AlarmState", { stat = "Sum" }]
          ]
        }
      }
    ]
  })
}
