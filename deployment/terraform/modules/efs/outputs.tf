output "file_system_id" {
  description = "EFS file system ID"
  value       = aws_efs_file_system.main.id
}

output "file_system_arn" {
  description = "EFS file system ARN"
  value       = aws_efs_file_system.main.arn
}

output "access_point_id" {
  description = "EFS access point ID"
  value       = aws_efs_access_point.main.id
}

output "access_point_arn" {
  description = "EFS access point ARN"
  value       = aws_efs_access_point.main.arn
}

output "security_group_id" {
  description = "Security group ID for EFS"
  value       = aws_security_group.efs.id
}

output "mount_target_ids" {
  description = "EFS mount target IDs (ensures they're created before Lambda)"
  value       = aws_efs_mount_target.main[*].id
}

output "backup_vault_name" {
  description = "AWS Backup vault name"
  value       = var.enable_backups ? aws_backup_vault.main[0].name : null
}

output "backup_plan_id" {
  description = "AWS Backup plan ID"
  value       = var.enable_backups ? aws_backup_plan.main[0].id : null
}

output "backup_kms_key_arn" {
  description = "KMS key ARN used for backup encryption"
  value       = var.enable_backups ? aws_kms_key.backup[0].arn : null
}

output "backup_kms_key_id" {
  description = "KMS key ID used for backup encryption"
  value       = var.enable_backups ? aws_kms_key.backup[0].key_id : null
}
