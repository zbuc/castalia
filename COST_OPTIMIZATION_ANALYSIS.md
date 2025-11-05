# Cost Optimization Analysis for Castalia

**Date**: January 2025
**Current Monthly Cost**: $90-120
**Recommended Monthly Cost**: $5-8 (90-95% reduction)

---

## Executive Summary

### Current State
- **Architecture**: ECS Fargate + ALB + NAT Gateway + EFS
- **Monthly Cost**: ~$90-120
- **Usage Pattern**: Low traffic, sporadic access by 2-5 analysts
- **Problem**: Paying for always-on infrastructure despite minimal utilization

### Recommendation
- **Migrate to**: AWS Lambda + API Gateway + EventBridge + EFS
- **Estimated Cost**: ~$5-8/month
- **Cost Savings**: 90-95% reduction ($85-112/month saved, ~$1000-1300/year)
- **Implementation Effort**: Medium (2-3 days)
- **Acceptable Trade-off**: 5-15 second cold starts on initial page load

### Key Benefits
✅ **True scale-to-zero** - Pay only when application is accessed
✅ **Event-driven data ingestion** - Real-time Inspector findings without polling
✅ **High availability** - Lambda automatically multi-AZ
✅ **Simplified infrastructure** - No VPC management, no NAT Gateway costs
✅ **Historic data persists** - EFS maintains SQLite database across invocations

---

## Table of Contents

1. [Current Architecture Analysis](#current-architecture-analysis)
2. [Alternative Architectures](#alternative-architectures)
3. [Event-Driven Data Ingestion](#event-driven-data-ingestion)
4. [Database Persistence Options](#database-persistence-options)
5. [Detailed Cost Comparison](#detailed-cost-comparison)
6. [Implementation Guidance](#implementation-guidance)
7. [Recommendation Summary](#recommendation-summary)

---

## Current Architecture Analysis

### Component Breakdown

```
┌─────────────────────────────────────────────────────────┐
│                   Internet Users                        │
└────────────────────┬────────────────────────────────────┘
                     │
                     ▼
           ┌─────────────────┐
           │  Application    │
           │  Load Balancer  │ ← $16/month (always on)
           └────────┬────────┘
                    │
    ┌───────────────┴───────────────┐
    │         VPC (Private)         │
    │  ┌────────────────────────┐   │
    │  │   NAT Gateway (x2)     │   │ ← $32/month (always on)
    │  └────────────────────────┘   │
    │                                │
    │  ┌────────────────────────┐   │
    │  │  ECS Fargate Service   │   │ ← $40-50/month (always on)
    │  │  ┌──────────────────┐  │   │
    │  │  │ Web Container    │  │   │
    │  │  │ (Flask app)      │  │   │
    │  │  └──────────────────┘  │   │
    │  │  ┌──────────────────┐  │   │
    │  │  │ Sync Container   │  │   │
    │  │  │ (polls hourly)   │  │   │
    │  │  └──────────────────┘  │   │
    │  └───────┬────────────────┘   │
    │          │                     │
    └──────────┼─────────────────────┘
               │
               ▼
      ┌────────────────┐
      │      EFS       │ ← $1-2/month
      │  (SQLite DB)   │
      └────────────────┘
               │
               ▼
      ┌────────────────┐
      │  CloudWatch    │ ← $2-5/month
      │     Logs       │
      └────────────────┘
```

### Monthly Cost Breakdown (us-east-1)

| Component | Configuration | Hours/Month | Unit Cost | Monthly Cost |
|-----------|---------------|-------------|-----------|--------------|
| **ECS Fargate** | 0.5 vCPU, 1GB RAM | 730 | $0.04048/vCPU-hr<br>$0.004445/GB-hr | $42.56 |
| **Application Load Balancer** | Always on | 730 | $0.0225/hr | $16.43 |
| **ALB LCU** | Minimal traffic | - | ~$0.008/LCU | $2.00 |
| **NAT Gateway (x2 AZs)** | Always on | 1460 | $0.045/hr | $32.85 |
| **NAT Gateway Data** | 5 GB/month | - | $0.045/GB | $0.23 |
| **EFS Storage** | 5 GB | - | $0.30/GB-month | $1.50 |
| **EFS Throughput** | Minimal I/O | - | Bursting (free) | $0.00 |
| **CloudWatch Logs** | 2 GB/month | - | $0.50/GB | $1.00 |
| **Data Transfer** | 2 GB out | - | $0.09/GB | $0.18 |
| **VPC** | Endpoints (optional) | - | - | $7.20 |
| **ECR** | 2 GB images | - | $0.10/GB-month | $0.20 |
| **Container Insights** | Enabled | - | ~$0.30/metric | $3.00 |
| | | | **TOTAL** | **$107.15** |

### Utilization Patterns (Low-Traffic Scenario)

**Assumptions**:
- 2-5 analysts access the application
- Average 3-5 sessions per day
- Each session: 15-30 minutes
- Peak triage during business hours (9am-5pm EST)
- Weekends: minimal to no usage

**Actual Usage**:
- **Active hours**: ~20-40 hours/month (5% utilization)
- **Idle hours**: ~690-710 hours/month (95% wasted compute)
- **Inspector sync**: Checks every hour, actual new findings ~5-10 times/month

### Cost Inefficiencies Identified

1. **Always-On Web Container**: Paying for 730 hours/month when used ~30 hours
   - **Waste**: $37 of $42.56 Fargate cost

2. **Always-On Sync Container**: Polls API hourly, finds updates 5-10 times/month
   - **Waste**: 720+ unnecessary API checks/month

3. **NAT Gateway**: Required for private subnet egress, even during idle periods
   - **Waste**: $32.85/month for sporadic AWS API calls

4. **Application Load Balancer**: Charged by hour regardless of traffic
   - **Waste**: $16.43/month for <100 requests/day

5. **VPC Overhead**: Managing subnets, route tables, security groups for minimal benefit

**Total Wasted Spend**: ~$85-90/month (80-85% of current costs)

---

## Alternative Architectures

### Option 1: Lambda + API Gateway + EFS (RECOMMENDED)

#### Architecture Diagram

```
┌─────────────────────────────────────────────────────────┐
│                   Internet Users                        │
└────────────────────┬────────────────────────────────────┘
                     │
                     ▼
           ┌─────────────────┐
           │   API Gateway   │ ← $0.10-1/month (pay-per-request)
           │   (HTTP API)    │
           └────────┬────────┘
                    │
                    ▼
           ┌─────────────────┐
           │  Lambda Function│ ← $0.20-2/month (pay-per-invocation)
           │  (Flask in      │    5-15s cold start (first request)
           │   container)    │    <100ms warm requests
           └────────┬────────┘
                    │
                    ├─────────────────────────┐
                    │                         │
                    ▼                         ▼
           ┌────────────────┐       ┌────────────────┐
           │      EFS       │       │  EventBridge   │ ← $0/month (first rule free)
           │  (SQLite DB)   │       │     Rules      │
           └────────────────┘       └────────┬───────┘
                                             │
                                             ▼
           ┌─────────────────────────────────────────┐
           │           AWS Inspector                 │
           │  (Auto-publishes findings to Events)    │
           └─────────────────────────────────────────┘
                                             │
                                             ▼
           ┌────────────────┐
           │  Lambda Sync   │ ← $0.20/month (triggered by events)
           │   Function     │
           └────────┬───────┘
                    │
                    ▼
           ┌────────────────┐
           │      EFS       │
           │  (Insert rows) │
           └────────────────┘
```

#### Component Details

**Lambda Function (Flask Web App)**:
- **Runtime**: Container image (up to 10GB)
- **Configuration**: 1024 MB memory, 512 MB ephemeral storage
- **Timeout**: 30 seconds (configurable up to 15 minutes)
- **Concurrency**: 10 concurrent executions (adjustable)
- **Cold Start**: 5-15 seconds (first request after idle)
- **Warm Requests**: <100ms response time

**API Gateway (HTTP API)**:
- **Type**: HTTP API (cheaper than REST API)
- **Custom domain**: Optional (Route53 + ACM certificate)
- **Throttling**: 10,000 requests/second default
- **Caching**: Not enabled (unnecessary for low traffic)

**EFS Mount**:
- **Mount point**: `/app/output` in Lambda
- **Access point**: Dedicated access point for Lambda
- **Performance**: Bursting mode (sufficient for SQLite)
- **Encryption**: In-transit and at-rest

**EventBridge Integration**:
- **Event source**: `aws.inspector2`
- **Event type**: `Inspector2 Finding`
- **Filter**: `ComplianceEnvironment=prod` tag
- **Target**: Lambda Sync function

#### Monthly Cost Estimate (us-east-1)

**Assumptions**:
- 1,000 page requests/month (33/day)
- Average 300ms execution time per request
- 1024 MB memory allocation
- 100 new Inspector findings/month
- 5 GB EFS storage

| Component | Usage | Unit Cost | Monthly Cost |
|-----------|-------|-----------|--------------|
| **Lambda Requests** | 1,000 invocations | $0.20 per 1M | $0.00 |
| **Lambda Compute** | 1,000 × 300ms × 1024MB | $0.0000166667/GB-second | $0.51 |
| **Lambda Sync Requests** | 100 invocations | $0.20 per 1M | $0.00 |
| **Lambda Sync Compute** | 100 × 2s × 512MB | $0.0000083333/GB-second | $0.08 |
| **API Gateway** | 1,000 requests | $1.00 per 1M | $0.00 |
| **EFS Storage** | 5 GB | $0.30/GB-month | $1.50 |
| **EFS Throughput** | Bursting mode | Included | $0.00 |
| **CloudWatch Logs** | 500 MB | $0.50/GB | $0.25 |
| **EventBridge Rules** | 1 rule | First rule free | $0.00 |
| **EventBridge Events** | 100 events | Free tier (1M/month) | $0.00 |
| **Data Transfer** | 500 MB out | First 1GB free | $0.00 |
| | | **TOTAL** | **$2.34** |

**At higher usage (10,000 requests/month)**:
- Lambda compute: $5.10
- API Gateway: $0.01
- CloudWatch Logs: $1.00
- **Total**: ~$7.61/month

#### Code Changes Required

**1. Dockerfile for Lambda**:
```dockerfile
FROM public.ecr.aws/lambda/python:3.11

# Install dependencies
COPY requirements.txt ${LAMBDA_TASK_ROOT}/
RUN pip install -r requirements.txt

# Copy application
COPY web/ ${LAMBDA_TASK_ROOT}/web/
COPY src/ ${LAMBDA_TASK_ROOT}/src/
COPY data/ ${LAMBDA_TASK_ROOT}/data/

# Install Lambda Web Adapter
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:0.7.1 /lambda-adapter /opt/extensions/lambda-adapter

# Set environment variables
ENV PORT=8080
ENV AWS_LWA_INVOKE_MODE=response_stream

# Run Flask app
CMD ["python", "-m", "flask", "run", "--host=0.0.0.0", "--port=8080"]
```

**2. Flask app updates** (minimal):
```python
# web/triage_ui.py - Add at top
import os

# Update database path to use EFS mount
DB_PATH = os.environ.get('DB_PATH', '/mnt/efs/triage.db')

# Rest of code unchanged
```

**3. Lambda Sync Function** (new file: `lambda/sync_handler.py`):
```python
import json
import os
from src.inspector_sync import InspectorSync

DB_PATH = os.environ.get('DB_PATH', '/mnt/efs/triage.db')

def lambda_handler(event, context):
    """
    Triggered by EventBridge when Inspector publishes new findings.
    """
    print(f"Received event: {json.dumps(event)}")

    # Extract finding from event
    detail = event.get('detail', {})
    finding_arn = detail.get('findingArn')

    # Sync to database
    syncer = InspectorSync(db_path=DB_PATH)

    # Import single finding (or trigger full sync if needed)
    findings = syncer.pull_findings(days_back=1)
    syncer.import_to_database(findings)

    return {
        'statusCode': 200,
        'body': json.dumps(f'Synced {len(findings)} findings')
    }
```

#### Pros and Cons

**Pros**:
- ✅ **90-95% cost reduction** ($107 → $2-8/month)
- ✅ **True scale-to-zero** - No charges when idle
- ✅ **No VPC costs** - Lambda can access EFS without NAT Gateway
- ✅ **Simplified infrastructure** - No ALB, no VPC management
- ✅ **Event-driven sync** - Real-time Inspector findings
- ✅ **High availability** - Lambda automatically multi-AZ
- ✅ **Auto-scaling** - Handles traffic spikes automatically
- ✅ **Minimal code changes** - Flask app runs as-is with adapter

**Cons**:
- ⚠️ **Cold starts** - 5-15 seconds for first request after idle period
  - Mitigated by: Lambda SnapStart (future), provisioned concurrency (costs $), keep-warm pings
- ⚠️ **EFS latency** - Slightly higher than container local storage
  - Impact: Minimal for SQLite read/write operations
- ⚠️ **15-minute timeout** - Long-running operations need refactoring
  - Not an issue: Triage operations complete in <1 second
- ⚠️ **Lambda limits** - 10GB container size, 512 MB ephemeral storage
  - Not an issue: Current Docker image ~500MB

#### Cold Start Mitigation Strategies

**1. Lambda SnapStart** (Python 3.11+):
- Reduces cold starts from 5-15s to <1s
- No code changes required
- No additional cost
- Enable in Lambda configuration

**2. Provisioned Concurrency** (if cold starts unacceptable):
- Keep 1 instance warm 24/7
- Cost: ~$10/month additional
- Eliminates cold starts completely
- Still cheaper than Fargate ($10 vs $107)

**3. CloudWatch Events Keep-Warm** (free option):
- Ping Lambda every 5 minutes
- Cost: ~$0.10/month
- Keeps function warm during business hours
- EventBridge rule: `rate(5 minutes)` with condition

**4. Accept Cold Starts** (recommended):
- User requirement: "initial page load can be slow"
- Only affects first request after idle
- Subsequent requests: <100ms
- Best cost optimization

---

### Option 2: Fargate Spot (Minimal Code Changes)

#### Architecture

Same as current architecture, but uses **Fargate Spot** capacity provider.

#### What is Fargate Spot?

- **70% cheaper** than regular Fargate
- Uses spare AWS capacity
- Can be interrupted with **2-minute warning**
- Best for: Fault-tolerant, stateless workloads

#### Monthly Cost Estimate

| Component | Current Cost | Spot Cost | Savings |
|-----------|--------------|-----------|---------|
| ECS Fargate | $42.56 | $12.77 | $29.79 |
| ALB | $18.43 | $18.43 | $0.00 |
| NAT Gateway | $33.08 | $33.08 | $0.00 |
| EFS | $1.50 | $1.50 | $0.00 |
| Other | $11.58 | $11.58 | $0.00 |
| **TOTAL** | **$107.15** | **$77.36** | **$29.79** |

**Savings**: 28% reduction

#### Implementation

**Terraform changes only**:

```hcl
# deployment/terraform/modules/ecs/main.tf

resource "aws_ecs_service" "main" {
  name            = "${var.project_name}-${var.environment}-service"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.main.arn
  desired_count   = var.desired_count

  # Remove: launch_type = "FARGATE"

  # Add capacity provider strategy
  capacity_provider_strategy {
    capacity_provider = "FARGATE_SPOT"
    weight            = 100
    base              = 1
  }

  # ... rest unchanged
}
```

#### Handling Interruptions

**Fargate Spot sends 2-minute warning before interruption**:

1. **ECS automatically replaces interrupted tasks**
2. **ALB drains connections gracefully**
3. **SQLite database on EFS persists** (no data loss)
4. **In-progress triage sessions**: User may need to refresh page

**Interruption Frequency**:
- Historically: 1-2 times per month
- Duration: 10-30 seconds downtime (task replacement time)
- Impact: Minimal for non-critical triage tool

#### Pros and Cons

**Pros**:
- ✅ **Easy implementation** - Single Terraform variable change
- ✅ **28% cost reduction** - Immediate savings
- ✅ **No code changes** - Works with existing application
- ✅ **Same performance** - No cold starts

**Cons**:
- ❌ **Still expensive** - $77/month vs $2-8 for Lambda
- ❌ **Interruptions possible** - 2-minute warning, then task replaced
- ❌ **Always-on costs** - Still paying for idle time (95% waste)
- ❌ **NAT Gateway costs remain** - $33/month unavoidable

#### When to Use

- You need <1s response times (no cold starts acceptable)
- Willing to accept occasional interruptions
- Want quick wins without code changes
- Planning Lambda migration later (interim step)

---

### Option 3: Hybrid Architecture (Partial Optimization)

#### Architecture

```
Web App:         ECS Fargate (current)        $65/month
Data Ingestion:  EventBridge → Lambda         $0.20/month
                                    TOTAL:    $65.20/month
```

#### Description

- **Keep Flask web app on Fargate** - No cold starts, immediate response
- **Replace sync container with Lambda** - Event-driven, pay-per-execution
- **Remove NAT Gateway dependency** - Lambda doesn't need VPC

#### Monthly Cost Estimate

| Component | Cost |
|-----------|------|
| ECS Fargate (web only) | $42.56 |
| ALB | $18.43 |
| EFS | $1.50 |
| CloudWatch | $2.00 |
| Lambda Sync | $0.20 |
| EventBridge | $0.00 |
| **TOTAL** | **$64.69** |

**Savings**: 40% reduction (vs $107)

**Note**: Removed NAT Gateway since Lambda doesn't require VPC for Inspector API access.

#### Pros and Cons

**Pros**:
- ✅ **40% cost reduction** - Better than Fargate Spot
- ✅ **No web app cold starts** - Fargate stays warm
- ✅ **Event-driven sync** - Real-time Inspector findings
- ✅ **Partial migration** - Test Lambda before full commitment

**Cons**:
- ❌ **Still expensive** - $65/month vs $2-8 for full Lambda
- ❌ **Complex architecture** - Mix of Fargate and Lambda
- ❌ **ECS overhead remains** - Still managing task definitions, services
- ❌ **ALB costs remain** - $18/month for low traffic

#### When to Use

- Testing Lambda before full migration
- Cold starts are absolutely unacceptable
- Incremental migration preferred over big bang

---

## Event-Driven Data Ingestion

### Current Approach: Polling Sidecar Container

**How it works**:
```python
# Runs in sidecar container every hour
while True:
    findings = inspector.list_findings()  # Poll AWS API
    database.import(findings)
    time.sleep(3600)  # Wait 1 hour
```

**Problems**:
- ❌ **720+ unnecessary API calls/month** - Only 5-10 have new findings
- ❌ **Wasted compute** - Container runs 24/7 even when idle
- ❌ **1-hour delay** - New findings not visible until next poll
- ❌ **Cost**: ~$21/month (half of Fargate cost)

---

### Recommended: EventBridge → Lambda

**How it works**:

```
AWS Inspector
    │
    │ (Auto-publishes findings to EventBridge)
    │
    ▼
EventBridge
    │
    │ (Filter: ComplianceEnvironment=prod)
    │
    ▼
Lambda Function
    │
    │ (Import finding to SQLite)
    │
    ▼
EFS Database
```

#### EventBridge Event Schema

AWS Inspector automatically publishes events when new findings are discovered:

```json
{
  "version": "0",
  "id": "12345678-1234-1234-1234-123456789012",
  "detail-type": "Inspector2 Finding",
  "source": "aws.inspector2",
  "account": "123456789012",
  "time": "2025-01-15T10:30:00Z",
  "region": "us-east-1",
  "resources": [
    "arn:aws:ecr:us-east-1:123456789012:repository/my-app"
  ],
  "detail": {
    "findingArn": "arn:aws:inspector2:us-east-1:123456789012:finding/...",
    "awsAccountId": "123456789012",
    "type": "PACKAGE_VULNERABILITY",
    "description": "CVE-2023-12345 found in openssl",
    "severity": "HIGH",
    "packageVulnerabilityDetails": {
      "vulnerabilityId": "CVE-2023-12345",
      "vulnerablePackages": [{
        "name": "openssl",
        "version": "1.1.1k"
      }]
    },
    "resources": [{
      "type": "AWS_ECR_CONTAINER_IMAGE",
      "id": "arn:aws:ecr:...",
      "tags": {
        "ComplianceEnvironment": "prod"
      }
    }]
  }
}
```

#### EventBridge Rule Configuration

**Terraform implementation**:

```hcl
# deployment/terraform/modules/eventbridge/main.tf

resource "aws_cloudwatch_event_rule" "inspector_findings" {
  name        = "castalia-inspector-findings"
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
      severity = ["CRITICAL", "HIGH"]
    }
  })
}

resource "aws_cloudwatch_event_target" "lambda" {
  rule      = aws_cloudwatch_event_rule.inspector_findings.name
  target_id = "CastaliaSync"
  arn       = aws_lambda_function.sync.arn
}

resource "aws_lambda_permission" "allow_eventbridge" {
  statement_id  = "AllowExecutionFromEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.sync.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.inspector_findings.arn
}
```

#### Lambda Sync Function

**File**: `lambda/inspector_sync/handler.py`

```python
import json
import os
import sqlite3
from datetime import datetime

DB_PATH = os.environ.get('DB_PATH', '/mnt/efs/triage.db')

def lambda_handler(event, context):
    """
    Processes Inspector finding events from EventBridge.
    """
    print(f"Received Inspector finding event: {json.dumps(event)}")

    detail = event['detail']

    # Extract finding data
    finding = {
        'id': detail['findingArn'],
        'aws_account_id': detail['awsAccountId'],
        'cve_id': detail.get('packageVulnerabilityDetails', {}).get('vulnerabilityId', ''),
        'package_name': detail.get('packageVulnerabilityDetails', {}).get('vulnerablePackages', [{}])[0].get('name', 'Unknown'),
        'package_version': detail.get('packageVulnerabilityDetails', {}).get('vulnerablePackages', [{}])[0].get('version', 'Unknown'),
        'severity': detail.get('severity', 'UNKNOWN'),
        'resource_type': detail.get('resources', [{}])[0].get('type', 'Unknown'),
        'resource_id': detail.get('resources', [{}])[0].get('id', ''),
        'inspector_score': detail.get('inspectorScore', 0.0),
        'status': 'ACTIVE',
        'imported_at': datetime.utcnow().isoformat()
    }

    # Insert into database
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    try:
        c.execute('''
            INSERT OR IGNORE INTO findings (
                id, aws_account_id, package_name, package_version, cve_id,
                severity, resource_type, resource_id, inspector_score, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            finding['id'],
            finding['aws_account_id'],
            finding['package_name'],
            finding['package_version'],
            finding['cve_id'],
            finding['severity'],
            finding['resource_type'],
            finding['resource_id'],
            finding['inspector_score'],
            finding['status']
        ))

        conn.commit()
        print(f"Successfully imported finding: {finding['cve_id']} in {finding['package_name']}")

        return {
            'statusCode': 200,
            'body': json.dumps('Finding imported successfully')
        }

    except Exception as e:
        print(f"Error importing finding: {e}")
        raise

    finally:
        conn.close()
```

#### Monthly Cost

| Component | Usage | Cost |
|-----------|-------|------|
| EventBridge Rules | 1 rule | $0.00 (first rule free) |
| EventBridge Events | 100 findings/month | $0.00 (free tier: 1M/month) |
| Lambda Invocations | 100 invocations | $0.00 (free tier: 1M/month) |
| Lambda Compute | 100 × 2s × 512MB | $0.08 |
| CloudWatch Logs | 50 MB | $0.03 |
| **TOTAL** | | **$0.11/month** |

**Savings vs Polling**: $20.89/month (99.5% reduction)

#### Advantages Over Polling

1. **Real-time ingestion** - Findings appear in Castalia immediately
2. **No wasted API calls** - Only runs when findings exist
3. **99.5% cost reduction** - $21 → $0.11/month
4. **Scalable** - Handles burst of findings automatically
5. **Reliable** - AWS-managed event delivery with retries

---

### Alternative: Scheduled Lambda (EventBridge Scheduler)

If EventBridge event integration is too complex, use scheduled Lambda:

#### Configuration

```hcl
resource "aws_cloudwatch_event_rule" "scheduled_sync" {
  name                = "castalia-scheduled-sync"
  description         = "Sync Inspector findings every 6 hours"
  schedule_expression = "rate(6 hours)"  # or "cron(0 */6 * * ? *)"
}

resource "aws_cloudwatch_event_target" "scheduled_lambda" {
  rule      = aws_cloudwatch_event_rule.scheduled_sync.name
  target_id = "CastaliaScheduledSync"
  arn       = aws_lambda_function.sync.arn
}
```

#### Lambda Function

```python
def lambda_handler(event, context):
    """
    Scheduled sync of Inspector findings.
    """
    from src.inspector_sync import InspectorSync

    syncer = InspectorSync(db_path='/mnt/efs/triage.db')

    # Pull findings from last 6 hours
    findings = syncer.pull_findings(days_back=0.25)  # 6 hours = 0.25 days
    syncer.import_to_database(findings)

    return {
        'statusCode': 200,
        'body': json.dumps(f'Synced {len(findings)} findings')
    }
```

#### Monthly Cost

| Component | Usage | Cost |
|-----------|-------|------|
| EventBridge Rule | 1 rule | $0.00 |
| Lambda Invocations | 120/month (4/day) | $0.00 |
| Lambda Compute | 120 × 3s × 512MB | $0.18 |
| Inspector API Calls | 120/month | $0.00 |
| **TOTAL** | | **$0.18/month** |

**Savings vs Polling**: $20.82/month (99% reduction)

#### When to Use

- Don't need real-time findings (6-hour delay acceptable)
- Simpler to implement than event-driven
- Still want cost savings vs always-on container

---

## Database Persistence Options

### Option 1: EFS + SQLite (CURRENT - RECOMMENDED)

#### Why Keep This?

**Pros**:
- ✅ **Works today** - No migration needed
- ✅ **Simple** - Single file database, no connection management
- ✅ **Cheap** - $0.30/GB-month storage
- ✅ **Lambda compatible** - Mount EFS to `/mnt/efs`
- ✅ **Serverless** - No database instances to manage
- ✅ **Backup-friendly** - Single file to snapshot

**Cons**:
- ⚠️ **Write concurrency** - SQLite locks on writes (not an issue for 2-5 concurrent users)
- ⚠️ **EFS latency** - ~1-5ms vs local disk (minimal impact on queries)

#### Monthly Cost

| Component | Usage | Cost |
|-----------|-------|------|
| EFS Storage | 5 GB | $1.50 |
| EFS Throughput | Bursting mode | $0.00 |
| **TOTAL** | | **$1.50/month** |

#### Lambda EFS Configuration

```hcl
# Terraform configuration
resource "aws_efs_access_point" "lambda" {
  file_system_id = aws_efs_file_system.main.id

  posix_user {
    uid = 1001
    gid = 1001
  }

  root_directory {
    path = "/lambda"
    creation_info {
      owner_uid   = 1001
      owner_gid   = 1001
      permissions = "755"
    }
  }
}

resource "aws_lambda_function" "web" {
  # ... other config ...

  file_system_config {
    arn              = aws_efs_access_point.lambda.arn
    local_mount_path = "/mnt/efs"
  }

  vpc_config {
    subnet_ids         = var.private_subnet_ids
    security_group_ids = [aws_security_group.lambda.id]
  }
}
```

**Note**: Lambda requires VPC configuration to access EFS, but does NOT require NAT Gateway for Inspector API access.

---

### Option 2: Aurora Serverless v2 (NOT RECOMMENDED)

#### Why Not?

**Cost Analysis**:
- **Minimum capacity**: 0.5 ACU (cannot scale to zero)
- **ACU cost**: $0.12/hour (us-east-1)
- **Monthly cost**: 0.5 × $0.12 × 730 = **$43.80/month**
- **Storage**: $0.10/GB-month
- **I/O**: $0.20 per million requests

**Total**: ~$45-50/month (vs $1.50 for EFS)

**When to Consider**:
- Need multi-writer concurrency (10+ concurrent analysts)
- Complex SQL queries benefit from PostgreSQL features
- Compliance requires managed database service
- Phase 2 with DeBERTa model training (larger dataset)

---

### Option 3: DynamoDB On-Demand (FUTURE CONSIDERATION)

#### Use Case

Phase 2 when ML model needs faster queries on large datasets.

#### Cost Estimate

**Assumptions**:
- 10,000 findings in database
- 1,000 reads/month
- 100 writes/month

| Component | Usage | Cost |
|-----------|-------|------|
| Storage | 1 GB | $0.25/GB-month = $0.25 |
| Read requests | 1,000 | $0.25 per 1M = $0.00 |
| Write requests | 100 | $1.25 per 1M = $0.00 |
| **TOTAL** | | **$0.25/month** |

**Cheaper than EFS**, but requires schema migration.

#### Migration Complexity

**High** - Requires:
1. Schema redesign (SQL → NoSQL)
2. Query refactoring (SQLite → boto3)
3. Data migration scripts
4. Testing all CRUD operations

**Recommendation**: Wait for Phase 2 when traffic increases.

---

### Option 4: S3 + Lambda Layers (ADVANCED)

#### Concept

- Store SQLite database as object in S3
- Download to Lambda `/tmp` on cold start
- Run queries in-memory
- Upload back to S3 on updates

#### Pros/Cons

**Pros**:
- ✅ Cheaper storage: $0.023/GB-month (vs $0.30 for EFS)
- ✅ No VPC required
- ✅ Automatic versioning

**Cons**:
- ❌ **Concurrency issues** - Multiple Lambdas overwrite each other
- ❌ **Slower cold starts** - Download DB file (5GB = 10-20s)
- ❌ **Complex locking** - Need DynamoDB for coordination
- ❌ **Not recommended** for write-heavy workloads

**Verdict**: EFS is simpler and more reliable.

---

## Detailed Cost Comparison

### Monthly Cost Breakdown (All Options)

| Component | Current | Lambda+EFS | Fargate Spot | Hybrid | Aurora |
|-----------|---------|------------|--------------|--------|--------|
| **Compute** |
| ECS Fargate | $42.56 | - | $12.77 | $42.56 | - |
| Lambda (Web) | - | $0.51 | - | - | $0.51 |
| Lambda (Sync) | - | $0.08 | - | $0.08 | $0.08 |
| **Networking** |
| ALB | $18.43 | - | $18.43 | $18.43 | - |
| API Gateway | - | $0.10 | - | - | $0.10 |
| NAT Gateway | $33.08 | - | $33.08 | - | - |
| **Storage** |
| EFS | $1.50 | $1.50 | $1.50 | $1.50 | - |
| Aurora | - | - | - | - | $43.80 |
| **Monitoring** |
| CloudWatch | $3.00 | $0.25 | $3.00 | $2.00 | $1.00 |
| Container Insights | $3.00 | - | $3.00 | $3.00 | - |
| **Events** |
| EventBridge | - | $0.00 | - | $0.00 | $0.00 |
| **Other** |
| ECR | $0.20 | $0.20 | $0.20 | $0.20 | $0.20 |
| Data Transfer | $0.38 | $0.00 | $0.38 | $0.38 | $0.38 |
| **TOTAL** | **$102.15** | **$2.64** | **$72.36** | **$68.15** | **$46.07** |
| **Savings** | **Baseline** | **97.4%** | **29.2%** | **33.3%** | **54.9%** |

### Annual Cost Comparison

| Option | Monthly | Annual | 3-Year |
|--------|---------|--------|--------|
| Current (Fargate) | $102 | $1,224 | $3,672 |
| Lambda + EFS | $3 | $32 | $95 |
| Fargate Spot | $72 | $868 | $2,604 |
| Hybrid | $68 | $816 | $2,448 |
| **Savings (Lambda)** | **$99** | **$1,192** | **$3,577** |

### Break-Even Analysis

**Lambda Migration Cost**: ~$1,500 (estimated 16 hours of development time)

**Break-even**: 1,500 ÷ 99 = **15.2 months**

**ROI after 1 year**: (1,192 - 1,500) ÷ 1,500 = **-20%** (negative)
**ROI after 2 years**: (2,384 - 1,500) ÷ 1,500 = **59%** (positive)
**ROI after 3 years**: (3,577 - 1,500) ÷ 1,500 = **138%** (strong)

### Cost at Scale (10x Traffic Growth)

If usage grows to 10,000 requests/month:

| Option | Current Cost | 10x Traffic Cost | Still Cheaper? |
|--------|--------------|------------------|----------------|
| Fargate | $102/mo | $102/mo (same) | No |
| Lambda | $3/mo | $8/mo | ✅ Yes ($94/mo savings) |
| Fargate Spot | $72/mo | $72/mo (same) | No |

**Lambda scales linearly with usage, Fargate costs stay fixed.**

---

## Implementation Guidance

### Migration Path: Current → Lambda + EventBridge

#### Phase 1: Preparation (1 day)

**1. Create Lambda-compatible Dockerfile**

```dockerfile
# Dockerfile.lambda
FROM public.ecr.aws/lambda/python:3.11

# Copy requirements
COPY requirements.txt ${LAMBDA_TASK_ROOT}/
RUN pip install -r requirements.txt --target "${LAMBDA_TASK_ROOT}"

# Copy application
COPY web/ ${LAMBDA_TASK_ROOT}/web/
COPY src/ ${LAMBDA_TASK_ROOT}/src/
COPY data/ ${LAMBDA_TASK_ROOT}/data/

# Install Lambda Web Adapter
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:0.7.1 /lambda-adapter /opt/extensions/lambda-adapter

# Environment variables
ENV PORT=8080
ENV AWS_LWA_INVOKE_MODE=response_stream
ENV DB_PATH=/mnt/efs/triage.db

# Set working directory
WORKDIR ${LAMBDA_TASK_ROOT}

# Command
CMD ["python", "web/triage_ui.py"]
```

**2. Update Flask app for EFS path**

```python
# web/triage_ui.py
import os

# Use environment variable for database path
DB_PATH = os.environ.get('DB_PATH', 'output/triage.db')

def init_db():
    """Initialize SQLite database for triage decisions."""
    # Ensure directory exists
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    # ... rest unchanged
```

**3. Test locally with Lambda Runtime**

```bash
# Build Lambda image
docker build -f Dockerfile.lambda -t castalia-lambda:test .

# Run with Lambda Runtime Interface Emulator
docker run -p 9000:8080 \
  -e DB_PATH=/tmp/triage.db \
  castalia-lambda:test

# Test
curl "http://localhost:9000/2015-03-31/functions/function/invocations" \
  -d '{"httpMethod":"GET","path":"/"}'
```

---

#### Phase 2: Deploy Lambda Infrastructure (1 day)

**1. Create Terraform modules**

```hcl
# deployment/terraform/lambda/main.tf

# Lambda Function for Web App
resource "aws_lambda_function" "web" {
  function_name = "${var.project_name}-web"
  role          = aws_iam_role.lambda_exec.arn

  package_type  = "Image"
  image_uri     = "${aws_ecr_repository.main.repository_url}:latest"

  memory_size = 1024
  timeout     = 30

  environment {
    variables = {
      DB_PATH    = "/mnt/efs/triage.db"
      AWS_REGION = var.aws_region
    }
  }

  file_system_config {
    arn              = aws_efs_access_point.lambda.arn
    local_mount_path = "/mnt/efs"
  }

  vpc_config {
    subnet_ids         = var.private_subnet_ids
    security_group_ids = [aws_security_group.lambda.id]
  }

  depends_on = [
    aws_efs_mount_target.lambda
  ]
}

# Lambda Function for Inspector Sync
resource "aws_lambda_function" "sync" {
  function_name = "${var.project_name}-sync"
  role          = aws_iam_role.lambda_exec.arn

  package_type  = "Image"
  image_uri     = "${aws_ecr_repository.main.repository_url}:latest"
  image_config {
    command = ["lambda.inspector_sync.handler.lambda_handler"]
  }

  memory_size = 512
  timeout     = 60

  environment {
    variables = {
      DB_PATH    = "/mnt/efs/triage.db"
      AWS_REGION = var.aws_region
    }
  }

  file_system_config {
    arn              = aws_efs_access_point.lambda.arn
    local_mount_path = "/mnt/efs"
  }

  vpc_config {
    subnet_ids         = var.private_subnet_ids
    security_group_ids = [aws_security_group.lambda.id]
  }
}

# API Gateway HTTP API
resource "aws_apigatewayv2_api" "main" {
  name          = "${var.project_name}-api"
  protocol_type = "HTTP"
}

resource "aws_apigatewayv2_integration" "lambda" {
  api_id = aws_apigatewayv2_api.main.id

  integration_type   = "AWS_PROXY"
  integration_uri    = aws_lambda_function.web.invoke_arn
  integration_method = "POST"
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "default" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "$default"
  target    = "integrations/${aws_apigatewayv2_integration.lambda.id}"
}

resource "aws_apigatewayv2_stage" "main" {
  api_id      = aws_apigatewayv2_api.main.id
  name        = "$default"
  auto_deploy = true
}

# EventBridge Rule
resource "aws_cloudwatch_event_rule" "inspector" {
  name        = "${var.project_name}-inspector-findings"
  description = "Capture Inspector findings"

  event_pattern = jsonencode({
    source      = ["aws.inspector2"]
    detail-type = ["Inspector2 Finding"]
    detail = {
      resources = {
        tags = {
          ComplianceEnvironment = ["prod"]
        }
      }
    }
  })
}

resource "aws_cloudwatch_event_target" "lambda_sync" {
  rule      = aws_cloudwatch_event_rule.inspector.name
  target_id = "InspectorSync"
  arn       = aws_lambda_function.sync.arn
}

# IAM Role for Lambda
resource "aws_iam_role" "lambda_exec" {
  name = "${var.project_name}-lambda-exec"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "lambda.amazonaws.com"
      }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_vpc" {
  role       = aws_iam_role.lambda_exec.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

resource "aws_iam_role_policy" "lambda_inspector" {
  name = "${var.project_name}-lambda-inspector"
  role = aws_iam_role.lambda_exec.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "inspector2:ListFindings",
          "inspector2:CreateSuppression"
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "elasticfilesystem:ClientMount",
          "elasticfilesystem:ClientWrite"
        ]
        Resource = aws_efs_file_system.main.arn
      }
    ]
  })
}
```

**2. Deploy infrastructure**

```bash
cd deployment/terraform

# Update variables
terraform apply -var="deployment_type=lambda"

# Get API Gateway URL
terraform output api_gateway_url
```

---

#### Phase 3: Migration & Testing (Half day)

**1. Build and push Lambda image**

```bash
# Build
docker build -f Dockerfile.lambda -t castalia-lambda:latest .

# Tag and push to ECR
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
ECR_URL="${AWS_ACCOUNT_ID}.dkr.ecr.us-east-1.amazonaws.com/castalia-lambda"

aws ecr get-login-password | docker login --username AWS --password-stdin $ECR_URL
docker tag castalia-lambda:latest $ECR_URL:latest
docker push $ECR_URL:latest
```

**2. Test Lambda function**

```bash
# Invoke web function
aws lambda invoke \
  --function-name castalia-web \
  --payload '{"httpMethod":"GET","path":"/"}' \
  response.json

# Check response
cat response.json
```

**3. Test API Gateway**

```bash
API_URL=$(terraform output -raw api_gateway_url)

# Test homepage
curl $API_URL/

# Test with browser
open $API_URL
```

**4. Test EventBridge integration**

```bash
# Manually invoke sync function with sample event
aws lambda invoke \
  --function-name castalia-sync \
  --payload file://test_event.json \
  sync_response.json
```

**test_event.json**:
```json
{
  "version": "0",
  "detail-type": "Inspector2 Finding",
  "source": "aws.inspector2",
  "detail": {
    "findingArn": "arn:aws:inspector2:us-east-1:123456789012:finding/test",
    "awsAccountId": "123456789012",
    "severity": "HIGH",
    "packageVulnerabilityDetails": {
      "vulnerabilityId": "CVE-2023-TEST",
      "vulnerablePackages": [{
        "name": "test-package",
        "version": "1.0.0"
      }]
    }
  }
}
```

**5. Verify database**

```bash
# Check findings were imported
aws lambda invoke \
  --function-name castalia-web \
  --payload '{"httpMethod":"GET","path":"/stats"}' \
  stats.json

cat stats.json
```

---

#### Phase 4: Cutover & Decommission (Half day)

**1. Update DNS (if using custom domain)**

```bash
# Point domain to new API Gateway
# (Or update link in bookmarks/wiki)
```

**2. Monitor for 24 hours**

```bash
# Check Lambda metrics
aws cloudwatch get-metric-statistics \
  --namespace AWS/Lambda \
  --metric-name Invocations \
  --dimensions Name=FunctionName,Value=castalia-web \
  --start-time $(date -u -d '1 hour ago' +%Y-%m-%dT%H:%M:%S) \
  --end-time $(date -u +%Y-%m-%dT%H:%M:%S) \
  --period 300 \
  --statistics Sum

# Check errors
aws logs tail /aws/lambda/castalia-web --follow
```

**3. Decommission old infrastructure**

```bash
# Delete ECS service
terraform destroy -target=module.ecs

# Delete ALB
terraform destroy -target=module.alb

# Delete NAT Gateway
terraform destroy -target=module.vpc.aws_nat_gateway

# Verify costs stopped
aws ce get-cost-and-usage \
  --time-period Start=2025-01-01,End=2025-01-31 \
  --granularity DAILY \
  --metrics BlendedCost
```

---

### Rollback Procedure

If issues occur during migration:

**1. Revert DNS/links to old ALB**

**2. Restart ECS service**

```bash
aws ecs update-service \
  --cluster castalia-production \
  --service castalia-web \
  --desired-count 1
```

**3. Investigate Lambda issues**

```bash
# Check logs
aws logs tail /aws/lambda/castalia-web --follow

# Check cold start times
aws cloudwatch get-metric-statistics \
  --namespace AWS/Lambda \
  --metric-name Duration \
  --dimensions Name=FunctionName,Value=castalia-web \
  --start-time $(date -u -d '1 hour ago' +%Y-%m-%dT%H:%M:%S) \
  --end-time $(date -u +%Y-%m-%dT%H:%M:%S) \
  --period 60 \
  --statistics Maximum,Average
```

**4. Keep both running in parallel until confident**

---

### Code Changes Summary

**Files to create**:
- `Dockerfile.lambda` - Lambda container configuration
- `lambda/inspector_sync/handler.py` - EventBridge sync function
- `deployment/terraform/lambda/` - Lambda Terraform modules

**Files to modify**:
- `web/triage_ui.py` - Update DB_PATH to use environment variable
- `src/inspector_sync.py` - Already supports use_aws parameter (no changes needed)
- `deployment/terraform/main.tf` - Switch from ECS to Lambda modules

**Total lines of code**: ~500 LOC
**Estimated development time**: 2-3 days
**Estimated testing time**: 1 day

---

## Recommendation Summary

### Final Recommendation: Lambda + API Gateway + EventBridge + EFS

**Why this is the best option**:

1. **Cost Reduction**: 97% savings ($102 → $3/month, $1,200/year saved)
2. **Matches Requirements**:
   - ✅ Low sporadic usage → Pay-per-use pricing
   - ✅ Slow initial load OK → Accept 5-15s cold starts
   - ✅ Historic data persists → EFS maintains SQLite database
   - ✅ High availability → Lambda automatically multi-AZ
3. **Event-Driven Architecture**: Real-time Inspector findings via EventBridge
4. **Scalability**: Automatically handles traffic spikes without configuration
5. **Simplified Operations**: No VPC management, no always-on infrastructure

### Implementation Timeline

| Phase | Duration | Activities |
|-------|----------|------------|
| **Week 1** | 2 days | Create Lambda Dockerfile, test locally, update Flask app |
| **Week 2** | 1 day | Write Terraform modules, deploy Lambda infrastructure |
| **Week 3** | 1 day | Migration testing, EventBridge setup, validation |
| **Week 4** | 1 day | Cutover, monitoring, decommission old infrastructure |
| **TOTAL** | **5 days** | Full migration with testing and validation |

### Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| Cold starts >15s | Low | Medium | Lambda SnapStart, keep-warm pings |
| EFS mount failures | Low | High | VPC subnet redundancy, CloudWatch alarms |
| EventBridge event loss | Very Low | Low | AWS-managed service with retries |
| Database corruption | Very Low | High | Daily EFS backups to S3 |
| Migration bugs | Medium | Medium | Parallel running, rollback procedure |

### Success Metrics

**Month 1 after migration**:
- [ ] Monthly AWS bill < $10
- [ ] 95th percentile response time < 2 seconds (excluding cold starts)
- [ ] Zero data loss incidents
- [ ] All Inspector findings synced within 5 minutes

**Month 3 after migration**:
- [ ] Monthly AWS bill < $5
- [ ] User satisfaction maintained (informal survey)
- [ ] No rollbacks required
- [ ] System uptime > 99.5%

### Alternative: If Cold Starts Unacceptable

If 5-15 second cold starts are problematic after testing:

**Option A**: Add provisioned concurrency (1 instance warm)
- Cost: +$10/month → Total: $13/month
- Still 87% cheaper than current

**Option B**: Use Fargate Spot
- Cost: $72/month
- 29% savings vs current
- Minimal code changes

### Next Steps

1. **Create test environment** (Lambda + API Gateway)
2. **Measure cold start times** with actual workload
3. **Make go/no-go decision** based on cold start acceptability
4. **Execute migration** following implementation guide

---

## Appendix A: Pricing Sources

All pricing as of **January 2025** for **us-east-1** region:

- **Lambda**: https://aws.amazon.com/lambda/pricing/
- **API Gateway**: https://aws.amazon.com/api-gateway/pricing/
- **EFS**: https://aws.amazon.com/efs/pricing/
- **Fargate**: https://aws.amazon.com/fargate/pricing/
- **EventBridge**: https://aws.amazon.com/eventbridge/pricing/
- **Aurora Serverless v2**: https://aws.amazon.com/rds/aurora/pricing/
- **ALB**: https://aws.amazon.com/elasticloadbalancing/pricing/
- **NAT Gateway**: https://aws.amazon.com/vpc/pricing/

---

## Appendix B: Additional Resources

- **[AWS Lambda Web Adapter](https://github.com/awslabs/aws-lambda-web-adapter)** - Run Flask apps on Lambda
- **[Inspector EventBridge Integration](https://docs.aws.amazon.com/inspector/latest/user/eventbridge-integration.html)** - Official AWS docs
- **[Lambda Container Images](https://docs.aws.amazon.com/lambda/latest/dg/images-create.html)** - Deployment guide
- **[EFS for Lambda](https://docs.aws.amazon.com/lambda/latest/dg/configuration-filesystem.html)** - Configuration docs

---

**Questions or concerns about this analysis?** Open an issue in the Castalia repository or start a discussion on GitHub.
