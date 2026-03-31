"""
Ticket integration endpoints (Jira).
"""

import os
import sqlite3
from pathlib import Path
from typing import List
from fastapi import APIRouter, HTTPException

from backend.models import (
    CreateTicketRequest,
    CreateTicketResponse,
    ValidateTicketRequest,
    ValidateTicketResponse,
    TicketDetails,
    LinkTicketRequest,
    LinkTicketResponse,
)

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


def get_jira_plugin():
    """Get configured Jira plugin instance."""
    from src.integrations.jira_plugin import JiraPlugin

    jira_url = os.environ.get('JIRA_URL')
    jira_email = os.environ.get('JIRA_EMAIL')
    jira_api_token = os.environ.get('JIRA_API_TOKEN')
    jira_project_key = os.environ.get('JIRA_PROJECT_KEY')

    if not all([jira_url, jira_email, jira_api_token, jira_project_key]):
        return None

    return JiraPlugin(
        url=jira_url,
        email=jira_email,
        api_token=jira_api_token,
        project_key=jira_project_key,
        db_path=DB_PATH
    )


@router.get("/configured")
async def check_ticket_configuration():
    """Check if ticket system is configured."""
    jira_plugin = get_jira_plugin()
    return {"jira_configured": jira_plugin is not None}


@router.post("/create", response_model=CreateTicketResponse)
async def create_ticket(request: CreateTicketRequest):
    """Create Jira ticket(s) for finding(s)."""
    jira_plugin = get_jira_plugin()
    if not jira_plugin:
        raise HTTPException(status_code=400, detail="Jira not configured")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = dict_factory
    c = conn.cursor()

    # Get findings
    placeholders = ",".join(["?" for _ in request.finding_ids])
    c.execute(f"""
        SELECT * FROM findings WHERE id IN ({placeholders})
    """, request.finding_ids)
    findings = c.fetchall()

    if not findings:
        conn.close()
        raise HTTPException(status_code=404, detail="No findings found")

    try:
        if request.mode == "individual":
            # Create individual tickets
            tickets_created = 0
            for finding in findings:
                result = jira_plugin.create_ticket(
                    finding=finding,
                    remediation_steps=request.remediation_steps
                )
                if result.get("success"):
                    tickets_created += 1
                    # Store ticket association
                    c.execute("""
                        INSERT INTO ticket_integrations
                        (finding_id, plugin_name, ticket_id, ticket_url)
                        VALUES (?, ?, ?, ?)
                    """, (
                        finding["id"],
                        "jira",
                        result.get("ticket_key"),
                        result.get("ticket_url")
                    ))

                    # Store remediation steps
                    c.execute("""
                        UPDATE triage_decisions
                        SET remediation_steps = ?
                        WHERE finding_id = ?
                    """, (request.remediation_steps, finding["id"]))

            conn.commit()
            conn.close()

            return CreateTicketResponse(
                success=True,
                tickets_created=tickets_created
            )

        else:  # single_bulk
            # Create one ticket for all findings
            result = jira_plugin.create_bulk_ticket(
                findings=findings,
                remediation_steps=request.remediation_steps
            )

            if result.get("success"):
                # Store ticket association for all findings
                for finding in findings:
                    c.execute("""
                        INSERT INTO ticket_integrations
                        (finding_id, plugin_name, ticket_id, ticket_url)
                        VALUES (?, ?, ?, ?)
                    """, (
                        finding["id"],
                        "jira",
                        result.get("ticket_key"),
                        result.get("ticket_url")
                    ))

                    # Store remediation steps
                    c.execute("""
                        UPDATE triage_decisions
                        SET remediation_steps = ?
                        WHERE finding_id = ?
                    """, (request.remediation_steps, finding["id"]))

                conn.commit()
                conn.close()

                return CreateTicketResponse(
                    success=True,
                    ticket_key=result.get("ticket_key"),
                    ticket_url=result.get("ticket_url"),
                    tickets_created=1
                )
            else:
                conn.close()
                return CreateTicketResponse(
                    success=False,
                    error=result.get("error", "Unknown error")
                )

    except Exception as e:
        conn.close()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/validate", response_model=ValidateTicketResponse)
async def validate_ticket(request: ValidateTicketRequest):
    """Validate that a ticket exists."""
    jira_plugin = get_jira_plugin()
    if not jira_plugin:
        raise HTTPException(status_code=400, detail="Jira not configured")

    try:
        ticket_details = jira_plugin.get_ticket_details(request.ticket_id)

        if ticket_details:
            return ValidateTicketResponse(
                valid=True,
                ticket=TicketDetails(**ticket_details)
            )
        else:
            return ValidateTicketResponse(
                valid=False,
                error="Ticket not found"
            )

    except Exception as e:
        return ValidateTicketResponse(
            valid=False,
            error=str(e)
        )


@router.post("/link", response_model=LinkTicketResponse)
async def link_to_ticket(request: LinkTicketRequest):
    """Link finding(s) to existing ticket."""
    jira_plugin = get_jira_plugin()
    if not jira_plugin:
        raise HTTPException(status_code=400, detail="Jira not configured")

    # Determine finding IDs
    finding_ids = request.finding_ids if request.finding_ids else ([request.finding_id] if request.finding_id else [])

    if not finding_ids:
        raise HTTPException(status_code=400, detail="No finding IDs provided")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = dict_factory
    c = conn.cursor()

    # Get findings
    placeholders = ",".join(["?" for _ in finding_ids])
    c.execute(f"""
        SELECT * FROM findings WHERE id IN ({placeholders})
    """, finding_ids)
    findings = c.fetchall()

    if not findings:
        conn.close()
        raise HTTPException(status_code=404, detail="No findings found")

    try:
        # Append findings to existing ticket
        result = jira_plugin.append_findings_to_ticket(
            ticket_id=request.ticket_id,
            findings=findings,
            remediation_steps=request.remediation_steps
        )

        if result.get("success"):
            # Get ticket URL
            ticket_details = jira_plugin.get_ticket_details(request.ticket_id)
            ticket_url = ticket_details.get("url") if ticket_details else None

            # Store ticket associations
            for finding in findings:
                c.execute("""
                    INSERT OR REPLACE INTO ticket_integrations
                    (finding_id, plugin_name, ticket_id, ticket_url)
                    VALUES (?, ?, ?, ?)
                """, (
                    finding["id"],
                    "jira",
                    request.ticket_id,
                    ticket_url
                ))

                # Store remediation steps if provided
                if request.remediation_steps:
                    c.execute("""
                        UPDATE triage_decisions
                        SET remediation_steps = ?
                        WHERE finding_id = ?
                    """, (request.remediation_steps, finding["id"]))

            conn.commit()
            conn.close()

            return LinkTicketResponse(
                success=True,
                count=len(findings)
            )
        else:
            conn.close()
            return LinkTicketResponse(
                success=False,
                error=result.get("error", "Unknown error")
            )

    except Exception as e:
        conn.close()
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/status")
async def get_ticket_status(finding_id: str):
    """Get ticket status for a finding. Uses query param to avoid issues with slashes in ARNs."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = dict_factory
    c = conn.cursor()

    c.execute("""
        SELECT ticket_id, ticket_url, plugin_name
        FROM ticket_integrations
        WHERE finding_id = ?
    """, (finding_id,))

    ticket = c.fetchone()
    conn.close()

    if ticket:
        return {
            "has_ticket": True,
            "ticket_id": ticket["ticket_id"],
            "ticket_url": ticket["ticket_url"],
            "plugin": ticket["plugin_name"]
        }
    else:
        return {"has_ticket": False}
