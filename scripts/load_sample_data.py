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
from web.triage_ui import init_db


def init_database_schema(db_path):
    """Initialize the database schema using the canonical init_db from triage_ui.py."""
    import os

    # Set DB_PATH environment variable if different from default
    if db_path != "output/triage.db":
        os.environ["DB_PATH"] = db_path

    # Ensure directory exists
    os.makedirs(os.path.dirname(db_path), exist_ok=True)

    # Use the canonical schema from triage_ui
    init_db()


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


def generate_triage_history(db_path):
    """
    Generate realistic triage decisions with learnable patterns for AI testing.

    This function simulates an organization that has already triaged ~70% of findings,
    creating consistent patterns that the pre-triage AI classifier can learn from.

    PATTERNS CREATED (see SAMPLE_DATA.md for full documentation):

    1. IRRELEVANT CVEs (100% irrelevant):
       - CVE-2023-45853, CVE-2023-38545, CVE-2022-40674
       - Simulates CVEs determined not applicable to environment

    2. RELEVANT PACKAGES (100% relevant if HIGH/CRITICAL):
       - openssl, boto3, urllib3, requests
       - Simulates critical infrastructure libraries requiring immediate patching

    3. MITIGATED Lambda Layers (40% mitigated):
       - Findings with source_lambda_layer_arn
       - Simulates compensating controls while waiting for patches

    4. LOW SEVERITY (70% irrelevant):
       - Simulates deprioritization of low-severity findings

    5. EDGE CASES (15% random):
       - Adds variety to prevent overfitting

    STATISTICS:
    - ~70% of findings receive triage decisions
    - ~30% left untriaged for testing AI suggestions
    - Deterministic (seeded random for reproducibility)
    - 4 different analyst names for realism

    Args:
        db_path: Path to SQLite database with findings already loaded

    Side Effects:
        - Inserts triage decisions into triage_decisions table
        - Prints summary statistics to console

    Example:
        >>> load_sample_data("data/findings.json", "output/triage.db")
        >>> generate_triage_history("output/triage.db")
        🤖 Generating triage history for 203 findings...
           Created 142 triage decisions
           ...
    """
    conn = sqlite3.connect(db_path)
    c = conn.cursor()

    # Get all findings
    c.execute("SELECT id, cve_id, package_name, package_version, resource_type, severity, source_lambda_layer_arn FROM findings")
    findings = c.fetchall()

    print(f"\n🤖 Generating triage history for {len(findings)} findings...")

    # Define triage patterns (what the AI should learn)
    patterns = {
        # CVEs to mark as consistently irrelevant (dev dependencies, low exploitability)
        'irrelevant_cves': ['CVE-2023-45853', 'CVE-2023-38545', 'CVE-2022-40674'],
        'irrelevant_rationale': [
            'Dev dependency not used in production runtime',
            'Vulnerability requires local access which is not possible in our containerized environment',
            'Affected code path not reachable in our implementation',
            'Mitigated by VPC isolation and private subnets - no public exposure',
        ],

        # Packages to mark as relevant (critical libraries)
        'relevant_packages': ['openssl', 'boto3', 'urllib3', 'requests'],
        'relevant_rationale': [
            'Critical library used extensively in production code - requires immediate patching',
            'Public-facing service component - security risk requires remediation',
            'Authentication/authorization library - high priority to patch',
            'Data handling library with potential for exploitation',
        ],

        # Findings with specific characteristics to mark as mitigated
        'mitigated_rationale': [
            'WAF rules deployed to block exploitation attempts',
            'Compensating controls in place via security group restrictions',
            'Upgrade scheduled for next deployment cycle',
            'Vendor patch applied via custom Lambda layer update',
        ],

        # Analyst names for variety
        'analysts': [
            'alice@security.local',
            'bob@security.local',
            'carol@security.local',
            'analyst@dev.local',
        ]
    }

    decisions_created = 0
    import random
    random.seed(42)  # Deterministic for reproducibility (same patterns every run)

    for finding_id, cve_id, pkg_name, pkg_version, resource_type, severity, layer_arn in findings:
        decision = None
        rationale = None
        analyst = random.choice(patterns['analysts'])  # Simulate team of analysts

        # ===== PATTERN 1: Irrelevant CVEs (100% consistency) =====
        # These specific CVEs are ALWAYS marked irrelevant
        # AI will learn: "CVE-2023-45853" → "irrelevant"
        if cve_id in patterns['irrelevant_cves']:
            decision = 'irrelevant'
            rationale = random.choice(patterns['irrelevant_rationale'])

        # ===== PATTERN 2: Critical Packages (100% consistency when HIGH/CRITICAL) =====
        # openssl, boto3, etc. at high severity are ALWAYS relevant
        # AI will learn: "openssl + HIGH severity" → "relevant"
        elif pkg_name in patterns['relevant_packages'] and severity in ['HIGH', 'CRITICAL']:
            decision = 'relevant'
            rationale = random.choice(patterns['relevant_rationale'])

        # ===== PATTERN 3: Mitigated Lambda Layers (40% probability) =====
        # Some Lambda layer findings marked as mitigated (not 100% to add realism)
        # AI will learn: "Lambda layer" → "sometimes mitigated"
        elif layer_arn and resource_type == 'AWS_LAMBDA_FUNCTION' and random.random() > 0.6:
            decision = 'mitigated'
            rationale = random.choice(patterns['mitigated_rationale'])

        # ===== PATTERN 4: Low Severity (70% irrelevant) =====
        # Most LOW severity findings are deprioritized
        # AI will learn: "LOW severity" → "likely irrelevant"
        elif severity == 'LOW' and random.random() > 0.3:
            decision = 'irrelevant'
            rationale = 'Low severity finding with minimal security impact'

        # ===== PATTERN 5: Edge Cases (15% random for variety) =====
        # Prevents overfitting by adding some unpredictable decisions
        # AI will learn to be less confident on edge cases
        elif random.random() > 0.85:
            decision = random.choice(['relevant', 'irrelevant', 'investigate'])
            if decision == 'relevant':
                rationale = 'Requires investigation and potential remediation'
            elif decision == 'irrelevant':
                rationale = 'Not applicable to our environment'
            else:
                rationale = 'Needs further analysis to determine impact'

        # If no pattern matched, leave untriaged (~30% of findings)
        # This gives us realistic test data for the AI suggestions
        if decision:
            try:
                c.execute("""
                    INSERT INTO triage_decisions (finding_id, decision, rationale, analyst_name, confidence, time_spent_seconds)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (finding_id, decision, rationale, analyst, 1.0, random.randint(30, 180)))
                decisions_created += 1
            except sqlite3.IntegrityError:
                # Skip if decision already exists
                pass

    conn.commit()
    conn.close()

    print(f"   Created {decisions_created} triage decisions")
    print(f"   Patterns created for pre-triage classifier learning:")
    print(f"     - Irrelevant CVEs: {', '.join(patterns['irrelevant_cves'])}")
    print(f"     - Relevant packages: {', '.join(patterns['relevant_packages'])}")
    print(f"     - Mixed decisions for edge cases")
    print(f"   Tip: Run pre-triage classifier to test learning:")
    print(f"        ENABLE_PRE_TRIAGE=true python src/pre_triage_classifier.py --days 30")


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
    parser.add_argument(
        "--with-triage-history",
        action="store_true",
        help=(
            "Generate realistic triage decisions (~70%% of findings) with learnable patterns. "
            "Creates: (1) Specific CVEs always marked irrelevant, (2) Critical packages always relevant, "
            "(3) Lambda layers sometimes mitigated, (4) LOW severity mostly irrelevant. "
            "Leaves ~30%% untriaged for testing AI suggestions. See SAMPLE_DATA.md for details."
        ),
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

    if args.with_triage_history:
        generate_triage_history(args.db)
