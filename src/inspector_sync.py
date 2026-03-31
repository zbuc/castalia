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
        Normalize Inspector finding to our internal format with rich context.

        Args:
            raw_finding: Raw finding from Inspector API

        Returns:
            Normalized finding dict with enriched context fields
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

        # Extract resource details (first resource)
        resource = resources[0] if resources else {}

        return {
            'id': raw_finding['findingArn'],
            'aws_account_id': raw_finding.get('awsAccountId'),
            'package_name': vulnerable_pkg.get('name', 'Unknown'),
            'package_version': vulnerable_pkg.get('version', 'Unknown'),
            'cve_id': package_vuln.get('vulnerabilityId', ''),
            'severity': raw_finding.get('severity', 'UNKNOWN'),
            'resource_type': resource.get('type', 'Unknown'),
            'resource_id': resource.get('id', ''),
            'vulnerability_type': raw_finding.get('type', 'PACKAGE_VULNERABILITY'),
            'fixed_version': vulnerable_pkg.get('fixedInVersion', ''),
            'file_path': vulnerable_pkg.get('filePath', ''),
            'source_lambda_layer_arn': vulnerable_pkg.get('sourceLambdaLayerArn', ''),
            'lambda_layers': json.dumps(lambda_layers),
            'inspector_score': raw_finding.get('inspectorScore', 0.0),
            'status': raw_finding.get('status', 'ACTIVE'),
            'first_observed': raw_finding.get('firstObservedAt'),
            'last_observed': raw_finding.get('lastObservedAt'),

            # Rich context fields for pre-triage
            'description': raw_finding.get('description', ''),
            'cvss_adjustments': self._extract_cvss_adjustments(raw_finding),
            'package_remediation': vulnerable_pkg.get('remediation', ''),
            'resource_tags': json.dumps(resource.get('tags', {})),
            'vpc_id': self._extract_vpc_id(resource),
            'subnet_id': self._extract_subnet_id(resource),
            'has_public_ip': self._has_public_ip(resource),
            'iam_role': self._extract_iam_role(resource),
            'platform': self._extract_platform(resource),
            'image_id': self._extract_image_id(resource),
            # Generic fields - tags are NOT extracted into individual columns
            'resource_name': self._extract_resource_name(resource),
            'repository_name': self._extract_repository_name(resource),
            'image_tags': self._extract_image_tags(resource),

            'raw_finding': json.dumps(raw_finding)
        }

    def _extract_cvss_adjustments(self, raw_finding: Dict) -> str:
        """Extract CVSS adjustments as JSON string."""
        adjustments = (raw_finding.get('inspectorScoreDetails', {})
                                  .get('adjustedCvss', {})
                                  .get('adjustments', []))
        return json.dumps(adjustments)

    def _extract_vpc_id(self, resource: Dict) -> str:
        """Extract VPC ID from resource details."""
        details = resource.get('details', {})
        # Check different resource types
        for resource_type in ['awsEc2Instance', 'awsEcsTask', 'awsLambdaFunction']:
            resource_details = details.get(resource_type, {})
            if 'vpcId' in resource_details:
                return resource_details['vpcId']
        return ''

    def _extract_subnet_id(self, resource: Dict) -> str:
        """Extract Subnet ID from resource details."""
        details = resource.get('details', {})
        for resource_type in ['awsEc2Instance', 'awsEcsTask', 'awsLambdaFunction']:
            resource_details = details.get(resource_type, {})
            if 'subnetId' in resource_details:
                return resource_details['subnetId']
        return ''

    def _has_public_ip(self, resource: Dict) -> bool:
        """Check if resource has public IP addresses."""
        details = resource.get('details', {})

        # Check EC2 instance
        ec2 = details.get('awsEc2Instance', {})
        ipv4_addresses = ec2.get('ipV4Addresses', [])

        for ip in ipv4_addresses:
            # Check if IP is not in private ranges
            if not (ip.startswith('10.') or
                    ip.startswith('172.16.') or
                    ip.startswith('172.17.') or
                    ip.startswith('172.18.') or
                    ip.startswith('172.19.') or
                    ip.startswith('172.20.') or
                    ip.startswith('172.21.') or
                    ip.startswith('172.22.') or
                    ip.startswith('172.23.') or
                    ip.startswith('172.24.') or
                    ip.startswith('172.25.') or
                    ip.startswith('172.26.') or
                    ip.startswith('172.27.') or
                    ip.startswith('172.28.') or
                    ip.startswith('172.29.') or
                    ip.startswith('172.30.') or
                    ip.startswith('172.31.') or
                    ip.startswith('192.168.')):
                return True

        return False

    def _extract_iam_role(self, resource: Dict) -> str:
        """Extract IAM role/instance profile from resource."""
        details = resource.get('details', {})

        # EC2 instance profile
        ec2 = details.get('awsEc2Instance', {})
        if 'iamInstanceProfileArn' in ec2:
            return ec2['iamInstanceProfileArn']

        # ECS task role
        ecs = details.get('awsEcsTask', {})
        if 'taskRoleArn' in ecs:
            return ecs['taskRoleArn']

        # Lambda execution role
        lambda_fn = details.get('awsLambdaFunction', {})
        if 'executionRoleArn' in lambda_fn:
            return lambda_fn['executionRoleArn']

        return ''

    def _extract_platform(self, resource: Dict) -> str:
        """Extract platform/OS information."""
        details = resource.get('details', {})

        # EC2 platform
        ec2 = details.get('awsEc2Instance', {})
        if 'platform' in ec2:
            return ec2['platform']

        # Lambda runtime
        lambda_fn = details.get('awsLambdaFunction', {})
        if 'runtime' in lambda_fn:
            return lambda_fn['runtime']

        # ECR image OS
        ecr = details.get('awsEcrContainerImage', {})
        if 'platform' in ecr:
            return ecr['platform']

        return ''

    def _extract_image_id(self, resource: Dict) -> str:
        """Extract AMI ID or container image ID."""
        details = resource.get('details', {})

        # EC2 AMI
        ec2 = details.get('awsEc2Instance', {})
        if 'imageId' in ec2:
            return ec2['imageId']

        # ECR image
        ecr = details.get('awsEcrContainerImage', {})
        if 'imageHash' in ecr:
            return ecr['imageHash']

        return ''

    def _extract_resource_name(self, resource: Dict) -> str:
        """Extract human-readable resource name."""
        # Try resource tags first (EC2 instances, etc.)
        tags = resource.get('tags', {})
        if 'Name' in tags:
            return tags['Name']

        # For Lambda functions, extract function name
        details = resource.get('details', {})
        lambda_fn = details.get('awsLambdaFunction', {})
        if 'functionName' in lambda_fn:
            return lambda_fn['functionName']

        # For ECR images, use repository name
        ecr = details.get('awsEcrContainerImage', {})
        if 'repositoryName' in ecr:
            return ecr['repositoryName']

        return ''

    def _extract_repository_name(self, resource: Dict) -> str:
        """Extract ECR repository name if applicable."""
        details = resource.get('details', {})
        ecr = details.get('awsEcrContainerImage', {})
        return ecr.get('repositoryName', '')

    def _extract_image_tags(self, resource: Dict) -> str:
        """Extract ECR image tags as JSON string."""
        details = resource.get('details', {})
        ecr = details.get('awsEcrContainerImage', {})
        image_tags = ecr.get('imageTags', [])
        return json.dumps(image_tags)

    def import_to_database(self, findings: List[Dict]):
        """
        Import findings into SQLite database.

        Args:
            findings: List of normalized finding dicts
        """
        logger.info(f"Importing {len(findings)} findings to database...")

        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()

        imported = 0
        updated = 0
        archived = 0
        unarchived = 0

        for finding in findings:
            # Check if finding already exists and get current status
            c.execute('SELECT id, status, archived FROM findings WHERE id = ?', (finding['id'],))
            existing = c.fetchone()

            if existing:
                old_status = existing['status']
                new_status = finding['status']
                was_archived = existing['archived']

                # Detect status change
                if old_status != new_status:
                    logger.info(f"Status change detected for {finding['id']}: {old_status} -> {new_status}")

                    # Check if finding has been triaged
                    c.execute('SELECT finding_id FROM triage_decisions WHERE finding_id = ?', (finding['id'],))
                    has_triage = c.fetchone() is not None

                    # Auto-archive if ACTIVE -> CLOSED without triage
                    should_archive = (old_status == 'ACTIVE' and new_status == 'CLOSED' and not has_triage)

                    # Unarchive if CLOSED -> ACTIVE (finding reopened)
                    should_unarchive = (old_status == 'CLOSED' and new_status == 'ACTIVE' and was_archived)

                    if should_archive:
                        c.execute('''
                            UPDATE findings
                            SET severity = ?, inspector_score = ?, status = ?,
                                archived = 1, archived_at = CURRENT_TIMESTAMP,
                                previous_status = ?, status_updated_at = CURRENT_TIMESTAMP
                            WHERE id = ?
                        ''', (
                            finding['severity'],
                            finding['inspector_score'],
                            new_status,
                            old_status,
                            finding['id']
                        ))

                        # Record status change in history
                        c.execute('''
                            INSERT INTO finding_status_history (finding_id, old_status, new_status, changed_by, notes)
                            VALUES (?, ?, ?, ?, ?)
                        ''', (
                            finding['id'],
                            old_status,
                            new_status,
                            'inspector_sync',
                            'Auto-archived: Finding closed by AWS Inspector without manual triage'
                        ))

                        archived += 1
                        logger.info(f"Auto-archived {finding['id']} (closed without triage)")

                    elif should_unarchive:
                        c.execute('''
                            UPDATE findings
                            SET severity = ?, inspector_score = ?, status = ?,
                                archived = 0, archived_at = NULL,
                                previous_status = ?, status_updated_at = CURRENT_TIMESTAMP
                            WHERE id = ?
                        ''', (
                            finding['severity'],
                            finding['inspector_score'],
                            new_status,
                            old_status,
                            finding['id']
                        ))

                        # Record status change in history
                        c.execute('''
                            INSERT INTO finding_status_history (finding_id, old_status, new_status, changed_by, notes)
                            VALUES (?, ?, ?, ?, ?)
                        ''', (
                            finding['id'],
                            old_status,
                            new_status,
                            'inspector_sync',
                            'Unarchived: Finding reopened by AWS Inspector'
                        ))

                        unarchived += 1
                        logger.info(f"Unarchived {finding['id']} (reopened by Inspector)")

                    else:
                        # Normal status update
                        c.execute('''
                            UPDATE findings
                            SET severity = ?, inspector_score = ?, status = ?,
                                previous_status = ?, status_updated_at = CURRENT_TIMESTAMP
                            WHERE id = ?
                        ''', (
                            finding['severity'],
                            finding['inspector_score'],
                            new_status,
                            old_status,
                            finding['id']
                        ))

                        # Record status change in history
                        c.execute('''
                            INSERT INTO finding_status_history (finding_id, old_status, new_status, changed_by, notes)
                            VALUES (?, ?, ?, ?, ?)
                        ''', (
                            finding['id'],
                            old_status,
                            new_status,
                            'inspector_sync',
                            f'Status updated during sync'
                        ))

                else:
                    # No status change, just update other fields
                    c.execute('''
                        UPDATE findings
                        SET severity = ?, inspector_score = ?
                        WHERE id = ?
                    ''', (
                        finding['severity'],
                        finding['inspector_score'],
                        finding['id']
                    ))

                updated += 1
            else:
                # Insert new finding with all fields including rich context
                c.execute('''
                    INSERT INTO findings (
                        id, package_name, package_version, cve_id, severity,
                        resource_type, resource_id, vulnerability_type,
                        fixed_version, file_path, source_lambda_layer_arn, lambda_layers, inspector_score,
                        description, cvss_adjustments, package_remediation, resource_tags,
                        vpc_id, subnet_id, has_public_ip, iam_role, platform, image_id,
                        compliance_environment, service_identifier, resource_name, repository_name, image_tags, raw_finding
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    finding['inspector_score'],
                    finding.get('description', ''),
                    finding.get('cvss_adjustments', '[]'),
                    finding.get('package_remediation', ''),
                    finding.get('resource_tags', '{}'),
                    finding.get('vpc_id', ''),
                    finding.get('subnet_id', ''),
                    finding.get('has_public_ip', False),
                    finding.get('iam_role', ''),
                    finding.get('platform', ''),
                    finding.get('image_id', ''),
                    finding.get('compliance_environment', ''),
                    finding.get('service_identifier', ''),
                    finding.get('resource_name', ''),
                    finding.get('repository_name', ''),
                    finding.get('image_tags', '[]'),
                    finding.get('raw_finding', '{}')
                ))
                imported += 1

        conn.commit()
        conn.close()

        logger.info(f"Imported {imported} new findings, updated {updated} existing")
        if archived > 0:
            logger.info(f"Auto-archived {archived} findings (closed without triage)")
        if unarchived > 0:
            logger.info(f"Unarchived {unarchived} findings (reopened by Inspector)")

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
