"""
AWS Lambda handler for Castalia Inspector sync function.
Runs the AWS Inspector sync to pull findings into the database.
"""

import sys
import os
import logging

# Add app directory to Python path
sys.path.insert(0, '/app')

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def lambda_handler(event, context):
    """
    AWS Lambda handler for Inspector sync.

    This function is triggered by EventBridge on a schedule to:
    1. Pull findings from AWS Inspector2. Store findings in the EFS-backed SQLite database
    3. Optionally push suppression rules back to Inspector

    Args:
        event: EventBridge scheduled event
        context: Lambda context object

    Returns:
        Dict with status and findings count
    """
    try:
        from src.inspector_sync import InspectorSync

        # Get configuration from environment
        db_path = os.environ.get('DB_PATH', '/mnt/efs/triage.db')
        days_back = int(os.environ.get('SYNC_DAYS_BACK', '30'))
        push_suppressions = os.environ.get('PUSH_SUPPRESSIONS', 'false').lower() == 'true'

        logger.info(f"Starting Inspector sync: db_path={db_path}, days_back={days_back}, push_suppressions={push_suppressions}")

        # Initialize sync
        sync = InspectorSync(db_path=db_path)

        # Pull findings from Inspector
        findings_count = sync.pull_findings(days_back=days_back)
        logger.info(f"Pulled {findings_count} findings from AWS Inspector")

        # Optionally push suppression rules
        suppressions_count = 0
        if push_suppressions:
            suppressions_count = sync.push_suppressions()
            logger.info(f"Pushed {suppressions_count} suppression rules to AWS Inspector")

        return {
            'statusCode': 200,
            'body': {
                'message': 'Sync completed successfully',
                'findings_pulled': findings_count,
                'suppressions_pushed': suppressions_count
            }
        }

    except Exception as e:
        logger.error(f"Sync failed: {str(e)}", exc_info=True)
        return {
            'statusCode': 500,
            'body': {
                'message': 'Sync failed',
                'error': str(e)
            }
        }
