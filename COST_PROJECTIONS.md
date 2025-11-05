# Cost Projections

**Status**: UPDATED - Manual triage approach
**Last Updated**: 2025-10-24
**Owner**: TBD

## Purpose

This document tracks the cost analysis for running Castalia.

**Important**: Phase 1 (manual triage) has ZERO infrastructure/API costs. This analysis focuses on Phase 2 (AI-assisted) options.

## Phase 1: Manual Triage Tool (Current MVP)

### Costs
- **Infrastructure**: $0 (runs locally)
- **API calls**: $0 (no LLM usage)
- **Storage**: Negligible (SQLite database, ~10MB)
- **Total monthly cost**: **$0**

### Time Investment
- **Setup**: 1 week (build triage UI)
- **Triage time**: X minutes per finding (TODO: measure baseline)
- **Goal**: Reduce triage time from X min to X/10 min via keyboard shortcuts

### Value
- Immediate productivity improvement (faster triage)
- Builds training dataset for Phase 2 (500+ labels)
- Zero financial risk

## Phase 2: AI-Assisted Classification (After 500+ Labels)

Three options to consider once you have training data:

### Option A: Fine-tuned DeBERTa (RECOMMENDED)

**Pros**: Fastest, cheapest at scale
**Cons**: Requires ML expertise

| Cost Category | Amount |
|--------------|---------|
| Training time (one-time) | 2-4 hours GPU ($10-20 on Colab/Lambda Labs) |
| Inference hosting | EC2 t3.small ($15/month) or free (local) |
| Per-finding cost | $0 |
| **Total monthly cost** | **$0-15** |

**Performance**: <100ms per finding, 85%+ accuracy

### Option B: AWS Bedrock (Claude 3 Haiku)

**Pros**: Zero setup, managed service
**Cons**: Ongoing costs per use

See sections below for detailed Bedrock pricing.

### Option C: Hybrid (DeBERTa + Bedrock fallback)

**Best of both worlds**: Use fast DeBERTa for 90% of cases, Bedrock for low-confidence edge cases.

---

## AWS Bedrock Pricing (If Using Option B)

### Claude 3.5 Sonnet on Bedrock

**Pricing Model**: Pay-per-token
- Input tokens: $X per 1M tokens (TODO: Get current Bedrock pricing)
- Output tokens: $X per 1M tokens (TODO: Get current Bedrock pricing)

**Typical Usage Per Finding**:
- Input: ~XXX tokens (finding JSON + environment context + prompt)
- Output: ~XXX tokens (decision JSON + rationale)
- Estimated cost per finding: $X.XX (TODO: Calculate after testing)

## Monthly Cost Projections

### Scenario 1: Small Deployment
- **Findings per month**: X,XXX
- **Rule coverage**: XX%
- **LLM-processed findings**: X,XXX
- **Estimated monthly cost**: $XXX

### Scenario 2: Medium Deployment
- **Findings per month**: XX,XXX
- **Rule coverage**: XX%
- **LLM-processed findings**: XX,XXX
- **Estimated monthly cost**: $XXX

### Scenario 3: Large Deployment
- **Findings per month**: XXX,XXX
- **Rule coverage**: XX%
- **LLM-processed findings**: XXX,XXX
- **Estimated monthly cost**: $XXX

## Cost Optimization Strategies

### Rule-Based Filtering
- **Impact**: Each rule that auto-classifies findings reduces LLM costs
- **Target**: 60-70% rule coverage
- **Savings**: $XXX per month per 10% improvement in rule coverage

### Batch Processing
- **Strategy**: Process findings in batches to reduce overhead
- **Impact**: Minimal - Bedrock charges per token regardless

### Model Selection
Current: Claude 3.5 Sonnet (high accuracy, moderate cost)

Alternatives to evaluate:
- Claude 3 Haiku (faster, cheaper, lower accuracy)
- Claude 3 Opus (highest accuracy, highest cost)

TODO: Benchmark accuracy vs. cost tradeoff

## ROI Analysis

### Current Manual Process
- **Analyst time per finding**: X minutes (TODO: Measure baseline)
- **Analyst hourly rate**: $XXX
- **Findings per month**: XXX
- **Monthly cost**: $XXX

### With Castalia
- **Auto-classified (rules)**: XX%
- **LLM-classified**: XX%
- **Manual review**: XX%
- **Time saved**: XX hours/month
- **Labor savings**: $XXX/month
- **Bedrock costs**: $XXX/month
- **Net savings**: $XXX/month

### Break-Even Analysis
- **Monthly savings needed**: $XXX
- **Findings to process**: XXX
- **Rule coverage required**: XX%

## Data Collection Plan

To calculate accurate projections, collect:

1. **Baseline Metrics** (Week 1)
   - [ ] Export 1 month of Inspector findings
   - [ ] Count total findings
   - [ ] Measure average manual triage time (sample 50-100 findings)
   - [ ] Calculate current monthly labor cost

2. **Token Usage** (Week 1-2)
   - [ ] Run 100 test findings through Bedrock
   - [ ] Record input/output token counts
   - [ ] Calculate average cost per finding
   - [ ] Estimate monthly Bedrock costs

3. **Rule Effectiveness** (Week 2)
   - [ ] Implement initial rule set
   - [ ] Measure % of findings auto-classified
   - [ ] Calculate rule coverage impact on costs

4. **Accuracy Validation** (Week 2)
   - [ ] Collect analyst feedback on 50+ findings
   - [ ] Measure agreement rate
   - [ ] Estimate time savings vs. manual process

## AWS Bedrock Specific Considerations

### Advantages
- **Data sovereignty**: All processing stays in AWS VPC
- **No data retention**: Bedrock doesn't store or train on customer data
- **Compliance**: SOC 2, ISO 27001, HIPAA eligible
- **Same region as Inspector**: Reduces latency and data transfer costs

### Potential Costs Beyond LLM
- **Data transfer**: Minimal (findings are small JSON payloads)
- **Lambda invocations**: If deployed serverless
- **CloudWatch logs**: For audit trail storage
- **S3 storage**: For findings archive and feedback database

TODO: Estimate these auxiliary costs

## Next Steps

1. **Immediate** (Before MVP):
   - [ ] Get AWS Bedrock pricing for Claude 3.5 Sonnet in target region
   - [ ] Export 1 month sample of Inspector findings to count volume
   - [ ] Set up Bedrock access and test single finding

2. **Week 1** (During MVP):
   - [ ] Run 100 findings through pipeline, record token usage
   - [ ] Calculate per-finding cost
   - [ ] Measure baseline manual triage time

3. **Week 2** (MVP Validation):
   - [ ] Complete cost projection spreadsheet
   - [ ] Calculate ROI based on actual metrics
   - [ ] Present to stakeholders for production decision

## Notes

- Consider using AWS Cost Explorer to track actual spend during testing
- Set up billing alerts for Bedrock usage
- Compare costs across AWS regions (if multi-region deployment)
- Factor in potential volume growth over 12 months

## Questions to Answer

- [ ] What is our current monthly volume of Inspector findings?
- [ ] What percentage are false positives (baseline to improve upon)?
- [ ] How much analyst time is currently spent on triage?
- [ ] What is our target for reduced manual review?
- [ ] Are there budget constraints for AWS Bedrock usage?
- [ ] Would we batch process (daily) or real-time?

---

**Action Required**: Update this document after Week 1 testing with actual token counts and cost calculations.
