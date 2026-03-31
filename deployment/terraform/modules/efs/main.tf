# EFS File System
resource "aws_efs_file_system" "main" {
  creation_token = "${var.project_name}-${var.environment}-db"
  encrypted      = true

  performance_mode = "generalPurpose"
  throughput_mode  = "bursting"

  lifecycle_policy {
    transition_to_ia = "AFTER_30_DAYS"
  }

  tags = {
    Name = "${var.project_name}-${var.environment}-db"
  }
}

# Security Group for EFS
resource "aws_security_group" "efs" {
  name        = "${var.project_name}-${var.environment}-efs-sg"
  description = "Security group for EFS mount targets"
  vpc_id      = var.vpc_id

  egress {
    description = "Allow all outbound"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "${var.project_name}-${var.environment}-efs-sg"
  }
}

# Separate rule for Lambda ingress (breaks circular dependency)
resource "aws_security_group_rule" "efs_from_lambda" {
  type                     = "ingress"
  from_port                = 2049
  to_port                  = 2049
  protocol                 = "tcp"
  security_group_id        = aws_security_group.efs.id
  source_security_group_id = var.lambda_security_group_id
  description              = "NFS from Lambda"
}

# EFS Mount Targets (one per private subnet)
resource "aws_efs_mount_target" "main" {
  count = length(var.private_subnet_ids)

  file_system_id  = aws_efs_file_system.main.id
  subnet_id       = var.private_subnet_ids[count.index]
  security_groups = [aws_security_group.efs.id]
}

# Wait for mount targets to be available before creating access point
# EFS mount targets need time to transition from "creating" to "available"
resource "time_sleep" "wait_for_mount_targets" {
  depends_on = [aws_efs_mount_target.main]

  create_duration = "90s"
}

# Access Point for Lambda
resource "aws_efs_access_point" "main" {
  file_system_id = aws_efs_file_system.main.id

  root_directory {
    path = "/castalia"

    creation_info {
      owner_gid   = 0
      owner_uid   = 0
      permissions = "777"
    }
  }

  posix_user {
    gid = 0
    uid = 0
  }

  depends_on = [time_sleep.wait_for_mount_targets]

  tags = {
    Name = "${var.project_name}-${var.environment}-access-point"
  }
}

# Backup policy (enables AWS Backup automatic backups)
resource "aws_efs_backup_policy" "main" {
  count = var.enable_backups ? 1 : 0

  file_system_id = aws_efs_file_system.main.id

  backup_policy {
    status = "ENABLED"
  }
}

# KMS key for AWS Backup encryption (multi-region)
resource "aws_kms_key" "backup" {
  count = var.enable_backups ? 1 : 0

  description             = "Multi-region KMS key for ${var.project_name} ${var.environment} EFS backups"
  deletion_window_in_days = 30
  enable_key_rotation     = true
  multi_region            = true

  # Key policy allowing AWS Backup service to use this key
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "Enable IAM User Permissions"
        Effect = "Allow"
        Principal = {
          AWS = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:root"
        }
        Action   = "kms:*"
        Resource = "*"
      },
      {
        Sid    = "Allow AWS Backup to use the key"
        Effect = "Allow"
        Principal = {
          Service = "backup.amazonaws.com"
        }
        Action = [
          "kms:CreateGrant",
          "kms:DescribeKey",
          "kms:GenerateDataKey",
          "kms:Decrypt"
        ]
        Resource = "*"
      }
    ]
  })

  tags = {
    Name = "${var.project_name}-${var.environment}-backup-kms"
  }
}

resource "aws_kms_alias" "backup" {
  count = var.enable_backups ? 1 : 0

  name          = "alias/${var.project_name}-${var.environment}-backup"
  target_key_id = aws_kms_key.backup[0].key_id
}

# Data source for current AWS account ID
data "aws_caller_identity" "current" {}

# AWS Backup vault for EFS backups
resource "aws_backup_vault" "main" {
  count = var.enable_backups ? 1 : 0

  name        = "${var.project_name}-${var.environment}-efs-backup"
  kms_key_arn = aws_kms_key.backup[0].arn

  tags = {
    Name = "${var.project_name}-${var.environment}-efs-backup"
  }
}

# AWS Backup plan with configurable retention
resource "aws_backup_plan" "main" {
  count = var.enable_backups ? 1 : 0

  name = "${var.project_name}-${var.environment}-efs-backup"

  rule {
    rule_name         = "daily_backup"
    target_vault_name = aws_backup_vault.main[0].name
    schedule          = "cron(0 5 * * ? *)" # Daily at 5 AM UTC

    lifecycle {
      delete_after = var.backup_retention_days
    }

    recovery_point_tags = {
      Environment = var.environment
      Project     = var.project_name
    }
  }

  tags = {
    Name = "${var.project_name}-${var.environment}-efs-backup"
  }
}

# IAM role for AWS Backup
resource "aws_iam_role" "backup" {
  count = var.enable_backups ? 1 : 0

  name = "${var.project_name}-${var.environment}-backup-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "backup.amazonaws.com"
        }
      }
    ]
  })

  tags = {
    Name = "${var.project_name}-${var.environment}-backup-role"
  }
}

# Attach AWS managed backup policy
resource "aws_iam_role_policy_attachment" "backup" {
  count = var.enable_backups ? 1 : 0

  role       = aws_iam_role.backup[0].name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSBackupServiceRolePolicyForBackup"
}

resource "aws_iam_role_policy_attachment" "restore" {
  count = var.enable_backups ? 1 : 0

  role       = aws_iam_role.backup[0].name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSBackupServiceRolePolicyForRestores"
}

# Backup selection - which EFS to backup
resource "aws_backup_selection" "main" {
  count = var.enable_backups ? 1 : 0

  name         = "${var.project_name}-${var.environment}-efs"
  iam_role_arn = aws_iam_role.backup[0].arn
  plan_id      = aws_backup_plan.main[0].id

  resources = [
    aws_efs_file_system.main.arn
  ]
}
