# Model Selection Analysis

## The Question: Why Claude 3.5 Sonnet?

This document addresses a critical design decision: What model should power vulnerability classification?

## Model Comparison

### Option 1: Claude 3.5 Sonnet (via AWS Bedrock)
**Type**: Large Language Model (175B+ parameters)

#### Pros
- ✅ **Zero training data required** - Works out of the box
- ✅ **Generates explanations** - Built-in rationales for decisions
- ✅ **Handles novel patterns** - Can reason about CVEs it's never seen
- ✅ **Fast to deploy** - Days, not weeks
- ✅ **AWS Bedrock native** - Meets compliance requirements
- ✅ **JSON output** - Reliable structured responses
- ✅ **Builds training dataset** - Analyst feedback creates labels for future models

#### Cons
- ❌ **Expensive** - $3-15 per 1M input tokens, $15-75 per 1M output tokens
- ❌ **Slower** - 2-5 seconds per inference
- ❌ **Overkill** - Classification doesn't need 175B parameters
- ❌ **Variable cost** - Scales with usage
- ❌ **Token overhead** - Long prompts and explanations increase cost

**Best for**: MVP, proof-of-concept, building training dataset

---

### Option 2: DeBERTa or BERT-based Classifier
**Type**: Encoder-only transformer (100-400M parameters)

#### Pros
- ✅ **Extremely fast** - <100ms inference (50x faster than Claude)
- ✅ **Cheap** - Self-hosted, zero per-inference cost
- ✅ **Optimized for classification** - Built for this task
- ✅ **Small footprint** - Runs on CPU
- ✅ **Predictable latency** - No API dependency
- ✅ **Fine-tunable** - Customize to your data

#### Cons
- ❌ **Requires training data** - Need 500+ labeled examples minimum
- ❌ **No explanations** - Outputs label only, no rationale
- ❌ **Can't handle novelty** - Only knows what it's trained on
- ❌ **ML expertise needed** - Training, evaluation, deployment
- ❌ **Not on Bedrock** - Need separate deployment
- ❌ **Separate model for rationales** - If you want explanations

**Best for**: Production after you have labeled data from MVP

#### Example Architecture
```python
from transformers import AutoTokenizer, AutoModelForSequenceClassification

model = AutoModelForSequenceClassification.from_pretrained(
    "microsoft/deberta-v3-base",
    num_labels=3  # relevant, irrelevant, mitigated
)

# Fine-tune on your labeled Inspector findings
# Inference: <100ms per finding
# Cost: $0
```

---

### Option 3: DeepSeek-R1 (Original ChatGPT Plan)
**Type**: Reasoning-optimized LLM (7B-70B parameters)

#### Pros
- ✅ **Strong reasoning** - Better logic than standard LLMs
- ✅ **Cheaper than Claude** - If self-hosted
- ✅ **Good at CVE analysis** - Trained on technical content
- ✅ **Generates explanations** - Chain-of-thought built-in

#### Cons
- ❌ **Infrastructure required** - GPU deployment (24GB+ VRAM)
- ❌ **Slower than Claude** - 5-15s per inference (chain-of-thought overhead)
- ❌ **Not on Bedrock** - Can't use AWS managed service
- ❌ **Maintenance burden** - Model updates, scaling, monitoring
- ❌ **Longer prompts** - Reasoning = more tokens = more cost
- ❌ **Setup time** - Weeks to deploy properly

**Best for**: When you need local deployment AND complex reasoning

---

### Option 4: Claude 3 Haiku (via AWS Bedrock)
**Type**: Smaller, faster LLM

#### Pros
- ✅ **5-10x cheaper than Sonnet** - $0.25/$1.25 per 1M tokens
- ✅ **3x faster** - Sub-second inference
- ✅ **On Bedrock** - Same infrastructure as Sonnet
- ✅ **Still generates explanations** - Decent rationales
- ✅ **Zero training data** - Works out of box

#### Cons
- ❌ **Lower accuracy** - Less nuanced reasoning
- ❌ **Shorter context** - May miss complex patterns
- ❌ **Still overkill** - For simple classification

**Best for**: Cost-optimized MVP or high-volume production

---

## Recommended Strategy: Tiered Approach

### Phase 1: MVP (Weeks 1-2) → **Claude 3.5 Sonnet**

**Why**: Fastest path to value
- No training data needed
- Generates rationales that help analysts
- Creates labeled dataset for future models
- Proves the concept works

**Expected cost**: $10-50 for testing, $50-200/month initially

### Phase 2: Optimization (Weeks 3-4) → **Add Claude 3 Haiku**

**Why**: Reduce costs while maintaining quality
- Use Haiku for "easy" cases (high rule confidence scores)
- Use Sonnet for complex edge cases
- 70% cost reduction

**Architecture**:
```python
if finding_complexity_score < 0.5:
    result = classify_with_haiku(finding)  # Fast & cheap
else:
    result = classify_with_sonnet(finding)  # Slow & accurate
```

### Phase 3: Production (Month 2-3) → **Fine-tuned DeBERTa**

**Why**: Maximum efficiency at scale
- By now you have 500-1000 labeled examples from analyst feedback
- Fine-tune DeBERTa on your specific data
- 100x faster, zero marginal cost
- Use LLM only for low-confidence cases

**Architecture**:
```python
# 80% of cases: Fast classifier
result = deberta_classifier(finding)

if result.confidence < 0.85:
    # 20% of cases: LLM fallback
    result = classify_with_haiku(finding)
```

---

## Why NOT Start with DeBERTa?

The **cold start problem**:

| Requirement | Reality Week 1 |
|-------------|----------------|
| Training data needed | 500-1000 labeled examples |
| What you have | 0 labeled examples |
| Time to label manually | 20-40 analyst hours |
| Time to train model | 2-4 hours |
| Time to evaluate | 1 week |
| **Total time to first result** | **3-4 weeks** |

vs.

| Claude 3.5 Sonnet | Reality Week 1 |
|-------------------|----------------|
| Training data needed | 0 |
| Setup time | 1 day |
| **Time to first result** | **2 days** |

**The MVP generates the training data you need for DeBERTa.**

---

## Why NOT DeepSeek-R1?

### Infrastructure Reality Check

DeepSeek-R1-Distill-Qwen-14B requirements:
```
Hardware: 24GB VRAM GPU (RTX 4090, A100, etc.)
Cost: $1500+ (hardware) or $2-4/hour (cloud GPU)
Setup time: 1-2 weeks (deployment, quantization, testing)
Maintenance: Model updates, scaling, monitoring
Latency: 5-15s per inference (chain-of-thought)
```

vs. Bedrock:
```
Hardware: None (managed service)
Cost: $0 infrastructure + per-token usage
Setup time: 1 day
Maintenance: Zero (AWS handles it)
Latency: 2-4s per inference
```

**For 1000 findings/month**:
- DeepSeek: $0 per finding + $1500 upfront + 2 weeks setup
- Bedrock: $0.01-0.02 per finding = $10-20/month

**Break-even**: ~75,000 findings before DeepSeek is cheaper

---

## The Honest Answer

**For this specific use case (vulnerability triage), the "right" model is probably DeBERTa fine-tuned on your data.**

But you can't start there because you don't have data.

**Therefore, the optimal path is**:

```
Week 1-2:  Claude 3.5 Sonnet (prove concept, build dataset)
           ↓
Week 3-4:  Claude 3 Haiku (reduce costs 70%)
           ↓
Month 2-3: Fine-tuned DeBERTa (eliminate marginal costs)
           ↓
Month 6+:  Evaluate local LLM if volume exceeds 100K findings/month
```

---

## Decision Matrix

| Scenario | Recommended Model | Why |
|----------|------------------|-----|
| **MVP (Week 1-2)** | Claude 3.5 Sonnet | Zero setup, generates training data |
| **Cost optimization** | Claude 3 Haiku | 10x cheaper, still zero-shot |
| **High volume (>10K/month)** | Fine-tuned DeBERTa | 100x faster, no marginal cost |
| **Air-gapped environment** | DeepSeek-R1 local | Only option without external API |
| **Budget <$50/month** | Rules only + manual review | Cheapest possible |

---

## My Recommendation

**Start with Claude 3.5 Sonnet for MVP** because:

1. **Speed to value**: Working prototype in 1-2 weeks
2. **No ML expertise required**: Focus on problem, not infrastructure
3. **Builds training dataset**: Analyst feedback = labeled data for future
4. **AWS Bedrock native**: Meets your compliance needs
5. **Flexible**: Easy to swap models later

**But plan to migrate** to DeBERTa within 2-3 months:
- By then you'll have labeled data from analyst feedback
- Costs will justify the fine-tuning effort
- You'll know which features matter most

**Don't use DeepSeek-R1 unless**:
- You can't use external APIs (air-gapped)
- You process >100K findings/month
- You have GPU infrastructure already

---

## Questions to Guide Your Decision

1. **Do you have 500+ labeled vulnerability triage examples already?**
   - Yes → DeBERTa
   - No → Claude 3.5 Sonnet (to generate them)

2. **What's your expected monthly volume?**
   - <5K findings → Claude Haiku ($5-20/month)
   - 5-50K findings → Claude Sonnet → DeBERTa migration ($50-200/month)
   - >50K findings → Start with DeBERTa plan from day 1

3. **Can you use AWS Bedrock?**
   - Yes → Claude (easiest path)
   - No → DeepSeek-R1 local (harder path)

4. **What's your timeline?**
   - Need results in 1-2 weeks → Claude
   - Have 4-6 weeks → DeBERTa with manual labeling first
   - Have 2-3 months → DeepSeek-R1 deployment

5. **What's your ML team capacity?**
   - No ML team → Claude (managed service)
   - Have ML engineers → DeBERTa (optimized solution)

---

## Cost Comparison Example

**Scenario**: 10,000 findings/month, 30% handled by rules

| Model | Setup Cost | Monthly Cost | Latency | 1-Year Total |
|-------|-----------|--------------|---------|--------------|
| **Claude 3.5 Sonnet** | $0 | $140 | 3s | $1,680 |
| **Claude 3 Haiku** | $0 | $15 | 1s | $180 |
| **DeBERTa fine-tuned** | $500* | $10** | 0.1s | $630 |
| **DeepSeek-R1 (cloud GPU)** | $1000 | $80*** | 8s | $1,960 |
| **DeepSeek-R1 (owned GPU)** | $3000 | $20*** | 8s | $3,240 |

*Labeling + training time
**Hosting only (EC2 t3.small)
***GPU runtime costs

**Winner**: Claude Haiku for year 1, DeBERTa for year 2+

---

## Final Recommendation

**Use Claude 3.5 Sonnet for your MVP**, but architect it so you can swap models later:

```python
# Abstract the classifier
class VulnerabilityClassifier:
    def classify(self, finding, context):
        raise NotImplementedError

# Easy to swap implementations
class BedrockClassifier(VulnerabilityClassifier):
    # Current MVP

class DeBertaClassifier(VulnerabilityClassifier):
    # Future optimization

class HybridClassifier(VulnerabilityClassifier):
    # Use DeBERTa first, fall back to Bedrock for low confidence
```

This gives you the best of both worlds: fast MVP + optimized production.
