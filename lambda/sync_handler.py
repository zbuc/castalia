"""
AWS Lambda handler for syncing Inspector findings.

Triggered by:
1. EventBridge when new Inspector findings are published
2. EventBridge Scheduler for periodic full syncs

Imports findings into SQLite database on EFS.
"""

import json
import os
import sys
import logging
from datetime import datetime

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.inspector_sync import InspectorSync

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Database path from environment (EFS mount)
DB_PATH = os.environ.get('DB_PATH', '/mnt/efs/triage.db')


def lambda_handler(event, context):
    """
    Lambda handler for Inspector finding sync.

    Args:
        event: EventBridge event or scheduled event
        context: Lambda context

    Returns:
        dict: Response with status and count of findings synced
    """
    logger.info(f"Received event: {json.dumps(event, default=str)}")

    # Determine event type
    event_source = event.get('source', '')
    detail_type = event.get('detail-type', '')

    try:
        syncer = InspectorSync(db_path=DB_PATH, use_aws=True)

        if event_source == 'aws.inspector2' and detail_type == 'Inspector2 Finding':
            # Single finding event from Inspector
            return handle_inspector_finding(event, syncer)

        elif event_source == 'aws.events' or 'schedule' in detail_type.lower():
            # Scheduled full sync
            return handle_scheduled_sync(event, syncer)

        else:
            # Default: perform full sync
            logger.info("Unknown event type, performing full sync")
            return handle_scheduled_sync(event, syncer)

    except Exception as e:
        logger.error(f"Error syncing findings: {e}", exc_info=True)
        return {
            'statusCode': 500,
            'body': json.dumps({
                'error': str(e),
                'message': 'Failed to sync findings'
            })
        }


def handle_inspector_finding(event, syncer):
    """
    Handle a single Inspector finding event from EventBridge.

    Args:
        event: EventBridge event with finding details
        syncer: InspectorSync instance

    Returns:
        dict: Response with status
    """
    detail = event.get('detail', {})
    finding_arn = detail.get('findingArn', 'unknown')

    logger.info(f"Processing single finding: {finding_arn}")

    # Extract finding data
    finding = normalize_eventbridge_finding(detail)

    # Import to database
    syncer.import_to_database([finding])

    logger.info(f"Successfully imported finding: {finding_arn}")

    return {
        'statusCode': 200,
        'body': json.dumps({
            'message': 'Finding imported successfully',
            'finding_arn': finding_arn
        })
    }


def handle_scheduled_sync(event, syncer):
    """
    Handle a scheduled full sync from EventBridge Scheduler.

    Args:
        event: Scheduled event
        syncer: InspectorSync instance

    Returns:
        dict: Response with count of findings synced
    """
    logger.info("Performing scheduled full sync of Inspector findings")

    # Pull findings from last 30 days
    days_back = int(os.environ.get('SYNC_DAYS_BACK', '30'))
    findings = syncer.pull_findings(days_back=days_back)

    # Import to database
    syncer.import_to_database(findings)

    # Optionally push suppression rules for triaged findings
    if os.environ.get('PUSH_SUPPRESSIONS', 'false').lower() == 'true':
        syncer.push_triage_decisions()

    logger.info(f"Successfully synced {len(findings)} findings")

    return {
        'statusCode': 200,
        'body': json.dumps({
            'message': 'Sync completed successfully',
            'findings_count': len(findings),
            'days_back': days_back
        })
    }


def normalize_eventbridge_finding(detail):
    """
    Convert EventBridge finding event to normalized format.

    Args:
        detail: Event detail from EventBridge

    Returns:
        dict: Normalized finding for database import
    """
    # Extract package vulnerability details
    package_vuln = detail.get('packageVulnerabilityDetails', {})
    vulnerable_packages = package_vuln.get('vulnerablePackages', [{}])
    first_package = vulnerable_packages[0] if vulnerable_packages else {}

    # Extract resource details
    resources = detail.get('resources', [{}])
    first_resource = resources[0] if resources else {}

    return {
        'id': detail.get('findingArn', ''),
        'aws_account_id': detail.get('awsAccountId', ''),
        'package_name': first_package.get('name', 'Unknown'),
        'package_version': first_package.get('version', 'Unknown'),
        'cve_id': package_vuln.get('vulnerabilityId', ''),
        'severity': detail.get('severity', 'UNKNOWN'),
        'resource_type': first_resource.get('type', 'Unknown'),
        'resource_id': first_resource.get('id', ''),
        'vulnerability_type': detail.get('type', 'PACKAGE_VULNERABILITY'),
        'fixed_version': first_package.get('fixedInVersion', ''),
        'inspector_score': detail.get('inspectorScore', 0.0),
        'status': detail.get('status', 'ACTIVE'),
        'first_observed': detail.get('firstObservedAt', datetime.utcnow().isoformat()),
        'last_observed': detail.get('lastObservedAt', datetime.utcnow().isoformat()),
        'raw_finding': json.dumps(detail)
    }


# For local testing
if __name__ == '__main__':
    # Test with sample event
    test_event = {
        'version': '0',
        'id': 'test-event-id',
        'detail-type': 'Inspector2 Finding',
        'source': 'aws.inspector2',
        'time': '2025-01-15T10:30:00Z',
        'region': 'us-east-1',
        'resources': [],
        'detail': {
            'findingArn': 'arn:aws:inspector2:us-east-1:123456789012:finding/test',
            'awsAccountId': '123456789012',
            'type': 'PACKAGE_VULNERABILITY',
            'severity': 'HIGH',
            'inspectorScore': 7.5,
            'packageVulnerabilityDetails': {
                'vulnerabilityId': 'CVE-2023-TEST',
                'vulnerablePackages': [{
                    'name': 'test-package',
                    'version': '1.0.0',
                    'fixedInVersion': '1.0.1'
                }]
            },
            'resources': [{
                'type': 'AWS_ECR_CONTAINER_IMAGE',
                'id': 'arn:aws:ecr:us-east-1:123456789012:repository/test'
            }]
        }
    }

    # Use local database for testing
    os.environ['DB_PATH'] = 'output/triage.db'

    result = lambda_handler(test_event, None)
    print(json.dumps(result, indent=2))
