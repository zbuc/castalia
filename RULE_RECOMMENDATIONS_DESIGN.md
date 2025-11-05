# Rule Recommendations Design Documentation

## Overview

The Rule Recommendation Engine is an intelligent automation system that analyzes triage history to detect patterns and automatically generate rules, reducing manual review workload over time. It implements a "learn from doing" approach where the system observes analyst decisions and suggests automation opportunities.

**Last Updated**: 2025-11-03
**Version**: 1.0

---

## Table of Contents

1. [Design Philosophy](#design-philosophy)
2. [Architecture](#architecture)
3. [Pattern Detection Algorithms](#pattern-detection-algorithms)
4. [Confidence Scoring](#confidence-scoring)
5. [Code Generation](#code-generation)
6. [User Interface](#user-interface)
7. [API Reference](#api-reference)
8. [Safety Features](#safety-features)
9. [Use Cases](#use-cases)
10. [Implementation Details](#implementation-details)
11. [Integration with Rules Engine](#integration-with-rules-engine)
12. [Performance](#performance)
13. [Future Enhancements](#future-enhancements)

---

## Design Philosophy

### Core Principles

1. **Learn From Doing**: Extract automation rules from actual analyst decisions, not theoretical patterns
2. **Human-in-the-Loop**: All rules require explicit approval before activation
3. **Statistical Confidence**: Only recommend patterns with strong statistical support (85%+ agreement)
4. **Transparency**: Show analysts the data behind each recommendation
5. **Conservative Thresholds**: Higher bars for broader pattern types (e.g., 95% for severity rules)

### The Automation Pyramid

```
┌─────────────────────────────────────────┐
│  Phase 1: Manual Triage (Week 1-2)      │
│  - 100% manual review                   │
│  - Build decision history               │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│  Phase 2: Pattern Detection (Week 2-3)  │
│  - Analyze 50+ decisions                │
│  - Detect consistent patterns           │
│  - Recommend automation rules           │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│  Phase 3: Rule-Based Automation (Week 3+)│
│  - 60-70% auto-classified               │
│  - Manual review for edge cases         │
│  - Continuous pattern learning          │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│  Phase 4: ML Automation (Month 2+)      │
│  - DeBERTa classifier (500+ labels)     │
│  - 85-90% auto-classified               │
│  - 5-10% manual review                  │
└─────────────────────────────────────────┘
```

### Why Pattern-Based Learning?

**Traditional Approach**:
```
Security team defines rules → Hope they cover everything → Miss edge cases
```

**Our Approach**:
```
Analysts triage findings → System learns patterns → Recommends proven rules
```

**Benefits**:
- ✅ Rules based on actual decisions, not assumptions
- ✅ Environment-specific (your AWS setup, not generic)
- ✅ Evolves with your security posture
- ✅ Discovers patterns humans might miss

---

## Architecture

### System Components

```
┌──────────────────────────────────────────────────────────┐
│                    Triage Interface                       │
│  Analysts make decisions → Stored in triage_decisions    │
└────────────┬─────────────────────────────────────────────┘
             │
             ▼
┌──────────────────────────────────────────────────────────┐
│                  Pattern Detector                         │
│  ┌────────────┐  ┌──────────────┐  ┌────────────────┐   │
│  │CVE Pattern │  │Package+CVE   │  │Environment     │   │
│  │Analyzer    │  │Analyzer      │  │Analyzer        │   │
│  └────────────┘  └──────────────┘  └────────────────┘   │
│  ┌────────────┐                                          │
│  │Severity    │  Each analyzes different dimensions     │
│  │Analyzer    │  of triage history                      │
│  └────────────┘                                          │
└────────────┬─────────────────────────────────────────────┘
             │
             ▼
┌──────────────────────────────────────────────────────────┐
│                Confidence Scorer                          │
│  Calculates: agreement_rate = dominant / total           │
│  Filters: confidence >= 0.85 AND samples >= 5            │
└────────────┬─────────────────────────────────────────────┘
             │
             ▼
┌──────────────────────────────────────────────────────────┐
│                  Code Generator                           │
│  Generates Python if/elif/else rule code                 │
│  Includes: condition, decision, confidence, rationale    │
└────────────┬─────────────────────────────────────────────┘
             │
             ▼
┌──────────────────────────────────────────────────────────┐
│             Recommendation UI                             │
│  ┌──────────────────────────────────────────────────┐   │
│  │ Review recommendations                            │   │
│  │ View generated code                               │   │
│  │ Approve or reject                                 │   │
│  └──────────────────────────────────────────────────┘   │
└────────────┬─────────────────────────────────────────────┘
             │
             ▼
┌──────────────────────────────────────────────────────────┐
│          rule_recommendations table                       │
│  Approved rules stored for integration                   │
└──────────────────────────────────────────────────────────┘
```

### Data Flow

```
1. ACCUMULATION PHASE
   - Analyst triages 50+ findings
   - Decisions stored: finding_id → decision + rationale
   - Database grows with labeled examples

2. DETECTION PHASE (On-demand or scheduled)
   - RuleRecommender.analyze_patterns() runs
   - 4 pattern analyzers examine triage history
   - Statistical tests applied (confidence, sample size)

3. GENERATION PHASE
   - High-confidence patterns → rule recommendations
   - Python code auto-generated for each rule
   - Common rationale extracted

4. REVIEW PHASE
   - Analyst visits /rule_recommendations
   - Reviews pattern, confidence, code
   - Approves or rejects each rule

5. ACTIVATION PHASE
   - Approved rules stored with approved=1
   - Rules engine loads approved rules
   - Future findings auto-classified
```

---

## Pattern Detection Algorithms

### 1. CVE-Based Pattern Detection

**Purpose**: Detect CVEs that consistently receive the same triage decision

**Algorithm**:
```python
FOR each CVE in triage history:
    decisions = GROUP BY decision
    total_count = SUM(decision counts)

    IF total_count >= min_samples (5):
        dominant_decision = MAX(decisions by count)
        confidence = dominant_count / total_count

        IF confidence >= min_confidence (0.85):
            RECOMMEND rule for this CVE
```

**SQL Query** (`rule_recommender.py:71-81`):
```sql
SELECT
    f.cve_id,
    td.decision,
    COUNT(*) as count,
    GROUP_CONCAT(td.rationale, ' | ') as rationales
FROM triage_decisions td
JOIN findings f ON td.finding_id = f.id
WHERE f.cve_id IS NOT NULL AND f.cve_id != ''
GROUP BY f.cve_id, td.decision
```

**Example**:
```
CVE-2023-12345:
  - irrelevant: 8 decisions
  - relevant: 1 decision
  - mitigated: 0 decisions

Total: 9 decisions
Confidence: 8/9 = 88.9%
Status: ✅ Recommend (>85% threshold, >5 samples)

Generated Rule:
if finding.get("cve_id") == "CVE-2023-12345":
    return ("irrelevant", 0.95, "Pattern learned from 9+ consistent triage decisions")
```

**When to Use**:
- CVE is universally irrelevant (e.g., Windows-only CVE in Linux environment)
- CVE always triggers same mitigation
- Organization-wide policy on specific CVE

**Limitations**:
- Doesn't consider resource type (Lambda vs EC2)
- May be too broad for context-dependent CVEs

---

### 2. Package + CVE Pattern Detection

**Purpose**: Detect specific package+CVE combinations (more granular than CVE-only)

**Algorithm**:
```python
FOR each (package, CVE) pair in triage history:
    decisions = GROUP BY decision
    total_count = SUM(decision counts)

    IF total_count >= min_samples (5):
        dominant_decision = MAX(decisions by count)
        confidence = dominant_count / total_count

        IF confidence >= min_confidence (0.85):
            RECOMMEND rule for this package+CVE
```

**SQL Query** (`rule_recommender.py:125-136`):
```sql
SELECT
    f.package_name,
    f.cve_id,
    td.decision,
    COUNT(*) as count,
    GROUP_CONCAT(td.rationale, ' | ') as rationales
FROM triage_decisions td
JOIN findings f ON td.finding_id = f.id
WHERE f.package_name IS NOT NULL AND f.cve_id IS NOT NULL
GROUP BY f.package_name, f.cve_id, td.decision
```

**Example**:
```
axios + CVE-2023-45857:
  - irrelevant: 6 decisions
  - relevant: 0 decisions

fast-json + CVE-2023-45857:
  - relevant: 4 decisions
  - irrelevant: 0 decisions

Analysis:
- Same CVE affects different packages differently
- axios implementation is safe (6/6 irrelevant)
- fast-json has vulnerable code path (4/4 relevant)

Generated Rules (2):
1. if (finding.get("package_name") == "axios" and
       finding.get("cve_id") == "CVE-2023-45857"):
       return ("irrelevant", 0.95, "axios CVE-2023-45857 pattern from triage history")

2. if (finding.get("package_name") == "fast-json" and
       finding.get("cve_id") == "CVE-2023-45857"):
       return ("relevant", 0.95, "fast-json CVE-2023-45857 pattern from triage history")
```

**When to Use**:
- Same CVE affects different packages differently
- Package-specific implementation details matter
- More precise than CVE-only rules

**Benefits Over CVE-Only**:
- ✅ Avoids false positives from different package implementations
- ✅ Higher precision
- ✅ Smaller blast radius if rule is wrong

---

### 3. Environment-Based Pattern Detection

**Purpose**: Detect resource type + vulnerability type patterns (e.g., file write on Lambda)

**Algorithm**:
```python
FOR each (resource_type, vulnerability_type) pair in history:
    decisions = GROUP BY decision
    total_count = SUM(decision counts)

    IF total_count >= min_samples (5):
        dominant_decision = MAX(decisions by count)
        confidence = dominant_count / total_count

        IF confidence >= min_confidence (0.85):
            RECOMMEND environment rule
```

**SQL Query** (`rule_recommender.py:179-190`):
```sql
SELECT
    f.resource_type,
    f.vulnerability_type,
    td.decision,
    COUNT(*) as count,
    GROUP_CONCAT(td.rationale, ' | ') as rationales
FROM triage_decisions td
JOIN findings f ON td.finding_id = f.id
WHERE f.resource_type IS NOT NULL AND f.vulnerability_type IS NOT NULL
GROUP BY f.resource_type, f.vulnerability_type, td.decision
```

**Example**:
```
AWS_LAMBDA_FUNCTION + "file write":
  - irrelevant: 12 decisions
  - relevant: 0 decisions
  - mitigated: 0 decisions

Reason: Lambda has read-only filesystem
Confidence: 12/12 = 100%
Status: ✅ Recommend

Generated Rule:
if (finding.get("resource_type") == "AWS_LAMBDA_FUNCTION" and
    "file write" in finding.get("vulnerability_type", "").lower()):
    return ("irrelevant", 0.90, "file write on AWS_LAMBDA_FUNCTION - learned pattern")
```

**Real-World Examples**:

| Resource Type | Vulnerability Type | Decision | Reason |
|---------------|-------------------|----------|---------|
| AWS_LAMBDA_FUNCTION | File write | Irrelevant | Read-only FS |
| AWS_LAMBDA_FUNCTION | Privilege escalation | Irrelevant | Isolated execution |
| AWS_EC2_INSTANCE | Network access | Relevant | Full network access |
| AWS_ECS_TASK | Container escape | Mitigated | SELinux enabled |

**When to Use**:
- Environment-specific mitigations apply universally
- AWS service constraints prevent exploitation
- Infrastructure configuration provides defense

**Benefits**:
- ✅ Captures infrastructure-level security controls
- ✅ Reusable across many CVEs
- ✅ Environment-aware (not just package-based)

---

### 4. Severity-Based Pattern Detection

**Purpose**: Detect severity + resource type patterns (use with caution)

**Algorithm**:
```python
FOR each (severity, resource_type) pair in history:
    decisions = GROUP BY decision
    total_count = SUM(decision counts)

    IF total_count >= min_samples (5):
        dominant_decision = MAX(decisions by count)
        confidence = dominant_count / total_count

        IF confidence >= 0.95:  # HIGHER threshold (95% vs 85%)
            RECOMMEND severity rule
```

**Why Higher Threshold?**
- Severity is a broad categorization
- Risk of over-generalizing
- False negatives are dangerous (missing real threats)

**SQL Query** (`rule_recommender.py:238-248`):
```sql
SELECT
    f.severity,
    f.resource_type,
    td.decision,
    COUNT(*) as count,
    GROUP_CONCAT(td.rationale, ' | ') as rationales
FROM triage_decisions td
JOIN findings f ON td.finding_id = f.id
GROUP BY f.severity, f.resource_type, td.decision
```

**Example (Rare but Valid)**:
```
LOW severity + AWS_LAMBDA_FUNCTION:
  - irrelevant: 19 decisions
  - relevant: 1 decision

Confidence: 19/20 = 95.0%
Status: ✅ Recommend (exactly at threshold)

Reason: Organization policy - Lambda is ephemeral,
        only HIGH+ findings triaged for Lambda

Generated Rule:
if (finding.get("severity") == "LOW" and
    finding.get("resource_type") == "AWS_LAMBDA_FUNCTION"):
    return ("irrelevant", 0.85, "LOW findings on AWS_LAMBDA_FUNCTION - learned pattern")
```

**Warning Signs** (Don't recommend):
```
HIGH severity + AWS_EC2_INSTANCE:
  - irrelevant: 8 decisions
  - relevant: 2 decisions

Confidence: 8/10 = 80%
Status: ❌ Do NOT recommend (below 95% threshold)

Reason: Too risky - HIGH severity should always be reviewed
```

**When to Use** (Rarely):
- Organization-wide policy on severity thresholds
- Specific resource types have blanket policies
- Very high confidence (95%+) and many samples (10+)

**When NOT to Use**:
- ❌ Never for HIGH or CRITICAL severity
- ❌ Not for production EC2 instances
- ❌ Not with <95% confidence

---

## Confidence Scoring

### Statistical Foundation

**Confidence Formula**:
```
confidence = dominant_decision_count / total_decision_count
```

**Minimum Requirements**:
```python
min_confidence = 0.85  # 85% agreement
min_samples = 5        # At least 5 decisions

# Exception: Severity rules
severity_min_confidence = 0.95  # 95% agreement required
```

### Confidence Tiers

| Confidence | Color Code | Meaning | Action |
|------------|------------|---------|--------|
| 95-100% | Green | Very high agreement | Auto-approve safe |
| 85-94% | Yellow | High agreement | Review carefully |
| <85% | N/A | Insufficient agreement | Not recommended |

### Sample Size Impact

```
Same confidence, different sample sizes:

Pattern A: 5/5 = 100% confidence (5 samples)
Pattern B: 20/20 = 100% confidence (20 samples)

Pattern B is more reliable despite same confidence!
```

**UI Display**:
```
✅ 100% confident (20 samples)  ← More trustworthy
✅ 100% confident (5 samples)   ← Less trustworthy
⚠️  88% confident (8 samples)   ← Review carefully
```

### Edge Cases

**Scenario 1: Split Decisions**
```
CVE-2023-12345:
  - irrelevant: 5
  - relevant: 4

Confidence: 5/9 = 55.6%
Status: ❌ Not recommended (below 85%)

Reason: Unclear pattern - needs more data or is context-dependent
```

**Scenario 2: Exactly at Threshold**
```
Package + CVE:
  - mitigated: 5
  - relevant: 1
  - irrelevant: 0

Confidence: 5/6 = 83.3%
Status: ❌ Not recommended (below 85%)

Need: 1 more 'mitigated' decision to reach 6/7 = 85.7%
```

**Scenario 3: High Confidence, Low Samples**
```
Environment pattern:
  - irrelevant: 4
  - relevant: 0

Confidence: 4/4 = 100%
Status: ❌ Not recommended (below 5 samples)

Reason: Sample size too small, could be coincidence
```

---

## Code Generation

### Auto-Generated Rule Format

All generated rules follow this template:

```python
# Auto-generated rule from triage patterns
if <condition>:
    return (<decision>, <confidence>, <rationale>)
```

### Pattern-Specific Templates

**1. CVE Rule** (`rule_recommender.py:301-307`):
```python
# Auto-generated rule from triage patterns
if finding.get("cve_id") == "CVE-2023-45857":
    return ("irrelevant", 0.95, "Pattern learned from 5+ consistent triage decisions")
```

**2. Package+CVE Rule** (`rule_recommender.py:309-316`):
```python
# Auto-generated rule from triage patterns
if (finding.get("package_name") == "axios" and
    finding.get("cve_id") == "CVE-2023-45857"):
    return ("irrelevant", 0.95, "axios CVE-2023-45857 pattern from triage history")
```

**3. Environment Rule** (`rule_recommender.py:318-325`):
```python
# Auto-generated rule from triage patterns
if (finding.get("resource_type") == "AWS_LAMBDA_FUNCTION" and
    "file write" in finding.get("vulnerability_type", "").lower()):
    return ("irrelevant", 0.90, "file write on AWS_LAMBDA_FUNCTION - learned pattern")
```

**4. Severity Rule** (`rule_recommender.py:327-334`):
```python
# Auto-generated rule from triage patterns
if (finding.get("severity") == "LOW" and
    finding.get("resource_type") == "AWS_LAMBDA_FUNCTION"):
    return ("irrelevant", 0.85, "LOW findings on AWS_LAMBDA_FUNCTION - learned pattern")
```

### Code Integration

**Manual Integration** (Current):
```python
# Copy approved rule code to src/rules.py

def triage_finding(finding: Dict) -> Tuple[str, float, str]:
    """Apply automated triage rules."""

    # Existing manual rules
    ...

    # Paste approved auto-generated rules here
    if finding.get("cve_id") == "CVE-2023-45857":
        return ("irrelevant", 0.95, "Pattern learned from 5+ consistent triage decisions")

    ...
```

**Future: Automated Integration**:
```python
# Load approved rules dynamically
approved_rules = RuleRecommender().get_approved_rules()

for rule in approved_rules:
    # Execute rule condition dynamically
    if eval(rule['condition']):
        return (rule['decision'], rule['confidence'], rule['rationale'])
```

---

## User Interface

### Accessing Rule Recommendations

**From Triage Interface**:
```
Main triage page → "🤖 View Rule Recommendations →" link (top right)
```

**Direct URL**:
```
http://localhost:6500/rule_recommendations
```

### Dashboard View

```
┌──────────────────────────────────────────────────────────┐
│ 🤖 Automated Rule Recommendations                        │
│ Based on your triage history, these patterns have been   │
│ detected and can be automated.                           │
├──────────────────────────────────────────────────────────┤
│ ┌────────────┐  ┌────────────┐  ┌────────────┐          │
│ │     8      │  │     6      │  │    45      │          │
│ │   Rules    │  │High Conf   │  │Total       │          │
│ │Recommended │  │  (>90%)    │  │Samples     │          │
│ └────────────┘  └────────────┘  └────────────┘          │
└──────────────────────────────────────────────────────────┘
```

### Recommendation Card

```
┌──────────────────────────────────────────────────────────┐
│ CVE CVE-2023-45857                         95% confident │ ← Green badge
├──────────────────────────────────────────────────────────┤
│ Rule Type: Cve Rule                                      │
│ Decision:  [IRRELEVANT]                                  │
│ Based on:  8 consistent triage decisions                │
│ Common Rationale: "Dev dependency, not in production"   │
│                                                          │
│ ▸ View generated rule code                              │ ← Expandable
│                                                          │
│ [✓ Approve & Add to Rules]  [✗ Not Now]                │
└──────────────────────────────────────────────────────────┘
```

### Expandable Code View

```
▾ View generated rule code

┌──────────────────────────────────────────────────────────┐
│ # Auto-generated rule from triage patterns               │
│ if finding.get("cve_id") == "CVE-2023-45857":           │
│     return ("irrelevant", 0.95,                         │
│             "Pattern learned from 5+ consistent triage   │
│              decisions")                                 │
└──────────────────────────────────────────────────────────┘
```

### Approval Workflow

**1. Click "Approve & Add to Rules"**
```javascript
Confirmation dialog:
"Approve rule: 'CVE CVE-2023-45857'?

This will auto-classify future findings matching this pattern."

[OK] [Cancel]
```

**2. On Approval**
```javascript
POST /approve_rule
{
    "recommendation": {
        "type": "cve_rule",
        "pattern": "CVE CVE-2023-45857",
        "condition": {"cve_id": "CVE-2023-45857"},
        "decision": "irrelevant",
        "confidence": 0.95,
        "sample_size": 8,
        ...
    }
}

Response:
"Rule approved! It will be active on next sync."
```

**3. Card Updates**
- Card disappears or shows "Approved" badge
- Page reloads to show remaining recommendations

### No Recommendations View

```
┌──────────────────────────────────────────────────────────┐
│                                                          │
│           No Rule Recommendations Yet                    │
│                                                          │
│      Continue triaging findings to build pattern data.   │
│                                                          │
│      Rules are recommended after 5+ consistent           │
│      decisions on the same pattern.                      │
│                                                          │
└──────────────────────────────────────────────────────────┘

[← Back to Triage]
```

---

## API Reference

### GET /rule_recommendations

**Purpose**: Display rule recommendations UI

**Endpoint**: `GET /rule_recommendations`

**Process**:
1. Initialize RuleRecommender
2. Run analyze_patterns()
3. Render template with recommendations

**Implementation** (`triage_ui.py:413-421`):
```python
@app.route('/rule_recommendations')
def rule_recommendations():
    """Show recommended rules based on triage patterns."""
    from src.rule_recommender import RuleRecommender

    recommender = RuleRecommender()
    recommendations = recommender.analyze_patterns()

    return render_template('rule_recommendations.html',
                         recommendations=recommendations)
```

**Response**: HTML page with recommendation cards

**Example Recommendations Data**:
```python
[
    {
        "type": "cve_rule",
        "pattern": "CVE CVE-2023-45857",
        "condition": {"cve_id": "CVE-2023-45857"},
        "decision": "irrelevant",
        "confidence": 0.95,
        "sample_size": 8,
        "rationale": "Dev dependency, not in production",
        "rule_code": "if finding.get(\"cve_id\") == \"CVE-2023-45857\":\n..."
    },
    ...
]
```

---

### POST /approve_rule

**Purpose**: Approve a recommended rule for activation

**Endpoint**: `POST /approve_rule`

**Request Body**:
```json
{
    "recommendation": {
        "type": "cve_rule",
        "pattern": "CVE CVE-2023-45857",
        "condition": {"cve_id": "CVE-2023-45857"},
        "decision": "irrelevant",
        "confidence": 0.95,
        "sample_size": 8,
        "rationale": "Dev dependency, not in production",
        "rule_code": "if finding.get(\"cve_id\") == \"CVE-2023-45857\":\n..."
    }
}
```

**Implementation** (`triage_ui.py:424-433`):
```python
@app.route('/approve_rule', methods=['POST'])
def approve_rule():
    """Approve a recommended rule."""
    from src.rule_recommender import RuleRecommender

    data = request.json
    recommender = RuleRecommender()
    recommender.save_recommendation(data['recommendation'], approved=True)

    return jsonify({'status': 'success'})
```

**Database Operation**:
```sql
INSERT INTO rule_recommendations
(type, pattern, condition, decision, confidence, sample_size,
 rationale, rule_code, approved)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
```

**Response**:
```json
{
    "status": "success"
}
```

**Side Effects**:
- Rule saved to database with `approved=1`
- Available via `get_approved_rules()` for integration
- Ready for manual copy-paste to `rules.py`

---

## Safety Features

### 1. Human-in-the-Loop Approval

**No Auto-Activation**:
```
Rules are NEVER automatically activated
    ↓
Every rule requires explicit analyst approval
    ↓
Analyst reviews pattern, confidence, code before approving
```

**Review Process**:
```
1. Analyst examines recommendation card
2. Checks confidence score and sample size
3. Reviews common rationale
4. Expands and reads generated code
5. Decides: Approve or Reject
```

---

### 2. Statistical Thresholds

**Minimum Confidence**:
```python
min_confidence = 0.85  # 85% for most patterns
severity_min_confidence = 0.95  # 95% for severity rules
```

**Minimum Samples**:
```python
min_samples = 5  # Need at least 5 decisions
```

**Rationale**:
```
85% = 1 dissenting opinion per 6-7 decisions (acceptable)
95% = 1 dissenting opinion per 20 decisions (conservative)
5 samples = Enough to avoid coincidence, not too many
```

---

### 3. Pattern-Specific Safeguards

**Severity Rules - Higher Bar**:
```python
# Severity rules require 95% confidence (vs 85%)
if confidence >= 0.95:  # More conservative
    recommend_severity_rule()
```

**Why**: Severity is broad categorization, higher risk of false negatives

**Environment Rules - Lower Confidence Score**:
```python
return ("irrelevant", 0.90, "...")  # 0.90 vs 0.95
```

**Why**: Environment patterns are strong but not 100% deterministic

---

### 4. Transparency & Traceability

**Every Recommendation Shows**:
- ✅ Exact confidence percentage
- ✅ Sample size (number of decisions)
- ✅ Common rationale from actual triage
- ✅ Generated code (reviewable before approval)

**Audit Trail**:
```sql
-- Every approval tracked in database
SELECT * FROM rule_recommendations
WHERE approved = 1
ORDER BY created_at DESC;
```

**Code Comments**:
```python
# Auto-generated rule from triage patterns
# ^^^ Clearly marked as ML-generated
```

---

### 5. Graceful Degradation

**Insufficient Data**:
```
< 5 samples → No recommendation shown
< 85% confidence → No recommendation shown
```

**No Recommendations State**:
```
Shows helpful message:
"No Rule Recommendations Yet
 Continue triaging findings to build pattern data.
 Rules are recommended after 5+ consistent decisions."
```

**Never Fails**:
```python
try:
    recommendations = recommender.analyze_patterns()
except Exception:
    recommendations = []  # Show empty state
```

---

## Use Cases

### Use Case 1: Dev Dependency Auto-Classification

**Scenario**: Test utilities package appears across 15 Lambda functions

**Week 1-2 (Manual Triage)**:
```
Finding 1: test-utils@1.0.0 CVE-2023-12345 on lambda-api-handler
Decision: Irrelevant
Rationale: "Dev dependency, excluded from production builds"

Finding 2: test-utils@1.0.0 CVE-2023-12345 on lambda-auth-service
Decision: Irrelevant
Rationale: "Dev dependency not in production bundle"

... (repeat for 8 more findings)

Total: 10 findings, all "irrelevant", similar rationale
```

**Week 3 (Pattern Detection)**:
```
Visit /rule_recommendations

Recommendation Card:
┌────────────────────────────────────────────┐
│ test-utils with CVE-2023-12345   100% ✓   │
│ Package+CVE Rule                           │
│ Decision: IRRELEVANT                       │
│ Based on: 10 consistent decisions          │
│ Rationale: "Dev dependency, excluded..."  │
│                                            │
│ Generated Code:                            │
│ if (finding.get("package_name") ==         │
│     "test-utils" and                       │
│     finding.get("cve_id") ==               │
│     "CVE-2023-12345"):                     │
│     return ("irrelevant", 0.95, ...)       │
│                                            │
│ [Approve] [Reject]                         │
└────────────────────────────────────────────┘

Analyst approves.
```

**Week 3+ (Automated)**:
```
Finding 11: test-utils@1.0.0 CVE-2023-12345 on lambda-data-processor
Auto-classified: Irrelevant (by approved rule)
Manual review: Not needed

Savings: 30 seconds per finding × 5 remaining = 2.5 minutes
```

---

### Use Case 2: Lambda Read-Only Filesystem Pattern

**Scenario**: File write vulnerabilities on Lambda consistently irrelevant

**Triage History**:
```
12 findings: "file write" vulnerability on AWS_LAMBDA_FUNCTION
All 12 marked "irrelevant"
Rationale: "Lambda read-only filesystem prevents exploitation"
```

**Detected Pattern**:
```
Environment Rule:
- Resource Type: AWS_LAMBDA_FUNCTION
- Vulnerability Type: Contains "file write"
- Decision: Irrelevant (12/12 = 100%)
- Confidence: 100%
```

**Generated Rule**:
```python
if (finding.get("resource_type") == "AWS_LAMBDA_FUNCTION" and
    "file write" in finding.get("vulnerability_type", "").lower()):
    return ("irrelevant", 0.90,
            "file write on AWS_LAMBDA_FUNCTION - learned pattern")
```

**Impact**:
```
Future file write CVEs on Lambda → Auto-classified
Works across ALL file write CVEs (not just one)
Reusable: Any new file write vulnerability on Lambda
```

---

### Use Case 3: Multi-Pattern Detection

**Scenario**: Same CVE, different patterns emerge

**Triage History**:
```
CVE-2023-98765 (affects multiple packages):

axios + CVE-2023-98765:
  - 8 findings: All "irrelevant"
  - Reason: "axios implementation not vulnerable"

lodash + CVE-2023-98765:
  - 6 findings: All "relevant"
  - Reason: "lodash vulnerable code path confirmed"

Package-agnostic pattern:
  - Confidence: 8/14 = 57% (irrelevant)
  - Status: ❌ Below 85% threshold
```

**Recommendations**:
```
✅ Recommend: axios + CVE-2023-98765 → irrelevant (100%)
✅ Recommend: lodash + CVE-2023-98765 → relevant (100%)
❌ Do NOT recommend: CVE-2023-98765 alone (57% confidence)

Result: 2 package-specific rules, no CVE-only rule
```

**Why This Is Correct**:
```
CVE affects packages differently
Package-specific rules = Higher precision
Avoids false classification
```

---

### Use Case 4: Insufficient Data - No Recommendation

**Scenario**: Pattern exists but insufficient samples

**Triage History**:
```
nginx + CVE-2023-55555:
  - 4 findings: All "mitigated"
  - Reason: "WAF blocks exploit attempts"

Confidence: 4/4 = 100%
Sample Size: 4
Status: ❌ Below 5 sample threshold
```

**No Recommendation**:
```
System does NOT recommend this rule because:
- Sample size (4) < min_samples (5)
- Could be coincidence or small dataset

Action: Continue triaging nginx findings
After 1 more consistent decision (5 total) → Rule recommended
```

**Conservative Approach**:
```
Better to wait for 1 more sample than recommend premature rule
Prevents overfitting to small datasets
```

---

## Implementation Details

### File Structure

```
castalia/
├── src/
│   └── rule_recommender.py          # Pattern detection engine
│       ├── RuleRecommender class
│       ├── _analyze_cve_patterns()
│       ├── _analyze_package_cve_patterns()
│       ├── _analyze_environment_patterns()
│       ├── _analyze_severity_patterns()
│       ├── _generate_*_rule_code()
│       └── save_recommendation()
├── web/
│   ├── triage_ui.py                 # Web routes
│   │   ├── /rule_recommendations
│   │   └── /approve_rule
│   └── templates/
│       └── rule_recommendations.html # UI template
├── output/
│   └── triage.db
│       ├── triage_decisions        # Source data
│       ├── findings                 # Metadata
│       └── rule_recommendations     # Approved rules
└── RULE_RECOMMENDATIONS_DESIGN.md  # This document
```

---

### Pattern Detection Algorithm (Detailed)

**High-Level Flow**:
```python
def analyze_patterns() -> List[Dict]:
    recommendations = []

    # Run all 4 pattern analyzers
    recommendations.extend(_analyze_cve_patterns())
    recommendations.extend(_analyze_package_cve_patterns())
    recommendations.extend(_analyze_environment_patterns())
    recommendations.extend(_analyze_severity_patterns())

    # Sort by confidence and sample size
    recommendations.sort(
        key=lambda x: (x['confidence'], x['sample_size']),
        reverse=True
    )

    return recommendations
```

**CVE Pattern Analysis (Detailed)**:
```python
def _analyze_cve_patterns() -> List[Dict]:
    # Step 1: Query database
    c.execute('''
        SELECT cve_id, decision, COUNT(*) as count,
               GROUP_CONCAT(rationale, ' | ') as rationales
        FROM triage_decisions td
        JOIN findings f ON td.finding_id = f.id
        WHERE f.cve_id IS NOT NULL
        GROUP BY f.cve_id, td.decision
    ''')

    # Step 2: Group by CVE
    cve_decisions = defaultdict(list)
    for row in c.fetchall():
        cve_decisions[row['cve_id']].append({
            'decision': row['decision'],
            'count': row['count'],
            'rationales': row['rationales']
        })

    # Step 3: Analyze each CVE
    recommendations = []
    for cve_id, decisions in cve_decisions.items():
        total_count = sum(d['count'] for d in decisions)

        # Filter: Minimum samples
        if total_count < self.min_samples:
            continue

        # Find dominant decision
        dominant = max(decisions, key=lambda x: x['count'])
        confidence = dominant['count'] / total_count

        # Filter: Minimum confidence
        if confidence >= self.min_confidence:
            recommendations.append({
                'type': 'cve_rule',
                'pattern': f"CVE {cve_id}",
                'condition': {'cve_id': cve_id},
                'decision': dominant['decision'],
                'confidence': confidence,
                'sample_size': total_count,
                'rationale': _extract_common_rationale(
                    dominant['rationales']
                ),
                'rule_code': _generate_cve_rule_code(
                    cve_id, dominant['decision']
                )
            })

    return recommendations
```

**Rationale Extraction**:
```python
def _extract_common_rationale(rationales_str: str) -> str:
    """Extract most common rationale from concatenated string."""
    rationales = rationales_str.split(' | ')

    # Count occurrences
    counter = Counter(rationales)
    most_common = counter.most_common(1)[0][0]

    return most_common

# Example:
# Input: "Dev dep not in prod | Dev dependency | Dev dep not in prod"
# Output: "Dev dep not in prod" (appears 2/3 times)
```

---

### Database Schema

**rule_recommendations table** (`rule_recommender.py:348-362`):
```sql
CREATE TABLE IF NOT EXISTS rule_recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT,                    -- 'cve_rule', 'package_cve_rule', etc.
    pattern TEXT,                 -- Human-readable pattern description
    condition TEXT,               -- JSON condition dict
    decision TEXT,                -- 'relevant', 'irrelevant', 'mitigated'
    confidence REAL,              -- 0.85 to 1.0
    sample_size INTEGER,          -- Number of decisions
    rationale TEXT,               -- Common rationale
    rule_code TEXT,               -- Generated Python code
    approved INTEGER DEFAULT 0,   -- 0=pending, 1=approved
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

**Example Row**:
```sql
INSERT INTO rule_recommendations VALUES (
    1,
    'cve_rule',
    'CVE CVE-2023-45857',
    '{"cve_id": "CVE-2023-45857"}',
    'irrelevant',
    0.95,
    8,
    'Dev dependency, not in production',
    'if finding.get("cve_id") == "CVE-2023-45857":\n    return ("irrelevant", 0.95, "Pattern learned from 5+ consistent triage decisions")',
    1,
    '2024-01-15 10:30:00'
);
```

**Querying Approved Rules**:
```python
def get_approved_rules() -> List[Dict]:
    c.execute('''
        SELECT * FROM rule_recommendations
        WHERE approved = 1
        ORDER BY confidence DESC, sample_size DESC
    ''')
    return [dict(row) for row in c.fetchall()]
```

---

## Integration with Rules Engine

### Current Integration (Manual)

**Step 1: Approve Rule in UI**
```
Visit /rule_recommendations → Click "Approve"
```

**Step 2: Copy Generated Code**
```python
# From UI, copy the generated code:
if finding.get("cve_id") == "CVE-2023-45857":
    return ("irrelevant", 0.95, "Pattern learned from 5+ consistent triage decisions")
```

**Step 3: Paste into rules.py**
```python
# src/rules.py

def triage_finding(finding: Dict) -> Tuple[str, float, str]:
    """Apply automated triage rules."""

    # --- Manually added rules ---
    ...

    # --- Auto-generated rules (approved) ---
    # Paste approved rules here
    if finding.get("cve_id") == "CVE-2023-45857":
        return ("irrelevant", 0.95, "Pattern learned from 5+ consistent triage decisions")

    if (finding.get("package_name") == "test-utils" and
        finding.get("cve_id") == "CVE-2023-12345"):
        return ("irrelevant", 0.95, "test-utils CVE-2023-12345 pattern from triage history")

    # No rule matched
    return (None, 0.0, "")
```

---

### Future: Dynamic Loading

**Proposed Enhancement**:
```python
def triage_finding(finding: Dict) -> Tuple[str, float, str]:
    """Apply automated triage rules (with dynamic loading)."""

    # Load approved ML-generated rules
    from src.rule_recommender import RuleRecommender
    recommender = RuleRecommender()
    approved_rules = recommender.get_approved_rules()

    for rule in approved_rules:
        condition = json.loads(rule['condition'])

        # Check if all conditions match
        if all(finding.get(k) == v for k, v in condition.items()):
            return (
                rule['decision'],
                rule['confidence'],
                rule['rationale']
            )

    # No ML rule matched, continue to manual rules
    ...
```

**Benefits**:
- ✅ No code changes needed to activate rules
- ✅ Rules activate immediately after approval
- ✅ Can disable rules via database (set approved=0)

**Challenges**:
- ⚠️ Simple conditions only (AND logic)
- ⚠️ No complex expressions (e.g., "contains", "regex")
- ⚠️ Performance overhead (database query per finding)

---

## Performance

### Pattern Detection Performance

**Typical Dataset**:
```
100 triage decisions
50 unique CVEs
30 unique packages
5 resource types
```

**Benchmark**:
```
CVE pattern analysis:        ~50ms
Package+CVE analysis:        ~60ms
Environment analysis:        ~40ms
Severity analysis:           ~40ms
Total pattern detection:     ~200ms
```

**Scalability**:
```
1,000 decisions:   ~500ms
10,000 decisions:  ~2-3s
100,000 decisions: ~20-30s (consider indexing)
```

**Database Indexes** (Future):
```sql
CREATE INDEX idx_cve_id ON findings(cve_id);
CREATE INDEX idx_package_cve ON findings(package_name, cve_id);
CREATE INDEX idx_resource_vuln ON findings(resource_type, vulnerability_type);
```

---

### Rule Execution Performance

**Current (Manual Copy-Paste)**:
```
Rule check: O(1) per finding
If/elif chain: Linear search
Average: <1ms per finding
```

**Future (Dynamic Loading)**:
```
Database query: ~5-10ms (cached)
Rule matching: O(n) where n = approved rules
Average: ~10-20ms per finding
```

**Optimization**:
```python
# Cache approved rules in memory
_approved_rules_cache = None
_cache_timestamp = None

def get_approved_rules():
    global _approved_rules_cache, _cache_timestamp

    # Refresh cache every 5 minutes
    if (_cache_timestamp is None or
        time.time() - _cache_timestamp > 300):
        _approved_rules_cache = _load_from_db()
        _cache_timestamp = time.time()

    return _approved_rules_cache
```

---

## Future Enhancements

### 1. A/B Testing for Rules

**Feature**: Test rule performance before full activation

**Design**:
```
Approved rule → Shadow mode (log predictions, don't auto-classify)
    ↓
Compare rule predictions vs analyst decisions
    ↓
After 20 decisions: Show accuracy report
    ↓
If accuracy >95% → Activate for real
If accuracy <95% → Disable and alert
```

**UI**:
```
Rule Status: Shadow Mode (20 predictions so far)
Accuracy: 18/20 = 90% ✓
[Activate Now] [Continue Testing] [Disable]
```

---

### 2. Rule Versioning & Rollback

**Feature**: Track rule changes and revert if needed

**Schema**:
```sql
CREATE TABLE rule_versions (
    id INTEGER PRIMARY KEY,
    rule_id INTEGER,
    version INTEGER,
    condition TEXT,
    decision TEXT,
    activated_at DATETIME,
    deactivated_at DATETIME,
    FOREIGN KEY (rule_id) REFERENCES rule_recommendations(id)
);
```

**UI**:
```
Rule History:
v2 (Active)   - 95% conf - Activated 2024-01-20
v1 (Archived) - 88% conf - Activated 2024-01-10, Deactivated 2024-01-20

[Rollback to v1]
```

---

### 3. Rule Conflict Detection

**Feature**: Detect overlapping or contradictory rules

**Example Conflict**:
```
Rule 1: CVE-2023-12345 → irrelevant
Rule 2: axios + CVE-2023-12345 → relevant

Conflict: Both rules match same finding
Resolution: More specific rule (Rule 2) takes precedence
```

**Detection Algorithm**:
```python
for r1 in rules:
    for r2 in rules:
        if r1.overlaps(r2) and r1.decision != r2.decision:
            warn(f"Conflict: {r1} vs {r2}")
            suggest_precedence_order()
```

---

### 4. Analytics Dashboard

**Feature**: Track rule performance over time

**Metrics**:
```
- Rules active: 12
- Findings auto-classified today: 45
- Time saved: 22.5 minutes
- Rule accuracy: 96%
- Most used rule: CVE-2023-45857 (18 auto-classifications)
```

**Visualizations**:
```
[Line Chart] Auto-classification rate over time
[Bar Chart] Top 10 most-used rules
[Pie Chart] Decision distribution (relevant/irrelevant/mitigated)
```

---

### 5. Rule Expiration

**Feature**: Auto-disable rules after certain conditions

**Examples**:
```
Rule: CVE-2023-12345 → irrelevant
Expires: After 100 auto-classifications OR 90 days

Reason: Ensure rule still relevant over time
Action: After expiration, move to "Review Needed" status
```

**Implementation**:
```python
if rule.classifications_count >= 100 or rule.age_days >= 90:
    rule.status = 'needs_review'
    notify_analysts()
```

---

## Related Documentation

- [Architecture Overview](./ARCHITECTURE.md)
- [Bulk Apply Design](./BULK_APPLY_DESIGN.md)
- [Model Selection Analysis](./MODEL_SELECTION.md)
- [Local Development Guide](./LOCAL_DEV.md)

---

## Version History

### Version 1.0 (2025-11-03)
- Initial release
- 4 pattern types: CVE, Package+CVE, Environment, Severity
- Confidence thresholds: 85% (general), 95% (severity)
- Minimum 5 samples required
- Manual copy-paste integration

---

## Feedback & Improvements

For questions or suggestions about Rule Recommendations:
- GitHub Issues: https://github.com/your-org/castalia/issues
- Documentation: https://docs.castalia.example.com
- Contact: security-tools@example.com

---

**Document Maintainer**: Security Engineering Team
**Last Review**: 2025-11-03
**Next Review**: 2025-12-01
