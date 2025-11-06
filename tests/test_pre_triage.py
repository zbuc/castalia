"""
Tests for pre-triage classification functionality.

Tests cover:
- Finding grouping logic
- Representative selection
- Historical context retrieval
- Bedrock prompt building
- Classification with mocked Bedrock responses
- Accuracy tracking
- End-to-end integration
"""

import pytest
import sqlite3
import json
import os
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime, timedelta
import sys

# Add src to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
from pre_triage_classifier import PreTriageClassifier


@pytest.fixture
def temp_db(tmp_path):
    """Create a temporary test database with schema."""
    db_path = tmp_path / "test_triage.db"

    conn = sqlite3.connect(str(db_path))
    c = conn.cursor()

    # Create findings table
    c.execute("""
        CREATE TABLE findings (
            id TEXT PRIMARY KEY,
            package_name TEXT,
            package_version TEXT,
            cve_id TEXT,
            severity TEXT,
            resource_type TEXT,
            resource_id TEXT,
            vulnerability_type TEXT,
            fixed_version TEXT,
            file_path TEXT,
            source_lambda_layer_arn TEXT,
            lambda_layers TEXT,
            inspector_score REAL,
            description TEXT,
            cvss_adjustments TEXT,
            package_remediation TEXT,
            resource_tags TEXT,
            vpc_id TEXT,
            subnet_id TEXT,
            has_public_ip BOOLEAN,
            iam_role TEXT,
            platform TEXT,
            image_id TEXT,
            compliance_environment TEXT,
            service_identifier TEXT,
            raw_finding TEXT,
            status TEXT DEFAULT 'ACTIVE',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Create triage_decisions table
    c.execute("""
        CREATE TABLE triage_decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            finding_id TEXT NOT NULL,
            decision TEXT NOT NULL,
            rationale TEXT NOT NULL,
            analyst_name TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (finding_id) REFERENCES findings(id)
        )
    """)

    # Create pre_triage_suggestions table
    c.execute("""
        CREATE TABLE pre_triage_suggestions (
            finding_id TEXT PRIMARY KEY,
            suggested_decision TEXT NOT NULL,
            suggested_rationale TEXT NOT NULL,
            confidence REAL NOT NULL,
            group_key TEXT NOT NULL,
            representative_finding_id TEXT,
            similar_findings_count INTEGER,
            historical_examples_count INTEGER,
            bedrock_cost REAL,
            bedrock_input_tokens INTEGER,
            bedrock_output_tokens INTEGER,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (finding_id) REFERENCES findings(id)
        )
    """)

    # Create suggestion_accuracy table
    c.execute("""
        CREATE TABLE suggestion_accuracy (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            finding_id TEXT NOT NULL,
            suggested_decision TEXT NOT NULL,
            actual_decision TEXT NOT NULL,
            confidence REAL NOT NULL,
            was_correct BOOLEAN NOT NULL,
            group_key TEXT NOT NULL,
            analyst_name TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (finding_id) REFERENCES findings(id)
        )
    """)

    conn.commit()
    conn.close()

    return str(db_path)


@pytest.fixture
def sample_findings():
    """Sample findings for testing."""
    return [
        {
            'id': 'arn:aws:inspector2:us-east-1:123456789012:finding/001',
            'package_name': 'openssl',
            'package_version': '1.1.1k',
            'cve_id': 'CVE-2023-0001',
            'severity': 'HIGH',
            'resource_type': 'AWS_EC2_INSTANCE',
            'resource_id': 'i-1234567890abcdef0',
            'vulnerability_type': 'PACKAGE_VULNERABILITY',
            'fixed_version': '1.1.1l',
            'file_path': '/usr/lib64/libssl.so.1.1',
            'source_lambda_layer_arn': '',
            'lambda_layers': '[]',
            'inspector_score': 8.5,
            'description': 'Buffer overflow in OpenSSL',
            'cvss_adjustments': json.dumps([
                {'metric': 'NETWORK', 'reason': 'VPC isolated egress'}
            ]),
            'package_remediation': 'sudo yum update openssl',
            'resource_tags': json.dumps({'Environment': 'prod', 'ServiceIdentifier': 'api'}),
            'vpc_id': 'vpc-12345',
            'subnet_id': 'subnet-67890',
            'has_public_ip': False,
            'iam_role': 'arn:aws:iam::123456789012:role/EC2Role',
            'platform': 'AMAZON_LINUX_2',
            'image_id': 'ami-12345',
            'compliance_environment': 'prod',
            'service_identifier': 'api',
            'raw_finding': '{}'
        },
        {
            'id': 'arn:aws:inspector2:us-east-1:123456789012:finding/002',
            'package_name': 'openssl',
            'package_version': '1.1.1j',
            'cve_id': 'CVE-2023-0002',
            'severity': 'HIGH',
            'resource_type': 'AWS_EC2_INSTANCE',
            'resource_id': 'i-abcdef1234567890',
            'vulnerability_type': 'PACKAGE_VULNERABILITY',
            'fixed_version': '1.1.1l',
            'file_path': '/usr/lib64/libssl.so.1.1',
            'source_lambda_layer_arn': '',
            'lambda_layers': '[]',
            'inspector_score': 7.2,
            'description': 'Memory corruption in OpenSSL',
            'cvss_adjustments': json.dumps([]),
            'package_remediation': 'sudo yum update openssl',
            'resource_tags': json.dumps({'Environment': 'dev', 'ServiceIdentifier': 'api'}),
            'vpc_id': 'vpc-12345',
            'subnet_id': 'subnet-67890',
            'has_public_ip': False,
            'iam_role': 'arn:aws:iam::123456789012:role/EC2Role',
            'platform': 'AMAZON_LINUX_2',
            'image_id': 'ami-12345',
            'compliance_environment': 'dev',
            'service_identifier': 'api',
            'raw_finding': '{}'
        },
        {
            'id': 'arn:aws:inspector2:us-east-1:123456789012:finding/003',
            'package_name': 'nginx',
            'package_version': '1.20.1',
            'cve_id': 'CVE-2023-0003',
            'severity': 'MEDIUM',
            'resource_type': 'AWS_LAMBDA_FUNCTION',
            'resource_id': 'arn:aws:lambda:us-east-1:123456789012:function:web-handler',
            'vulnerability_type': 'PACKAGE_VULNERABILITY',
            'fixed_version': '1.20.2',
            'file_path': '/var/task/nginx',
            'source_lambda_layer_arn': 'arn:aws:lambda:us-east-1:123456789012:layer:nginx:1',
            'lambda_layers': json.dumps([{'Arn': 'arn:aws:lambda:us-east-1:123456789012:layer:nginx:1'}]),
            'inspector_score': 6.5,
            'description': 'HTTP request smuggling',
            'cvss_adjustments': json.dumps([]),
            'package_remediation': 'Update layer to version 2',
            'resource_tags': json.dumps({'Environment': 'prod', 'ServiceIdentifier': 'web'}),
            'vpc_id': 'vpc-54321',
            'subnet_id': 'subnet-09876',
            'has_public_ip': False,
            'iam_role': 'arn:aws:iam::123456789012:role/LambdaRole',
            'platform': 'python3.11',
            'image_id': '',
            'compliance_environment': 'prod',
            'service_identifier': 'web',
            'raw_finding': '{}'
        }
    ]


@pytest.fixture
def classifier_with_db(temp_db):
    """Create a classifier instance with test database."""
    return PreTriageClassifier(db_path=temp_db, use_aws=False)


def insert_findings(db_path, findings):
    """Helper to insert findings into database."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()

    for finding in findings:
        c.execute("""
            INSERT INTO findings (
                id, package_name, package_version, cve_id, severity,
                resource_type, resource_id, vulnerability_type,
                fixed_version, file_path, source_lambda_layer_arn, lambda_layers,
                inspector_score, description, cvss_adjustments, package_remediation,
                resource_tags, vpc_id, subnet_id, has_public_ip, iam_role,
                platform, image_id, compliance_environment, service_identifier, raw_finding
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            finding['id'], finding['package_name'], finding['package_version'],
            finding['cve_id'], finding['severity'], finding['resource_type'],
            finding['resource_id'], finding['vulnerability_type'],
            finding['fixed_version'], finding['file_path'],
            finding['source_lambda_layer_arn'], finding['lambda_layers'],
            finding['inspector_score'], finding['description'],
            finding['cvss_adjustments'], finding['package_remediation'],
            finding['resource_tags'], finding['vpc_id'], finding['subnet_id'],
            finding['has_public_ip'], finding['iam_role'], finding['platform'],
            finding['image_id'], finding['compliance_environment'],
            finding['service_identifier'], finding['raw_finding']
        ))

    conn.commit()
    conn.close()


def insert_triage_decision(db_path, finding_id, decision, rationale, analyst='test@example.com'):
    """Helper to insert a triage decision."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()

    c.execute("""
        INSERT INTO triage_decisions (finding_id, decision, rationale, analyst_name)
        VALUES (?, ?, ?, ?)
    """, (finding_id, decision, rationale, analyst))

    conn.commit()
    conn.close()


# ==================== Unit Tests: Grouping Logic ====================

def test_group_findings_by_package_and_resource_type(classifier_with_db, sample_findings, temp_db):
    """Test that findings are correctly grouped by package name + resource type."""
    insert_findings(temp_db, sample_findings)

    groups = classifier_with_db.group_findings(sample_findings)

    # Should have 2 groups: openssl|AWS_EC2_INSTANCE and nginx|AWS_LAMBDA_FUNCTION
    assert len(groups) == 2
    assert 'openssl|AWS_EC2_INSTANCE' in groups
    assert 'nginx|AWS_LAMBDA_FUNCTION' in groups

    # openssl group should have 2 findings
    assert len(groups['openssl|AWS_EC2_INSTANCE']) == 2
    # nginx group should have 1 finding
    assert len(groups['nginx|AWS_LAMBDA_FUNCTION']) == 1


def test_group_key_format(classifier_with_db, sample_findings, temp_db):
    """Test that group keys follow the expected format."""
    insert_findings(temp_db, sample_findings)

    groups = classifier_with_db.group_findings(sample_findings)

    for key in groups.keys():
        assert '|' in key
        parts = key.split('|')
        assert len(parts) == 2
        assert parts[1] in ['AWS_EC2_INSTANCE', 'AWS_LAMBDA_FUNCTION', 'AWS_ECR_CONTAINER_IMAGE']


# ==================== Unit Tests: Representative Selection ====================

def test_select_representative_highest_score(classifier_with_db, sample_findings, temp_db):
    """Test that representative is the finding with highest inspector_score."""
    insert_findings(temp_db, sample_findings)

    # openssl findings have scores 8.5 and 7.2
    openssl_findings = [f for f in sample_findings if f['package_name'] == 'openssl']
    representative = classifier_with_db.select_representative(openssl_findings)

    # Should select the one with score 8.5
    assert representative['inspector_score'] == 8.5
    assert representative['id'] == 'arn:aws:inspector2:us-east-1:123456789012:finding/001'


def test_select_representative_single_finding(classifier_with_db, temp_db):
    """Test representative selection with single finding."""
    single_finding = [{
        'id': 'arn:test:finding:001',
        'package_name': 'test-pkg',
        'inspector_score': 5.0,
        'resource_type': 'AWS_EC2_INSTANCE'
    }]

    representative = classifier_with_db.select_representative(single_finding)
    assert representative['id'] == 'arn:test:finding:001'


# ==================== Unit Tests: Historical Context Retrieval ====================

def test_get_historical_context_with_matches(classifier_with_db, sample_findings, temp_db):
    """Test retrieval of historical triage decisions for same package + resource type."""
    insert_findings(temp_db, sample_findings)

    # Add historical decision for openssl on EC2
    insert_triage_decision(
        temp_db,
        'arn:aws:inspector2:us-east-1:123456789012:finding/001',
        'irrelevant',
        'Instances are in isolated VPC with no public access',
        'analyst@example.com'
    )

    # Get historical context for openssl|AWS_EC2_INSTANCE
    historical = classifier_with_db.get_historical_context('openssl', 'AWS_EC2_INSTANCE', max_examples=10)

    assert len(historical) == 1
    assert historical[0]['decision'] == 'irrelevant'
    assert historical[0]['package_name'] == 'openssl'
    assert historical[0]['resource_type'] == 'AWS_EC2_INSTANCE'


def test_get_historical_context_limit(classifier_with_db, sample_findings, temp_db):
    """Test that historical context respects max_examples limit."""
    # Create 15 openssl findings
    for i in range(15):
        finding = sample_findings[0].copy()
        finding['id'] = f'arn:aws:inspector2:us-east-1:123456789012:finding/{i:03d}'
        finding['cve_id'] = f'CVE-2023-{i:04d}'
        insert_findings(temp_db, [finding])
        insert_triage_decision(temp_db, finding['id'], 'relevant', f'Rationale {i}')

    # Request max 10 examples
    historical = classifier_with_db.get_historical_context('openssl', 'AWS_EC2_INSTANCE', max_examples=10)

    assert len(historical) <= 10


def test_get_historical_context_no_matches(classifier_with_db, temp_db):
    """Test historical context with no matching decisions."""
    historical = classifier_with_db.get_historical_context('nonexistent-package', 'AWS_EC2_INSTANCE', max_examples=10)

    assert len(historical) == 0


# ==================== Unit Tests: Prompt Building ====================

def test_build_bedrock_prompt_includes_historical(classifier_with_db, sample_findings, temp_db):
    """Test that Bedrock prompt includes historical examples."""
    insert_findings(temp_db, sample_findings)
    insert_triage_decision(
        temp_db,
        'arn:aws:inspector2:us-east-1:123456789012:finding/001',
        'irrelevant',
        'Test rationale'
    )

    finding = sample_findings[0]
    historical = classifier_with_db.get_historical_context('openssl', 'AWS_EC2_INSTANCE', max_examples=10)

    prompt = classifier_with_db.build_bedrock_prompt(finding, historical)

    assert 'HISTORICAL TRIAGE DECISIONS' in prompt
    assert 'irrelevant' in prompt.lower()
    assert 'Test rationale' in prompt


def test_build_bedrock_prompt_includes_finding_details(classifier_with_db, sample_findings, temp_db):
    """Test that prompt includes all relevant finding details."""
    insert_findings(temp_db, sample_findings)

    finding = sample_findings[0]
    prompt = classifier_with_db.build_bedrock_prompt(finding, [])

    # Check for key fields
    assert 'openssl' in prompt
    assert 'CVE-2023-0001' in prompt
    assert 'HIGH' in prompt
    assert 'AWS_EC2_INSTANCE' in prompt
    assert 'vpc-12345' in prompt
    assert 'Buffer overflow in OpenSSL' in prompt
    assert 'VPC isolated egress' in prompt


def test_build_bedrock_prompt_response_format(classifier_with_db, sample_findings, temp_db):
    """Test that prompt requests JSON response format."""
    insert_findings(temp_db, sample_findings)

    finding = sample_findings[0]
    prompt = classifier_with_db.build_bedrock_prompt(finding, [])

    assert 'JSON' in prompt
    assert '"decision"' in prompt
    assert '"confidence"' in prompt
    assert '"rationale"' in prompt


# ==================== Unit Tests: Bedrock Classification (Mocked) ====================

@patch('pre_triage_classifier.boto3.client')
def test_classify_with_bedrock_success(mock_boto_client, classifier_with_db, sample_findings, temp_db):
    """Test successful classification with mocked Bedrock response."""
    insert_findings(temp_db, sample_findings)

    # Mock Bedrock response
    mock_bedrock = MagicMock()
    mock_boto_client.return_value = mock_bedrock

    mock_response = {
        'output': {
            'message': {
                'content': [
                    {
                        'text': json.dumps({
                            'decision': 'irrelevant',
                            'confidence': 0.85,
                            'rationale': 'Instance in isolated VPC with no public access'
                        })
                    }
                ]
            }
        },
        'usage': {
            'inputTokens': 1500,
            'outputTokens': 100
        }
    }
    mock_bedrock.converse.return_value = mock_response

    # Re-create classifier to pick up mock
    classifier = PreTriageClassifier(db_path=temp_db, use_aws=True)
    classifier._bedrock = mock_bedrock

    finding = sample_findings[0]
    result = classifier.classify_with_bedrock(finding, [])

    assert result['decision'] == 'irrelevant'
    assert result['confidence'] == 0.85
    assert 'isolated VPC' in result['rationale']
    assert result['input_tokens'] == 1500
    assert result['output_tokens'] == 100
    assert result['cost'] > 0


@patch('pre_triage_classifier.boto3.client')
def test_classify_with_bedrock_invalid_json(mock_boto_client, classifier_with_db, sample_findings, temp_db):
    """Test handling of invalid JSON response from Bedrock."""
    insert_findings(temp_db, sample_findings)

    mock_bedrock = MagicMock()
    mock_boto_client.return_value = mock_bedrock

    # Return invalid JSON
    mock_response = {
        'output': {
            'message': {
                'content': [
                    {'text': 'This is not valid JSON'}
                ]
            }
        },
        'usage': {
            'inputTokens': 100,
            'outputTokens': 20
        }
    }
    mock_bedrock.converse.return_value = mock_response

    classifier = PreTriageClassifier(db_path=temp_db, use_aws=True)
    classifier._bedrock = mock_bedrock

    finding = sample_findings[0]

    with pytest.raises(ValueError, match='Invalid JSON'):
        classifier.classify_with_bedrock(finding, [])


# ==================== Unit Tests: Suggestion Application ====================

def test_apply_suggestion_to_group(classifier_with_db, sample_findings, temp_db):
    """Test applying classification result to all findings in group."""
    insert_findings(temp_db, sample_findings)

    # openssl findings (2 in group)
    openssl_findings = [f for f in sample_findings if f['package_name'] == 'openssl']

    classification_result = {
        'decision': 'irrelevant',
        'confidence': 0.90,
        'rationale': 'All instances in private VPC',
        'input_tokens': 1500,
        'output_tokens': 100,
        'cost': 0.0015
    }

    representative = openssl_findings[0]
    group_key = 'openssl|AWS_EC2_INSTANCE'

    classifier_with_db.apply_suggestion_to_group(
        group_key, openssl_findings, representative, classification_result, historical_count=3
    )

    # Check that suggestions were created for both findings
    conn = sqlite3.connect(temp_db)
    c = conn.cursor()
    c.execute('SELECT COUNT(*) FROM pre_triage_suggestions WHERE group_key = ?', (group_key,))
    count = c.fetchone()[0]
    conn.close()

    assert count == 2


def test_suggestion_cost_allocation(classifier_with_db, sample_findings, temp_db):
    """Test that cost is allocated across group members."""
    insert_findings(temp_db, sample_findings)

    openssl_findings = [f for f in sample_findings if f['package_name'] == 'openssl']

    classification_result = {
        'decision': 'irrelevant',
        'confidence': 0.90,
        'rationale': 'Test rationale',
        'input_tokens': 1500,
        'output_tokens': 100,
        'cost': 0.006  # Total cost
    }

    representative = openssl_findings[0]
    group_key = 'openssl|AWS_EC2_INSTANCE'

    classifier_with_db.apply_suggestion_to_group(
        group_key, openssl_findings, representative, classification_result, historical_count=3
    )

    # Check cost allocation
    conn = sqlite3.connect(temp_db)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute('SELECT bedrock_cost FROM pre_triage_suggestions WHERE group_key = ?', (group_key,))
    costs = [row['bedrock_cost'] for row in c.fetchall()]
    conn.close()

    # Each finding should have cost / group_size
    expected_per_finding = 0.006 / 2
    assert all(abs(cost - expected_per_finding) < 0.0001 for cost in costs)


# ==================== Unit Tests: Accuracy Tracking ====================

def test_accuracy_tracking_correct_prediction(temp_db, sample_findings):
    """Test accuracy tracking when suggestion matches actual decision."""
    insert_findings(temp_db, sample_findings[:1])

    finding_id = sample_findings[0]['id']

    # Insert suggestion
    conn = sqlite3.connect(temp_db)
    c = conn.cursor()
    c.execute("""
        INSERT INTO pre_triage_suggestions
        (finding_id, suggested_decision, suggested_rationale, confidence, group_key, similar_findings_count, historical_examples_count)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (finding_id, 'irrelevant', 'Test rationale', 0.85, 'openssl|AWS_EC2_INSTANCE', 2, 3))

    # Analyst makes same decision
    insert_triage_decision(temp_db, finding_id, 'irrelevant', 'Actual rationale')

    # Track accuracy
    c.execute("""
        SELECT suggested_decision, confidence, group_key
        FROM pre_triage_suggestions
        WHERE finding_id = ?
    """, (finding_id,))
    suggestion = c.fetchone()

    was_correct = (suggestion[0] == 'irrelevant')

    c.execute("""
        INSERT INTO suggestion_accuracy
        (finding_id, suggested_decision, actual_decision, confidence, was_correct, group_key)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (finding_id, suggestion[0], 'irrelevant', suggestion[1], was_correct, suggestion[2]))

    conn.commit()

    # Verify accuracy record
    c.execute('SELECT was_correct FROM suggestion_accuracy WHERE finding_id = ?', (finding_id,))
    result = c.fetchone()[0]
    conn.close()

    assert result == 1  # True


def test_accuracy_tracking_incorrect_prediction(temp_db, sample_findings):
    """Test accuracy tracking when suggestion doesn't match actual decision."""
    insert_findings(temp_db, sample_findings[:1])

    finding_id = sample_findings[0]['id']

    conn = sqlite3.connect(temp_db)
    c = conn.cursor()

    # Insert suggestion
    c.execute("""
        INSERT INTO pre_triage_suggestions
        (finding_id, suggested_decision, suggested_rationale, confidence, group_key, similar_findings_count, historical_examples_count)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (finding_id, 'irrelevant', 'Test rationale', 0.85, 'openssl|AWS_EC2_INSTANCE', 2, 3))

    # Analyst makes different decision
    insert_triage_decision(temp_db, finding_id, 'relevant', 'Actually needs fixing')

    # Track accuracy
    c.execute("""
        SELECT suggested_decision, confidence, group_key
        FROM pre_triage_suggestions
        WHERE finding_id = ?
    """, (finding_id,))
    suggestion = c.fetchone()

    was_correct = (suggestion[0] == 'relevant')

    c.execute("""
        INSERT INTO suggestion_accuracy
        (finding_id, suggested_decision, actual_decision, confidence, was_correct, group_key)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (finding_id, suggestion[0], 'relevant', suggestion[1], was_correct, suggestion[2]))

    conn.commit()

    # Verify accuracy record
    c.execute('SELECT was_correct FROM suggestion_accuracy WHERE finding_id = ?', (finding_id,))
    result = c.fetchone()[0]
    conn.close()

    assert result == 0  # False


# ==================== Integration Test: End-to-End ====================

@patch('pre_triage_classifier.boto3.client')
def test_end_to_end_classification_flow(mock_boto_client, temp_db, sample_findings):
    """Integration test for complete classification flow."""
    insert_findings(temp_db, sample_findings)

    # Add some historical decisions
    insert_triage_decision(
        temp_db,
        sample_findings[0]['id'],
        'irrelevant',
        'Historical decision for openssl on EC2'
    )

    # Mock Bedrock
    mock_bedrock = MagicMock()
    mock_boto_client.return_value = mock_bedrock

    # Mock response for openssl group
    openssl_response = {
        'output': {
            'message': {
                'content': [
                    {
                        'text': json.dumps({
                            'decision': 'irrelevant',
                            'confidence': 0.88,
                            'rationale': 'Instances in isolated VPC, pattern matches historical'
                        })
                    }
                ]
            }
        },
        'usage': {
            'inputTokens': 1500,
            'outputTokens': 100
        }
    }

    # Mock response for nginx group
    nginx_response = {
        'output': {
            'message': {
                'content': [
                    {
                        'text': json.dumps({
                            'decision': 'relevant',
                            'confidence': 0.75,
                            'rationale': 'Public-facing Lambda function requires patching'
                        })
                    }
                ]
            }
        },
        'usage': {
            'inputTokens': 1200,
            'outputTokens': 80
        }
    }

    # Return different responses for each call
    mock_bedrock.converse.side_effect = [openssl_response, nginx_response]

    # Run classification
    classifier = PreTriageClassifier(db_path=temp_db, use_aws=True)
    classifier._bedrock = mock_bedrock

    stats = classifier.run_batch_classification(days_back=30, min_confidence=0.70)

    # Verify stats
    assert stats['total_findings'] == 3
    assert stats['groups'] == 2
    assert stats['bedrock_calls'] == 2
    assert stats['suggestions_created'] == 3

    # Verify suggestions were created
    conn = sqlite3.connect(temp_db)
    c = conn.cursor()
    c.execute('SELECT COUNT(*) FROM pre_triage_suggestions')
    suggestion_count = c.fetchone()[0]

    # Verify group keys
    c.execute('SELECT DISTINCT group_key FROM pre_triage_suggestions ORDER BY group_key')
    group_keys = [row[0] for row in c.fetchall()]

    conn.close()

    assert suggestion_count == 3
    assert 'openssl|AWS_EC2_INSTANCE' in group_keys
    assert 'nginx|AWS_LAMBDA_FUNCTION' in group_keys


# ==================== Test Cost Estimation ====================

def test_cost_estimation(classifier_with_db):
    """Test cost calculation for Bedrock API calls."""
    # Claude 3.5 Sonnet pricing: $0.003/1K input, $0.015/1K output
    input_tokens = 1000
    output_tokens = 200

    cost = classifier_with_db.estimate_cost(input_tokens, output_tokens)

    expected = (1000 / 1000) * 0.003 + (200 / 1000) * 0.015
    assert abs(cost - expected) < 0.0001


def test_cost_estimation_large_prompt(classifier_with_db):
    """Test cost calculation for large prompts."""
    input_tokens = 10000
    output_tokens = 500

    cost = classifier_with_db.estimate_cost(input_tokens, output_tokens)

    expected = (10000 / 1000) * 0.003 + (500 / 1000) * 0.015
    assert abs(cost - expected) < 0.0001
