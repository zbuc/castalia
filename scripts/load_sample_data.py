#!/usr/bin/env python3
"""
Load sample Inspector findings into the database for local development.

This script reads sample_inspector_findings.json and imports it into the
database, simulating what the Inspector sync would do in production.
"""

import json
import sqlite3
import sys
from pathlib import Path

# Add parent directory to path so we can import src modules
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.inspector_sync import InspectorSync


def init_database_schema(db_path):
    """Initialize the database schema (same as web/triage_ui.py init_db())."""
    import os

    # Ensure directory exists
    os.makedirs(os.path.dirname(db_path), exist_ok=True)

    conn = sqlite3.connect(db_path)
    c = conn.cursor()

    # Store all findings
    c.execute('''
        CREATE TABLE IF NOT EXISTS findings (
            id TEXT PRIMARY KEY,
            package_name TEXT,
            package_version TEXT,
            cve_id TEXT,
            severity TEXT,
            resource_type TEXT,
            resource_id TEXT,
            vulnerability_type TEXT,
            fixed_version TEXT,
            inspector_score REAL,
            file_path TEXT,
            source_lambda_layer_arn TEXT,
            lambda_layers TEXT,
            rule_decision TEXT,
            rule_confidence REAL,
            rule_rationale TEXT,
            status TEXT DEFAULT 'pending',
            imported_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Store analyst decisions
    c.execute('''
        CREATE TABLE IF NOT EXISTS triage_decisions (
            finding_id TEXT PRIMARY KEY,
            decision TEXT NOT NULL,
            rationale TEXT NOT NULL,
            confidence REAL,
            analyst_name TEXT,
            time_spent_seconds INTEGER,
            decided_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (finding_id) REFERENCES findings(id)
        )
    ''')

    # Track common rationale patterns for templates
    c.execute('''
        CREATE TABLE IF NOT EXISTS rationale_templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pattern TEXT UNIQUE,
            template TEXT,
            use_count INTEGER DEFAULT 0
        )
    ''')

    # Track ticket integrations (which findings have tickets)
    c.execute('''
        CREATE TABLE IF NOT EXISTS ticket_integrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            finding_id TEXT NOT NULL,
            plugin_name TEXT NOT NULL,
            ticket_id TEXT NOT NULL,
            ticket_url TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            created_by TEXT,
            is_bulk_ticket BOOLEAN DEFAULT 0,
            FOREIGN KEY (finding_id) REFERENCES findings(id)
        )
    ''')

    # Log all ticket operations for debugging
    c.execute('''
        CREATE TABLE IF NOT EXISTS ticket_operations_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            operation_type TEXT NOT NULL,
            plugin_name TEXT,
            message TEXT NOT NULL,
            level TEXT DEFAULT 'info',
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            details TEXT
        )
    ''')

    conn.commit()
    conn.close()


def load_sample_data(
    json_path="data/sample_inspector_findings.json", db_path="output/triage.db"
):
    """Load sample Inspector findings from JSON file."""

    print(f"📥 Loading sample data from {json_path}...")

    # Read sample data
    try:
        with open(json_path, "r") as f:
            raw_findings = json.load(f)
            raw_findings = raw_findings.get("findings", [])
    except FileNotFoundError:
        print(f"❌ Sample data file not found: {json_path}")
        print("   Run this from the project root directory")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"❌ Invalid JSON in {json_path}: {e}")
        sys.exit(1)

    print(f"   Found {len(raw_findings)} sample findings")

    # Initialize database schema first
    print(f"🔨 Initializing database schema...")
    init_database_schema(db_path)

    # Initialize sync helper (for normalization) - disable AWS for local testing
    syncer = InspectorSync(db_path=db_path, use_aws=False)

    # Normalize findings
    normalized_findings = []
    for raw in raw_findings:
        try:
            normalized = syncer._normalize_finding(raw)
            normalized_findings.append(normalized)
        except Exception as e:
            print(f"⚠️  Skipping malformed finding: {e}")
            continue

    # Import to database
    print(f"📝 Importing {len(normalized_findings)} findings to database...")
    syncer.import_to_database(normalized_findings)

    # Print summary
    print_summary(db_path)

    print("✅ Sample data loaded successfully!")
    print(f"   Access the UI at http://localhost:6500")


def print_summary(db_path):
    """Print database summary."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()

    # Total findings
    c.execute("SELECT COUNT(*) FROM findings")
    total = c.fetchone()[0]

    # By severity
    c.execute("""
        SELECT severity, COUNT(*) as count
        FROM findings
        GROUP BY severity
        ORDER BY
            CASE severity
                WHEN 'CRITICAL' THEN 1
                WHEN 'HIGH' THEN 2
                WHEN 'MEDIUM' THEN 3
                WHEN 'LOW' THEN 4
                ELSE 5
            END
    """)
    by_severity = c.fetchall()

    # By resource type
    c.execute("""
        SELECT resource_type, COUNT(*) as count
        FROM findings
        GROUP BY resource_type
        ORDER BY count DESC
    """)
    by_resource = c.fetchall()

    # Triaged count
    c.execute("SELECT COUNT(*) FROM triage_decisions")
    triaged = c.fetchone()[0]

    conn.close()

    print("\n📊 Database Summary:")
    print(f"   Total findings: {total}")
    print(f"   Triaged: {triaged}")
    print(f"   Pending: {total - triaged}")
    print()
    print("   By Severity:")
    for severity, count in by_severity:
        print(f"     {severity}: {count}")
    print()
    print("   By Resource Type:")
    for resource_type, count in by_resource:
        print(f"     {resource_type}: {count}")
    print()


def create_additional_samples():
    """
    Create additional sample findings for testing different scenarios.

    Returns a list of sample findings with various patterns for testing:
    - Different CVEs on same package
    - Same CVE on different resources
    - Dev dependencies
    - Already patched versions
    - Lambda-specific vulnerabilities
    """
    return [
        # Pattern: Same CVE appears multiple times (good for bulk operations)
        {
            "findingArn": "arn:aws:inspector2:us-east-1:123456789012:finding/bulk-test-1",
            "awsAccountId": "123456789012",
            "type": "PACKAGE_VULNERABILITY",
            "severity": "LOW",
            "status": "ACTIVE",
            "firstObservedAt": "2024-01-20T10:00:00Z",
            "lastObservedAt": "2024-01-20T10:00:00Z",
            "inspectorScore": 3.5,
            "resources": [
                {
                    "id": "arn:aws:lambda:us-east-1:123456789012:function:test1",
                    "type": "AWS_LAMBDA_FUNCTION",
                }
            ],
            "packageVulnerabilityDetails": {
                "vulnerabilityId": "CVE-2020-11111",
                "vulnerablePackages": [
                    {
                        "name": "test-package",
                        "version": "1.0.0",
                        "architecture": "noarch",
                        "fixedInVersion": "1.1.0",
                    }
                ],
            },
        },
        {
            "findingArn": "arn:aws:inspector2:us-east-1:123456789012:finding/bulk-test-2",
            "awsAccountId": "123456789012",
            "type": "PACKAGE_VULNERABILITY",
            "severity": "LOW",
            "status": "ACTIVE",
            "firstObservedAt": "2024-01-20T10:00:00Z",
            "lastObservedAt": "2024-01-20T10:00:00Z",
            "inspectorScore": 3.5,
            "resources": [
                {
                    "id": "arn:aws:lambda:us-east-1:123456789012:function:test2",
                    "type": "AWS_LAMBDA_FUNCTION",
                }
            ],
            "packageVulnerabilityDetails": {
                "vulnerabilityId": "CVE-2020-11111",  # Same CVE
                "vulnerablePackages": [
                    {
                        "name": "test-package",
                        "version": "1.0.0",
                        "architecture": "noarch",
                        "fixedInVersion": "1.1.0",
                    }
                ],
            },
        },
        {
            "findingArn": "arn:aws:inspector2:us-east-1:123456789012:finding/bulk-test-3",
            "awsAccountId": "123456789012",
            "type": "PACKAGE_VULNERABILITY",
            "severity": "LOW",
            "status": "ACTIVE",
            "firstObservedAt": "2024-01-20T10:00:00Z",
            "lastObservedAt": "2024-01-20T10:00:00Z",
            "inspectorScore": 3.5,
            "resources": [
                {
                    "id": "arn:aws:lambda:us-east-1:123456789012:function:test3",
                    "type": "AWS_LAMBDA_FUNCTION",
                }
            ],
            "packageVulnerabilityDetails": {
                "vulnerabilityId": "CVE-2020-11111",  # Same CVE
                "vulnerablePackages": [
                    {
                        "name": "test-package",
                        "version": "1.0.0",
                        "architecture": "noarch",
                        "fixedInVersion": "1.1.0",
                    }
                ],
            },
        },
    ]


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Load sample Inspector findings")
    parser.add_argument(
        "--json",
        default="data/sample_inspector_findings.json",
        help="Path to sample findings JSON",
    )
    parser.add_argument("--db", default="output/triage.db", help="Path to database")
    parser.add_argument(
        "--with-extras", action="store_true", help="Include extra test scenarios"
    )

    args = parser.parse_args()

    load_sample_data(args.json, args.db)

    if args.with_extras:
        print("\n📦 Loading additional test scenarios...")
        syncer = InspectorSync(db_path=args.db, use_aws=False)
        extra_findings = create_additional_samples()
        normalized = [syncer._normalize_finding(f) for f in extra_findings]
        syncer.import_to_database(normalized)
        print(f"   Added {len(extra_findings)} extra test findings")
