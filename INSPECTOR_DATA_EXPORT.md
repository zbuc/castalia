# AWS Inspector Data Export Guide

**Purpose**: Export production vulnerability findings from AWS Inspector for local development and testing of the Castalia triage system.

**Audience**: Developers setting up local Castalia environments who need real production data for testing the triage interface.

**Important**: This guide covers **one-time manual exports** for local development. Production deployments should use the automated `inspector_sync.py` integration for real-time syncing.

---

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Method 1: Web Console Export](#method-1-web-console-export-recommended-for-one-time-exports)
3. [Method 2: AWS CLI Direct Export](#method-2-aws-cli-direct-export-recommended-for-developers)
4. [Importing to Castalia](#importing-to-castalia)
5. [Troubleshooting](#troubleshooting)
6. [Production vs Development](#production-vs-development)

---

## Prerequisites

### AWS Credentials

Ensure your AWS CLI is configured with credentials that have access to Inspector:

```bash
aws configure
# Or use environment variables:
export AWS_ACCESS_KEY_ID=your_access_key
export AWS_SECRET_ACCESS_KEY=your_secret_key
export AWS_DEFAULT_REGION=us-east-1
```

### IAM Permissions

Your AWS credentials need the following permissions:

**Minimum for CLI Direct Export** (Method 2):
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "inspector2:ListFindings"
      ],
      "Resource": "*"
    }
  ]
}
```

**Additional for Web Console Export** (Method 1):
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "inspector2:ListFindings",
        "inspector2:CreateFindingsReport",
        "inspector2:GetFindingsReportStatus",
        "s3:PutObject",
        "s3:GetObject",
        "kms:Decrypt",
        "kms:GenerateDataKey"
      ],
      "Resource": "*"
    }
  ]
}
```

### Required Tools

- **AWS CLI v2**: `aws --version` (must be 2.x)
- **jq**: For JSON processing (optional but recommended)
  ```bash
  # macOS
  brew install jq

  # Linux
  sudo apt-get install jq
  ```

---

## Method 1: Web Console Export (Recommended for One-Time Exports)

**Use Case**: Best for non-technical users, one-time exports, or when you need CSV format.

**Limitation**: Requires S3 bucket setup and downloads from S3 (cannot export directly to local machine).

### Step 1: Configure S3 Bucket (One-Time Setup)

1. **Create or select an S3 bucket** in the same region as your Inspector findings
2. **Update bucket policy** to allow Inspector to write:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "AllowInspectorToWriteFindings",
      "Effect": "Allow",
      "Principal": {
        "Service": "inspector2.amazonaws.com"
      },
      "Action": [
        "s3:PutObject",
        "s3:PutObjectAcl",
        "s3:AbortMultipartUpload"
      ],
      "Resource": "arn:aws:s3:::your-bucket-name/*",
      "Condition": {
        "StringEquals": {
          "aws:SourceAccount": "YOUR_ACCOUNT_ID"
        },
        "ArnLike": {
          "aws:SourceArn": "arn:aws:inspector2:YOUR_REGION:YOUR_ACCOUNT_ID:report/*"
        }
      }
    }
  ]
}
```

### Step 2: Configure KMS Key (One-Time Setup)

1. **Create or select a KMS key** (customer-managed, symmetric)
2. **Update key policy** to allow Inspector:

```json
{
  "Sid": "AllowInspectorToEncrypt",
  "Effect": "Allow",
  "Principal": {
    "Service": "inspector2.amazonaws.com"
  },
  "Action": [
    "kms:Decrypt",
    "kms:GenerateDataKey"
  ],
  "Resource": "*",
  "Condition": {
    "StringEquals": {
      "aws:SourceAccount": "YOUR_ACCOUNT_ID"
    }
  }
}
```

### Step 3: Filter and Export Findings

1. **Navigate to AWS Inspector Console**
   - Go to: https://console.aws.amazon.com/inspector/v2/
   - Click **"Findings"** → **"All findings"**

2. **Apply Filters** (Critical for Production Data)
   - Click **"Add filter"** dropdown

   **Resource Tag Filter** (Required):
   - Select **"Resource tag"**
   - Enter:
     - **Key**: `ComplianceEnvironment`
     - **Value**: `prod`
   - Click **"Apply"**

   **Additional Recommended Filters**:
   - **Finding status**: Select `ACTIVE` (excludes closed findings)
   - **Severity**: Select `CRITICAL`, `HIGH` (optional - for high-priority testing)
   - **Exploit available**: Select `YES` (optional - for exploitable vulnerabilities)

3. **Verify Filter Results**
   - Check the findings count at the top of the page
   - Verify findings shown match your expectations

4. **Export Findings**
   - Click **"Export findings"** button (top-right)
   - **Report format**: Choose **JSON** (recommended - includes all fields)
     - JSON includes ~60+ fields per finding
     - CSV includes ~45 key fields
   - **S3 destination**:
     - Click **"Browse S3"** and select your bucket
     - Or enter manually: `s3://your-bucket-name/inspector-exports/`
   - **KMS key**: Select your configured KMS key from dropdown
   - Click **"Export"**

5. **Monitor Export Status**
   - Export duration varies based on findings count
   - Typical: 1-5 minutes for 100-1000 findings
   - Status shown in console notification bar

### Step 4: Download from S3

**Option A: AWS Console**
1. Navigate to S3 console
2. Find your bucket → `inspector-exports/` folder
3. Download the JSON/CSV file

**Option B: AWS CLI** (Faster)
```bash
# List recent exports
aws s3 ls s3://your-bucket-name/inspector-exports/

# Download the latest export
aws s3 cp s3://your-bucket-name/inspector-exports/findings-report-XXXXX.json \
  ./data/production_findings.json
```

**Result**: JSON file ready for import to Castalia

---

## Method 2: AWS CLI Direct Export (Recommended for Developers)

**Use Case**: Best for developers, scripting, automation, or when you don't have S3 setup. **No S3 bucket required.**

**Advantages**:
- ✅ Exports directly to local file (no S3 needed)
- ✅ Faster for small-to-medium datasets (<5,000 findings)
- ✅ Scriptable and automatable
- ✅ Customizable field selection
- ✅ Real-time data (no S3 delay)

### Basic Export - Production Findings Only

Export all active production findings to JSON:

```bash
aws inspector2 list-findings \
  --filter-criteria '{
    "findingStatus": [{
      "comparison": "EQUALS",
      "value": "ACTIVE"
    }],
    "resourceTags": [{
      "comparison": "EQUALS",
      "key": "ComplianceEnvironment",
      "value": "prod"
    }]
  }' \
  --output json > data/production_findings.json
```

**Verify export**:
```bash
jq '.findings | length' data/production_findings.json
# Output: 237 (example)
```

### Filtered Export - High Severity Only

Export only CRITICAL and HIGH severity findings:

```bash
aws inspector2 list-findings \
  --filter-criteria '{
    "findingStatus": [{
      "comparison": "EQUALS",
      "value": "ACTIVE"
    }],
    "resourceTags": [{
      "comparison": "EQUALS",
      "key": "ComplianceEnvironment",
      "value": "prod"
    }],
    "severity": [
      {"comparison": "EQUALS", "value": "CRITICAL"},
      {"comparison": "EQUALS", "value": "HIGH"}
    ]
  }' \
  --output json > data/critical_high_findings.json
```

### Filtered Export - Exploitable Vulnerabilities Only

Export findings with known exploits available:

```bash
aws inspector2 list-findings \
  --filter-criteria '{
    "findingStatus": [{
      "comparison": "EQUALS",
      "value": "ACTIVE"
    }],
    "resourceTags": [{
      "comparison": "EQUALS",
      "key": "ComplianceEnvironment",
      "value": "prod"
    }],
    "exploitAvailable": [{
      "comparison": "EQUALS",
      "value": "YES"
    }]
  }' \
  --output json > data/exploitable_findings.json
```

### Custom Field Export

Export only the fields you need for faster processing:

```bash
aws inspector2 list-findings \
  --filter-criteria '{
    "resourceTags": [{
      "comparison": "EQUALS",
      "key": "ComplianceEnvironment",
      "value": "prod"
    }],
    "findingStatus": [{
      "comparison": "EQUALS",
      "value": "ACTIVE"
    }]
  }' \
  --query 'findings[*].{
    FindingArn: findingArn,
    CVE: packageVulnerabilityDetails.vulnerabilityId,
    PackageName: packageVulnerabilityDetails.vulnerablePackages[0].name,
    PackageVersion: packageVulnerabilityDetails.vulnerablePackages[0].version,
    FixedVersion: packageVulnerabilityDetails.vulnerablePackages[0].fixedVersion,
    Severity: severity,
    InspectorScore: inspectorScore,
    ResourceType: resources[0].type,
    ResourceId: resources[0].id,
    ExploitAvailable: exploitAvailable,
    FixAvailable: fixAvailable,
    FirstObserved: firstObservedAt,
    LastObserved: lastObservedAt
  }' \
  --output json > data/custom_findings.json
```

### Export with Pagination (Large Datasets)

For accounts with many findings (>500), use pagination:

```bash
#!/bin/bash
# scripts/export_all_production_findings.sh

OUTPUT_FILE="data/all_production_findings.json"
TEMP_DIR="data/temp_exports"

mkdir -p "$TEMP_DIR"

echo "Exporting production findings with pagination..."

# Initial request
aws inspector2 list-findings \
  --max-results 500 \
  --filter-criteria '{
    "findingStatus": [{"comparison": "EQUALS", "value": "ACTIVE"}],
    "resourceTags": [{
      "comparison": "EQUALS",
      "key": "ComplianceEnvironment",
      "value": "prod"
    }]
  }' \
  --output json > "${TEMP_DIR}/page_1.json"

NEXT_TOKEN=$(jq -r '.nextToken // empty' "${TEMP_DIR}/page_1.json")
PAGE=2

# Continue pagination while nextToken exists
while [ -n "$NEXT_TOKEN" ]; do
  echo "Fetching page $PAGE..."

  aws inspector2 list-findings \
    --max-results 500 \
    --next-token "$NEXT_TOKEN" \
    --filter-criteria '{
      "findingStatus": [{"comparison": "EQUALS", "value": "ACTIVE"}],
      "resourceTags": [{
        "comparison": "EQUALS",
        "key": "ComplianceEnvironment",
        "value": "prod"
      }]
    }' \
    --output json > "${TEMP_DIR}/page_${PAGE}.json"

  NEXT_TOKEN=$(jq -r '.nextToken // empty' "${TEMP_DIR}/page_${PAGE}.json")
  PAGE=$((PAGE + 1))
done

# Merge all pages
echo "Merging $(($PAGE - 1)) pages..."
jq -s '{findings: [.[] | .findings[]] | unique_by(.findingArn)}' \
  ${TEMP_DIR}/page_*.json > "$OUTPUT_FILE"

# Cleanup
rm -rf "$TEMP_DIR"

TOTAL=$(jq '.findings | length' "$OUTPUT_FILE")
echo "✅ Export complete: $TOTAL findings in $OUTPUT_FILE"
```

**Make executable and run**:
```bash
chmod +x scripts/export_all_production_findings.sh
./scripts/export_all_production_findings.sh
```

### Export Multiple Tag Filters

Filter by multiple tags (all must match - AND logic):

```bash
aws inspector2 list-findings \
  --filter-criteria '{
    "findingStatus": [{
      "comparison": "EQUALS",
      "value": "ACTIVE"
    }],
    "resourceTags": [
      {
        "comparison": "EQUALS",
        "key": "ComplianceEnvironment",
        "value": "prod"
      },
      {
        "comparison": "EQUALS",
        "key": "Team",
        "value": "Platform"
      },
      {
        "comparison": "EQUALS",
        "key": "CriticalityLevel",
        "value": "tier1"
      }
    ]
  }' \
  --output json > data/platform_tier1_findings.json
```

**Important**:
- Maximum 10 `resourceTags` filters per request
- Only `EQUALS` comparison operator supported
- Tag matching is **case-sensitive** (`prod` ≠ `Prod`)

---

## Importing to Castalia

After exporting findings from AWS Inspector, import them into your local Castalia database.

### Step 1: Ensure Database Exists

The database is automatically created when you start the app, but you can verify:

```bash
# Check if database exists
ls -lh output/triage.db

# If needed, initialize manually
python -c "from web.triage_ui import init_db; init_db()"
```

### Step 2: Load Sample Data Script

Use the existing `load_sample_data.py` script to import your exported findings:

```bash
# Default: loads data/sample_inspector_findings.json
python scripts/load_sample_data.py

# Custom file path
python scripts/load_sample_data.py data/production_findings.json
```

**Expected Output**:
```
Loading findings from: data/production_findings.json
Found 237 findings to import
Imported finding: CVE-2023-12345 in openssl (arn:aws:ecr:...)
Imported finding: CVE-2023-54321 in libssl (arn:aws:lambda:...)
...
✅ Successfully imported 237 findings into output/triage.db

Next steps:
1. Start triage interface: python web/triage_ui.py
2. Open http://localhost:6500
3. Start triaging! Use keyboard shortcuts (1=relevant, 2=irrelevant, 3=mitigated)
```

### Step 3: Verify Import

```bash
# Check findings count
sqlite3 output/triage.db "SELECT COUNT(*) FROM findings;"

# Check sample findings
sqlite3 output/triage.db "SELECT cve_id, package_name, severity, resource_type FROM findings LIMIT 5;"

# Check findings by severity
sqlite3 output/triage.db "
  SELECT severity, COUNT(*) as count
  FROM findings
  GROUP BY severity
  ORDER BY
    CASE severity
      WHEN 'CRITICAL' THEN 1
      WHEN 'HIGH' THEN 2
      WHEN 'MEDIUM' THEN 3
      WHEN 'LOW' THEN 4
    END;
"
```

### Step 4: Start Triage Interface

```bash
# Using justfile (recommended)
just dev

# Or manually
python web/triage_ui.py

# Open browser to http://localhost:6500
```

---

## Troubleshooting

### Issue: "No findings returned"

**Possible Causes**:
1. **Tag mismatch**: Verify the tag key/value is correct and case-sensitive
   ```bash
   # Check what tags exist on your resources
   aws inspector2 list-findings --max-results 1 --output json | \
     jq '.findings[0].resources[0].tags'
   ```

2. **No production resources scanned**: Verify Inspector is scanning tagged resources
   ```bash
   # Check Inspector coverage
   aws inspector2 list-coverage \
     --filter-criteria '{
       "resourceTags": [{
         "comparison": "EQUALS",
         "key": "ComplianceEnvironment",
         "value": "prod"
       }]
     }'
   ```

3. **Wrong region**: Ensure AWS CLI is configured for correct region
   ```bash
   aws configure get region
   # Or specify explicitly
   aws inspector2 list-findings --region us-east-1 ...
   ```

### Issue: "Access Denied" or Permission Errors

**Solution**: Verify IAM permissions

```bash
# Test Inspector access
aws inspector2 list-findings --max-results 1

# Check your identity
aws sts get-caller-identity

# Verify attached policies
aws iam list-attached-user-policies --user-name YOUR_USERNAME
```

Add the required permissions from the [Prerequisites](#iam-permissions) section.

### Issue: Export is Too Large / Slow

**Solutions**:

1. **Add severity filter** to reduce dataset:
   ```bash
   # Only CRITICAL and HIGH
   --filter-criteria '{
     "severity": [
       {"comparison": "EQUALS", "value": "CRITICAL"},
       {"comparison": "EQUALS", "value": "HIGH"}
     ],
     ...
   }'
   ```

2. **Add resource type filter**:
   ```bash
   # Only container images (not Lambda, EC2, etc.)
   --filter-criteria '{
     "resourceType": [{
       "comparison": "EQUALS",
       "value": "AWS_ECR_CONTAINER_IMAGE"
     }],
     ...
   }'
   ```

3. **Use pagination** with smaller page sizes:
   ```bash
   aws inspector2 list-findings --max-results 100 ...
   ```

4. **Use custom field selection** (see [Custom Field Export](#custom-field-export))

### Issue: JSON Parsing Errors in Castalia

**Solution**: Validate JSON structure

```bash
# Validate JSON syntax
jq empty data/production_findings.json

# Check findings array exists
jq 'has("findings")' data/production_findings.json
# Output: true

# Check structure matches expected format
jq '.findings[0] | keys' data/production_findings.json
```

If using CLI `--query` parameter, ensure output matches Castalia's expected schema:
- Must have `findings` array at root level
- Each finding must have required fields: `packageVulnerabilityDetails`, `resources`, etc.

### Issue: "botocore.exceptions.NoRegionError"

**Solution**: Set AWS region

```bash
# Option 1: Environment variable
export AWS_DEFAULT_REGION=us-east-1

# Option 2: AWS config
aws configure set region us-east-1

# Option 3: Specify in command
aws inspector2 list-findings --region us-east-1 ...
```

### Issue: Rate Limiting / Throttling

**Symptoms**: `ThrottlingException` or `Too Many Requests`

**Solutions**:
1. Add delays between paginated requests
2. Reduce `--max-results` (default: 100, max: 500)
3. Use findings report export (Method 1) for very large datasets

**Rate Limits**:
- `list-findings`: ~5 TPS (transactions per second)
- `create-findings-report`: 1 concurrent report per account

---

## Production vs Development

### This Guide: Local Development Setup

**Purpose**: One-time or occasional exports for testing and development

**Methods**:
- Manual web console exports
- CLI direct exports
- Import via `load_sample_data.py`

**Best For**:
- Setting up local dev environment
- Testing new features
- Creating sample datasets
- Developers without AWS access in production

### Production: Automated Sync

**Purpose**: Continuous real-time syncing for production triage operations

**Method**: Use `src/inspector_sync.py` with automated scheduling

**Implementation**:
```python
# Production sync example (in your deployment)
from src.inspector_sync import InspectorSync

syncer = InspectorSync(use_aws=True)

# Sync with tag filtering
syncer.sync_findings(tag_filters=[
    {"key": "ComplianceEnvironment", "value": "prod"}
])
```

**Deployment Options**:
1. **Scheduled Lambda**: Run every 6-12 hours via EventBridge
2. **ECS Task**: Cron-scheduled task in your ECS cluster
3. **Step Functions**: Multi-stage sync with error handling
4. **Direct Integration**: Real-time EventBridge → Inspector → Castalia

**Benefits**:
- ✅ Automatic updates as new findings appear
- ✅ No manual export/import steps
- ✅ Handles pagination automatically
- ✅ Integrated with Castalia's suppression rule push-back

**See Also**:
- [AWS Deployment Guide](AWS_DEPLOYMENT.md) - Production deployment architecture
- [Deployment Summary](DEPLOYMENT_SUMMARY.md) - Quick production setup reference

---

## Quick Reference

### One-Liner Export Commands

**Production findings (basic)**:
```bash
aws inspector2 list-findings \
  --filter-criteria '{"findingStatus":[{"comparison":"EQUALS","value":"ACTIVE"}],"resourceTags":[{"comparison":"EQUALS","key":"ComplianceEnvironment","value":"prod"}]}' \
  --output json > data/prod.json
```

**Critical/High only**:
```bash
aws inspector2 list-findings \
  --filter-criteria '{"findingStatus":[{"comparison":"EQUALS","value":"ACTIVE"}],"resourceTags":[{"comparison":"EQUALS","key":"ComplianceEnvironment","value":"prod"}],"severity":[{"comparison":"EQUALS","value":"CRITICAL"},{"comparison":"EQUALS","value":"HIGH"}]}' \
  --output json > data/critical.json
```

**Exploitable only**:
```bash
aws inspector2 list-findings \
  --filter-criteria '{"findingStatus":[{"comparison":"EQUALS","value":"ACTIVE"}],"resourceTags":[{"comparison":"EQUALS","key":"ComplianceEnvironment","value":"prod"}],"exploitAvailable":[{"comparison":"EQUALS","value":"YES"}]}' \
  --output json > data/exploitable.json
```

### Import and Start

```bash
# Export from AWS
aws inspector2 list-findings \
  --filter-criteria '{"resourceTags":[{"comparison":"EQUALS","key":"ComplianceEnvironment","value":"prod"}]}' \
  --output json > data/prod.json

# Import to Castalia
python scripts/load_sample_data.py data/prod.json

# Start triage UI
just dev
# or: python web/triage_ui.py

# Open http://localhost:6500
```

---

## Additional Resources

- **[AWS Inspector User Guide](https://docs.aws.amazon.com/inspector/latest/user/)** - Official AWS documentation
- **[AWS CLI Inspector2 Reference](https://docs.aws.amazon.com/cli/latest/reference/inspector2/)** - Complete CLI command reference
- **[FilterCriteria API Reference](https://docs.aws.amazon.com/inspector/v2/APIReference/API_FilterCriteria.html)** - All available filter options
- **[Local Development Guide](LOCAL_DEV.md)** - Complete Castalia local setup guide

---

## Summary

### For Non-Technical Users
→ Use **Method 1: Web Console Export** with tag filtering for `ComplianceEnvironment=prod`

### For Developers
→ Use **Method 2: CLI Direct Export** for faster, scriptable exports

### For Production Deployment
→ Use automated `inspector_sync.py` integration (see [AWS Deployment Guide](AWS_DEPLOYMENT.md))

**Questions?** Open an issue in the Castalia repository or consult the AWS Inspector documentation linked above.
