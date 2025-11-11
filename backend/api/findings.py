"""
Findings endpoints.
"""

import os
import sqlite3
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Query, HTTPException

from backend.models import FindingsListResponse, GroupedFindingsResponse, Finding, FindingWithDecision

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


@router.get("/", response_model=FindingsListResponse | GroupedFindingsResponse)
async def list_findings(
    section: str = Query("untriaged", pattern="^(untriaged|triaged)$"),
    grouped: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    severity: Optional[str] = None,
    resource_type: Optional[str] = None,
    package_name: Optional[str] = None,
):
    """
    List findings with optional filtering and grouping.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = dict_factory
    c = conn.cursor()

    # Build query
    where_clauses = []
    params = []

    if section == "untriaged":
        join_clause = "LEFT JOIN triage_decisions td ON f.id = td.finding_id"
        where_clauses.append("td.finding_id IS NULL")
        # Exclude archived findings from untriaged view
        where_clauses.append("(f.archived IS NULL OR f.archived = 0)")
    else:  # triaged
        join_clause = "INNER JOIN triage_decisions td ON f.id = td.finding_id"

    if severity:
        where_clauses.append("f.severity = ?")
        params.append(severity)

    if resource_type:
        where_clauses.append("f.resource_type = ?")
        params.append(resource_type)

    if package_name:
        where_clauses.append("f.package_name LIKE ?")
        params.append(f"%{package_name}%")

    where_sql = "WHERE " + " AND ".join(where_clauses) if where_clauses else ""

    # Handle grouped view
    if grouped and section == "untriaged":
        # Import grouping logic from Flask code
        from web.triage_ui import build_untriaged_groups

        # Fetch all untriaged findings
        findings_query = f"""
            SELECT f.id, f.cve_id, f.vulnerability_type, f.severity, f.resource_type,
                   f.package_name, f.package_version, f.inspector_score, f.resource_id,
                   f.fixed_version, f.file_path, f.source_lambda_layer_arn
            FROM findings f
            {join_clause}
            {where_sql}
            ORDER BY f.inspector_score DESC
        """
        c.execute(findings_query, params)
        all_findings = c.fetchall()

        # Build groups
        groups, ungrouped = build_untriaged_groups(all_findings, c)

        conn.close()

        return GroupedFindingsResponse(
            groups=groups,
            ungrouped=ungrouped,
            total_count=len(all_findings)
        )

    # Standard paginated view
    # Get total count
    count_query = f"""
        SELECT COUNT(*) as total
        FROM findings f
        {join_clause}
        {where_sql}
    """
    c.execute(count_query, params)
    total_count = c.fetchone()["total"]
    total_pages = (total_count + page_size - 1) // page_size

    offset = (page - 1) * page_size

    # Get findings for current page
    if section == "untriaged":
        findings_query = f"""
            SELECT f.id, f.cve_id, f.vulnerability_type, f.severity, f.resource_type,
                   f.package_name, f.package_version, f.inspector_score, f.resource_id
            FROM findings f
            {join_clause}
            {where_sql}
            ORDER BY f.inspector_score DESC
            LIMIT ? OFFSET ?
        """
    else:  # triaged
        findings_query = f"""
            SELECT f.id, f.cve_id, f.vulnerability_type, f.severity, f.resource_type,
                   f.package_name, f.package_version, f.inspector_score, f.resource_id,
                   td.decision, td.analyst_name, td.decided_at,
                   ti.ticket_url, ti.ticket_id
            FROM findings f
            {join_clause}
            LEFT JOIN ticket_integrations ti ON f.id = ti.finding_id
            {where_sql}
            ORDER BY td.decided_at DESC
            LIMIT ? OFFSET ?
        """

    c.execute(findings_query, params + [page_size, offset])
    findings = c.fetchall()

    conn.close()

    return FindingsListResponse(
        findings=[FindingWithDecision(**f) for f in findings],
        total_count=total_count,
        page=page,
        total_pages=total_pages,
        page_size=page_size
    )


@router.get("/filter-options")
async def get_filter_options():
    """Get available filter options."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = dict_factory
    c = conn.cursor()

    c.execute("SELECT DISTINCT severity FROM findings ORDER BY severity")
    severities = [row["severity"] for row in c.fetchall() if row["severity"]]

    c.execute("SELECT DISTINCT resource_type FROM findings ORDER BY resource_type")
    resource_types = [row["resource_type"] for row in c.fetchall() if row["resource_type"]]

    conn.close()

    return {
        "severities": severities,
        "resource_types": resource_types
    }


@router.get("/archived", response_model=FindingsListResponse)
async def list_archived_findings(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
):
    """
    List findings that were automatically archived (closed by AWS without triage).
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = dict_factory
    c = conn.cursor()

    # Get total count of archived findings
    c.execute("SELECT COUNT(*) as total FROM findings WHERE archived = 1")
    total_count = c.fetchone()["total"]
    total_pages = (total_count + page_size - 1) // page_size

    offset = (page - 1) * page_size

    # Get archived findings for current page
    c.execute("""
        SELECT f.id, f.cve_id, f.vulnerability_type, f.severity, f.resource_type,
               f.package_name, f.package_version, f.inspector_score, f.resource_id,
               f.status, f.archived_at, f.previous_status
        FROM findings f
        WHERE f.archived = 1
        ORDER BY f.archived_at DESC
        LIMIT ? OFFSET ?
    """, (page_size, offset))
    findings = c.fetchall()

    conn.close()

    return FindingsListResponse(
        findings=[FindingWithDecision(**f) for f in findings],
        total_count=total_count,
        page=page,
        total_pages=total_pages,
        page_size=page_size
    )


@router.get("/by-id", response_model=FindingWithDecision)
async def get_finding_by_id(finding_id: str = Query(..., description="The finding ID to fetch")):
    """Get a single finding by ID, including triage decision if available."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = dict_factory
    c = conn.cursor()

    # Join with triage_decisions and ticket_integrations to get full context
    c.execute("""
        SELECT f.*, td.decision, td.rationale, td.analyst_name, td.decided_at,
               ti.ticket_url, ti.ticket_id
        FROM findings f
        LEFT JOIN triage_decisions td ON f.id = td.finding_id
        LEFT JOIN ticket_integrations ti ON f.id = ti.finding_id
        WHERE f.id = ?
    """, (finding_id,))
    finding = c.fetchone()

    conn.close()

    if not finding:
        raise HTTPException(status_code=404, detail="Finding not found")

    return FindingWithDecision(**finding)
