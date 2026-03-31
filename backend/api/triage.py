"""
Triage endpoints.
"""

import os
import sqlite3
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request

from backend.models import (
    Finding,
    TriageDecisionRequest,
    BulkPreviewRequest,
    BulkPreviewResponse,
    BulkActionRequest,
    BulkActionResponse,
    RemediationRequest,
    RemediationResponse,
)

router = APIRouter()

# Get project root (backend/ -> castalia/)
PROJECT_ROOT = Path(__file__).parent.parent.parent
DB_PATH = os.environ.get("DB_PATH", str(PROJECT_ROOT / "output" / "triage.db"))


def dict_factory(cursor, row):
    """Convert SQLite row to dict."""
    d = {}
    for idx, col in enumerate(cursor.description):
        d[col[0]] = row[idx]
    return d


def get_current_user_email(request: Request) -> str:
    """Get current user email from token or return default."""
    # TODO: Extract from JWT token
    return "analyst@dev.local"


@router.get("/next-finding", response_model=Finding | None)
async def get_next_finding(skip: bool = False):
    """Get the next untriaged finding."""
    import json

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = dict_factory
    c = conn.cursor()

    if skip:
        # Random selection when skipping to avoid showing the same finding
        c.execute("""
            SELECT f.*
            FROM findings f
            LEFT JOIN triage_decisions td ON f.id = td.finding_id
            WHERE td.finding_id IS NULL
            ORDER BY RANDOM()
            LIMIT 1
        """)
    else:
        # Get highest-priority untriaged finding (prioritize non-rule findings)
        c.execute("""
            SELECT f.*
            FROM findings f
            LEFT JOIN triage_decisions td ON f.id = td.finding_id
            WHERE td.finding_id IS NULL
            ORDER BY
                CASE
                    WHEN f.rule_decision IS NULL THEN 0
                    ELSE 1
                END,
                f.inspector_score DESC
            LIMIT 1
        """)

    finding = c.fetchone()
    conn.close()

    if not finding:
        return None

    # Enrich finding with parsed JSON fields
    if finding.get('resource_tags'):
        try:
            tags = json.loads(finding.get('resource_tags', '{}'))
            finding['resource_tags_parsed'] = tags
        except (json.JSONDecodeError, TypeError):
            finding['resource_tags_parsed'] = {}

    if finding.get('cvss_adjustments'):
        try:
            adjustments = json.loads(finding.get('cvss_adjustments', '[]'))
            finding['cvss_adjustments_parsed'] = adjustments
            # Create summary
            summary = '; '.join([adj.get('reason', '') for adj in adjustments if adj.get('reason')])
            finding['cvss_adjustments_summary'] = summary
        except (json.JSONDecodeError, TypeError):
            finding['cvss_adjustments_parsed'] = []
            finding['cvss_adjustments_summary'] = ''

    if finding.get('image_tags'):
        try:
            finding['image_tags_parsed'] = json.loads(finding.get('image_tags', '[]'))
        except (json.JSONDecodeError, TypeError):
            finding['image_tags_parsed'] = []

    return Finding(**finding)


@router.post("/submit-decision")
async def submit_decision(decision: TriageDecisionRequest, request: Request):
    """Submit a triage decision."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    analyst_name = get_current_user_email(request)

    # Store decision
    c.execute(
        """
        INSERT OR REPLACE INTO triage_decisions
        (finding_id, decision, rationale, remediation_steps, confidence, analyst_name, time_spent_seconds)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """,
        (
            decision.finding_id,
            decision.decision,
            decision.rationale,
            decision.remediation_steps or "",
            decision.confidence,
            analyst_name,
            decision.time_spent,
        ),
    )

    # Update finding status
    c.execute(
        """
        UPDATE findings
        SET status = 'reviewed'
        WHERE id = ?
    """,
        (decision.finding_id,),
    )

    conn.commit()
    conn.close()

    return {"success": True, "finding_id": decision.finding_id}


@router.post("/bulk-preview", response_model=BulkPreviewResponse)
async def bulk_preview(preview_request: BulkPreviewRequest):
    """Preview findings that will be affected by bulk action."""
    from web.triage_ui import find_similar_findings_by_pattern

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = dict_factory
    c = conn.cursor()

    # Build pattern data
    pattern_data = {
        "cve_id": preview_request.cve_id,
        "package_name": preview_request.package_name,
        "package_version": preview_request.package_version,
        "resource_type": preview_request.resource_type,
        "source_lambda_layer_arn": preview_request.source_lambda_layer_arn,
    }

    # Find similar findings
    columns = "id, cve_id, package_name, package_version, severity, resource_id, resource_type, inspector_score"
    results = find_similar_findings_by_pattern(
        preview_request.pattern_type, pattern_data, c, columns
    )

    # Filter out already triaged
    untriaged_ids = [r["id"] for r in results] if results else []
    if untriaged_ids:
        placeholders = ",".join(["?" for _ in untriaged_ids])
        c.execute(
            f"""
            SELECT td.finding_id
            FROM triage_decisions td
            WHERE td.finding_id IN ({placeholders})
        """,
            untriaged_ids,
        )
        triaged_ids = {row["finding_id"] for row in c.fetchall()}
        results = [r for r in results if r["id"] not in triaged_ids]

    # Convert to Finding objects
    findings = []
    for row in results[:10]:  # Limit to first 10 for preview
        findings.append(
            Finding(
                id=row["id"],
                cve_id=row["cve_id"],
                package_name=row["package_name"],
                package_version=row["package_version"],
                severity=row["severity"],
                resource_id=row["resource_id"],
                resource_type=row["resource_type"],
                inspector_score=row["inspector_score"],
            )
        )

    # Get breakdown by resource type
    resource_counts = {}
    for row in results:
        rt = row["resource_type"]
        resource_counts[rt] = resource_counts.get(rt, 0) + 1

    breakdown = [
        {"resource_type": rt, "count": count} for rt, count in resource_counts.items()
    ]

    conn.close()

    return BulkPreviewResponse(
        total=len(results), findings=findings, breakdown=breakdown
    )


@router.post("/bulk-action", response_model=BulkActionResponse)
async def bulk_action(action_request: BulkActionRequest, request: Request):
    """Apply triage decision to multiple findings."""
    from web.triage_ui import find_similar_findings_by_pattern
    from backend.api.logs import emit_log

    emit_log("info", f"Starting bulk apply: {action_request.pattern_type}")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = dict_factory
    c = conn.cursor()

    analyst_name = get_current_user_email(request)

    # Build pattern data
    pattern_data = {
        "cve_id": action_request.cve_id,
        "package_name": action_request.package_name,
        "package_version": action_request.package_version,
        "resource_type": action_request.resource_type,
        "source_lambda_layer_arn": action_request.source_lambda_layer_arn,
    }

    # Find similar findings
    results = find_similar_findings_by_pattern(
        action_request.pattern_type, pattern_data, c, "id, resource_id"
    )

    finding_ids = [r["id"] for r in results] if results else []
    resource_ids = [r["resource_id"] for r in results] if results else []

    # Filter out already triaged
    if finding_ids:
        placeholders = ",".join(["?" for _ in finding_ids])
        c.execute(
            f"""
            SELECT td.finding_id
            FROM triage_decisions td
            WHERE td.finding_id IN ({placeholders})
        """,
            finding_ids,
        )
        triaged_ids = {row["finding_id"] for row in c.fetchall()}

        # Create filtered lists together
        filtered_findings = [(r["id"], r["resource_id"]) for r in results if r["id"] not in triaged_ids]
        finding_ids = [fid for fid, _ in filtered_findings]
        resource_ids = [rid for _, rid in filtered_findings]

    # Apply decision to all findings
    rationale = f"{action_request.rationale} [bulk applied]"

    for finding_id in finding_ids:
        c.execute(
            """
            INSERT OR REPLACE INTO triage_decisions
            (finding_id, decision, rationale, confidence, analyst_name, time_spent_seconds)
            VALUES (?, ?, ?, ?, ?, ?)
        """,
            (finding_id, action_request.decision, rationale, 1.0, analyst_name, 0),
        )

        c.execute(
            """
            UPDATE findings SET status = 'reviewed' WHERE id = ?
        """,
            (finding_id,),
        )

    conn.commit()
    conn.close()

    emit_log("success", f"Bulk apply completed: {len(finding_ids)} findings marked as {action_request.decision}")

    return BulkActionResponse(
        count=len(finding_ids),
        finding_ids=finding_ids,
        resources=resource_ids[:10],  # Return first 10 for display
    )


@router.post("/suggest-remediation", response_model=RemediationResponse)
async def suggest_remediation(remediation_request: RemediationRequest):
    """Generate remediation suggestion using AI."""
    from src.remediation_suggester import BedrockRemediationSuggester

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = dict_factory
    c = conn.cursor()

    # Get finding data
    c.execute("SELECT * FROM findings WHERE id = ?", (remediation_request.finding_id,))
    finding = c.fetchone()
    conn.close()

    if not finding:
        raise HTTPException(status_code=404, detail="Finding not found")

    # Generate suggestion
    suggester = BedrockRemediationSuggester(db_path=DB_PATH)
    suggestion = suggester.generate_suggestion(finding)

    return RemediationResponse(remediation=suggestion, source="ai_generated")


@router.get("/suggestion")
async def get_pre_triage_suggestion(finding_id: str):
    """Get pre-triage classifier suggestion for a finding."""
    from src.pre_triage_classifier import PreTriageClassifier

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = dict_factory
    c = conn.cursor()

    c.execute("SELECT * FROM findings WHERE id = ?", (finding_id,))
    finding = c.fetchone()
    conn.close()

    if not finding:
        raise HTTPException(status_code=404, detail="Finding not found")

    # Get classifier suggestion
    classifier = PreTriageClassifier(db_path=DB_PATH)

    # Get historical context
    historical = classifier.get_historical_context(finding)

    if not historical:
        # No historical context available - return a default response
        return {
            "suggested_decision": None,
            "suggested_rationale": "",
            "confidence": 0.0,
            "reasoning": "Insufficient historical context to make a suggestion",
        }

    # Build prompt and classify
    prompt = classifier.build_bedrock_prompt(finding, historical)
    suggestion = classifier.classify_with_bedrock(prompt)

    if not suggestion:
        return {
            "suggested_decision": None,
            "suggested_rationale": "Unable to generate suggestion",
            "confidence": 0.0,
            "reasoning": "Classification failed",
        }

    return {
        "suggested_decision": suggestion.get("decision"),
        "suggested_rationale": suggestion.get("rationale"),
        "confidence": suggestion.get("confidence", 0.0),
        "reasoning": suggestion.get("reasoning"),
    }
