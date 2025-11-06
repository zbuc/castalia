# Pre-Triage Classification Design

AI-assisted vulnerability triage using AWS Bedrock and historical decision patterns.

## Overview

The pre-triage system uses AWS Bedrock (Claude 3.5 Sonnet) to analyze incoming vulnerability findings and suggest triage decisions based on historical patterns. It provides analysts with pre-filled recommendations while maintaining human oversight.

**Key Benefits:**
- ⚡ **Faster triage** - Pre-filled decisions and rationales save time
- 🎯 **Context-aware** - Uses environmental details (VPC, IAM, tags) for accurate suggestions
- 💰 **Cost-optimized** - Groups similar findings to minimize API calls (80-90% cost reduction)
- 📊 **Learning system** - Tracks accuracy to improve over time
- 🔒 **Safe** - No auto-apply, analysts review all suggestions

## Architecture

```
AWS Inspector Findings (with rich context)
        ↓
Group by package + resource type
        ↓
Select representative (highest score) per group
        ↓
Query historical decisions (same package + resource type)
        ↓
Build rich Bedrock prompt (finding + context + historical)
        ↓
AWS Bedrock Claude 3.5 Sonnet
        ↓
Classification Result (decision + confidence + rationale)
        ↓
Apply to ALL findings in group (cost optimization)
        ↓
Store as suggestions in database
        ↓
Analyst reviews in UI (pre-filled, must confirm)
        ↓
Track accuracy (suggested vs actual)
```

## Cost Optimization Strategy

### Problem
Calling Bedrock for every finding would be expensive:
- 1000 findings × $0.015 per call = $15.00

### Solution: Grouping
Group similar findings and classify ONE representative:
- Group by: `package_name|resource_type`
- Example: `openssl|AWS_EC2_INSTANCE`
- Select representative: Finding with highest `inspector_score`
- Apply result to entire group

### Cost Savings Example
```
100 findings across 10 packages on EC2:
- Without grouping: 100 calls × $0.015 = $1.50
- With grouping: 10 calls × $0.015 = $0.15
- Savings: $1.35 (90% reduction)

Typical amplification: 1 API call → 5-50 suggestions
Cost per finding: $0.003 - $0.0003 instead of $0.015
```

## Rich Context Extraction

The system extracts comprehensive context from AWS Inspector findings to improve classification accuracy:

### Finding Details
- Package name, version, CVE ID
- Severity, Inspector score
- Vulnerability description
- Fixed version available
- File path (shows dev vs prod dependencies)

### Environmental Context
```json
{
  "network": {
    "vpc_id": "vpc-12345",
    "subnet_id": "subnet-67890",
    "has_public_ip": false
  },
  "iam": {
    "role": "arn:aws:iam::123:role/EC2-ReadOnly"
  },
  "platform": "AMAZON_LINUX_2023",
  "image_id": "ami-12345"
}
```

### CVSS Adjustments (Critical for Accuracy)
Inspector provides environmental adjustments to base CVSS scores:
```json
[
  {
    "metric": "NETWORK",
    "reason": "VPC isolated egress"
  },
  {
    "metric": "PRIVILEGES",
    "reason": "Restricted IAM role"
  },
  {
    "metric": "USER_INTERACTION",
    "reason": "Lambda read-only filesystem"
  }
]
```

These adjustments reveal mitigations that make vulnerabilities irrelevant in your environment.

### Resource Tags
```json
{
  "ComplianceEnvironment": "prod",
  "ServiceIdentifier": "mcam",
  "ServiceFeature": "web-api",
  "Environment": "production"
}
```

Tags provide business context about how resources are used.

### Remediation Commands
```json
{
  "recommendation": {
    "text": "Update openssl package"
  },
  "vulnerablePackages": [
    {
      "remediation": "sudo yum update openssl -y"
    }
  ]
}
```

Package-level remediation is more specific than general recommendations.

## Bedrock Prompt Structure

### Complete Prompt Template

```
You are a security analyst triaging AWS Inspector vulnerability findings.

HISTORICAL TRIAGE DECISIONS (same package + resource type):

Finding 1:
- Package: openssl v1.1.1k → Fixed in: 1.1.1l
- CVE: CVE-2023-0001 (HIGH, Inspector Score: 8.5)
- Description: Buffer overflow in OpenSSL TLS implementation allowing remote code execution
- Resource: AWS_EC2_INSTANCE (i-1234567890abcdef0)
- Platform: AMAZON_LINUX_2
- Network: VPC vpc-a92ee2cc, Subnet subnet-8ecb32f9 (private IPs only)
- IAM Role: arn:aws:iam::123456789012:instance-profile/EC2-ReadOnly-Role
- Tags: {ComplianceEnvironment: prod, ServiceIdentifier: api-gateway}
- CVSS Adjustments:
  [
    {"metric": "NETWORK", "reason": "VPC isolated egress"},
    {"metric": "PRIVILEGES", "reason": "Restricted IAM role - read-only permissions"},
    {"metric": "ATTACK_COMPLEXITY", "reason": "Requires authenticated access"}
  ]
- Remediation: sudo yum update openssl -y
- File Path: /usr/lib64/libssl.so.1.1

ANALYST DECISION: IRRELEVANT (confidence: 0.90)
RATIONALE: "Instance in isolated private subnet with no public IPs. VPC has egress-only
internet gateway. IAM role is read-only with no ability to exfiltrate data. Even if
exploited, attacker cannot establish reverse shell or move laterally due to network
isolation. Risk is effectively mitigated by infrastructure controls."
Analyst: security-team@company.com
Date: 2025-01-15

Finding 2:
[Similar format...]

[Up to 10 historical examples]

---

CURRENT FINDING TO CLASSIFY:

- Package: openssl v1.1.1j → Fixed in: 1.1.1l
- CVE: CVE-2023-0002 (HIGH, Inspector Score: 7.8)
- Description: Memory corruption in OpenSSL certificate parsing
- Resource: AWS_EC2_INSTANCE (i-abcdef1234567890)
- Platform: AMAZON_LINUX_2
- Network: VPC vpc-a92ee2cc, Subnet subnet-8ecb32f9 (private IPs only)
- IAM Role: arn:aws:iam::123456789012:instance-profile/EC2-ReadOnly-Role
- Tags: {ComplianceEnvironment: dev, ServiceIdentifier: api-gateway}
- CVSS Adjustments:
  [
    {"metric": "NETWORK", "reason": "VPC isolated egress"}
  ]
- Remediation: sudo yum update openssl -y
- File Path: /usr/lib64/libssl.so.1.1

---

TASK:
Based on the historical patterns and current finding's context, recommend a triage decision.

Consider:
1. Environmental mitigations (VPC isolation, IAM restrictions, etc.)
2. Consistency with past decisions for this package + resource type
3. Actual exploitability given the network/IAM context
4. Business impact based on tags (prod vs dev, service type)

Respond with decision ("relevant", "irrelevant", or "mitigated"), confidence (0.0-1.0),
and 2-3 sentence rationale explaining why based on environmental context.

Respond with ONLY valid JSON (no markdown formatting):
{"decision": "irrelevant", "confidence": 0.85, "rationale": "Similar to previous findings..."}
```

## Classification Algorithm

### 1. Group Findings
```python
groups = {}
for finding in findings:
    key = f"{finding['package_name']}|{finding['resource_type']}"
    groups[key].append(finding)
```

**Why this grouping?**
- Same package → Same vulnerability characteristics
- Same resource type → Same architectural patterns
- Pattern consistency: `krb5-libs` on EC2 has consistent mitigation patterns

### 2. Select Representative
```python
def select_representative(group):
    return max(group, key=lambda f: f['inspector_score'])
```

**Why highest score?**
- Represents "worst case" in the group
- If worst case is irrelevant, entire group likely is
- Conservative approach for safety

### 3. Query Historical Context
```sql
SELECT f.*, td.decision, td.rationale, td.analyst_name, td.created_at
FROM findings f
JOIN triage_decisions td ON f.id = td.finding_id
WHERE f.package_name = ? AND f.resource_type = ?
ORDER BY td.created_at DESC
LIMIT 10
```

**Why limit to 10?**
- Balance: Enough context vs token usage
- Recent decisions more relevant
- Diminishing returns after ~10 examples

### 4. Classify with Bedrock
```python
response = bedrock.converse(
    modelId="anthropic.claude-3-5-sonnet-20241022-v2:0",
    messages=[{"role": "user", "content": prompt}],
    inferenceConfig={
        "maxTokens": 500,
        "temperature": 0.3  # Low temperature for consistent decisions
    }
)

result = json.loads(response['output']['message']['content'][0]['text'])
# {"decision": "irrelevant", "confidence": 0.88, "rationale": "..."}
```

**Token usage:**
- Input: 1,000-5,000 tokens (depends on historical examples)
- Output: 50-150 tokens
- Cost: $0.003-$0.015 per classification

### 5. Apply to Group
```python
for finding in group:
    store_suggestion(
        finding_id=finding['id'],
        suggested_decision=result['decision'],
        suggested_rationale=result['rationale'],
        confidence=result['confidence'],
        group_key=group_key,
        representative_finding_id=representative['id'],
        similar_findings_count=len(group),
        bedrock_cost=total_cost / len(group)  # Allocate cost
    )
```

## Database Schema

### pre_triage_suggestions
```sql
CREATE TABLE pre_triage_suggestions (
    finding_id TEXT PRIMARY KEY,
    suggested_decision TEXT NOT NULL,          -- "relevant" | "irrelevant" | "mitigated"
    suggested_rationale TEXT NOT NULL,         -- AI-generated explanation
    confidence REAL NOT NULL,                  -- 0.0 - 1.0
    group_key TEXT NOT NULL,                   -- "package|resource_type"
    representative_finding_id TEXT,            -- Which finding was sent to Bedrock
    similar_findings_count INTEGER,            -- Group size
    historical_examples_count INTEGER,         -- How many examples in prompt
    bedrock_cost REAL,                         -- Cost allocated to this suggestion
    bedrock_input_tokens INTEGER,              -- Token usage
    bedrock_output_tokens INTEGER,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
)
```

### suggestion_accuracy
```sql
CREATE TABLE suggestion_accuracy (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    finding_id TEXT NOT NULL,
    suggested_decision TEXT NOT NULL,          -- What AI suggested
    actual_decision TEXT NOT NULL,             -- What analyst chose
    confidence REAL NOT NULL,                  -- AI's confidence
    was_correct BOOLEAN NOT NULL,              -- suggested == actual
    group_key TEXT NOT NULL,
    analyst_name TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
)
```

**Indexes:**
```sql
CREATE INDEX idx_accuracy_group ON suggestion_accuracy(group_key);
CREATE INDEX idx_accuracy_correct ON suggestion_accuracy(was_correct);
```

## User Interface

### Triage View (with Suggestions)

```
┌─────────────────────────────────────────────────────────────────┐
│  Finding 1 of 142                                    [87% done] │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  💡 AI Suggestion: IRRELEVANT (85% confidence)                  │
│     Based on 7 similar past decisions (12 findings in group)    │
│                                                                  │
│  Package: openssl v1.1.1k → v1.1.1l                             │
│  CVE: CVE-2023-0001 (HIGH, Score: 8.5)                          │
│  Resource: AWS_EC2_INSTANCE (i-1234567890abcdef0)               │
│                                                                  │
│  Description: Buffer overflow in OpenSSL...                      │
│                                                                  │
│  Network: Private subnet, no public IPs                         │
│  IAM: Read-only role                                            │
│  Tags: prod, api-gateway                                        │
│                                                                  │
│  ┌──────────────────────────────────────────────┐               │
│  │ Decision:                                    │               │
│  │  ● Relevant   ○ Irrelevant   ○ Mitigated   │   [SUGGESTED] │
│  └──────────────────────────────────────────────┘               │
│                                                                  │
│  Rationale:                                                     │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │ Instance in isolated VPC with egress-only gateway.       │  │
│  │ IAM role is read-only preventing data exfiltration.      │  │
│  │ Risk mitigated by infrastructure controls.               │  │
│  └──────────────────────────────────────────────────────────┘  │
│                                                                  │
│  [Enter] Submit   [Tab] Skip   [Ctrl+B] Bulk Apply             │
└─────────────────────────────────────────────────────────────────┘
```

**User Experience:**
1. Badge shows suggestion with confidence
2. Decision button pre-selected (visual indicator)
3. Rationale pre-filled in textarea
4. Analyst can accept as-is or modify
5. Must explicitly submit (no auto-apply)

### Statistics Dashboard (`/pre_triage_stats`)

```
┌────────────────────────────────────────────────────────────────┐
│  📊 Pre-Triage Performance                    [← Back to Triage]│
├────────────────────────────────────────────────────────────────┤
│                                                                 │
│  Overall Accuracy                                               │
│  ┌──────────────┬──────────────┬──────────────┬──────────────┐ │
│  │    87.5%     │      120     │      105     │      85%     │ │
│  │  Accuracy    │ Suggestions  │   Correct    │ Avg Confidence│ │
│  └──────────────┴──────────────┴──────────────┴──────────────┘ │
│                                                                 │
│  Accuracy by Decision Type                                      │
│  ┌────────────────────────────────────────────────────────────┐│
│  │ Decision     Total  Correct  Accuracy  Avg Confidence     ││
│  │ ──────────────────────────────────────────────────────────││
│  │ IRRELEVANT     85      78      91.8%        88%           ││
│  │ RELEVANT       28      22      78.6%        79%           ││
│  │ MITIGATED       7       5      71.4%        72%           ││
│  └────────────────────────────────────────────────────────────┘│
│                                                                 │
│  Confidence Calibration                                         │
│  ┌────────────────────────────────────────────────────────────┐│
│  │ Confidence   Count   Actual Accuracy   Calibration         ││
│  │ ──────────────────────────────────────────────────────────││
│  │ 90-100%       42        91.2%          ✓ Well calibrated  ││
│  │ 80-90%        53        85.3%          ✓ Well calibrated  ││
│  │ 70-80%        25        76.0%          ⚠ Miscalibrated    ││
│  └────────────────────────────────────────────────────────────┘│
│                                                                 │
│  Cost Efficiency                                                │
│  ┌──────────────┬──────────────┬──────────────┬──────────────┐ │
│  │   $0.47      │      18      │     120      │    6.7x      │ │
│  │ Total Cost   │  API Calls   │ Suggestions  │Amplification │ │
│  └──────────────┴──────────────┴──────────────┴──────────────┘ │
│                                                                 │
│  💰 Cost Savings from Grouping                                 │
│  Saved $3.13 (86.9% reduction)                                 │
│                                                                 │
│  Without grouping: $3.60                                       │
│  With grouping: $0.47                                          │
│  Cost per finding: $0.0039                                     │
└────────────────────────────────────────────────────────────────┘
```

## Confidence Calibration

**Goal**: Predicted confidence should match actual accuracy.

### Calibration Metrics

| Confidence Range | Expected Accuracy | Interpretation |
|-----------------|-------------------|----------------|
| 90-100% | ≥85% | High confidence should be highly accurate |
| 80-90% | 75-90% | Medium-high confidence |
| 70-80% | 65-80% | Medium confidence |
| <70% | <70% | Low confidence (still shown, but analyst aware) |

### Example: Well-Calibrated
```
Confidence 90%: 45/50 correct (90% accuracy) ✓ Well calibrated
```

### Example: Over-Confident
```
Confidence 95%: 60/80 correct (75% accuracy) ⚠ Over-confident
```

**Action**: Lower confidence threshold or tune prompt if consistently miscalibrated.

## Configuration

### Environment Variables (`.env`)

```bash
# Enable/disable pre-triage
ENABLE_PRE_TRIAGE=true

# Minimum confidence to show suggestions
# Suggestions below this threshold are not displayed
PRE_TRIAGE_MIN_CONFIDENCE=0.70

# How many days of findings to process in batch
PRE_TRIAGE_BATCH_DAYS=7

# Maximum historical examples to include in prompt
PRE_TRIAGE_MAX_HISTORICAL=10

# Future: Auto-apply threshold (currently unused)
PRE_TRIAGE_AUTO_APPLY_THRESHOLD=0.95

# AWS Bedrock Configuration
AWS_BEDROCK_REGION=us-east-1
BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20241022-v2:0
```

## Running Pre-Triage

### Command-Line Interface

```bash
# Classify findings from last 7 days with min 70% confidence
python src/pre_triage_classifier.py --days 7 --min-confidence 0.70

# Use custom database path
python src/pre_triage_classifier.py --db output/custom.db --days 30

# Dry run (no database writes)
python src/pre_triage_classifier.py --dry-run --days 7
```

### Workflow

```bash
# 1. Sync findings from AWS Inspector
python src/inspector_sync.py --pull --days 30

# 2. Run pre-triage classification
python src/pre_triage_classifier.py --days 7 --min-confidence 0.70

# 3. Start triage UI
python web/triage_ui.py

# 4. Open http://localhost:5000
# Findings will show AI suggestions

# 5. View statistics
# Open http://localhost:5000/pre_triage_stats
```

### Batch Processing (Production)

```bash
# Add to cron for daily pre-triage
0 2 * * * cd /app && python src/pre_triage_classifier.py --days 1 --min-confidence 0.70
```

## Performance Characteristics

### Latency
- **Group formation**: <1 second (database query)
- **Historical retrieval**: <100ms per group (indexed query)
- **Bedrock API call**: 1-3 seconds per group
- **Total**: 1-3 seconds per group (not per finding!)

### Throughput
- **100 findings, 10 groups**: ~30 seconds total
- **1000 findings, 50 groups**: ~2.5 minutes total
- Parallel group processing possible for scaling

### Cost (Claude 3.5 Sonnet)
- **Input**: $0.003 per 1K tokens
- **Output**: $0.015 per 1K tokens
- **Typical finding**: $0.003 - $0.015 per group
- **With grouping**: $0.0003 - $0.003 per finding

### Example: 1000 Findings/Month
```
Without grouping: 1000 × $0.015 = $15.00/month
With grouping (10x): 100 × $0.015 = $1.50/month

Savings: $13.50/month (90% reduction)
```

## Accuracy Analysis

### Expected Performance

| Scenario | Expected Accuracy | Reason |
|----------|------------------|--------|
| Consistent patterns | 85-95% | Historical examples strong signal |
| New vulnerability type | 60-75% | Less historical data |
| Environmental edge cases | 70-85% | Claude understands context |
| Mixed environments (prod/dev) | 75-90% | Tags help differentiate |

### Accuracy Drivers

**High Accuracy (>85%):**
- Package has 10+ historical decisions
- Consistent patterns in past decisions
- Clear environmental mitigations (VPC, IAM)
- Same analyst made historical decisions

**Lower Accuracy (60-75%):**
- New package (few historical decisions)
- Conflicting past decisions
- Complex edge cases
- Business context not in tags

## Future Enhancements

### Phase 1.5: Confidence-Based Auto-Apply (Future)
```python
if confidence >= 0.95 and accuracy_for_group >= 0.90:
    auto_apply_decision()
    notify_analyst_for_review()
```

**Criteria for auto-apply:**
- Confidence ≥95%
- Historical accuracy for group ≥90%
- At least 10 past decisions for pattern
- Analyst review within 24 hours

### Phase 2: Fine-Tuning (After 500+ Labels)
- Fine-tune Claude on your specific environment
- Custom model learns organizational patterns
- Lower costs with smaller model
- Faster inference

### Phase 3: Active Learning
- Prioritize uncertain findings for human review
- Focus analyst time on edge cases
- Continuous model improvement

## Safety Features

### 1. No Auto-Apply
- All suggestions require analyst confirmation
- Pre-filled for speed, not automated
- Analyst can modify or reject

### 2. Grouping Safety
- Conservative grouping (package + resource type)
- Highest score as representative (worst case)
- All group members visible in stats

### 3. Accuracy Tracking
- Every suggestion vs actual decision logged
- Dashboard shows miscalibration
- Low accuracy groups highlighted

### 4. Confidence Thresholds
- Configurable minimum confidence
- Low confidence suggestions not shown
- Analyst sees confidence score

### 5. Human-in-the-Loop
- Analyst makes final decision
- Can override any suggestion
- Rationale can be edited

## Troubleshooting

### Issue: Low Accuracy (<70%)

**Diagnosis:**
```sql
SELECT group_key,
       AVG(was_correct) as accuracy,
       COUNT(*) as samples
FROM suggestion_accuracy
GROUP BY group_key
HAVING accuracy < 0.70
ORDER BY samples DESC;
```

**Solutions:**
1. Check if historical decisions are inconsistent
2. Review prompt template for clarity
3. Increase `PRE_TRIAGE_MAX_HISTORICAL` for more context
4. Consider excluding problematic groups

### Issue: High Costs

**Diagnosis:**
```sql
SELECT group_key,
       COUNT(*) as group_size,
       AVG(bedrock_cost) as avg_cost
FROM pre_triage_suggestions
GROUP BY group_key
ORDER BY group_size ASC;
```

**Solutions:**
1. Check for over-fragmented groups (size < 3)
2. Adjust grouping strategy to consolidate
3. Increase `PRE_TRIAGE_MIN_CONFIDENCE` to reduce API calls
4. Batch less frequently (increase `PRE_TRIAGE_BATCH_DAYS`)

### Issue: Over-Confident Predictions

**Diagnosis:**
Check calibration in `/pre_triage_stats` dashboard.

**Solutions:**
1. Prompt engineering: Add uncertainty instructions
2. Increase temperature in Bedrock call (e.g., 0.3 → 0.5)
3. Require more historical examples before high confidence
4. Scale confidence scores (multiply by 0.9)

### Issue: Missing Suggestions

**Diagnosis:**
```sql
SELECT COUNT(*) FROM findings WHERE id NOT IN (
    SELECT finding_id FROM pre_triage_suggestions
);
```

**Solutions:**
1. Check `ENABLE_PRE_TRIAGE=true` in `.env`
2. Verify `PRE_TRIAGE_MIN_CONFIDENCE` threshold
3. Check Bedrock API permissions
4. Review classifier logs for errors

## Comparison with Other Approaches

### vs Traditional Rule Engine
| Aspect | Pre-Triage AI | Rule Engine |
|--------|--------------|-------------|
| Setup time | Minutes | Weeks |
| Adapts to new patterns | Yes | Manual updates |
| Handles edge cases | Good | Brittle |
| Explainability | Rationale provided | Rule logic |
| Cost | ~$0.001/finding | $0 |

### vs Full Auto-Triage
| Aspect | Pre-Triage AI | Auto-Triage |
|--------|--------------|-------------|
| Safety | Human review | Auto-applied |
| Risk | Low | High |
| Speed | Fast (pre-filled) | Fastest |
| Learning | Continuous | Periodic retraining |
| Cost | Low | Lower |

### vs Manual-Only Triage
| Aspect | Pre-Triage AI | Manual Only |
|--------|--------------|-------------|
| Speed | 3-5x faster | Baseline |
| Consistency | High | Variable |
| Analyst fatigue | Lower | Higher |
| Training data | Generated | Generated |
| Cost | ~$1-5/month | $0 |

## License

MIT License - See LICENSE file for details.
