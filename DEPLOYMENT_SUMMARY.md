# Deployment Summary

Quick reference for deploying Castalia to AWS.

## Two Deployment Methods

### Method 1: Terraform (Recommended)

**Pros**: Infrastructure as Code, reproducible, version controlled
**Time**: 10 minutes
**See**: [deployment/terraform/README.md](deployment/terraform/README.md)

```bash
cd deployment/terraform
cp terraform.tfvars.example terraform.tfvars
terraform init
terraform apply
# Follow outputs for Docker build/push
```

### Method 2: Bash Scripts

**Pros**: Simpler, no Terraform knowledge needed
**Time**: 15 minutes
**See**: [AWS_DEPLOYMENT.md](AWS_DEPLOYMENT.md)

```bash
cd deployment/ecs
./setup-infrastructure.sh
# Update task-definition.json with outputs
./deploy.sh
```

## What Gets Deployed

| Resource | Purpose | Cost/Month |
|----------|---------|------------|
| VPC + Subnets | Network isolation | Included |
| NAT Gateway | Private subnet internet | ~$32/AZ |
| ALB | Load balancer | ~$20 |
| ECS Fargate | Container hosting | ~$15 (1 task) |
| EFS | Database storage | ~$0.30 (1GB) |
| CloudWatch | Logs & monitoring | ~$5 |
| **Total** | | **~$105/month** |

**Cost optimization**: See Terraform README for ways to reduce to ~$40/month.

## Post-Deployment Checklist

- [ ] Build and push Docker image to ECR
- [ ] Verify ECS tasks are running
- [ ] Access ALB URL and confirm UI loads
- [ ] Test Inspector sync: `python src/inspector_sync.py --pull --days 7`
- [ ] Triage 10-20 findings to test workflow
- [ ] Check CloudWatch logs for errors
- [ ] Set up CloudWatch alarms (optional)
- [ ] Configure custom domain + HTTPS (optional)

## Deployment Architecture

```
┌─────────────────────────────────────────────────────┐
│                     Internet                        │
└──────────────────────┬──────────────────────────────┘
                       │
                  ┌────▼────┐
                  │   ALB   │ (Public Subnets)
                  └────┬────┘
                       │
        ┌──────────────┴──────────────┐
        │                             │
   ┌────▼─────┐                 ┌────▼─────┐
   │ ECS Task │ (AZ 1)          │ ECS Task │ (AZ 2)
   │  - Web   │                 │  - Web   │
   │  - Sync  │                 │  - Sync  │
   └────┬─────┘                 └────┬─────┘
        │                             │
        └──────────────┬──────────────┘
                       │
                  ┌────▼────┐
                  │   EFS   │ (Shared SQLite DB)
                  └─────────┘
                       │
                  ┌────▼────┐
                  │Inspector│ (Findings API)
                  └─────────┘
```

## Quick Commands

### View Logs
```bash
# Using Terraform
LOG_GROUP=$(cd deployment/terraform && terraform output -raw cloudwatch_log_group)
aws logs tail $LOG_GROUP --follow

# Using bash scripts
aws logs tail /ecs/castalia --follow
```

### SSH into Container
```bash
# Get task ARN
TASK_ARN=$(aws ecs list-tasks \
  --cluster castalia-production-cluster \
  --service-name castalia-production-service \
  --query 'taskArns[0]' --output text)

# Execute command
aws ecs execute-command \
  --cluster castalia-production-cluster \
  --task $TASK_ARN \
  --container castalia-web \
  --command "/bin/bash" \
  --interactive
```

### Manual Inspector Sync
```bash
# Inside container
python src/inspector_sync.py --sync --days 30
```

### Deploy New Version
```bash
# Build image
docker build -t castalia .

# Get ECR URL (Terraform)
ECR_URL=$(cd deployment/terraform && terraform output -raw ecr_repository_url)

# Login, tag, push
aws ecr get-login-password --region us-east-1 | \
  docker login --username AWS --password-stdin $ECR_URL
docker tag castalia:latest $ECR_URL:latest
docker push $ECR_URL:latest

# Force new deployment
aws ecs update-service \
  --cluster castalia-production-cluster \
  --service castalia-production-service \
  --force-new-deployment
```

## Troubleshooting

### ECS Tasks Not Starting

1. Check CloudWatch logs: `aws logs tail /ecs/castalia --follow`
2. Verify image exists in ECR: `aws ecr describe-images --repository-name castalia-production`
3. Check EFS mount: Ensure security groups allow NFS (port 2049)
4. Verify IAM permissions: Task role needs Inspector + EFS access

### Can't Access Application

1. Check target health: `aws elbv2 describe-target-health --target-group-arn <arn>`
2. Verify security groups: ALB → ECS tasks on port 5000
3. Wait for health checks: Takes 1-2 minutes after task starts
4. Check task is running: `aws ecs list-tasks --cluster castalia-production-cluster`

### Inspector Sync Failing

1. Verify Inspector is enabled in AWS account
2. Check IAM role has `inspector2:ListFindings` permission
3. View sync logs: `aws logs tail /ecs/castalia --filter-pattern "sync" --follow`
4. Test manually: SSH into container and run sync command

### Database Issues

1. Check EFS is mounted: `df -h` inside container
2. Verify permissions: `ls -la /app/output` inside container
3. Backup database: `sqlite3 /app/output/triage.db ".backup /tmp/backup.db"`
4. Check EFS backups: AWS Backup console

## Security Checklist

- [ ] ECS tasks in private subnets ✅
- [ ] EFS encrypted at rest ✅
- [ ] EFS encrypted in transit ✅
- [ ] Least-privilege IAM roles ✅
- [ ] ECR image scanning enabled ✅
- [ ] VPC Flow Logs enabled ✅
- [ ] HTTPS configured (if public-facing)
- [ ] WAF enabled on ALB (optional)
- [ ] GuardDuty enabled (optional)
- [ ] CloudTrail logging (recommended)

## Monitoring

### Key Metrics to Watch

1. **ECS Service Health**
   - HealthyHostCount > 0
   - DesiredCount = RunningCount

2. **Application Performance**
   - Average triage time per finding
   - Rule coverage percentage
   - Inspector sync success rate

3. **Infrastructure**
   - CPU utilization < 70%
   - Memory utilization < 80%
   - EFS throughput

4. **Costs**
   - Monthly AWS bill
   - NAT Gateway data transfer
   - ALB request count

### CloudWatch Dashboards

Create custom dashboard:
```bash
aws cloudwatch put-dashboard \
  --dashboard-name Castalia \
  --dashboard-body file://dashboard-config.json
```

## Backup Strategy

1. **EFS Automatic Backups** ✅
   - Enabled via Terraform/bash scripts
   - Retention: 30 days
   - Daily snapshots

2. **Manual Database Export**
   ```bash
   # SSH into container
   sqlite3 /app/output/triage.db ".backup /tmp/triage-$(date +%Y%m%d).db"

   # Download locally (from your machine)
   aws s3 cp ... # or use ECS exec to extract
   ```

3. **Export Training Data**
   - Regular exports to S3 (optional)
   - Version controlled rules (git)

## Scaling

### Horizontal Scaling (More Tasks)

```bash
# Manual
aws ecs update-service \
  --cluster castalia-production-cluster \
  --service castalia-production-service \
  --desired-count 3

# Auto-scaling (Terraform only)
# Set enable_autoscaling = true in terraform.tfvars
```

### Vertical Scaling (Bigger Tasks)

```hcl
# In terraform.tfvars
container_cpu = 1024  # 1 vCPU (was 512)
container_memory = 2048  # 2 GB (was 1024)
```

Then: `terraform apply`

## Next Steps

1. **Week 1-2**: Triage 200-500 findings
2. **Week 3**: Review rule recommendations, approve 5-10 new rules
3. **Week 4**: Export training data, measure automation %
4. **Month 2**: Fine-tune DeBERTa model (Phase 2)
5. **Month 3+**: 95% automation achieved

## Support Resources

- [Terraform README](deployment/terraform/README.md) - Complete IaC guide
- [AWS Deployment Guide](AWS_DEPLOYMENT.md) - Detailed AWS setup
- [Model Selection Analysis](MODEL_SELECTION.md) - Why this approach
- [Cost Projections](COST_PROJECTIONS.md) - ROI analysis

## Getting Help

1. Check CloudWatch logs first
2. Review [Troubleshooting](#troubleshooting) section above
3. Verify IAM permissions match [deployment/ecs/iam-task-role-policy.json](deployment/ecs/iam-task-role-policy.json)
4. Test Inspector API access manually
5. Check AWS service health dashboard
