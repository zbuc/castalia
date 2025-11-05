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

| Architecture | Monthly Cost | Use Case |
|--------------|--------------|----------|
| **Lambda (this)** | **$2-8** | Low traffic, sporadic usage |
| ECS Fargate | $102 | Always-on, consistent traffic |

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

3. **Docker** (for building Lambda images)
   ```bash
   docker --version
   ```

4. **AWS Permissions**
   - VPC, Lambda, API Gateway, EFS, ECR, IAM, CloudWatch
   - Inspector2 (for findings API)
   - EventBridge (for real-time sync)

## Quick Start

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

```bash
terraform plan
```

Review the resources that will be created (~30 resources).

### 5. Deploy Infrastructure

```bash
terraform apply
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
     region         = "us-east-1"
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

| Resource | Configuration | Monthly Cost |
|----------|--------------|--------------|
| API Gateway | HTTP API, low traffic | ~$1 |
| Lambda Web | 2GB, 100 invocations | <$1 (within free tier) |
| Lambda Sync | 1GB, event-driven | <$1 (within free tier) |
| VPC Endpoints | Inspector, Logs, ECR, S3 | ~$7 |
| EFS | 1GB storage + access | ~$1 |
| CloudWatch Logs | 1GB ingested, 30d retention | ~$1 |
| **Total** | | **~$8-12/month** |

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
          aws-region: us-east-1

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
