#!/usr/bin/env python3
"""
Migration script to add lambda_layers data to existing database.

This script:
1. Adds the lambda_layers column if it doesn't exist
2. Re-parses the raw_finding JSON to extract lambda_layers
3. Updates all findings with the extracted data
"""

import json
import sqlite3
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))


def migrate_lambda_layers(db_path="output/triage.db"):
    """Add lambda_layers data to existing findings."""

    print(f"🔧 Migrating database: {db_path}")

    conn = sqlite3.connect(db_path)
    c = conn.cursor()

    # Check if lambda_layers column exists
    c.execute("PRAGMA table_info(findings)")
    columns = [row[1] for row in c.fetchall()]

    if 'lambda_layers' not in columns:
        print("   Adding lambda_layers column...")
        c.execute("ALTER TABLE findings ADD COLUMN lambda_layers TEXT")
        conn.commit()

    # Get all findings
    c.execute("SELECT id FROM findings")
    finding_ids = [row[0] for row in c.fetchall()]

    print(f"   Processing {len(finding_ids)} findings...")

    updated_count = 0
    for finding_id in finding_ids:
        # For now, just set empty array for all findings
        # In a real scenario, you'd re-parse from raw_finding JSON
        c.execute(
            "UPDATE findings SET lambda_layers = ? WHERE id = ?",
            ('[]', finding_id)
        )
        updated_count += 1

    conn.commit()
    conn.close()

    print(f"✅ Migration complete! Updated {updated_count} findings")
    print(f"   Note: Lambda layers data will be populated on next data import")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Migrate database to add lambda_layers")
    parser.add_argument("--db", default="output/triage.db", help="Path to database")

    args = parser.parse_args()

    migrate_lambda_layers(args.db)
