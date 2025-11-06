# Pre-Triage Quick Start Guide

Get AI-assisted vulnerability triage suggestions in 5 minutes.

## What is Pre-Triage?

**Pre-Triage** uses AWS Bedrock (Claude 3.5 Sonnet) to suggest triage decisions based on your historical patterns. It:

- ✅ **Pre-fills** decision and rationale for faster triage
- ✅ **Learns** from your past decisions automatically
- ✅ **Saves costs** by grouping similar findings (80-90% reduction)
- ✅ **Tracks accuracy** so you can see how well it's working
- ✅ **Requires review** - all suggestions need analyst confirmation

**Example savings**: 100 findings with grouping → ~$0.15 instead of $1.50 (90% savings)

## Prerequisites

- AWS account with Bedrock access
- Claude 3.5 Sonnet model enabled in AWS Bedrock
- AWS credentials configured (access key or IAM role)
- At least 5-10 previously triaged findings for context

## Setup (5 Minutes)

### 1. Enable AWS Bedrock

```bash
# Via AWS Console:
# 1. Navigate to AWS Bedrock
# 2. Go to "Model access"
# 3. Enable "Claude 3.5 Sonnet"
# 4. Wait for approval (usually instant)

# Via AWS CLI:
aws bedrock list-foundation-models --region us-east-1 | grep claude-3-5
```

### 2. Configure Environment

Edit `.env`:

```bash
# Enable pre-triage
ENABLE_PRE_TRIAGE=true

# Minimum confidence to show suggestions (0.0-1.0)
PRE_TRIAGE_MIN_CONFIDENCE=0.70

# Process findings from last N days
PRE_TRIAGE_BATCH_DAYS=7

# Max historical examples in prompt
PRE_TRIAGE_MAX_HISTORICAL=10

# AWS Bedrock Configuration
AWS_BEDROCK_REGION=us-east-1
BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20241022-v2:0
```

### 3. Verify AWS Credentials

```bash
# Check credentials
aws sts get-caller-identity

# Test Bedrock access
aws bedrock list-foundation-models --region us-east-1
```

## Usage

### Step 1: Triage Some Findings Manually

Pre-triage learns from your decisions. Start by triaging 10-20 findings manually to build training data:

```bash
# Start triage UI
python web/triage_ui.py

# Open http://localhost:5000
# Triage 10-20 findings to create historical patterns
```

**Tip**: Focus on creating consistent patterns (e.g., always mark `dev-requirements.txt` vulnerabilities as irrelevant).

### Step 2: Run Pre-Triage Classification

```bash
# Classify recent untriaged findings
python src/pre_triage_classifier.py --days 7 --min-confidence 0.70

# Expected output:
# ✓ Grouped 50 findings into 8 groups
# ✓ Classified 8 representatives via Bedrock
# ✓ Generated 50 suggestions
# ✓ Total cost: $0.12
# ✓ Average confidence: 0.83
```

### Step 3: Review Suggestions in UI

```bash
# Open triage UI
open http://localhost:5000
```

You'll see findings with AI suggestions:

```
┌────────────────────────────────────────────────────────┐
│  💡 AI Suggestion: IRRELEVANT (85% confidence)        │
│     Based on 7 similar past decisions                 │
│                                                        │
│  Package: openssl v1.1.1k → v1.1.1l                   │
│  CVE: CVE-2023-0001 (HIGH)                            │
│                                                        │
│  Decision: [IRRELEVANT] ← Pre-selected               │
│  Rationale: [Pre-filled explanation]                  │
│                                                        │
│  [Enter] Submit   [Tab] Skip                          │
└────────────────────────────────────────────────────────┘
```

**Actions**:
- ✅ **Accept**: Press Enter to submit as-is
- ✏️ **Modify**: Edit rationale or change decision, then submit
- ⏭️ **Skip**: Tab to next finding

### Step 4: Monitor Performance

```bash
# View accuracy dashboard
open http://localhost:5000/pre_triage_stats
```

Dashboard shows:
- **Overall accuracy** (e.g., 87.5% correct)
- **Accuracy by decision type** (relevant vs irrelevant)
- **Confidence calibration** (is 85% confidence actually 85% accurate?)
- **Cost savings** (how much you saved with grouping)

## Advanced Usage

### Batch Processing

Add to cron for automated daily pre-triage:

```bash
# Daily at 2 AM: classify yesterday's findings
0 2 * * * cd /app && python src/pre_triage_classifier.py --days 1 --min-confidence 0.70
```

### Custom Confidence Thresholds

```bash
# Only show high-confidence suggestions (≥85%)
python src/pre_triage_classifier.py --days 7 --min-confidence 0.85

# Show all suggestions (≥50%)
python src/pre_triage_classifier.py --days 7 --min-confidence 0.50
```

### Dry Run (Testing)

```bash
# See what would be classified without making database changes
python src/pre_triage_classifier.py --days 7 --dry-run
```

### Process Specific Date Range

```bash
# Last 30 days
python src/pre_triage_classifier.py --days 30

# Last 7 days with high confidence threshold
python src/pre_triage_classifier.py --days 7 --min-confidence 0.80
```

## Understanding the Results

### Grouping Strategy

Findings are grouped by: `package_name|resource_type`

**Example groups**:
- `openssl|AWS_EC2_INSTANCE` → All OpenSSL vulnerabilities on EC2
- `nginx|AWS_LAMBDA_FUNCTION` → All nginx vulnerabilities in Lambda
- `log4j|AWS_ECR_CONTAINER_IMAGE` → All Log4j in container images

**Why group?**
- Similar findings usually have same resolution
- 1 Bedrock API call → applied to entire group
- 80-90% cost reduction

### Representative Selection

For each group, the finding with the **highest inspector_score** is sent to Bedrock.

**Rationale**: If the worst case is irrelevant, the entire group likely is.

### Historical Context

Bedrock sees up to 10 past decisions for the same `package + resource_type`.

**Example prompt includes**:
```
Historical Decision 1:
- Package: openssl v1.1.1j
- Decision: IRRELEVANT
- Rationale: "Instances in isolated VPC with no public IPs..."
- Analyst: security-team@company.com

Historical Decision 2:
[...]

Current Finding:
- Package: openssl v1.1.1k
- [Bedrock suggests decision based on pattern]
```

### Confidence Scores

| Confidence | Interpretation | Action |
|-----------|---------------|---------|
| 90-100% | High confidence | Usually safe to accept |
| 80-90% | Medium-high | Quick review recommended |
| 70-80% | Medium | Careful review needed |
| <70% | Low | Thoroughly review or skip |

## Troubleshooting

### No Suggestions Generated

**Problem**: Ran pre-triage but no suggestions appear.

**Solutions**:
1. Check `ENABLE_PRE_TRIAGE=true` in `.env`
2. Verify AWS credentials: `aws sts get-caller-identity`
3. Verify Bedrock access: `aws bedrock list-foundation-models`
4. Check minimum confidence threshold (lower it to 0.50 for testing)
5. Ensure you have historical decisions: `sqlite3 output/triage.db "SELECT COUNT(*) FROM triage_decisions;"`

### Low Accuracy (<70%)

**Problem**: Suggestions are frequently wrong.

**Solutions**:
1. Triage more findings to build better training data (aim for 20-30)
2. Be consistent with your decisions (same pattern → same decision)
3. Increase `PRE_TRIAGE_MAX_HISTORICAL` to 15-20 for more context
4. Review miscalibrated groups in stats dashboard
5. Exclude problematic groups (wait for more training data)

### High Costs

**Problem**: Bedrock costs higher than expected.

**Solutions**:
1. Check group sizes: `SELECT group_key, COUNT(*) FROM pre_triage_suggestions GROUP BY group_key`
2. Over-fragmented groups (size < 3) reduce savings
3. Increase `PRE_TRIAGE_MIN_CONFIDENCE` to reduce low-value API calls
4. Run less frequently (e.g., weekly instead of daily)
5. Limit `--days` parameter (e.g., `--days 3` instead of `--days 30`)

### AWS Permissions Error

**Problem**: `AccessDeniedException` when calling Bedrock.

**Solution**: Add IAM policy to user/role:
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "bedrock:InvokeModel",
        "bedrock:ListFoundationModels"
      ],
      "Resource": "*"
    }
  ]
}
```

### Over-Confident Predictions

**Problem**: 95% confidence but only 70% accurate.

**Solutions**:
1. More diverse training data needed
2. Check for conflicting historical decisions
3. Review prompt clarity (may need tuning)
4. Scale confidence scores (multiply by 0.9)

## Cost Estimation

### Claude 3.5 Sonnet Pricing

- **Input**: $0.003 per 1,000 tokens
- **Output**: $0.015 per 1,000 tokens

### Typical Costs

**Single Classification** (without grouping):
- Input: ~1,500 tokens (finding + historical context)
- Output: ~100 tokens (decision + rationale)
- Cost: **$0.0045 + $0.0015 = $0.006**

**With Grouping** (10x amplification):
- 1 API call → 10 suggestions
- Cost per finding: **$0.0006**

### Monthly Estimates

| Volume | Without Grouping | With Grouping (10x) | Savings |
|--------|-----------------|---------------------|---------|
| 100 findings/month | $0.60 | $0.06 | $0.54 (90%) |
| 500 findings/month | $3.00 | $0.30 | $2.70 (90%) |
| 1000 findings/month | $6.00 | $0.60 | $5.40 (90%) |

**Note**: Actual costs vary based on grouping efficiency and historical context size.

## Best Practices

### 1. Build Training Data First

Triage 20-30 findings manually before enabling pre-triage. Focus on creating consistent patterns.

### 2. Start with High Confidence

Use `--min-confidence 0.80` initially. Lower threshold once accuracy is proven.

### 3. Review Regularly

Check `/pre_triage_stats` weekly to monitor:
- Accuracy trends
- Calibration quality
- Cost efficiency

### 4. Be Consistent

Same pattern → same decision. Inconsistent historical decisions confuse the model.

### 5. Iterate Confidence Threshold

Start high (0.80), lower gradually (0.70) as accuracy improves with more training data.

### 6. Use for Speed, Not Automation

Pre-triage speeds up manual review (3-5x faster). It's not auto-triage - always review suggestions.

### 7. Track Edge Cases

When you override a suggestion, note why. Use this to improve future classifications.

## What's Next?

After using pre-triage for a few weeks:

1. **Review accuracy** in stats dashboard
2. **Adjust confidence thresholds** based on calibration
3. **Consider auto-apply** for very high confidence (≥95%) after validation
4. **Fine-tune prompts** if needed for your environment
5. **Collect 500+ labels** for future DeBERTa fine-tuning (Phase 2)

## Full Documentation

For detailed technical information:
- [Pre-Triage Design Document](PRE_TRIAGE_DESIGN.md) - Complete architecture and algorithms
- [README.md](README.md) - Project overview
- [Local Development Guide](LOCAL_DEV.md) - Development setup

## Support

- Report issues: GitHub Issues
- View logs: `python src/pre_triage_classifier.py --verbose`
- Test Bedrock: `aws bedrock invoke-model --help`
