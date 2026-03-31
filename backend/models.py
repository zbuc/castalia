"""
Pydantic models for request/response validation.
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


# ===== Finding Models =====

class Finding(BaseModel):
    """Vulnerability finding model."""
    model_config = {"extra": "ignore"}  # Ignore extra fields from database

    id: str
    cve_id: Optional[str] = None
    vulnerability_type: Optional[str] = None
    severity: str
    resource_type: str
    resource_id: str
    package_name: str
    package_version: str
    fixed_version: Optional[str] = None
    inspector_score: float
    description: Optional[str] = None
    file_path: Optional[str] = None
    source_lambda_layer_arn: Optional[str] = None
    lambda_layers: Optional[str] = None  # JSON string
    status: Optional[str] = None
    first_seen: Optional[str] = None
    last_seen: Optional[str] = None
    # Rich metadata fields (AWS Inspector metadata, NOT tags)
    resource_name: Optional[str] = None  # Derived from Name tag OR function name
    platform: Optional[str] = None  # AWS platform/runtime info
    image_id: Optional[str] = None  # AMI ID or container image hash
    has_public_ip: Optional[bool] = None  # Network exposure
    # Generic tags (completely arbitrary, user-defined)
    resource_tags: Optional[str] = None  # JSON string of all tags
    resource_tags_parsed: Optional[Dict[str, str]] = None  # Parsed tags dict
    # CVSS score adjustments from AWS Inspector
    cvss_adjustments: Optional[str] = None  # JSON string
    cvss_adjustments_parsed: Optional[List[Any]] = None
    cvss_adjustments_summary: Optional[str] = None
    # ECR image tags (for container images)
    image_tags: Optional[str] = None  # JSON string
    image_tags_parsed: Optional[List[str]] = None
    repository_name: Optional[str] = None  # ECR repository name


class FindingWithDecision(Finding):
    """Finding with triage decision."""
    decision: Optional[str] = None
    rationale: Optional[str] = None
    analyst_name: Optional[str] = None
    decided_at: Optional[str] = None
    ticket_url: Optional[str] = None
    ticket_id: Optional[str] = None


class FindingsListResponse(BaseModel):
    """Response for findings list endpoint."""
    findings: List[FindingWithDecision]
    total_count: int
    page: int
    total_pages: int
    page_size: int


class GroupedFindingsResponse(BaseModel):
    """Response for grouped findings."""
    groups: List[Dict[str, Any]]
    ungrouped: List[Finding]
    total_count: int


# ===== Triage Models =====

class TriageDecisionRequest(BaseModel):
    """Request to submit a triage decision."""
    finding_id: str
    decision: str = Field(..., pattern="^(relevant|irrelevant|mitigated)$")
    rationale: str
    remediation_steps: Optional[str] = None
    confidence: Optional[float] = Field(1.0, ge=0, le=1)
    time_spent: Optional[int] = 0


class BulkPreviewRequest(BaseModel):
    """Request for bulk action preview."""
    pattern_type: str
    cve_id: Optional[str] = None
    package_name: Optional[str] = None
    package_version: Optional[str] = None
    resource_type: Optional[str] = None
    source_lambda_layer_arn: Optional[str] = None


class BulkPreviewResponse(BaseModel):
    """Response for bulk preview."""
    total: int
    findings: List[Finding]
    breakdown: List[Dict[str, Any]]


class BulkActionRequest(BaseModel):
    """Request to apply bulk triage action."""
    pattern_type: str
    decision: str
    rationale: str
    cve_id: Optional[str] = None
    package_name: Optional[str] = None
    package_version: Optional[str] = None
    resource_type: Optional[str] = None
    source_lambda_layer_arn: Optional[str] = None


class BulkActionResponse(BaseModel):
    """Response for bulk action."""
    count: int
    finding_ids: List[str]
    resources: List[str]


# ===== Ticket Models =====

class CreateTicketRequest(BaseModel):
    """Request to create a Jira ticket."""
    finding_ids: List[str]
    remediation_steps: str
    mode: str = Field("individual", pattern="^(individual|single_bulk)$")
    plugin: str = "jira"


class CreateTicketResponse(BaseModel):
    """Response for ticket creation."""
    success: bool
    ticket_key: Optional[str] = None
    ticket_url: Optional[str] = None
    tickets_created: Optional[int] = None
    error: Optional[str] = None


class ValidateTicketRequest(BaseModel):
    """Request to validate existing ticket."""
    ticket_id: str
    plugin: str = "jira"


class TicketDetails(BaseModel):
    """Ticket details from integration."""
    id: str
    status: str
    summary: str
    description: str
    url: str
    created: str
    updated: str
    is_closed: bool


class ValidateTicketResponse(BaseModel):
    """Response for ticket validation."""
    valid: bool
    ticket: Optional[TicketDetails] = None
    error: Optional[str] = None


class LinkTicketRequest(BaseModel):
    """Request to link finding(s) to existing ticket."""
    finding_id: Optional[str] = None  # Single finding
    finding_ids: Optional[List[str]] = None  # Bulk
    ticket_id: str
    plugin: str = "jira"
    remediation_steps: Optional[str] = None


class LinkTicketResponse(BaseModel):
    """Response for linking to ticket."""
    success: bool
    count: Optional[int] = None
    error: Optional[str] = None


# ===== Stats Models =====

class StatsResponse(BaseModel):
    """Response for statistics endpoint."""
    total_findings: int
    triaged_count: int
    untriaged_count: int
    archived_count: int
    by_decision: Dict[str, int]
    by_severity: Dict[str, int]
    by_resource_type: Dict[str, int]
    recent_decisions: List[Dict[str, Any]]


class PreTriageStatsResponse(BaseModel):
    """Response for pre-triage statistics."""
    total_auto_triaged: int
    by_decision: Dict[str, int]
    confidence_distribution: Dict[str, int]
    recent_pre_triaged: List[Dict[str, Any]]


# ===== Auth Models =====

class UserInfo(BaseModel):
    """User information."""
    email: str
    name: Optional[str] = None


class LoginResponse(BaseModel):
    """Response for login."""
    access_token: str
    token_type: str = "bearer"
    user: UserInfo


# ===== Remediation Models =====

class RemediationRequest(BaseModel):
    """Request for remediation suggestion."""
    finding_id: str
    is_bulk: bool = False
    pattern_type: Optional[str] = None


class RemediationResponse(BaseModel):
    """Response with remediation suggestion."""
    remediation: str
    source: str = "generated"
