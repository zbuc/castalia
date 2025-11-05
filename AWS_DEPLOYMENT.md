# AWS Deployment Guide

Complete guide for deploying Castalia on AWS ECS with Inspector integration.

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                        AWS Account                          │
│                                                             │
│  ┌─────────────────────────────────────────────────────┐   │
│  │                     VPC                             │   │
│  │                                                     │   │
│  │  ┌──────────────┐              ┌──────────────┐    │   │
│  │  │ Public       │              │ Private      │    │   │
│  │  │ Subnets      │              │ Subnets      │    │   │
│  │  │              │              │              │    │   │
│  │  │ ┌────────┐   │              │ ┌────────┐   │    │   │
│  │  │ │  ALB   │   │              │ │  ECS   │   │    │   │
│  │  │ │        │───┼─────────────▶│ │  Tasks │   │    │   │
│  │  │ └────────┘   │              │ └────────┘   │    │   │
│  │  │              │              │              │    │   │
│  │  │              │              │ ┌────────┐   │    │   │
│  │  │              │              │ │  EFS   │   │    │   │
│  │  │              │              │ │(SQLite)│   │    │   │
│  │  │              │              │ └────────┘   │    │   │
│  │  └──────────────┘              └──────────────┘    │   │
│  └─────────────────────────────────────────────────────┘   │
│                                                             │
│  ┌──────────────┐      ┌──────────────┐                    │
│  │  Inspector   │──────│  Findings    │                    │
│  │              │      │  (API)       │                    │
│  └──────────────┘      └──────────────┘                    │
│                                                             │
│  ┌──────────────┐      ┌──────────────┐                    │
│  │     ECR      │      │  CloudWatch  │                    │
│  │  (Container) │      │    Logs      │                    │
│  └──────────────┘      └──────────────┘                    │
└─────────────────────────────────────────────────────────────┘
```

## Prerequisites

- AWS CLI configured with credentials
- Docker installed locally
- Terraform or CloudFormation (optional, for IaC)
- AWS account with permissions for:
  - ECS, ECR, EFS, EC2, VPC, IAM, Inspector, CloudWatch

## Deployment Steps

### Step 1: Set Up Infrastructure

Run the infrastructure setup script:

```bash
cd deployment/ecs
export AWS_REGION=us-east-1
./setup-infrastructure.sh
```

This creates:
- VPC with public and private subnets
- ECS Cluster (Fargate)
- EFS filesystem for SQLite database persistence
- Application Load Balancer
- Security groups
- IAM roles and policies
- CloudWatch log groups

**Save the output values** - you'll need them for configuration.

### Step 2: Update Task Definition

Edit `deployment/ecs/task-definition.json`:

1. Replace `ACCOUNT_ID` with your AWS account ID
2. Replace `REGION` with your AWS region
3. Replace `fs-XXXXXXXXX` with the EFS filesystem ID from Step 1

### Step 3: Build and Deploy

Run the deployment script:

```bash
cd deployment/ecs
export AWS_REGION=us-east-1
export IMAGE_TAG=v1.0.0  # Optional, defaults to 'latest'
./deploy.sh
```

This will:
1. Create ECR repository
2. Build Docker image
3. Push to ECR
4. Register ECS task definition
5. Update ECS service

### Step 4: Create ECS Service (First Time Only)

If this is your first deployment, create the service:

```bash
aws ecs create-service \
  --cluster castalia-cluster \
  --service-name castalia-service \
  --task-definition castalia-triage \
  --desired-count 1 \
  --launch-type FARGATE \
  --network-configuration "awsvpcConfiguration={
    subnets=[subnet-xxx,subnet-yyy],
    securityGroups=[sg-zzz],
    assignPublicIp=DISABLED
  }" \
  --load-balancers "targetGroupArn=arn:aws:elasticloadbalancing:...,containerName=castalia-web,containerPort=5000" \
  --region us-east-1
```

Replace subnet IDs and security group IDs with values from Step 1.

### Step 5: Configure Application Load Balancer

1. Create target group for port 5000
2. Create ALB listener (HTTP 80 or HTTPS 443)
3. Configure health checks:
   - Path: `/`
   - Interval: 30 seconds
   - Healthy threshold: 2

### Step 6: Set Up Inspector Sync

The container includes an automatic sync service that:
- Pulls findings from Inspector every hour
- Applies triage decisions as suppression rules

To run manual sync:

```bash
# Get ECS task ID
TASK_ARN=$(aws ecs list-tasks --cluster castalia-cluster --service-name castalia-service --query 'taskArns[0]' --output text)

# Run sync command
aws ecs execute-command \
  --cluster castalia-cluster \
  --task $TASK_ARN \
  --container castalia-web \
  --command "python src/inspector_sync.py --sync --days 30" \
  --interactive
```

## IAM Permissions Required

### Task Execution Role

The `ecsTaskExecutionRole` needs:
- `AmazonECSTaskExecutionRolePolicy` (AWS managed)
- ECR pull permissions
- CloudWatch Logs write permissions

### Task Role

The `castalia-task-role` needs:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "inspector2:ListFindings",
        "inspector2:GetFindings",
        "inspector2:CreateSuppression",
        "inspector2:UpdateSuppression"
      ],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "elasticfilesystem:ClientMount",
        "elasticfilesystem:ClientWrite"
      ],
      "Resource": "arn:aws:elasticfilesystem:*:*:file-system/*"
    }
  ]
}
```

## Access the Application

### Via Load Balancer

```bash
# Get ALB DNS name
aws elbv2 describe-load-balancers \
  --names castalia-alb \
  --query 'LoadBalancers[0].DNSName' \
  --output text
```

Visit `http://<ALB-DNS-NAME>` in your browser.

### Via CloudFront (Optional)

For HTTPS and custom domain:

1. Create CloudFront distribution
2. Origin: ALB DNS name
3. Add SSL certificate from ACM
4. Update Route 53 with CNAME

## Environment Variables

Configure in task definition:

| Variable | Default | Description |
|----------|---------|-------------|
| `AWS_REGION` | `us-east-1` | AWS region |
| `FLASK_ENV` | `production` | Flask environment |
| `SYNC_INTERVAL` | `3600` | Sync interval in seconds |
| `MIN_CONFIDENCE` | `0.85` | Min confidence for rule recommendations |

## Monitoring

### CloudWatch Logs

View logs:

```bash
# Web container logs
aws logs tail /ecs/castalia --filter-pattern "web" --follow

# Sync container logs
aws logs tail /ecs/castalia --filter-pattern "sync" --follow
```

### CloudWatch Metrics

Key metrics to monitor:

- `CPUUtilization` - Task CPU usage
- `MemoryUtilization` - Task memory usage
- `HealthyHostCount` - ALB healthy targets
- Custom metrics:
  - Triage decisions per hour
  - Inspector sync duration
  - Rule recommendation count

### CloudWatch Alarms

Create alarms for:

```bash
# High error rate
aws cloudwatch put-metric-alarm \
  --alarm-name castalia-high-errors \
  --comparison-operator GreaterThanThreshold \
  --evaluation-periods 2 \
  --metric-name Errors \
  --namespace AWS/ECS \
  --period 300 \
  --statistic Sum \
  --threshold 10

# ECS service unhealthy
aws cloudwatch put-metric-alarm \
  --alarm-name castalia-unhealthy-tasks \
  --comparison-operator LessThanThreshold \
  --evaluation-periods 2 \
  --metric-name HealthyHostCount \
  --namespace AWS/ApplicationELB \
  --period 60 \
  --statistic Average \
  --threshold 1
```

## Backup and Recovery

### EFS Backup

Enable automatic backups:

```bash
aws backup create-backup-plan \
  --backup-plan file://backup-plan.json
```

Sample backup plan:
```json
{
  "BackupPlan": {
    "BackupPlanName": "castalia-efs-backup",
    "Rules": [
      {
        "RuleName": "DailyBackups",
        "TargetBackupVault": "Default",
        "ScheduleExpression": "cron(0 2 * * ? *)",
        "Lifecycle": {
          "DeleteAfterDays": 30
        }
      }
    ]
  }
}
```

### Database Export

Regularly export triage data:

```bash
# SSH into container or use ECS exec
aws ecs execute-command \
  --cluster castalia-cluster \
  --task $TASK_ARN \
  --container castalia-web \
  --command "/bin/bash" \
  --interactive

# Inside container
sqlite3 /app/output/triage.db ".backup /app/output/backup-$(date +%Y%m%d).db"
```

## Scaling

### Horizontal Scaling

Update service desired count:

```bash
aws ecs update-service \
  --cluster castalia-cluster \
  --service castalia-service \
  --desired-count 2
```

### Auto Scaling

Create auto-scaling policy:

```bash
aws application-autoscaling register-scalable-target \
  --service-namespace ecs \
  --scalable-dimension ecs:service:DesiredCount \
  --resource-id service/castalia-cluster/castalia-service \
  --min-capacity 1 \
  --max-capacity 5

aws application-autoscaling put-scaling-policy \
  --service-namespace ecs \
  --scalable-dimension ecs:service:DesiredCount \
  --resource-id service/castalia-cluster/castalia-service \
  --policy-name cpu-scaling \
  --policy-type TargetTrackingScaling \
  --target-tracking-scaling-policy-configuration file://scaling-policy.json
```

## Security Best Practices

### Network Security

- ✅ ECS tasks in private subnets (no public IP)
- ✅ ALB in public subnets
- ✅ Security groups restrict access
- ✅ VPC endpoints for AWS services (optional, reduces NAT costs)

### Data Security

- ✅ EFS encrypted at rest and in transit
- ✅ ECR images scanned for vulnerabilities
- ✅ Task IAM roles (not access keys)
- ✅ Secrets Manager for sensitive config (if needed)

### Access Control

- ✅ ALB with WAF (optional)
- ✅ Cognito or IAM authentication (optional)
- ✅ CloudTrail logging enabled
- ✅ VPC Flow Logs enabled

## Cost Optimization

### Estimated Monthly Costs

| Resource | Configuration | Monthly Cost |
|----------|--------------|--------------|
| ECS Fargate (1 task) | 0.5 vCPU, 1GB RAM | ~$15 |
| EFS | 1GB storage, bursting | ~$0.30 |
| ALB | Standard, minimal traffic | ~$20 |
| CloudWatch Logs | 1GB/month | ~$0.50 |
| **Total** | | **~$36/month** |

### Cost Savings

1. **Use Fargate Spot** - 70% cheaper, acceptable for non-critical workloads
2. **Schedule tasks** - Stop overnight if not 24/7 needed
3. **Use VPC endpoints** - Reduce NAT gateway costs
4. **Optimize logging** - Set retention periods, filter verbose logs

```bash
# Update to Fargate Spot
aws ecs update-service \
  --cluster castalia-cluster \
  --service castalia-service \
  --capacity-provider-strategy capacityProvider=FARGATE_SPOT,weight=1
```

## Troubleshooting

### Container Won't Start

Check CloudWatch logs:

```bash
aws logs tail /ecs/castalia --follow
```

Common issues:
- EFS mount failed → Check security groups allow NFS (port 2049)
- IAM permissions → Check task role has Inspector permissions
- Image pull failed → Check ECR permissions

### Inspector Sync Failing

Test sync manually:

```bash
python src/inspector_sync.py --pull --days 7
```

Check:
- IAM role has `inspector2:ListFindings` permission
- Inspector is enabled in the account
- Correct region configured

### Database Corruption

Restore from EFS backup:

```bash
aws backup start-restore-job \
  --recovery-point-arn <recovery-point-arn> \
  --metadata file-system-id=<new-efs-id>
```

## Maintenance

### Update Application

1. Build new image with updated tag
2. Run `./deploy.sh` with new tag
3. ECS will perform rolling update

### Database Migrations

If schema changes:

```bash
# Backup first!
sqlite3 /app/output/triage.db ".backup backup.db"

# Run migration
python src/migrate_database.py
```

### Clean Up Old Findings

Purge findings older than 90 days:

```sql
DELETE FROM findings
WHERE imported_at < datetime('now', '-90 days')
AND id NOT IN (SELECT finding_id FROM triage_decisions);
```

## Disaster Recovery

### RTO/RPO Targets

- **RTO** (Recovery Time): 30 minutes
- **RPO** (Recovery Point): 24 hours (EFS backup schedule)

### Recovery Procedure

1. Restore EFS from backup
2. Deploy new ECS service in alternate region (if regional failure)
3. Update ALB target group
4. Verify Inspector sync working

## Support

For issues:
1. Check CloudWatch logs
2. Review ECS task status
3. Test Inspector API connectivity
4. Verify IAM permissions
