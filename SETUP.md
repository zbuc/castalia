# Setup Guide

## Prerequisites

- Python 3.9 or higher
- AWS account with Bedrock access
- AWS CLI configured with credentials
- AWS Inspector running in your environment

## Step 1: Enable AWS Bedrock Access

### Request Model Access

1. Go to AWS Console → Bedrock
2. Navigate to "Model access" in the left sidebar
3. Click "Manage model access"
4. Select "Anthropic - Claude 3.5 Sonnet v2"
5. Click "Request model access"
6. Wait for approval (usually instant for Claude models)

### Verify Access

```bash
aws bedrock list-foundation-models --region us-east-1 | grep claude-3-5-sonnet
```

You should see: `anthropic.claude-3-5-sonnet-20241022-v2:0`

## Step 2: Set Up IAM Permissions

Create an IAM policy for Bedrock access:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "bedrock:InvokeModel",
        "bedrock:InvokeModelWithResponseStream"
      ],
      "Resource": "arn:aws:bedrock:*::foundation-model/anthropic.claude-3-5-sonnet-20241022-v2:0"
    }
  ]
}
```

Attach this policy to your IAM user or role.

## Step 3: Python Environment Setup

```bash
# Clone or navigate to project
cd castalia

# Create virtual environment
python -m venv venv

# Activate virtual environment
# On macOS/Linux:
source venv/bin/activate
# On Windows:
# venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## Step 4: Configure AWS Credentials

Option A: AWS CLI (recommended)
```bash
aws configure
# Enter your Access Key ID, Secret Access Key, region (us-east-1), output format (json)
```

Option B: Environment variables
```bash
export AWS_ACCESS_KEY_ID=your_access_key
export AWS_SECRET_ACCESS_KEY=your_secret_key
export AWS_DEFAULT_REGION=us-east-1
```

Option C: IAM role (if running on EC2/Lambda)
No configuration needed - uses instance profile.

## Step 5: Test Bedrock Connection

```bash
# Test the classifier
python src/bedrock_classifier.py
```

Expected output:
```
Testing Bedrock classifier...

Result:
{
  "decision": "relevant",
  "confidence": 0.85,
  "rationale": "High severity RCE in Lambda function requires patching",
  "needs_review": false,
  "_metadata": {
    "input_tokens": 450,
    "output_tokens": 75
  }
}

Estimated cost: $0.0025
```

## Step 6: Export Inspector Findings

### Via AWS Console

1. Go to AWS Console → Inspector
2. Click "Findings"
3. Select filters (e.g., last 30 days, specific resources)
4. Click "Actions" → "Export findings"
5. Choose CSV format
6. Download and save to `data/inspector_findings.csv`

### Via AWS CLI

```bash
# Export findings as JSON
aws inspector2 list-findings \
  --max-results 100 \
  --output json > data/inspector_findings.json

# Or export as CSV using a script (TODO: create export script)
```

## Step 7: Run the Pipeline

```bash
# Process findings
python src/triage_pipeline.py data/inspector_findings.csv

# Output will be in:
# - output/triage_results.json
# - output/triage_results.csv
```

## Step 8: Start Review Interface

```bash
# Start Flask app
python web/review_app.py

# Open browser to http://localhost:5000
```

## Troubleshooting

### "Model not found" error

**Problem**: `ModelNotFoundException`

**Solution**:
1. Verify model access granted in Bedrock console
2. Check region - model must be available in your region
3. Verify model ID: `anthropic.claude-3-5-sonnet-20241022-v2:0`

### "Access denied" error

**Problem**: `AccessDeniedException`

**Solution**:
1. Check IAM permissions include `bedrock:InvokeModel`
2. Verify AWS credentials are configured correctly
3. Check resource ARN in IAM policy matches model ID

### "Throttling" error

**Problem**: `ThrottlingException`

**Solution**:
1. Bedrock has default rate limits (usually 100 req/min)
2. Add retry logic with exponential backoff
3. Process findings in smaller batches
4. Request quota increase if needed

### High costs

**Problem**: Unexpectedly high AWS bills

**Solution**:
1. Check token counts in output logs
2. Verify rule coverage - more rules = fewer LLM calls
3. Review prompt size - reduce unnecessary context
4. Consider Claude 3 Haiku for lower-priority findings

## Configuration Options

Create `.env` file for custom settings:

```bash
# AWS Configuration
AWS_REGION=us-east-1
BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20241022-v2:0

# Classification Settings
CONFIDENCE_THRESHOLD=0.75
ENABLE_RULES=true

# Cost Controls
MAX_MONTHLY_SPEND=100.00
ALERT_EMAIL=security-team@company.com
```

## Next Steps

1. Review sample output in `output/triage_results.csv`
2. Adjust rules in `src/rules.py` based on your environment
3. Collect analyst feedback via review interface
4. Update cost projections in `COST_PROJECTIONS.md`
5. Measure baseline metrics (time saved, accuracy, etc.)

## Support

For issues:
1. Check CloudWatch logs for Bedrock API errors
2. Review `output/feedback.db` for classification patterns
3. Test individual findings with `bedrock_classifier.py`
4. Verify AWS service health: https://status.aws.amazon.com/
