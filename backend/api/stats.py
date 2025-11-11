"""
Statistics and analytics endpoints.
"""

import os
import sqlite3
from pathlib import Path
from fastapi import APIRouter

from backend.models import StatsResponse, PreTriageStatsResponse

router = APIRouter()

# Get project root (backend/ -> castalia/)
PROJECT_ROOT = Path(__file__).parent.parent.parent
DB_PATH = os.environ.get('DB_PATH', str(PROJECT_ROOT / 'output' / 'triage.db'))


def dict_factory(cursor, row):
    """Convert SQLite row to dict."""
    d = {}
    for idx, col in enumerate(cursor.description):
        d[col[0]] = row[idx]
    return d


@router.get("/", response_model=StatsResponse)
async def get_stats():
    """Get overall triage statistics."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = dict_factory
    c = conn.cursor()

    # Total findings
    c.execute("SELECT COUNT(*) as count FROM findings")
    total_findings = c.fetchone()["count"]

    # Triaged vs untriaged
    c.execute("SELECT COUNT(*) as count FROM triage_decisions")
    triaged_count = c.fetchone()["count"]

    # Archived findings (closed by AWS without triage)
    c.execute("SELECT COUNT(*) as count FROM findings WHERE archived = 1")
    archived_count = c.fetchone()["count"]

    untriaged_count = total_findings - triaged_count - archived_count

    # By decision
    c.execute("""
        SELECT decision, COUNT(*) as count
        FROM triage_decisions
        GROUP BY decision
    """)
    by_decision = {row["decision"]: row["count"] for row in c.fetchall()}

    # By severity
    c.execute("""
        SELECT severity, COUNT(*) as count
        FROM findings
        GROUP BY severity
    """)
    by_severity = {row["severity"]: row["count"] for row in c.fetchall()}

    # By resource type
    c.execute("""
        SELECT resource_type, COUNT(*) as count
        FROM findings
        GROUP BY resource_type
    """)
    by_resource_type = {row["resource_type"]: row["count"] for row in c.fetchall()}

    # Recent decisions
    c.execute("""
        SELECT td.finding_id, td.decision, td.analyst_name, td.decided_at,
               f.cve_id, f.package_name, f.severity
        FROM triage_decisions td
        JOIN findings f ON td.finding_id = f.id
        ORDER BY td.decided_at DESC
        LIMIT 10
    """)
    recent_decisions = [dict(row) for row in c.fetchall()]

    conn.close()

    return StatsResponse(
        total_findings=total_findings,
        triaged_count=triaged_count,
        untriaged_count=untriaged_count,
        archived_count=archived_count,
        by_decision=by_decision,
        by_severity=by_severity,
        by_resource_type=by_resource_type,
        recent_decisions=recent_decisions
    )


@router.get("/pre-triage", response_model=PreTriageStatsResponse)
async def get_pre_triage_stats():
    """Get pre-triage classifier statistics."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = dict_factory
    c = conn.cursor()

    # Total auto-triaged
    c.execute("""
        SELECT COUNT(*) as count
        FROM pre_triage_suggestions
    """)
    total_auto_triaged = c.fetchone()["count"]

    # By decision
    c.execute("""
        SELECT suggested_decision, COUNT(*) as count
        FROM pre_triage_suggestions
        GROUP BY suggested_decision
    """)
    by_decision = {row["suggested_decision"]: row["count"] for row in c.fetchall()}

    # Confidence distribution
    c.execute("""
        SELECT
            CASE
                WHEN confidence >= 0.9 THEN 'high'
                WHEN confidence >= 0.7 THEN 'medium'
                ELSE 'low'
            END as confidence_level,
            COUNT(*) as count
        FROM pre_triage_suggestions
        GROUP BY confidence_level
    """)
    confidence_distribution = {row["confidence_level"]: row["count"] for row in c.fetchall()}

    # Recent pre-triaged
    c.execute("""
        SELECT pts.finding_id, pts.suggested_decision, pts.confidence, pts.created_at,
               f.cve_id, f.package_name, f.severity
        FROM pre_triage_suggestions pts
        JOIN findings f ON pts.finding_id = f.id
        ORDER BY pts.created_at DESC
        LIMIT 10
    """)
    recent_pre_triaged = [dict(row) for row in c.fetchall()]

    conn.close()

    return PreTriageStatsResponse(
        total_auto_triaged=total_auto_triaged,
        by_decision=by_decision,
        confidence_distribution=confidence_distribution,
        recent_pre_triaged=recent_pre_triaged
    )


@router.get("/export-training-data")
async def export_training_data():
    """Export training data for ML models."""
    from web.triage_ui import export_training_data_impl

    result = export_training_data_impl()
    return result
