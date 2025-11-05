"""
Generate remediation step suggestions using AWS Bedrock (Claude).

Uses historical remediation steps from similar findings to provide
context-aware suggestions for vulnerability remediation.
"""

import os
import json
import sqlite3
import logging
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)


class BedrockRemediationSuggester:
    """Generate remediation suggestions using Claude via AWS Bedrock."""

    def __init__(self, db_path='output/triage.db', use_bedrock=True):
        """
        Initialize remediation suggester.

        Args:
            db_path: Path to SQLite database
            use_bedrock: Whether to use AWS Bedrock (False for testing)
        """
        self.db_path = db_path
        self.use_bedrock = use_bedrock and os.environ.get('ENABLE_REMEDIATION_SUGGESTIONS', 'false').lower() == 'true'
        self._bedrock_client = None

        # Bedrock configuration
        self.region = os.environ.get('AWS_BEDROCK_REGION', 'us-east-1')
        self.model_id = os.environ.get('BEDROCK_MODEL_ID', 'anthropic.claude-3-haiku-20240307-v1:0')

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

    def get_similar_remediations(self, finding_data: Dict) -> List[Dict]:
        """
        Query database for historical remediation steps from similar findings.

        Searches by:
        1. Same CVE (exact match)
        2. Same package (any CVE)
        3. Similar file paths (pattern matching)

        Args:
            finding_data: Dict with finding details (cve_id, package_name, file_path, etc.)

        Returns:
            List of dicts with {remediation_steps, context} from past decisions
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()

        similar_remediations = []

        # 1. Same CVE (most relevant)
        if finding_data.get('cve_id'):
            c.execute('''
                SELECT DISTINCT td.rationale as remediation_steps,
                       f.package_name, f.package_version, f.file_path, f.resource_type
                FROM triage_decisions td
                JOIN findings f ON td.finding_id = f.id
                WHERE f.cve_id = ?
                  AND td.decision = 'relevant'
                  AND td.rationale NOT LIKE '%[bulk applied]%'
                  AND LENGTH(td.rationale) > 50
                ORDER BY td.decided_at DESC
                LIMIT 5
            ''', (finding_data['cve_id'],))
            similar_remediations.extend([dict(row) for row in c.fetchall()])

        # 2. Same package (different CVE)
        if finding_data.get('package_name') and len(similar_remediations) < 10:
            c.execute('''
                SELECT DISTINCT td.rationale as remediation_steps,
                       f.package_name, f.package_version, f.file_path, f.resource_type, f.cve_id
                FROM triage_decisions td
                JOIN findings f ON td.finding_id = f.id
                WHERE f.package_name = ?
                  AND td.decision = 'relevant'
                  AND td.rationale NOT LIKE '%[bulk applied]%'
                  AND LENGTH(td.rationale) > 50
                ORDER BY td.decided_at DESC
                LIMIT 5
            ''', (finding_data['package_name'],))
            similar_remediations.extend([dict(row) for row in c.fetchall()])

        # 3. Similar file paths (e.g., all dev-requirements.txt, all requirements.txt)
        if finding_data.get('file_path') and len(similar_remediations) < 10:
            # Extract filename from path
            file_path = finding_data['file_path']
            filename = file_path.split('/')[-1] if file_path else ''

            if filename:
                c.execute('''
                    SELECT DISTINCT td.rationale as remediation_steps,
                           f.package_name, f.package_version, f.file_path, f.resource_type, f.cve_id
                    FROM triage_decisions td
                    JOIN findings f ON td.finding_id = f.id
                    WHERE f.file_path LIKE ?
                      AND td.decision = 'relevant'
                      AND td.rationale NOT LIKE '%[bulk applied]%'
                      AND LENGTH(td.rationale) > 50
                    ORDER BY td.decided_at DESC
                    LIMIT 5
                ''', (f'%{filename}%',))
                similar_remediations.extend([dict(row) for row in c.fetchall()])

        conn.close()

        # Deduplicate and limit to 10
        seen = set()
        unique_remediations = []
        for rem in similar_remediations:
            key = rem['remediation_steps']
            if key not in seen:
                seen.add(key)
                unique_remediations.append(rem)
            if len(unique_remediations) >= 10:
                break

        logger.info(f"Found {len(unique_remediations)} similar remediation examples")
        return unique_remediations

    def generate_suggestion(self, finding_data: Dict) -> str:
        """
        Generate remediation step suggestion using Claude.

        Args:
            finding_data: Dict with finding details

        Returns:
            Generated remediation steps as markdown text
        """
        if not self.use_bedrock:
            return self._generate_fallback_suggestion(finding_data)

        try:
            # Get similar remediations for context
            similar_remediations = self.get_similar_remediations(finding_data)

            # Build prompt
            prompt = self._build_prompt(finding_data, similar_remediations)

            # Call Bedrock
            response = self._call_bedrock(prompt)

            logger.info(f"Generated remediation suggestion for {finding_data.get('cve_id', 'unknown CVE')}")
            return response

        except Exception as e:
            logger.error(f"Error generating suggestion: {e}")
            return self._generate_fallback_suggestion(finding_data)

    def _build_prompt(self, finding_data: Dict, similar_remediations: List[Dict]) -> str:
        """Build prompt for Claude with finding details and historical context."""

        prompt_parts = [
            "You are a security engineer helping write remediation steps for vulnerability findings.",
            "",
            "Finding Details:",
            f"- CVE: {finding_data.get('cve_id', 'N/A')}",
            f"- Package: {finding_data.get('package_name', 'N/A')} {finding_data.get('package_version', 'N/A')}",
            f"- Severity: {finding_data.get('severity', 'N/A')}",
            f"- Resource Type: {finding_data.get('resource_type', 'N/A')}",
        ]

        if finding_data.get('file_path'):
            prompt_parts.append(f"- File Path: {finding_data['file_path']}")

        if finding_data.get('fixed_version'):
            prompt_parts.append(f"- Fixed Version Available: {finding_data['fixed_version']}")

        if finding_data.get('source_lambda_layer_arn'):
            prompt_parts.append(f"- Lambda Layer: {finding_data['source_lambda_layer_arn']}")

        # Add historical context
        if similar_remediations:
            prompt_parts.extend([
                "",
                "Historical Remediation Steps for Similar Findings:",
                ""
            ])
            for i, rem in enumerate(similar_remediations[:5], 1):  # Limit to 5 for token efficiency
                context = f"{rem.get('package_name', 'N/A')}"
                if rem.get('file_path'):
                    context += f" in {rem['file_path']}"
                if rem.get('cve_id'):
                    context += f" ({rem['cve_id']})"

                prompt_parts.extend([
                    f"Example {i} - {context}:",
                    rem['remediation_steps'],
                    ""
                ])

        # Add instructions
        prompt_parts.extend([
            "",
            "Based on the finding details and historical examples, generate clear, actionable remediation steps as a numbered list.",
            "",
            "Focus on:",
            "1. Exact commands or file changes needed",
            "2. Testing steps to verify the fix",
            "3. Deployment considerations (if applicable)",
            "",
            "Output only the numbered remediation steps, no preamble or explanation."
        ])

        return "\n".join(prompt_parts)

    def _call_bedrock(self, prompt: str) -> str:
        """Call AWS Bedrock with Claude."""

        # Prepare request for Claude 3
        request_body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 1000,
            "messages": [
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "temperature": 0.3,  # Lower temperature for more focused, deterministic output
        }

        response = self.bedrock_client.invoke_model(
            modelId=self.model_id,
            body=json.dumps(request_body)
        )

        response_body = json.loads(response['body'].read())

        # Extract text from Claude 3 response
        text_content = response_body.get('content', [])
        if text_content and len(text_content) > 0:
            return text_content[0].get('text', '')

        return "Error: Could not generate suggestion"

    def _generate_fallback_suggestion(self, finding_data: Dict) -> str:
        """Generate basic template-based suggestion when Bedrock is unavailable."""

        package = finding_data.get('package_name', 'the package')
        current_version = finding_data.get('package_version', 'current version')
        fixed_version = finding_data.get('fixed_version', 'latest version')
        file_path = finding_data.get('file_path', 'requirements file')

        steps = [
            f"1. Update {package} from {current_version} to {fixed_version}",
        ]

        # Add file-specific steps
        if 'requirements' in file_path.lower():
            steps.append(f"2. Modify {file_path} to specify version {fixed_version}")
            steps.append("3. Run: pip install -r requirements.txt")
        elif finding_data.get('resource_type') == 'AWS_LAMBDA_FUNCTION':
            steps.extend([
                "2. Update Lambda layer or function dependencies",
                "3. Rebuild and redeploy Lambda function",
                "4. Test function in staging environment"
            ])
        else:
            steps.extend([
                "2. Update package dependencies",
                "3. Test in staging environment",
                "4. Deploy to production"
            ])

        steps.append("5. Verify vulnerability is resolved in AWS Inspector")

        return "\n".join(steps)


def main():
    """CLI for testing remediation suggestions."""
    import argparse

    parser = argparse.ArgumentParser(description='Generate remediation suggestions')
    parser.add_argument('--cve', required=True, help='CVE ID')
    parser.add_argument('--package', help='Package name')
    parser.add_argument('--file-path', help='File path')

    args = parser.parse_args()

    suggester = BedrockRemediationSuggester()

    finding_data = {
        'cve_id': args.cve,
        'package_name': args.package,
        'file_path': args.file_path,
    }

    suggestion = suggester.generate_suggestion(finding_data)
    print("\n=== Generated Remediation Suggestion ===")
    print(suggestion)
    print()


if __name__ == '__main__':
    main()
