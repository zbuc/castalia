# Castalia Terraform Deployment

Infrastructure as Code for deploying Castalia on AWS Lambda.

## Architecture

This Terraform configuration deploys a serverless, cost-optimized architecture:

- **Lambda Functions** with AWS Lambda Web Adapter for Flask app
- **API Gateway HTTP API** for public access
- **VPC** with private subnets only (no NAT Gateway)
- **VPC Endpoints** for AWS service access (Inspector, CloudWatch, ECR, S3)
- **EFS** for persistent SQLite database storage
- **ECR** for Lambda container images
- **IAM roles** with least-privilege permissions for Inspector and EFS
- **EventBridge** for real-time Inspector findings sync
- **CloudWatch** logs with configurable retention

### Cost Comparison

| Architecture      | Monthly Cost | Use Case                      |
| ----------------- | ------------ | ----------------------------- |
| **Lambda (this)** | **$2-8**     | Low traffic, sporadic usage   |
| ECS Fargate       | $102         | Always-on, consistent traffic |

**Cost savings: 92-98% reduction**

Key optimizations:

- True scale-to-zero with Lambda
- No NAT Gateway ($33/month savings) - uses VPC Endpoints instead
- No ALB ($20/month savings) - uses API Gateway HTTP API
- Event-driven sync eliminates polling sidecar

## Prerequisites

1. **Terraform** >= 1.0

   ```bash
   # Install Terraform
   brew install terraform  # macOS
   # or download from https://www.terraform.io/downloads
   ```

2. **AWS CLI** configured

   ```bash
   aws configure
   ```

3. **IAM Policies** for Terraform deployment (see below)

4. **Docker** (for building Lambda images)

   ```bash
   docker --version
   ```

5. **AWS Permissions** - See IAM Setup section below

## IAM Setup for Terraform Deployment

AWS IAM policies have size limits (6,144 characters for managed policies). To handle the comprehensive permissions needed for Terraform, we split them into multiple managed policies and attach them to an **IAM role** that you assume for deployments.

### Why Use a Role Instead of Direct User Permissions?

**Security Benefits:**

- ✅ **Temporary credentials** - Role sessions expire (1-12 hours), reducing credential exposure
- ✅ **Audit trail** - Every role assumption is logged in CloudTrail
- ✅ **MFA support** - Can require MFA for role assumption (optional)
- ✅ **Principle of least privilege** - Elevated permissions only when actively deploying

### Automated Setup (Recommended)

Use the provided script to create the role and policies:

```bash
cd deployment/terraform

# Make script executable
chmod +x apply-policies.sh

# Create role that your IAM user can assume
./apply-policies.sh <your-iam-username>

# Example:
./apply-policies.sh castalia_dev

# If using 1Password AWS wrapper:
AWS_CMD="op plugin run -- aws" ./apply-policies.sh castalia_dev
```

This creates:

1. **IAM Role**: `CastaliaTerraformDeployer` with trust policy allowing your user to assume it
2. **4 Managed Policies** attached to the role:
   - **CastaliaTerraformNetworking** - VPC, subnets, security groups, EFS
   - **CastaliaTerraformCompute** - Lambda functions, ECR repositories
   - **CastaliaTerraformIAM** - IAM roles and policies for Lambda execution
   - **CastaliaTerraformApiLogging** - API Gateway, CloudWatch Logs, EventBridge

### Using the Role for Deployment

After setup, you need to assume the role to get elevated permissions for Terraform.

**Note:** The Terraform provider in `main.tf` includes an `assume_role` block that automatically assumes the deployment role. This works with both standard AWS credentials and credential providers like 1Password.

#### Option 1: AWS Profile with Role Assumption

Add the role profile to your AWS config file (`~/.aws/config`):

```ini
[profile castalia-deployer]
role_arn = arn:aws:iam::851725647446:role/CastaliaTerraformDeployer
source_profile = default  # Your existing AWS profile
region = us-east-2
```

**Verify it works:**

```bash
AWS_PROFILE=castalia-deployer aws sts get-caller-identity
# Should show: arn:aws:sts::851725647446:assumed-role/CastaliaTerraformDeployer/...
```

**Use with Terraform:**

```bash
# Run terraform with the role
AWS_PROFILE=castalia-deployer terraform plan
AWS_PROFILE=castalia-deployer terraform apply

# Or export it for your session
export AWS_PROFILE=castalia-deployer
terraform plan
terraform apply
unset AWS_PROFILE  # When done
```

#### Option 2: 1Password AWS Plugin

If you use 1Password's AWS plugin for credential management, the Terraform provider's `assume_role` block handles role assumption automatically:

```bash
# No profile needed - just run through the plugin wrapper
op plugin run -- terraform plan
op plugin run -- terraform apply

# The provider assumes the role using your base credentials
# Verify you're using the role:
op plugin run -- aws sts get-caller-identity
# Should show: assumed-role/CastaliaTerraformDeployer
```

**Why this works:** The `assume_role` block in `main.tf` uses your base user credentials (injected by 1Password) to assume the deployment role automatically.

#### Option 3: aws-vault

If you prefer aws-vault for credential management:

```bash
# Configure aws-vault with the role
aws-vault add castalia-deployer

# Run terraform with the role
aws-vault exec castalia-deployer -- terraform plan
aws-vault exec castalia-deployer -- terraform apply
```

#### Option 4: Manual Role Assumption

For one-off usage:

```bash
# Assume the role and get temporary credentials
CREDS=$(aws sts assume-role \
  --role-arn arn:aws:iam::851725647446:role/CastaliaTerraformDeployer \
  --role-session-name terraform-deploy \
  --query 'Credentials.[AccessKeyId,SecretAccessKey,SessionToken]' \
  --output text)

# Export the credentials
export AWS_ACCESS_KEY_ID=$(echo $CREDS | awk '{print $1}')
export AWS_SECRET_ACCESS_KEY=$(echo $CREDS | awk '{print $2}')
export AWS_SESSION_TOKEN=$(echo $CREDS | awk '{print $3}')

# Run terraform
terraform apply

# Clean up
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
```

### Manual Setup

If you prefer manual setup via AWS Console:

1. **Create Policies** - IAM → Policies → Create Policy

   - Copy content from: `policy-networking.json`, `policy-compute.json`, `policy-iam.json`, `policy-api-logging.json`
   - Name them: `CastaliaTerraformNetworking`, `CastaliaTerraformCompute`, etc.

2. **Create Role** - IAM → Roles → Create Role

   - Trusted entity type: AWS account → This account
   - Add the 4 policies created above
   - Role name: `CastaliaTerraformDeployer`

3. **Update Trust Policy** - Add your user to the trust policy:
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Principal": {
           "AWS": "arn:aws:iam::851725647446:user/your-username"
         },
         "Action": "sts:AssumeRole"
       }
     ]
   }
   ```

### Cleanup

To remove the role and all policies:

```bash
chmod +x cleanup-policies.sh
./cleanup-policies.sh
```

### Security Features

All policies follow AWS least-privilege best practices:

- **ARN restrictions**: Resources scoped to `castalia-*` naming pattern
- **Regional restriction**: EC2 resources limited to `us-east-2`
- **Service-linked roles**: IAM CreateServiceLinkedRole restricted to EFS and Lambda services only
- **No wildcards** except where AWS APIs require account-level permissions (e.g., List operations)
- **Role-based access**: Temporary credentials with session expiration

## Quick Reference

**Always use the deployment role when running Terraform:**

### With Standard AWS Credentials

```bash
# Set profile for your session
export AWS_PROFILE=castalia-deployer

# Verify you're using the role
aws sts get-caller-identity
# Should show: assumed-role/CastaliaTerraformDeployer

# Run terraform commands
terraform plan
terraform apply
terraform destroy
```

### With 1Password AWS Plugin

The Terraform provider is configured to assume the role directly, so you don't need to set `AWS_PROFILE`:

```bash
# Run terraform through 1Password plugin
op plugin run -- terraform plan
op plugin run -- terraform apply
op plugin run -- terraform destroy

# Verify role assumption (should show assumed-role/CastaliaTerraformDeployer)
op plugin run -- aws sts get-caller-identity
```

**Note:** The `assume_role` block in `main.tf` handles role assumption for you when using 1Password.

## Quick Start

**Prerequisites:** Complete the [IAM Setup](#iam-setup-for-terraform-deployment) section above before proceeding.

### 1. Configure Variables

```bash
cd deployment/terraform

# Copy example config
cp terraform.tfvars.example terraform.tfvars

# Edit with your settings
vim terraform.tfvars
```

Key variables to set:

- `aws_region` - Your AWS region
- `web_image_uri` - Lambda web container image URI (from ECR)
- `sync_image_uri` - Lambda sync container image URI (from ECR)
- `enable_eventbridge_sync` - Enable real-time Inspector sync (default: true)

### 2. Build Lambda Container Images

```bash
# Navigate to project root
cd ../..

# Build Lambda image
docker build -f Dockerfile.lambda -t castalia-lambda:latest .

# Tag for ECR (you'll get ECR URL after terraform apply)
# See step 6 for pushing to ECR
```

### 3. Initialize Terraform

```bash
cd deployment/terraform
terraform init
```

This downloads provider plugins and initializes modules.

### 4. Review Plan

**Important:** Use the deployment role when running Terraform.

**With AWS Profile:**
```bash
AWS_PROFILE=castalia-deployer terraform plan
```

**With 1Password:**
```bash
op plugin run -- terraform plan
```

Review the resources that will be created (~30 resources).

### 5. Deploy Infrastructure

**With AWS Profile:**
```bash
AWS_PROFILE=castalia-deployer terraform apply
```

**With 1Password:**
```bash
op plugin run -- terraform apply
```

Type `yes` when prompted. Deployment takes ~3-5 minutes.

**Save the outputs** - you'll need them for the next steps:

- `ecr_repository_url`
- `api_gateway_url`
- `deployment_instructions`

### 6. Push Lambda Images to ECR

Use the output instructions or run:

```bash
# Get ECR URL from Terraform output
ECR_URL=$(terraform output -raw ecr_repository_url)
REGION=$(terraform output -raw aws_region)

# Login to ECR
aws ecr get-login-password --region $REGION | \
  docker login --username AWS --password-stdin $ECR_URL

# Tag and push web image
docker tag castalia-lambda:latest $ECR_URL:web-latest
docker push $ECR_URL:web-latest

# Tag and push sync image (same image, different tag)
docker tag castalia-lambda:latest $ECR_URL:sync-latest
docker push $ECR_URL:sync-latest
```

### 7. Update Lambda Functions

After pushing images, update the Lambda functions:

```bash
WEB_FUNCTION=$(terraform output -raw web_lambda_function_name)
SYNC_FUNCTION=$(terraform output -raw sync_lambda_function_name)

# Update web Lambda
aws lambda update-function-code \
  --function-name $WEB_FUNCTION \
  --image-uri $ECR_URL:web-latest \
  --region $REGION

# Update sync Lambda
aws lambda update-function-code \
  --function-name $SYNC_FUNCTION \
  --image-uri $ECR_URL:sync-latest \
  --region $REGION
```

### 8. Access Application

```bash
# Get API Gateway URL
terraform output api_gateway_url

# Open in browser
open $(terraform output -raw api_gateway_url)
```

**Note**: First request may take 5-15 seconds (Lambda cold start). Subsequent requests are fast.

## Module Structure

```
terraform/
├── main.tf                 # Root configuration
├── variables.tf            # Input variables
├── outputs.tf              # Output values
├── terraform.tfvars        # Your custom values (gitignored)
├── terraform.tfvars.example
└── modules/
    ├── vpc-lambda/         # Simplified VPC with VPC endpoints
    ├── lambda-iam/         # Lambda execution roles
    ├── efs/                # EFS file system with Lambda access
    └── lambda/             # Lambda functions, API Gateway, EventBridge
```

## State Management

### Local State (Default)

Terraform state is stored locally in `terraform.tfstate`.

**⚠️ Warning**: Don't commit `terraform.tfstate` to git!

### S3 Backend (Recommended for Production)

1. Create S3 bucket and DynamoDB table:

   ```bash
   aws s3 mb s3://your-terraform-state-bucket

   aws dynamodb create-table \
     --table-name terraform-state-lock \
     --attribute-definitions AttributeName=LockID,AttributeType=S \
     --key-schema AttributeName=LockID,KeyType=HASH \
     --billing-mode PAY_PER_REQUEST
   ```

2. Uncomment backend in `main.tf`:

   ```hcl
   backend "s3" {
     bucket         = "your-terraform-state-bucket"
     key            = "castalia/terraform.tfstate"
     region         = "us-east-2"
     encrypt        = true
     dynamodb_table = "terraform-state-lock"
   }
   ```

3. Initialize backend:
   ```bash
   terraform init -migrate-state
   ```

## Configuration Options

### EventBridge Real-Time Sync

```hcl
# terraform.tfvars
enable_eventbridge_sync = true
inspector_severity_filter = ["CRITICAL", "HIGH", "MEDIUM"]
```

Automatically syncs new Inspector findings as they're published. Filters by:

- Resource tag: `ComplianceEnvironment=prod` (hardcoded in EventBridge rule)
- Severity levels (configurable)

### Scheduled Full Sync

```hcl
# terraform.tfvars
enable_scheduled_sync = true
scheduled_sync_expression = "rate(1 day)"
```

Optional backup full sync runs on a schedule (e.g., daily).

### Lambda Memory and Timeout

```hcl
# terraform.tfvars
web_memory_size = 2048    # MB (default)
web_timeout = 60          # seconds (default)
sync_memory_size = 1024   # MB (default)
sync_timeout = 300        # seconds (default)
```

Adjust based on workload:

- Higher memory = more CPU and faster execution
- Web timeout: Time for Flask to respond
- Sync timeout: Time to process Inspector findings

### VPC Flow Logs

```hcl
# terraform.tfvars
enable_flow_logs = true
```

Enable for security monitoring and compliance (adds ~$5/month).

### VPC Endpoint Cost Monitoring

Enable CloudWatch alarms and SNS notifications to monitor VPC endpoint data transfer costs:

```hcl
# terraform.tfvars
enable_cost_monitoring    = true                      # Enable CloudWatch alarms
cost_alert_email          = "your-email@example.com"  # Email for cost alerts
daily_data_threshold_gb   = 50                        # Alert if >50GB/day (~$0.50/day)
per_endpoint_threshold_gb = 20                        # Alert if any endpoint >20GB/day
monthly_cost_threshold    = 40                        # Alert if estimated monthly cost >$40
create_cost_dashboard     = true                      # Create visualization dashboard
```

**What This Monitors:**

The monitoring module creates 4 CloudWatch alarms:

1. **High Daily Data Transfer** (Warning)
   - Triggers when total VPC endpoint data transfer exceeds `daily_data_threshold_gb` per day
   - Example: 50 GB/day ≈ $0.50/day data transfer cost

2. **Critical Daily Data Transfer**
   - Triggers at 2x the warning threshold
   - Example: 100 GB/day ≈ $1.00/day data transfer cost

3. **Per-Endpoint Monitoring**
   - Individual alarms for each VPC endpoint
   - Helps identify which service is causing high data transfer
   - Monitors: Inspector, CloudWatch Logs, ECR API, ECR DKR, S3

4. **Estimated Monthly Cost**
   - Calculates total monthly cost: (data transfer × $0.01/GB × 30 days) + (endpoint hourly fees)
   - Example: $40/month = ~$28.80 in endpoint fees + ~$11.20 in data transfer

**Email Notifications:**

After applying Terraform, you'll receive a confirmation email from AWS SNS. **You must confirm the subscription** to receive alerts.

**CloudWatch Dashboard:**

When `create_cost_dashboard = true`, a dashboard is created showing:
- VPC endpoint data transfer trends (last 7 days)
- Estimated daily cost
- Projected monthly cost with budget threshold line
- Alarm status

Access at: CloudWatch Console → Dashboards → `castalia-production-vpc-endpoint-costs`

**Viewing Alarms:**

```bash
# List all cost monitoring alarms
aws cloudwatch describe-alarms \
  --alarm-name-prefix castalia-production-vpc \
  --query 'MetricAlarms[*].[AlarmName,StateValue,Threshold]' \
  --output table

# Get current VPC endpoint data transfer (last 24 hours)
aws cloudwatch get-metric-statistics \
  --namespace AWS/PrivateLink \
  --metric-name BytesProcessed \
  --dimensions Name=ServiceName,Value=com.amazonaws.us-east-2.inspector2 \
  --start-time $(date -u -v-1d +%Y-%m-%dT%H:%M:%S) \
  --end-time $(date -u +%Y-%m-%dT%H:%M:%S) \
  --period 86400 \
  --statistics Sum
```

**Why Monitor VPC Endpoint Costs?**

VPC endpoints charge for:
- **Hourly fees**: $0.01/hour per Interface endpoint (~$7.20/month each)
- **Data transfer**: $0.01/GB processed

With 4 Interface endpoints, baseline cost is ~$28.80/month. Data transfer costs vary by usage:
- Low traffic (<10 GB/day): +$3/month
- Medium traffic (50 GB/day): +$15/month
- High traffic (100 GB/day): +$30/month

Monitoring prevents unexpected bills from excessive data transfer.

**Disabling Monitoring:**

```hcl
# terraform.tfvars
enable_cost_monitoring = false  # Removes alarms and dashboard
```

## Common Operations

### View Logs

```bash
# Get log group names
WEB_LOG_GROUP="/aws/lambda/$(terraform output -raw web_lambda_function_name)"
SYNC_LOG_GROUP="/aws/lambda/$(terraform output -raw sync_lambda_function_name)"

# Tail web Lambda logs
aws logs tail $WEB_LOG_GROUP --follow

# Tail sync Lambda logs
aws logs tail $SYNC_LOG_GROUP --follow

# Filter for errors
aws logs tail $WEB_LOG_GROUP --filter-pattern "ERROR" --follow
```

### Manual Inspector Sync

Trigger a full sync manually:

```bash
SYNC_FUNCTION=$(terraform output -raw sync_lambda_function_name)

aws lambda invoke \
  --function-name $SYNC_FUNCTION \
  --payload '{"source":"aws.events","detail-type":"Scheduled Event"}' \
  --region $(terraform output -raw aws_region) \
  response.json

cat response.json
```

### Test EventBridge Integration

Send a test Inspector finding event:

```bash
SYNC_FUNCTION=$(terraform output -raw sync_lambda_function_name)

aws lambda invoke \
  --function-name $SYNC_FUNCTION \
  --payload '{"source":"aws.inspector2","detail-type":"Inspector2 Finding","detail":{"findingArn":"test-arn","severity":"HIGH"}}' \
  response.json
```

### Deploy New Version

```bash
# Build new image
cd ../..
docker build -f Dockerfile.lambda -t castalia-lambda:latest .

# Push to ECR
cd deployment/terraform
ECR_URL=$(terraform output -raw ecr_repository_url)
REGION=$(terraform output -raw aws_region)

aws ecr get-login-password --region $REGION | \
  docker login --username AWS --password-stdin $ECR_URL

docker tag castalia-lambda:latest $ECR_URL:web-latest
docker tag castalia-lambda:latest $ECR_URL:sync-latest

docker push $ECR_URL:web-latest
docker push $ECR_URL:sync-latest

# Update Lambda functions
aws lambda update-function-code \
  --function-name $(terraform output -raw web_lambda_function_name) \
  --image-uri $ECR_URL:web-latest

aws lambda update-function-code \
  --function-name $(terraform output -raw sync_lambda_function_name) \
  --image-uri $ECR_URL:sync-latest
```

### Monitor Lambda Performance

```bash
# Get function metrics
aws cloudwatch get-metric-statistics \
  --namespace AWS/Lambda \
  --metric-name Duration \
  --dimensions Name=FunctionName,Value=$(terraform output -raw web_lambda_function_name) \
  --start-time $(date -u -v-1H +%Y-%m-%dT%H:%M:%S) \
  --end-time $(date -u +%Y-%m-%dT%H:%M:%S) \
  --period 300 \
  --statistics Average,Maximum

# Check invocation count
aws cloudwatch get-metric-statistics \
  --namespace AWS/Lambda \
  --metric-name Invocations \
  --dimensions Name=FunctionName,Value=$(terraform output -raw web_lambda_function_name) \
  --start-time $(date -u -v-1d +%Y-%m-%dT%H:%M:%S) \
  --end-time $(date -u +%Y-%m-%dT%H:%M:%S) \
  --period 3600 \
  --statistics Sum
```

## Updating Infrastructure

### Modify Configuration

```bash
# Edit variables
vim terraform.tfvars

# Plan changes
terraform plan

# Apply changes
terraform apply
```

### Add New Variables

1. Add to `variables.tf`
2. Add default to `terraform.tfvars.example`
3. Update your `terraform.tfvars`
4. Run `terraform plan` and `terraform apply`

## Backup and Disaster Recovery

### Overview

The EFS filesystem (containing your SQLite database) is automatically backed up using **AWS Backup**:

- **Frequency**: Daily at 5 AM UTC
- **Retention**: Configurable (default: 35 days)
- **Type**: Incremental backups (first full, then only changes)
- **Cost**: ~$0.05/GB-month (very cost-effective)

### Configuration

Enable/disable backups in `terraform.tfvars`:

```hcl
# Backup Configuration
enable_efs_backups    = true  # Enable AWS Backup for EFS
backup_retention_days = 35    # How long to keep backups
```

**Retention options:**
- `7` - One week (minimum recommended)
- `35` - Default (35 days ~5 weeks)
- `90` - Three months (compliance standard)
- `365` - One year (regulatory requirements)

**Cost impact:**
- 1 GB database: ~$0.05/month for 35 days retention
- 10 GB database: ~$0.50/month for 35 days retention

### Monitoring Backups

#### Check Backup Status

```bash
# Get backup vault name
BACKUP_VAULT=$(terraform output -raw efs_backup_vault)

# View backup vault details
aws backup describe-backup-vault \
  --backup-vault-name $BACKUP_VAULT

# List all recovery points (backups)
aws backup list-recovery-points-by-backup-vault \
  --backup-vault-name $BACKUP_VAULT \
  --output table
```

#### View Recent Backup Jobs

```bash
# List backup jobs (last 30 days)
aws backup list-backup-jobs \
  --by-backup-vault-name $BACKUP_VAULT \
  --by-created-after $(date -u -v-30d +%Y-%m-%dT%H:%M:%S) \
  --output table

# Check if today's backup succeeded
aws backup list-backup-jobs \
  --by-backup-vault-name $BACKUP_VAULT \
  --by-state COMPLETED \
  --max-results 5 \
  --query 'BackupJobs[0].{CompletionDate:CompletionDate,BackupSize:BackupSizeInBytes,Status:State}'
```

#### Set Up Backup Alerts (Recommended)

Create CloudWatch alarms for failed backups:

```bash
# Get backup plan ID
BACKUP_PLAN_ID=$(terraform output -raw efs_backup_plan_id)

# Create SNS topic for alerts
TOPIC_ARN=$(aws sns create-topic \
  --name castalia-backup-alerts \
  --query 'TopicArn' \
  --output text)

# Subscribe your email
aws sns subscribe \
  --topic-arn $TOPIC_ARN \
  --protocol email \
  --notification-endpoint your-email@example.com

# Create CloudWatch alarm for failed backups
aws cloudwatch put-metric-alarm \
  --alarm-name castalia-backup-failures \
  --alarm-description "Alert on EFS backup failures" \
  --namespace AWS/Backup \
  --metric-name NumberOfBackupJobsFailed \
  --dimensions Name=BackupVaultName,Value=$BACKUP_VAULT \
  --statistic Sum \
  --period 86400 \
  --evaluation-periods 1 \
  --threshold 1 \
  --comparison-operator GreaterThanOrEqualToThreshold \
  --alarm-actions $TOPIC_ARN
```

### Restoring from Backup

#### Scenario 1: Restore to Existing EFS (In-Place Recovery)

Use this when your EFS is corrupted but infrastructure is intact.

```bash
# 1. List available recovery points
BACKUP_VAULT=$(terraform output -raw efs_backup_vault)
EFS_ID=$(terraform output -raw efs_file_system_id)

aws backup list-recovery-points-by-backup-vault \
  --backup-vault-name $BACKUP_VAULT \
  --by-resource-arn "arn:aws:elasticfilesystem:us-east-2:851725647446:file-system/$EFS_ID" \
  --output table

# 2. Note the RecoveryPointArn from desired backup

# 3. Start restore job (overwrites existing EFS)
# WARNING: This will replace current data!
aws backup start-restore-job \
  --recovery-point-arn <recovery-point-arn-from-step-1> \
  --metadata file-system-id=$EFS_ID,newFileSystem=false \
  --iam-role-arn $(aws iam get-role --role-name castalia-production-backup-role --query 'Role.Arn' --output text) \
  --resource-type EFS

# 4. Monitor restore progress
RESTORE_JOB_ID=<job-id-from-step-3>
aws backup describe-restore-job --restore-job-id $RESTORE_JOB_ID

# 5. Wait for completion, then verify data
# Lambda functions will automatically use restored data
```

#### Scenario 2: Restore to New EFS (New Deployment)

Use this for disaster recovery or migrating to a new region/account.

```bash
# 1. List available recovery points
BACKUP_VAULT=$(terraform output -raw efs_backup_vault)
aws backup list-recovery-points-by-backup-vault \
  --backup-vault-name $BACKUP_VAULT \
  --output table

# 2. Start restore job to create new EFS
aws backup start-restore-job \
  --recovery-point-arn <recovery-point-arn> \
  --metadata file-system-id=fs-new,newFileSystem=true,Encrypted=true,PerformanceMode=generalPurpose \
  --iam-role-arn $(aws iam get-role --role-name castalia-production-backup-role --query 'Role.Arn' --output text) \
  --resource-type EFS

# 3. Get new EFS ID from restore job
RESTORE_JOB_ID=<job-id-from-step-2>
NEW_EFS_ID=$(aws backup describe-restore-job \
  --restore-job-id $RESTORE_JOB_ID \
  --query 'CreatedResourceArn' \
  --output text | cut -d'/' -f2)

# 4. Update Terraform to use new EFS (manual process)
# This requires modifying the EFS module to import existing EFS
# Or manually update Lambda configuration

# 5. Verify Lambda functions connect to restored EFS
aws lambda get-function-configuration \
  --function-name $(terraform output -raw web_lambda_function_name) \
  --query 'FileSystemConfigs'
```

#### Scenario 3: Point-in-Time Recovery (Specific Date/Time)

```bash
# 1. Find recovery point closest to desired time
BACKUP_VAULT=$(terraform output -raw efs_backup_vault)

aws backup list-recovery-points-by-backup-vault \
  --backup-vault-name $BACKUP_VAULT \
  --by-created-after 2025-01-01T00:00:00Z \
  --by-created-before 2025-01-15T23:59:59Z \
  --output table

# 2. Follow Scenario 1 or 2 with the selected recovery point
```

### Testing Your Backups

**Best practice**: Test backups quarterly to ensure recovery works.

```bash
# 1. Create test recovery to verify backup integrity
# 2. Deploy test environment with restored data
# 3. Verify application functionality
# 4. Delete test resources

# Quick test script:
#!/bin/bash
BACKUP_VAULT=$(terraform output -raw efs_backup_vault)
LATEST_BACKUP=$(aws backup list-recovery-points-by-backup-vault \
  --backup-vault-name $BACKUP_VAULT \
  --max-results 1 \
  --query 'RecoveryPoints[0].RecoveryPointArn' \
  --output text)

echo "Latest backup: $LATEST_BACKUP"
echo "Backup is $(aws backup describe-recovery-point --backup-vault-name $BACKUP_VAULT --recovery-point-arn $LATEST_BACKUP --query 'Status' --output text)"

# Test restore to new EFS (dry run)
aws backup start-restore-job \
  --recovery-point-arn $LATEST_BACKUP \
  --metadata file-system-id=fs-test,newFileSystem=true,Encrypted=true \
  --iam-role-arn $(aws iam get-role --role-name castalia-production-backup-role --query 'Role.Arn' --output text) \
  --resource-type EFS

# Remember to delete test EFS after validation!
```

### Backup Best Practices

1. **Monitor backup jobs**: Set up CloudWatch alarms for failures
2. **Test restores quarterly**: Verify backups are restorable
3. **Document recovery procedures**: Keep this guide accessible
4. **Retain backups appropriately**:
   - Development: 7 days minimum
   - Production: 35+ days recommended
   - Compliance: 90-365 days as required
5. **Consider cross-region backups** for disaster recovery:
   ```bash
   # Copy backup to another region
   aws backup start-copy-job \
     --source-backup-vault-name $BACKUP_VAULT \
     --source-recovery-point-arn <recovery-point-arn> \
     --destination-backup-vault-arn arn:aws:backup:us-west-2:851725647446:backup-vault:castalia-dr \
     --iam-role-arn <backup-role-arn>
   ```

### Backup Costs

| Database Size | Daily Backup | 35-Day Retention | 90-Day Retention |
|---------------|--------------|------------------|------------------|
| 1 GB          | ~$0.002/day  | ~$0.05/month     | ~$0.14/month     |
| 10 GB         | ~$0.02/day   | ~$0.50/month     | ~$1.40/month     |
| 100 GB        | ~$0.20/day   | ~$5.00/month     | ~$14.00/month    |

**Calculation**:
- Backup storage: $0.05/GB-month
- Incremental backups reduce costs significantly after first full backup
- Restore jobs: Free (no data transfer charges within same region)

### Manual Database Export (Alternative)

For additional safety, you can export the SQLite database manually:

```bash
# Using just commands (local development)
just backup-db  # Creates output/triage-backup-<timestamp>.db

# From Lambda (via API endpoint or direct file access)
# Add this to your application or run via Lambda console:
aws lambda invoke \
  --function-name $(terraform output -raw web_lambda_function_name) \
  --payload '{"action": "backup_database"}' \
  response.json
```

## Destroy Infrastructure

**⚠️ Warning**: This deletes all resources!

```bash
terraform destroy
```

Type `yes` to confirm.

**Note**: EFS data will be deleted. Back up database first:

```bash
# Export database from UI or manually
# Database is stored in EFS at /mnt/efs/triage.db
```

## Troubleshooting

### Issue: Lambda Cold Starts Slow

**Expected behavior**: First request after inactivity takes 5-15 seconds.

**Solutions**:

1. Accept cold starts (cost-effective for low traffic)
2. Increase memory (more CPU = faster cold starts)
3. Use Lambda Provisioned Concurrency (adds cost)

### Issue: Lambda Timeout

**Check logs**:

```bash
aws logs tail /aws/lambda/$(terraform output -raw web_lambda_function_name) \
  --filter-pattern "Task timed out"
```

**Solutions**:

- Increase `web_timeout` or `sync_timeout` in terraform.tfvars
- Optimize database queries
- Increase memory (more CPU)

### Issue: EFS Mount Failed

**Common causes**:

- Security groups blocking NFS (port 2049)
- Lambda not in VPC
- EFS mount targets not ready

**Check**:

```bash
# Verify Lambda VPC configuration
aws lambda get-function-configuration \
  --function-name $(terraform output -raw web_lambda_function_name) \
  --query 'VpcConfig'

# Verify EFS mount targets
aws efs describe-mount-targets \
  --file-system-id $(terraform output -raw efs_file_system_id)
```

### Issue: EventBridge Not Triggering Sync

**Check**:

1. EventBridge rule exists and is enabled

   ```bash
   aws events list-rules --name-prefix castalia-production
   ```

2. Inspector findings have correct resource tag

   - Must have tag: `ComplianceEnvironment=prod`

3. Severity matches filter (default: CRITICAL, HIGH, MEDIUM)

4. Check sync Lambda logs for invocations

### Issue: API Gateway 502/504 Errors

**Common causes**:

- Lambda timeout (increase timeout)
- Lambda out of memory (increase memory)
- VPC connectivity issues

**Check logs**:

```bash
aws logs tail /aws/lambda/$(terraform output -raw web_lambda_function_name) --follow
```

### Issue: Inspector Sync Failing

**Check**:

1. IAM role has `inspector2:ListFindings`, `inspector2:BatchGetFindings` permissions
2. Inspector is enabled in AWS account
3. CloudWatch logs for sync Lambda

## Cost Breakdown

Estimated monthly costs for Lambda deployment:

| Resource        | Configuration               | Monthly Cost           |
| --------------- | --------------------------- | ---------------------- |
| API Gateway     | HTTP API, low traffic       | ~$1                    |
| Lambda Web      | 2GB, 100 invocations        | <$1 (within free tier) |
| Lambda Sync     | 1GB, event-driven           | <$1 (within free tier) |
| VPC Endpoints   | Inspector, Logs, ECR, S3    | ~$7                    |
| EFS             | 1GB storage + access        | ~$1                    |
| CloudWatch Logs | 1GB ingested, 30d retention | ~$1                    |
| **Total**       |                             | **~$8-12/month**       |

**Free tier benefits** (first 12 months):

- Lambda: 1M requests + 400k GB-seconds free/month
- API Gateway: 1M requests free/month
- Reduces cost to ~$2-8/month

### Cost Optimization Tips

1. **Adjust log retention**:

   - Set `log_retention_days = 7` (saves ~$0.50/month)

2. **Disable VPC Flow Logs**:

   - Set `enable_flow_logs = false` (default)

3. **Reduce Lambda memory**:

   - Test with lower memory settings
   - **Tradeoff**: Slower execution, longer cold starts

4. **Disable scheduled sync**:
   - Use EventBridge real-time sync only
   - Set `enable_scheduled_sync = false` (default)

## Security Best Practices

✅ **Implemented**:

- Lambda functions in private subnets
- Encrypted EFS (at rest and in transit)
- Least-privilege IAM roles
- ECR image scanning
- VPC endpoints for AWS service access (no internet exposure)
- API Gateway with throttling
- EventBridge resource tag filtering

🔒 **Additional Recommendations**:

1. Enable GuardDuty for threat detection
2. Use AWS WAF on API Gateway
3. Enable CloudTrail for audit logging
4. Use Secrets Manager for sensitive config
5. Regular security group audits
6. Implement API Gateway custom domain with TLS
7. Add Lambda reserved concurrency limits

## CI/CD Integration

### GitHub Actions

```yaml
# .github/workflows/deploy-lambda.yml
name: Deploy to Lambda

on:
  push:
    branches: [main]

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3

      - name: Configure AWS credentials
        uses: aws-actions/configure-aws-credentials@v2
        with:
          aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}
          aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
          aws-region: us-east-2

      - name: Login to ECR
        id: login-ecr
        uses: aws-actions/amazon-ecr-login@v1

      - name: Build and push Lambda image
        env:
          ECR_REGISTRY: ${{ steps.login-ecr.outputs.registry }}
          ECR_REPOSITORY: castalia-production
        run: |
          docker build -f Dockerfile.lambda -t $ECR_REGISTRY/$ECR_REPOSITORY:web-latest .
          docker push $ECR_REGISTRY/$ECR_REPOSITORY:web-latest

          docker tag $ECR_REGISTRY/$ECR_REPOSITORY:web-latest $ECR_REGISTRY/$ECR_REPOSITORY:sync-latest
          docker push $ECR_REGISTRY/$ECR_REPOSITORY:sync-latest

      - name: Update Lambda functions
        env:
          ECR_REGISTRY: ${{ steps.login-ecr.outputs.registry }}
          ECR_REPOSITORY: castalia-production
        run: |
          aws lambda update-function-code \
            --function-name castalia-production-web \
            --image-uri $ECR_REGISTRY/$ECR_REPOSITORY:web-latest

          aws lambda update-function-code \
            --function-name castalia-production-sync \
            --image-uri $ECR_REGISTRY/$ECR_REPOSITORY:sync-latest
```

## Local Development

Lambda architecture doesn't affect local development:

```bash
# Run locally with Docker
docker-compose up

# Or run Flask directly
python -m flask --app web.triage_ui run

# Database path uses DB_PATH environment variable
# Local: output/triage.db (default)
# Lambda: /mnt/efs/triage.db
```

## Migration from ECS

If migrating from the old ECS architecture:

1. **Export database**:

   ```bash
   # From ECS container
   sqlite3 /app/output/triage.db ".backup /tmp/backup.db"
   ```

2. **Deploy Lambda infrastructure** (this guide)

3. **Import database** to EFS:

   ```bash
   # Mount EFS locally or use Lambda function to upload
   ```

4. **Destroy old ECS infrastructure**:
   ```bash
   # In old terraform directory
   terraform destroy
   ```

## Support

For issues:

1. Check [COST_OPTIMIZATION_ANALYSIS.md](../../COST_OPTIMIZATION_ANALYSIS.md) for architecture details
2. Review CloudWatch logs
3. Verify IAM permissions
4. Check VPC endpoint connectivity

## License

This project is licensed under the MIT License - see the [LICENSE](../../LICENSE) file for details.
