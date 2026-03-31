"""
AWS Bedrock-based vulnerability classifier.

Uses Claude 3.5 Sonnet via AWS Bedrock to classify Inspector findings
that don't match rule-based patterns.
"""

import json
import os
import boto3
from typing import Dict, Any

# Initialize Bedrock client
bedrock_runtime = boto3.client(
    service_name='bedrock-runtime',
    region_name=os.environ.get('AWS_BEDROCK_REGION', 'us-east-1')
)

TRIAGE_PROMPT = """You are a security analyst reviewing AWS Inspector vulnerability findings.

FINDING:
{finding_json}

ENVIRONMENT CONTEXT:
{environment_json}

TASK:
Determine if this vulnerability is:
- "relevant": Real risk that needs remediation
- "irrelevant": False positive (e.g., package not used, wrong architecture)
- "mitigated": Real vulnerability but environmentally mitigated

Respond with ONLY valid JSON:
{{
  "decision": "relevant|irrelevant|mitigated",
  "confidence": 0.0-1.0,
  "rationale": "Brief explanation (1-2 sentences)"
}}
"""


def classify_with_bedrock(finding: Dict[str, Any], environment_context: Dict[str, Any]) -> Dict[str, Any]:
    """
    Classify a vulnerability finding using AWS Bedrock Claude 3.5 Sonnet.

    Args:
        finding: Normalized finding dict from parser
        environment_context: Environment metadata for the resource

    Returns:
        Dict with decision, confidence, rationale, needs_review

    Example:
        {
            "decision": "irrelevant",
            "confidence": 0.87,
            "rationale": "Package is not in execution path",
            "needs_review": False
        }
    """
    # Build prompt with context
    prompt = TRIAGE_PROMPT.format(
        finding_json=json.dumps(finding, indent=2),
        environment_json=json.dumps(environment_context, indent=2)
    )

    # Prepare Bedrock request
    request_body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 500,
        "messages": [
            {
                "role": "user",
                "content": prompt
            }
        ],
        "temperature": 0.0,  # Deterministic for consistency
    }

    try:
        # Invoke Bedrock model
        response = bedrock_runtime.invoke_model(
            modelId="anthropic.claude-3-5-sonnet-20241022-v2:0",
            body=json.dumps(request_body)
        )

        # Parse response
        response_body = json.loads(response['body'].read())

        # Extract the text content
        result_text = response_body['content'][0]['text']

        # Parse JSON from response
        # Handle potential markdown code blocks
        if '```json' in result_text:
            result_text = result_text.split('```json')[1].split('```')[0].strip()
        elif '```' in result_text:
            result_text = result_text.split('```')[1].split('```')[0].strip()

        result = json.loads(result_text)

        # Validate response structure
        required_fields = ['decision', 'confidence', 'rationale']
        if not all(field in result for field in required_fields):
            raise ValueError(f"Missing required fields. Got: {result.keys()}")

        # Validate decision value
        valid_decisions = ['relevant', 'irrelevant', 'mitigated']
        if result['decision'] not in valid_decisions:
            raise ValueError(f"Invalid decision: {result['decision']}")

        # Add flag for human review if confidence is low
        result['needs_review'] = result['confidence'] < 0.75

        # Track token usage for cost analysis
        result['_metadata'] = {
            'input_tokens': response_body.get('usage', {}).get('input_tokens', 0),
            'output_tokens': response_body.get('usage', {}).get('output_tokens', 0),
        }

        return result

    except json.JSONDecodeError as e:
        # Model didn't return valid JSON - flag for review
        return {
            "decision": "relevant",  # Conservative default
            "confidence": 0.0,
            "rationale": f"Error parsing model response: {str(e)}",
            "needs_review": True,
            "_error": str(e)
        }

    except Exception as e:
        # Bedrock API error or other issues
        return {
            "decision": "relevant",  # Conservative default
            "confidence": 0.0,
            "rationale": f"Error during classification: {str(e)}",
            "needs_review": True,
            "_error": str(e)
        }


def estimate_cost(input_tokens: int, output_tokens: int) -> float:
    """
    Estimate cost for Bedrock invocation.

    TODO: Update with actual Bedrock pricing for your region.

    Current placeholder rates (verify against AWS Bedrock pricing):
    - Input: $0.003 per 1K tokens
    - Output: $0.015 per 1K tokens
    """
    # TODO: Replace with actual Bedrock pricing
    INPUT_PRICE_PER_1K = 0.003
    OUTPUT_PRICE_PER_1K = 0.015

    input_cost = (input_tokens / 1000) * INPUT_PRICE_PER_1K
    output_cost = (output_tokens / 1000) * OUTPUT_PRICE_PER_1K

    return input_cost + output_cost


if __name__ == "__main__":
    # Test the classifier with a sample finding
    sample_finding = {
        "id": "test-001",
        "package_name": "openssl",
        "package_version": "1.1.1k",
        "cve_id": "CVE-2023-12345",
        "severity": "HIGH",
        "resource_id": "arn:aws:lambda:us-east-1:123456789:function:my-function",
        "resource_type": "Lambda",
        "fixed_version": "1.1.1n",
        "vulnerability_type": "Remote Code Execution",
        "inspector_score": 8.5
    }

    sample_environment = {
        "resource_type": "Lambda",
        "runtime": "python3.11",
        "network_access": "vpc-private",
        "iam_role": "restricted",
        "layers": ["security-layer-v1"]
    }

    print("Testing Bedrock classifier...")
    result = classify_with_bedrock(sample_finding, sample_environment)

    print("\nResult:")
    print(json.dumps(result, indent=2))

    if '_metadata' in result:
        cost = estimate_cost(
            result['_metadata']['input_tokens'],
            result['_metadata']['output_tokens']
        )
        print(f"\nEstimated cost: ${cost:.4f}")
