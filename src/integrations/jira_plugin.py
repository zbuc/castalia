"""
Jira ticketing system integration plugin.

Supports OAuth 2.0 authentication and ticket creation/management.
"""

import os
import json
from typing import Dict, List, Optional, Any
from jira import JIRA
from jira.exceptions import JIRAError
from authlib.integrations.requests_client import OAuth2Session

from .base import (
    TicketingPlugin,
    TicketData,
    TicketResult,
    TicketCreationMode
)


class JiraPlugin(TicketingPlugin):
    """Jira integration using OAuth 2.0."""

    def __init__(self, config: Dict[str, Any], logger_callback=None):
        """
        Initialize Jira plugin.

        Required config keys:
            - jira_url: Base URL of Jira instance
            - oauth_client_id: OAuth 2.0 client ID
            - oauth_client_secret: OAuth 2.0 client secret
            - project_key: Jira project key for ticket creation
            - issue_type: Issue type (e.g., "Task", "Bug")
        """
        super().__init__(config, logger_callback)
        self.jira_url = config.get('jira_url')
        self.project_key = config.get('project_key')
        self.issue_type = config.get('issue_type', 'Task')

        self._jira_client = None
        self._oauth_session = None
        self._access_token = config.get('access_token')

    @property
    def jira_client(self):
        """Lazy initialization of JIRA client."""
        if self._jira_client is None and self._access_token:
            self.log(f"Connecting to Jira at {self.jira_url}", "info")
            try:
                self._jira_client = JIRA(
                    server=self.jira_url,
                    token_auth=self._access_token
                )
                self.log("Successfully connected to Jira", "info")
            except JIRAError as e:
                self.log(f"Failed to connect to Jira: {e}", "error")
                raise
        return self._jira_client

    def test_connection(self) -> bool:
        """Test connection to Jira."""
        try:
            self.log("Testing Jira connection...", "info")
            # Try to get server info
            self.jira_client.server_info()
            self.log("Jira connection successful", "info")
            return True
        except Exception as e:
            self.log(f"Jira connection test failed: {e}", "error")
            return False

    def create_ticket(self, ticket_data: TicketData) -> TicketResult:
        """Create a single Jira ticket."""
        try:
            self.log(f"Creating Jira ticket for {ticket_data.cve_id} on {ticket_data.resource_id}", "info")

            # Check for duplicates
            duplicate = self.check_duplicate_ticket(ticket_data)
            if duplicate:
                self.log(f"Warning: Similar ticket already exists: {duplicate['key']}", "warning")
                # Continue anyway, but log the warning

            # Format ticket summary
            summary = self._format_summary(ticket_data)

            # Format ticket description
            description = self._format_description(ticket_data)

            # Create the issue
            issue_dict = {
                'project': {'key': self.project_key},
                'summary': summary,
                'description': description,
                'issuetype': {'name': self.issue_type},
                'labels': [
                    'castalia',
                    'vulnerability',
                    ticket_data.severity.lower(),
                    ticket_data.cve_id.replace('-', '_')
                ]
            }

            self.log(f"Creating issue with summary: {summary}", "debug")
            issue = self.jira_client.create_issue(fields=issue_dict)

            ticket_url = f"{self.jira_url}/browse/{issue.key}"
            self.log(f"Successfully created ticket: {issue.key}", "info")

            return TicketResult(
                success=True,
                ticket_id=issue.key,
                ticket_url=ticket_url,
                finding_id=ticket_data.finding_id
            )

        except JIRAError as e:
            error_msg = f"Failed to create Jira ticket: {e.text if hasattr(e, 'text') else str(e)}"
            self.log(error_msg, "error")
            return TicketResult(
                success=False,
                ticket_id=None,
                ticket_url=None,
                error=error_msg,
                finding_id=ticket_data.finding_id
            )
        except Exception as e:
            error_msg = f"Unexpected error creating ticket: {str(e)}"
            self.log(error_msg, "error")
            return TicketResult(
                success=False,
                ticket_id=None,
                ticket_url=None,
                error=error_msg,
                finding_id=ticket_data.finding_id
            )

    def bulk_create_tickets(
        self,
        tickets_data: List[TicketData],
        mode: TicketCreationMode,
        bulk_title: Optional[str] = None,
        bulk_description: Optional[str] = None
    ) -> List[TicketResult]:
        """Create tickets in bulk."""
        results = []

        if mode == TicketCreationMode.SINGLE_BULK:
            self.log(f"Creating single bulk ticket for {len(tickets_data)} findings", "info")
            result = self._create_bulk_ticket(tickets_data, bulk_title, bulk_description)
            # Return same result for all findings
            for ticket_data in tickets_data:
                results.append(TicketResult(
                    success=result.success,
                    ticket_id=result.ticket_id,
                    ticket_url=result.ticket_url,
                    error=result.error,
                    finding_id=ticket_data.finding_id
                ))

        elif mode == TicketCreationMode.INDIVIDUAL:
            self.log(f"Creating {len(tickets_data)} individual tickets", "info")
            for i, ticket_data in enumerate(tickets_data, 1):
                self.log(f"Creating ticket {i}/{len(tickets_data)}", "info")
                result = self.create_ticket(ticket_data)
                results.append(result)

        success_count = sum(1 for r in results if r.success)
        self.log(f"Bulk creation complete: {success_count}/{len(results)} successful", "info")

        return results

    def _create_bulk_ticket(
        self,
        tickets_data: List[TicketData],
        bulk_title: Optional[str],
        bulk_description: Optional[str]
    ) -> TicketResult:
        """Create a single ticket for multiple findings."""
        try:
            # Use provided title or generate one
            if bulk_title:
                summary = bulk_title
            else:
                # Group by CVE if all same, otherwise generic
                cves = list(set(t.cve_id for t in tickets_data))
                if len(cves) == 1:
                    summary = f"Remediate {cves[0]} across {len(tickets_data)} resources"
                else:
                    summary = f"Remediate {len(cves)} vulnerabilities across {len(tickets_data)} resources"

            # Build description with all findings
            description = self._format_bulk_description(tickets_data, bulk_description)

            # Create the issue
            issue_dict = {
                'project': {'key': self.project_key},
                'summary': summary,
                'description': description,
                'issuetype': {'name': self.issue_type},
                'labels': [
                    'castalia',
                    'vulnerability',
                    'bulk_remediation'
                ]
            }

            self.log(f"Creating bulk issue with summary: {summary}", "debug")
            issue = self.jira_client.create_issue(fields=issue_dict)

            ticket_url = f"{self.jira_url}/browse/{issue.key}"
            self.log(f"Successfully created bulk ticket: {issue.key}", "info")

            return TicketResult(
                success=True,
                ticket_id=issue.key,
                ticket_url=ticket_url
            )

        except Exception as e:
            error_msg = f"Failed to create bulk ticket: {str(e)}"
            self.log(error_msg, "error")
            return TicketResult(
                success=False,
                ticket_id=None,
                ticket_url=None,
                error=error_msg
            )

    def get_ticket_status(self, ticket_id: str) -> Optional[Dict[str, Any]]:
        """Get ticket status from Jira."""
        try:
            self.log(f"Fetching status for ticket {ticket_id}", "debug")
            issue = self.jira_client.issue(ticket_id)

            return {
                'id': issue.key,
                'status': issue.fields.status.name,
                'summary': issue.fields.summary,
                'url': f"{self.jira_url}/browse/{issue.key}",
                'created': str(issue.fields.created),
                'updated': str(issue.fields.updated)
            }
        except JIRAError as e:
            self.log(f"Failed to get ticket status: {e}", "error")
            return None

    def get_ticket_details(self, ticket_id: str) -> Optional[Dict[str, Any]]:
        """Get full ticket details from Jira including description."""
        try:
            self.log(f"Fetching details for ticket {ticket_id}", "debug")
            issue = self.jira_client.issue(ticket_id)

            status_name = issue.fields.status.name.lower()
            is_closed = status_name in ['done', 'closed', 'resolved', 'cancelled']

            return {
                'id': issue.key,
                'status': issue.fields.status.name,
                'summary': issue.fields.summary,
                'description': issue.fields.description or '',
                'url': f"{self.jira_url}/browse/{issue.key}",
                'created': str(issue.fields.created),
                'updated': str(issue.fields.updated),
                'is_closed': is_closed
            }
        except JIRAError as e:
            self.log(f"Failed to get ticket details: {e}", "error")
            return None

    def append_findings_to_ticket(
        self,
        ticket_id: str,
        findings_data: List[TicketData]
    ) -> bool:
        """Append new findings to an existing Jira ticket."""
        try:
            self.log(f"Appending {len(findings_data)} finding(s) to ticket {ticket_id}", "info")

            # Get current ticket
            issue = self.jira_client.issue(ticket_id)
            current_description = issue.fields.description or ''

            # Build appended findings section
            append_parts = [
                '',
                '',
                f'h2. Additional Findings Added ({len(findings_data)} finding{"s" if len(findings_data) > 1 else ""})',
                ''
            ]

            # Group by CVE
            cve_groups = {}
            for finding in findings_data:
                if finding.cve_id not in cve_groups:
                    cve_groups[finding.cve_id] = []
                cve_groups[finding.cve_id].append(finding)

            for cve_id, findings in cve_groups.items():
                append_parts.extend([
                    f'h3. {cve_id} ({len(findings)} resource{"s" if len(findings) > 1 else ""})',
                    f'*Package:* {findings[0].package_name} {findings[0].package_version}',
                    f'*Severity:* {findings[0].severity}',
                    '',
                    '*Affected Resources:*'
                ])

                for finding in findings[:20]:  # Limit to 20 per CVE
                    append_parts.append(f'* {finding.resource_id}')
                    if finding.file_path:
                        append_parts.append(f'  - File: {{{{monospace}}}}{finding.file_path}{{{{monospace}}}}')

                if len(findings) > 20:
                    append_parts.append(f'* _...and {len(findings) - 20} more_')

                append_parts.append('')

            # Add timestamp and attribution
            from datetime import datetime
            timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            append_parts.extend([
                '',
                f'_Added via Castalia on {timestamp}_'
            ])

            # Combine with existing description
            new_description = current_description + '\n'.join(append_parts)

            # Update the ticket
            issue.update(fields={'description': new_description})

            self.log(f"Successfully appended findings to ticket {ticket_id}", "info")
            return True

        except JIRAError as e:
            self.log(f"Failed to append findings to ticket: {e}", "error")
            return False
        except Exception as e:
            self.log(f"Unexpected error appending findings: {str(e)}", "error")
            return False

    def update_ticket(self, ticket_id: str, updates: Dict[str, Any]) -> bool:
        """Update a Jira ticket."""
        try:
            self.log(f"Updating ticket {ticket_id}", "info")
            issue = self.jira_client.issue(ticket_id)
            issue.update(fields=updates)
            self.log(f"Successfully updated ticket {ticket_id}", "info")
            return True
        except JIRAError as e:
            self.log(f"Failed to update ticket: {e}", "error")
            return False

    def check_duplicate_ticket(self, ticket_data: TicketData) -> Optional[Dict[str, Any]]:
        """Check for duplicate tickets in Jira."""
        try:
            # Search for tickets with same CVE and resource
            jql = f'project = {self.project_key} AND labels = "{ticket_data.cve_id.replace("-", "_")}" AND status != Done AND status != Closed'

            self.log(f"Checking for duplicates with JQL: {jql}", "debug")
            issues = self.jira_client.search_issues(jql, maxResults=5)

            if issues:
                # Check if any match the specific resource
                for issue in issues:
                    if ticket_data.resource_id in issue.fields.description:
                        return {
                            'key': issue.key,
                            'summary': issue.fields.summary,
                            'url': f"{self.jira_url}/browse/{issue.key}"
                        }

            return None

        except Exception as e:
            self.log(f"Error checking for duplicates: {e}", "warning")
            return None

    def get_auth_url(self) -> Optional[str]:
        """Get OAuth 2.0 authorization URL."""
        try:
            # OAuth 2.0 endpoints for Atlassian
            authorization_endpoint = "https://auth.atlassian.com/authorize"

            oauth = OAuth2Session(
                self.config['oauth_client_id'],
                self.config['oauth_client_secret'],
                redirect_uri=self.config.get('redirect_uri', 'http://localhost:6500/jira_oauth_callback'),
                scope='read:jira-work write:jira-work'
            )

            authorization_url, state = oauth.create_authorization_url(authorization_endpoint)

            # Store state for verification
            self.config['oauth_state'] = state

            return authorization_url

        except Exception as e:
            self.log(f"Error generating auth URL: {e}", "error")
            return None

    def handle_auth_callback(self, callback_data: Dict[str, Any]) -> bool:
        """Handle OAuth 2.0 callback."""
        try:
            token_endpoint = "https://auth.atlassian.com/oauth/token"

            oauth = OAuth2Session(
                self.config['oauth_client_id'],
                self.config['oauth_client_secret'],
                redirect_uri=self.config.get('redirect_uri', 'http://localhost:6500/jira_oauth_callback')
            )

            # Exchange code for token
            token = oauth.fetch_token(
                token_endpoint,
                authorization_response=callback_data.get('authorization_response'),
                code=callback_data.get('code')
            )

            # Store access token
            self._access_token = token['access_token']
            self.config['access_token'] = token['access_token']

            # Save to environment or config file
            self._save_token(token)

            self.log("OAuth authentication successful", "info")
            return True

        except Exception as e:
            self.log(f"OAuth callback failed: {e}", "error")
            return False

    def _save_token(self, token: Dict[str, Any]):
        """Save OAuth token to config file."""
        config_path = os.path.expanduser('~/.castalia/jira_config.json')
        os.makedirs(os.path.dirname(config_path), exist_ok=True)

        with open(config_path, 'w') as f:
            json.dump(token, f, indent=2)

        self.log(f"Token saved to {config_path}", "debug")

    def _format_summary(self, ticket_data: TicketData) -> str:
        """Format ticket summary."""
        return f"{ticket_data.cve_id}: {ticket_data.package_name} vulnerability in {ticket_data.resource_type}"

    def _format_description(self, ticket_data: TicketData) -> str:
        """Format ticket description with all details."""
        description_parts = [
            "h2. AWS Inspector Finding",
            f"*Inspector ARN:* [{ticket_data.inspector_arn}|https://console.aws.amazon.com/inspector/v2/home#/findings?search={ticket_data.cve_id}]",
            "",
            "h3. Vulnerability Details",
            f"*CVE:* {ticket_data.cve_id}",
            f"*Package:* {ticket_data.package_name} {ticket_data.package_version}",
            f"*Severity:* {ticket_data.severity}",
            f"*Inspector Score:* {ticket_data.inspector_score}",
            "",
            "h3. Affected Resource",
            f"*Type:* {ticket_data.resource_type}",
            f"*ID:* {ticket_data.resource_id}",
        ]

        if ticket_data.file_path:
            description_parts.append(f"*File Path:* {{{{monospace}}}}{ticket_data.file_path}{{{{monospace}}}}")

        if ticket_data.source_lambda_layer_arn:
            description_parts.extend([
                "",
                "h3. Lambda Layer",
                f"*Layer ARN:* {{{{monospace}}}}{ticket_data.source_lambda_layer_arn}{{{{monospace}}}}"
            ])

        description_parts.extend([
            "",
            "h3. Remediation Steps",
            ticket_data.remediation_steps,
            "",
            f"_Ticket created by {ticket_data.analyst_name} via Castalia_"
        ])

        return "\n".join(description_parts)

    def _format_bulk_description(
        self,
        tickets_data: List[TicketData],
        bulk_description: Optional[str]
    ) -> str:
        """Format description for bulk ticket."""
        description_parts = [
            "h2. Bulk Vulnerability Remediation",
            f"This ticket covers {len(tickets_data)} findings that require remediation.",
            ""
        ]

        if bulk_description:
            description_parts.extend([
                "h3. Overview",
                bulk_description,
                ""
            ])

        # Group by CVE
        cve_groups = {}
        for ticket_data in tickets_data:
            if ticket_data.cve_id not in cve_groups:
                cve_groups[ticket_data.cve_id] = []
            cve_groups[ticket_data.cve_id].append(ticket_data)

        description_parts.append("h3. Affected Findings")

        for cve_id, findings in cve_groups.items():
            description_parts.extend([
                "",
                f"h4. {cve_id} ({len(findings)} resources)",
                f"*Package:* {findings[0].package_name} {findings[0].package_version}",
                f"*Severity:* {findings[0].severity}",
                "",
                "*Affected Resources:*"
            ])

            for finding in findings[:10]:  # Limit to first 10 per CVE
                description_parts.append(f"* {finding.resource_id}")

            if len(findings) > 10:
                description_parts.append(f"* _...and {len(findings) - 10} more_")

        # Add first remediation steps as template
        if tickets_data:
            description_parts.extend([
                "",
                "h3. Remediation Steps",
                tickets_data[0].remediation_steps,
                "",
                "_Ticket created via Castalia bulk operation_"
            ])

        return "\n".join(description_parts)
