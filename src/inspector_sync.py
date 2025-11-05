"""
AWS Inspector integration using boto3.

Pulls findings from Inspector, applies triage decisions back as suppression rules.
"""

import boto3
import sqlite3
import json
from datetime import datetime, timedelta
from typing import List, Dict, Any
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class InspectorSync:
    """Sync findings between AWS Inspector and local triage database."""

    def __init__(self, db_path='output/triage.db', use_aws=True):
        self.db_path = db_path
        self.use_aws = use_aws
        self._inspector = None

    @property
    def inspector(self):
        """Lazy initialization of boto3 client."""
        if self._inspector is None and self.use_aws:
            self._inspector = boto3.client('inspector2')
        return self._inspector

    def pull_findings(self, days_back=30, max_results=1000):
        """
        Pull findings from AWS Inspector.

        Args:
            days_back: How many days of findings to fetch
            max_results: Maximum number of findings to retrieve

        Returns:
            List of finding dictionaries
        """
        logger.info(f"Pulling Inspector findings from last {days_back} days...")

        # Calculate date filter
        start_date = datetime.now() - timedelta(days=days_back)

        findings = []
        paginator = self.inspector.get_paginator('list_findings')

        # Build filter criteria
        filter_criteria = {
            'firstObservedAt': [
                {
                    'startInclusive': start_date,
                    'endInclusive': datetime.now()
                }
            ]
        }

        try:
            page_iterator = paginator.paginate(
                filterCriteria=filter_criteria,
                maxResults=100,  # Per-page limit
                PaginationConfig={'MaxItems': max_results}
            )

            for page in page_iterator:
                for finding in page.get('findings', []):
                    findings.append(self._normalize_finding(finding))

            logger.info(f"Pulled {len(findings)} findings from Inspector")
            return findings

        except Exception as e:
            logger.error(f"Error pulling findings: {e}")
            raise

    def _normalize_finding(self, raw_finding: Dict) -> Dict:
        """
        Normalize Inspector finding to our internal format.

        Args:
            raw_finding: Raw finding from Inspector API

        Returns:
            Normalized finding dict
        """
        # Extract package vulnerability details
        package_vuln = raw_finding.get('packageVulnerabilityDetails', {})
        vulnerable_pkg = package_vuln.get('vulnerablePackages', [{}])[0]

        # Extract Lambda layers if resource is a Lambda function
        lambda_layers = []
        resources = raw_finding.get('resources', [])
        if resources and resources[0].get('type') == 'AWS_LAMBDA_FUNCTION':
            lambda_details = resources[0].get('details', {}).get('awsLambdaFunction', {})
            lambda_layers = lambda_details.get('layers', [])

        return {
            'id': raw_finding['findingArn'],
            'aws_account_id': raw_finding.get('awsAccountId'),
            'package_name': vulnerable_pkg.get('name', 'Unknown'),
            'package_version': vulnerable_pkg.get('version', 'Unknown'),
            'cve_id': package_vuln.get('vulnerabilityId', ''),
            'severity': raw_finding.get('severity', 'UNKNOWN'),
            'resource_type': raw_finding['resources'][0]['type'] if raw_finding.get('resources') else 'Unknown',
            'resource_id': raw_finding['resources'][0]['id'] if raw_finding.get('resources') else '',
            'vulnerability_type': raw_finding.get('type', 'PACKAGE_VULNERABILITY'),
            'fixed_version': vulnerable_pkg.get('fixedInVersion', ''),
            'file_path': vulnerable_pkg.get('filePath', ''),
            'source_lambda_layer_arn': vulnerable_pkg.get('sourceLambdaLayerArn', ''),
            'lambda_layers': json.dumps(lambda_layers),  # Store as JSON array
            'inspector_score': raw_finding.get('inspectorScore', 0.0),
            'status': raw_finding.get('status', 'ACTIVE'),
            'first_observed': raw_finding.get('firstObservedAt'),
            'last_observed': raw_finding.get('lastObservedAt'),
            'raw_finding': json.dumps(raw_finding)  # Store full finding for reference
        }

    def import_to_database(self, findings: List[Dict]):
        """
        Import findings into SQLite database.

        Args:
            findings: List of normalized finding dicts
        """
        logger.info(f"Importing {len(findings)} findings to database...")

        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()

        imported = 0
        updated = 0

        for finding in findings:
            # Check if finding already exists
            c.execute('SELECT id FROM findings WHERE id = ?', (finding['id'],))
            exists = c.fetchone()

            if exists:
                # Update existing finding
                c.execute('''
                    UPDATE findings
                    SET severity = ?, inspector_score = ?, status = ?
                    WHERE id = ?
                ''', (
                    finding['severity'],
                    finding['inspector_score'],
                    finding['status'],
                    finding['id']
                ))
                updated += 1
            else:
                # Insert new finding
                c.execute('''
                    INSERT INTO findings (
                        id, package_name, package_version, cve_id, severity,
                        resource_type, resource_id, vulnerability_type,
                        fixed_version, file_path, source_lambda_layer_arn, lambda_layers, inspector_score
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    finding['id'],
                    finding['package_name'],
                    finding['package_version'],
                    finding['cve_id'],
                    finding['severity'],
                    finding['resource_type'],
                    finding['resource_id'],
                    finding['vulnerability_type'],
                    finding['fixed_version'],
                    finding['file_path'],
                    finding['source_lambda_layer_arn'],
                    finding['lambda_layers'],
                    finding['inspector_score']
                ))
                imported += 1

        conn.commit()
        conn.close()

        logger.info(f"Imported {imported} new findings, updated {updated} existing")

    def push_triage_decisions(self):
        """
        Push triage decisions back to AWS Inspector as suppression rules.

        Findings marked as 'irrelevant' or 'mitigated' are suppressed in Inspector.
        """
        logger.info("Pushing triage decisions to Inspector...")

        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()

        # Get all triaged findings that should be suppressed
        c.execute('''
            SELECT f.id, f.cve_id, f.package_name, td.decision, td.rationale
            FROM findings f
            JOIN triage_decisions td ON f.id = td.finding_id
            WHERE td.decision IN ('irrelevant', 'mitigated')
            AND f.status != 'SUPPRESSED'
        ''')

        findings_to_suppress = c.fetchall()
        conn.close()

        if not findings_to_suppress:
            logger.info("No findings to suppress")
            return

        logger.info(f"Suppressing {len(findings_to_suppress)} findings...")

        suppressed_count = 0
        for finding in findings_to_suppress:
            try:
                # Create suppression rule
                self._create_suppression_rule(
                    finding_arn=finding['id'],
                    reason=finding['rationale'],
                    decision=finding['decision']
                )
                suppressed_count += 1

            except Exception as e:
                logger.error(f"Failed to suppress {finding['id']}: {e}")

        logger.info(f"Successfully suppressed {suppressed_count} findings")

    def _create_suppression_rule(self, finding_arn: str, reason: str, decision: str):
        """
        Create a suppression rule in AWS Inspector.

        Args:
            finding_arn: ARN of the finding to suppress
            reason: Rationale for suppression
            decision: Triage decision (irrelevant/mitigated)
        """
        # Parse ARN to extract details
        # Format: arn:aws:inspector2:region:account:finding/finding-id
        parts = finding_arn.split(':')
        region = parts[3]
        account_id = parts[4]

        # Create suppression rule
        self.inspector.create_suppression(
            description=f"[Castalia] {decision.upper()}: {reason}",
            reason=reason,
            resourceType='AWS_EC2_INSTANCE',  # TODO: Extract from finding
            # Use filters to target specific CVE/package combinations
            filterCriteria={
                'findingArn': [
                    {
                        'comparison': 'EQUALS',
                        'value': finding_arn
                    }
                ]
            }
        )

        logger.info(f"Created suppression rule for {finding_arn}")

    def update_finding_status(self, finding_id: str, status: str):
        """
        Update finding status in local database.

        Args:
            finding_id: Finding ARN
            status: New status (e.g., 'SUPPRESSED', 'ACTIVE')
        """
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()

        c.execute(
            'UPDATE findings SET status = ? WHERE id = ?',
            (status, finding_id)
        )

        conn.commit()
        conn.close()

    def sync_all(self, days_back=30):
        """
        Complete sync: pull findings, import to DB, push suppression rules.

        Args:
            days_back: How many days of findings to sync
        """
        logger.info("Starting full sync with AWS Inspector...")

        # Step 1: Pull findings
        findings = self.pull_findings(days_back=days_back)

        # Step 2: Import to database
        self.import_to_database(findings)

        # Step 3: Push suppression rules for triaged findings
        self.push_triage_decisions()

        logger.info("Sync complete!")


def main():
    """CLI for syncing with Inspector."""
    import argparse

    parser = argparse.ArgumentParser(description='Sync findings with AWS Inspector')
    parser.add_argument('--pull', action='store_true', help='Pull findings from Inspector')
    parser.add_argument('--push', action='store_true', help='Push suppression rules to Inspector')
    parser.add_argument('--sync', action='store_true', help='Full sync (pull + push)')
    parser.add_argument('--days', type=int, default=30, help='Days of findings to pull')

    args = parser.parse_args()

    syncer = InspectorSync()

    if args.sync:
        syncer.sync_all(days_back=args.days)
    elif args.pull:
        findings = syncer.pull_findings(days_back=args.days)
        syncer.import_to_database(findings)
    elif args.push:
        syncer.push_triage_decisions()
    else:
        print("Specify --pull, --push, or --sync")


if __name__ == '__main__':
    main()
