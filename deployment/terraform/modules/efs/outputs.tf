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
