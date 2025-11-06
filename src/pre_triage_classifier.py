"""
Pre-triage classification using AWS Bedrock with historical context.

Groups similar findings to minimize API costs, uses Bedrock to classify
representative findings, and applies suggestions to entire groups.
"""

import os
import json
import sqlite3
import logging
from typing import List, Dict, Optional, Tuple
from collections import defaultdict

logger = logging.getLogger(__name__)


class PreTriageClassifier:
    """
    Intelligent pre-triage classification system.

    Groups findings by package+resource_type, classifies ONE representative
    per group using Bedrock with historical context, applies suggestion to all.
    """

    def __init__(self, db_path='output/triage.db', use_bedrock=True):
        """
        Initialize pre-triage classifier.

        Args:
            db_path: Path to SQLite database
            use_bedrock: Whether to use AWS Bedrock (False for testing)
        """
        self.db_path = db_path
        self.use_bedrock = use_bedrock and os.environ.get('ENABLE_PRE_TRIAGE', 'false').lower() == 'true'
        self._bedrock_client = None

        # Configuration
        self.region = os.environ.get('AWS_BEDROCK_REGION', 'us-east-1')
        self.model_id = os.environ.get('BEDROCK_MODEL_ID',
                                      'anthropic.claude-3-5-sonnet-20241022-v2:0')
        self.min_confidence = float(os.environ.get('PRE_TRIAGE_MIN_CONFIDENCE', '0.70'))
        self.max_historical = int(os.environ.get('PRE_TRIAGE_MAX_HISTORICAL', '10'))

    @property
    def bedrock_client(self):
        """Lazy initialization of Bedrock client."""
        if self._bedrock_client is None and self.use_bedrock:
            import boto3
            self._bedrock_client = boto3.client(
                service_name='bedrock-runtime',
                region_name=self.region
            )
        return self._bedrock_client

    def run_batch_classification(self, days_back=7) -> Dict:
        """
        Main entry point: Classify all untriaged findings from last N days.

        Args:
            days_back: Only classify findings from last N days

        Returns:
            Statistics dict with counts and costs
        """
        logger.info(f"Running pre-triage classification for findings from last {days_back} days...")

        if not self.use_bedrock:
            logger.warning("ENABLE_PRE_TRIAGE is false, skipping classification")
            return {'status': 'disabled'}

        # Get untriaged findings
        findings = self._get_untriaged_findings(days_back)

        if not findings:
            logger.info("No untriaged findings to classify")
            return {'status': 'no_findings', 'count': 0}

        logger.info(f"Found {len(findings)} untriaged findings")

        # Group by package + resource type
        groups = self.group_findings(findings)
        logger.info(f"Grouped into {len(groups)} unique groups")

        # Classify each group
        total_suggestions = 0
        total_bedrock_calls = 0
        total_cost = 0.0

        for group_key, group_findings in groups.items():
            try:
                # Select representative
                representative = self.select_representative(group_findings)

                # Get historical context
                historical = self.get_historical_context(representative)

                if not historical:
                    logger.info(f"No historical context for {group_key}, skipping Bedrock call")
                    continue

                # Build prompt
                prompt = self.build_bedrock_prompt(representative, historical)

                # Call Bedrock
                result = self.classify_with_bedrock(prompt)

                if result and result.get('confidence', 0) >= self.min_confidence:
                    # Apply suggestion to all findings in group
                    self.apply_suggestion_to_group(
                        suggestion=result,
                        group_findings=group_findings,
                        representative_id=representative['id'],
                        group_key=group_key,
                        historical_count=len(historical)
                    )

                    total_suggestions += len(group_findings)
                    total_bedrock_calls += 1
                    total_cost += result.get('cost', 0)

                    logger.info(f"✓ {group_key}: {result['decision']} "
                               f"({result['confidence']:.0%} conf) → {len(group_findings)} findings")
                else:
                    logger.info(f"✗ {group_key}: Low confidence or error, skipping")

            except Exception as e:
                logger.error(f"Error classifying group {group_key}: {e}")
                continue

        stats = {
            'status': 'completed',
            'total_findings': len(findings),
            'unique_groups': len(groups),
            'bedrock_calls': total_bedrock_calls,
            'suggestions_created': total_suggestions,
            'total_cost': total_cost,
            'cost_per_finding': total_cost / total_suggestions if total_suggestions > 0 else 0,
            'amplification_factor': total_suggestions / total_bedrock_calls if total_bedrock_calls > 0 else 0
        }

        logger.info(f"Pre-triage complete: {total_suggestions} suggestions from "
                   f"{total_bedrock_calls} API calls (${total_cost:.4f})")

        return stats

    def _get_untriaged_findings(self, days_back: int) -> List[Dict]:
        """
        Query database for untriaged findings from last N days.

        Returns:
            List of finding dicts with all fields
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()

        c.execute("""
            SELECT f.*
            FROM findings f
            LEFT JOIN triage_decisions td ON f.id = td.finding_id
            WHERE td.finding_id IS NULL
              AND datetime(f.imported_at) >= datetime('now', '-' || ? || ' days')
            ORDER BY f.inspector_score DESC
        """, (days_back,))

        findings = [dict(row) for row in c.fetchall()]
        conn.close()

        return findings

    def group_findings(self, findings: List[Dict]) -> Dict[str, List[Dict]]:
        """
        Group findings by package_name + resource_type.

        Args:
            findings: List of finding dicts

        Returns:
            Dict mapping group_key to list of findings:
            {
                "krb5-libs|AWS_EC2_INSTANCE": [finding1, finding2, ...],
                "pytest|AWS_LAMBDA_FUNCTION": [finding3, finding4, ...]
            }
        """
        groups = defaultdict(list)

        for finding in findings:
            package = finding.get('package_name', 'Unknown')
            resource_type = finding.get('resource_type', 'Unknown')
            group_key = f"{package}|{resource_type}"
            groups[group_key].append(finding)

        return dict(groups)

    def select_representative(self, findings: List[Dict]) -> Dict:
        """
        Select ONE finding from group to send to Bedrock.

        Strategy: Pick highest inspector_score (most critical = best example)

        Args:
            findings: List of findings in the group

        Returns:
            Single finding dict
        """
        return max(findings, key=lambda f: f.get('inspector_score', 0))

    def get_historical_context(self, finding: Dict) -> List[Dict]:
        """
        Query database for past triage decisions with same package+resource_type.

        Args:
            finding: Current finding to classify

        Returns:
            List of up to 10 historical findings with decisions
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()

        package = finding.get('package_name', 'Unknown')
        resource_type = finding.get('resource_type', 'Unknown')

        c.execute("""
            SELECT
                f.*,
                td.decision,
                td.rationale,
                td.confidence,
                td.analyst_name,
                td.decided_at
            FROM findings f
            INNER JOIN triage_decisions td ON f.id = td.finding_id
            WHERE f.package_name = ?
              AND f.resource_type = ?
            ORDER BY td.decided_at DESC
            LIMIT ?
        """, (package, resource_type, self.max_historical))

        historical = [dict(row) for row in c.fetchall()]
        conn.close()

        return historical

    def build_bedrock_prompt(self, finding: Dict, historical: List[Dict]) -> str:
        """
        Build rich context prompt for Bedrock.

        Args:
            finding: Current finding to classify
            historical: List of past decisions with same package+resource_type

        Returns:
            Prompt string with full context
        """
        prompt = """You are a security analyst triaging AWS Inspector vulnerability findings.

HISTORICAL TRIAGE DECISIONS (same package + resource type):

"""

        # Add historical examples
        for i, hist in enumerate(historical, 1):
            prompt += f"""Finding {i}:
- Package: {hist.get('package_name')} v{hist.get('package_version')} → Fixed in: {hist.get('fixed_version', 'N/A')}
- CVE: {hist.get('cve_id')} ({hist.get('severity')}, Score: {hist.get('inspector_score')})
- Description: {hist.get('description', 'N/A')[:200]}...
- Resource: {hist.get('resource_type')} ({hist.get('resource_id', '')})
"""

            # Network details
            if hist.get('vpc_id'):
                prompt += f"- Network: VPC {hist.get('vpc_id')}, Subnet {hist.get('subnet_id', 'N/A')}"
                if hist.get('has_public_ip'):
                    prompt += " (has public IPs)"
                else:
                    prompt += " (private IPs only)"
                prompt += "\n"

            # IAM role
            if hist.get('iam_role'):
                prompt += f"- IAM Role: {hist.get('iam_role')}\n"

            # Platform
            if hist.get('platform'):
                prompt += f"- Platform: {hist.get('platform')}\n"

            # Tags
            tags = json.loads(hist.get('resource_tags', '{}'))
            if tags:
                relevant_tags = {k: v for k, v in tags.items()
                               if k in ['ComplianceEnvironment', 'ServiceIdentifier',
                                       'ServiceFeature', 'EnvironmentName']}
                if relevant_tags:
                    prompt += f"- Tags: {json.dumps(relevant_tags)}\n"

            # CVSS Adjustments
            adjustments = json.loads(hist.get('cvss_adjustments', '[]'))
            if adjustments:
                prompt += "- CVSS Adjustments:\n"
                for adj in adjustments[:3]:  # Show up to 3
                    prompt += f"  • {adj.get('metric', 'N/A')}: {adj.get('reason', 'N/A')}\n"

            # Remediation command
            if hist.get('package_remediation'):
                prompt += f"- Remediation: {hist.get('package_remediation')}\n"

            # The decision
            prompt += f"- ANALYST DECISION: {hist.get('decision', '').upper()} (confidence: {hist.get('confidence', 0):.2f})\n"
            prompt += f"- RATIONALE: \"{hist.get('rationale', '')}\"\n"
            prompt += f"- Analyst: {hist.get('analyst_name', 'Unknown')}, Date: {hist.get('decided_at', '')}\n"
            prompt += "\n"

        # Add current finding
        prompt += """CURRENT FINDING TO CLASSIFY:
"""
        prompt += f"""- Package: {finding.get('package_name')} v{finding.get('package_version')} → Fixed in: {finding.get('fixed_version', 'N/A')}
- CVE: {finding.get('cve_id')} ({finding.get('severity')}, Score: {finding.get('inspector_score')})
- Description: {finding.get('description', 'N/A')[:200]}...
- Resource: {finding.get('resource_type')} ({finding.get('resource_id', '')})
"""

        # Network details
        if finding.get('vpc_id'):
            prompt += f"- Network: VPC {finding.get('vpc_id')}, Subnet {finding.get('subnet_id', 'N/A')}"
            if finding.get('has_public_ip'):
                prompt += " (has public IPs)"
            else:
                prompt += " (private IPs only)"
            prompt += "\n"

        # IAM role
        if finding.get('iam_role'):
            prompt += f"- IAM Role: {finding.get('iam_role')}\n"

        # Platform
        if finding.get('platform'):
            prompt += f"- Platform: {finding.get('platform')}\n"

        # Tags
        tags = json.loads(finding.get('resource_tags', '{}'))
        if tags:
            relevant_tags = {k: v for k, v in tags.items()
                           if k in ['ComplianceEnvironment', 'ServiceIdentifier',
                                   'ServiceFeature', 'EnvironmentName']}
            if relevant_tags:
                prompt += f"- Tags: {json.dumps(relevant_tags)}\n"

        # CVSS Adjustments
        adjustments = json.loads(finding.get('cvss_adjustments', '[]'))
        if adjustments:
            prompt += "- CVSS Adjustments:\n"
            for adj in adjustments[:3]:
                prompt += f"  • {adj.get('metric', 'N/A')}: {adj.get('reason', 'N/A')}\n"

        # Remediation command
        if finding.get('package_remediation'):
            prompt += f"- Remediation: {finding.get('package_remediation')}\n"

        # Instructions
        prompt += """
TASK:
Based on the historical patterns and current finding context, recommend:
1. Decision: "relevant", "irrelevant", or "investigate"
2. Confidence: 0.0-1.0 (how certain are you based on historical consistency?)
3. Rationale: 2-3 sentence explanation referencing specific context (network, IAM, CVSS adjustments, tags, etc.)

Respond with ONLY valid JSON:
{
  "decision": "relevant|irrelevant|investigate",
  "confidence": 0.85,
  "rationale": "Your explanation here"
}
"""

        return prompt

    def classify_with_bedrock(self, prompt: str) -> Optional[Dict]:
        """
        Call Bedrock with prompt, parse JSON response.

        Args:
            prompt: Formatted prompt with context

        Returns:
            {
                "decision": "irrelevant",
                "confidence": 0.87,
                "rationale": "Instance in isolated subnet...",
                "tokens": {"input": 2500, "output": 150},
                "cost": 0.015
            }
            or None if error
        """
        if not self.bedrock_client:
            logger.error("Bedrock client not initialized")
            return None

        try:
            # Prepare request
            request_body = {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 500,
                "messages": [
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                "temperature": 0.0,  # Deterministic
            }

            # Invoke Bedrock
            response = self.bedrock_client.invoke_model(
                modelId=self.model_id,
                body=json.dumps(request_body)
            )

            # Parse response
            response_body = json.loads(response['body'].read())
            result_text = response_body['content'][0]['text']

            # Extract JSON (handle markdown code blocks)
            if '```json' in result_text:
                result_text = result_text.split('```json')[1].split('```')[0].strip()
            elif '```' in result_text:
                result_text = result_text.split('```')[1].split('```')[0].strip()

            result = json.loads(result_text)

            # Validate response
            required = ['decision', 'confidence', 'rationale']
            if not all(field in result for field in required):
                logger.error(f"Missing required fields in response: {result}")
                return None

            if result['decision'] not in ['relevant', 'irrelevant', 'investigate']:
                logger.error(f"Invalid decision: {result['decision']}")
                return None

            # Add token usage and cost
            usage = response_body.get('usage', {})
            input_tokens = usage.get('input_tokens', 0)
            output_tokens = usage.get('output_tokens', 0)

            result['tokens'] = {
                'input': input_tokens,
                'output': output_tokens
            }
            result['cost'] = self.estimate_cost(input_tokens, output_tokens)

            return result

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse Bedrock response as JSON: {e}")
            return None
        except Exception as e:
            logger.error(f"Bedrock API error: {e}")
            return None

    def estimate_cost(self, input_tokens: int, output_tokens: int) -> float:
        """
        Calculate Bedrock cost.

        Claude 3.5 Sonnet pricing (as of Jan 2025):
        - Input: $0.003 per 1K tokens
        - Output: $0.015 per 1K tokens
        """
        INPUT_PRICE_PER_1K = 0.003
        OUTPUT_PRICE_PER_1K = 0.015

        input_cost = (input_tokens / 1000) * INPUT_PRICE_PER_1K
        output_cost = (output_tokens / 1000) * OUTPUT_PRICE_PER_1K

        return input_cost + output_cost

    def apply_suggestion_to_group(self,
                                   suggestion: Dict,
                                   group_findings: List[Dict],
                                   representative_id: str,
                                   group_key: str,
                                   historical_count: int):
        """
        Store suggestion for ALL findings in group.

        Args:
            suggestion: Bedrock result with decision, confidence, rationale
            group_findings: All findings in this group
            representative_id: ID of the finding used for Bedrock call
            group_key: "package|resource_type"
            historical_count: Number of historical examples used
        """
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()

        for finding in group_findings:
            try:
                c.execute("""
                    INSERT OR REPLACE INTO pre_triage_suggestions
                    (finding_id, suggested_decision, suggested_rationale, confidence,
                     group_key, representative_finding_id, similar_findings_count,
                     historical_examples_count, bedrock_cost, bedrock_input_tokens, bedrock_output_tokens)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    finding['id'],
                    suggestion['decision'],
                    suggestion['rationale'],
                    suggestion['confidence'],
                    group_key,
                    representative_id,
                    len(group_findings),
                    historical_count,
                    suggestion.get('cost', 0) / len(group_findings),  # Allocate cost across group
                    suggestion['tokens']['input'],
                    suggestion['tokens']['output']
                ))
            except Exception as e:
                logger.error(f"Error storing suggestion for {finding['id']}: {e}")
                continue

        conn.commit()
        conn.close()


if __name__ == '__main__':
    # For testing
    import sys
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    db_path = sys.argv[1] if len(sys.argv) > 1 else 'output/triage.db'

    classifier = PreTriageClassifier(db_path=db_path)
    stats = classifier.run_batch_classification(days_back=7)

    print("\nClassification Results:")
    print(json.dumps(stats, indent=2))
