"""
Reusable mock helpers for AWS Bedrock testing.

Provides consistent mock responses for Bedrock API calls across tests.
"""

import json
from unittest.mock import MagicMock
from typing import Dict, Any, Optional


def create_bedrock_response(
    decision: str,
    confidence: float,
    rationale: str,
    input_tokens: int = 1500,
    output_tokens: int = 100
) -> Dict[str, Any]:
    """
    Create a mock Bedrock Converse API response.

    Args:
        decision: Triage decision (relevant/irrelevant/investigate/mitigated)
        confidence: Confidence score (0.0-1.0)
        rationale: Explanation for the decision
        input_tokens: Number of input tokens (for cost tracking)
        output_tokens: Number of output tokens (for cost tracking)

    Returns:
        Mock response dict matching Bedrock Converse API format
    """
    response_content = {
        'decision': decision,
        'confidence': confidence,
        'rationale': rationale
    }

    return {
        'output': {
            'message': {
                'content': [
                    {
                        'text': json.dumps(response_content)
                    }
                ]
            }
        },
        'usage': {
            'inputTokens': input_tokens,
            'outputTokens': output_tokens
        }
    }


def create_bedrock_mock(response: Optional[Dict[str, Any]] = None) -> MagicMock:
    """
    Create a mock Bedrock client with a pre-configured response.

    Args:
        response: Optional dict to use as the response. If not provided,
                  uses a default "irrelevant" classification.

    Returns:
        MagicMock configured as a Bedrock client

    Example:
        >>> mock_bedrock = create_bedrock_mock(
        ...     create_bedrock_response('relevant', 0.85, 'Test rationale')
        ... )
        >>> result = mock_bedrock.converse(...)
    """
    if response is None:
        response = create_bedrock_response(
            decision='irrelevant',
            confidence=0.80,
            rationale='Default test response'
        )

    mock = MagicMock()
    mock.converse.return_value = response
    return mock


def create_bedrock_error_response(error_message: str) -> Dict[str, Any]:
    """
    Create a mock Bedrock response with invalid JSON (for testing error handling).

    Args:
        error_message: Error message text to return

    Returns:
        Mock response with invalid JSON content
    """
    return {
        'output': {
            'message': {
                'content': [
                    {'text': error_message}  # Not valid JSON
                ]
            }
        },
        'usage': {
            'inputTokens': 100,
            'outputTokens': 20
        }
    }


def create_bedrock_multi_response(*responses: Dict[str, Any]) -> MagicMock:
    """
    Create a mock Bedrock client that returns different responses for each call.

    Useful for integration tests that make multiple Bedrock API calls.

    Args:
        *responses: Variable number of response dicts to return in sequence

    Returns:
        MagicMock with side_effect configured for multiple calls

    Example:
        >>> mock_bedrock = create_bedrock_multi_response(
        ...     create_bedrock_response('irrelevant', 0.88, 'First group'),
        ...     create_bedrock_response('relevant', 0.75, 'Second group')
        ... )
        >>> result1 = mock_bedrock.converse(...)  # Returns first response
        >>> result2 = mock_bedrock.converse(...)  # Returns second response
    """
    mock = MagicMock()
    mock.converse.side_effect = list(responses)
    return mock


# Pre-configured response templates for common scenarios
TEMPLATES = {
    'irrelevant_vpc_isolation': create_bedrock_response(
        decision='irrelevant',
        confidence=0.88,
        rationale='Instance in isolated VPC with no public access',
        input_tokens=1500,
        output_tokens=100
    ),

    'relevant_public_facing': create_bedrock_response(
        decision='relevant',
        confidence=0.92,
        rationale='Public-facing Lambda function requires patching',
        input_tokens=1200,
        output_tokens=80
    ),

    'mitigated_waf': create_bedrock_response(
        decision='mitigated',
        confidence=0.85,
        rationale='WAF rules deployed to block exploitation attempts',
        input_tokens=1400,
        output_tokens=90
    ),

    'investigate_uncertain': create_bedrock_response(
        decision='investigate',
        confidence=0.65,
        rationale='Requires further analysis to determine exploitability',
        input_tokens=1600,
        output_tokens=110
    ),

    'low_confidence': create_bedrock_response(
        decision='relevant',
        confidence=0.45,
        rationale='Insufficient context for confident classification',
        input_tokens=1000,
        output_tokens=60
    ),
}


def get_template(template_name: str) -> Dict[str, Any]:
    """
    Get a pre-configured response template by name.

    Args:
        template_name: Name of the template (see TEMPLATES dict)

    Returns:
        Response dict for the template

    Example:
        >>> response = get_template('irrelevant_vpc_isolation')
        >>> mock_bedrock = create_bedrock_mock(response)
    """
    if template_name not in TEMPLATES:
        raise ValueError(f"Unknown template: {template_name}. Available: {list(TEMPLATES.keys())}")
    return TEMPLATES[template_name]
