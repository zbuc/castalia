/**
 * TypeScript type definitions for Castalia.
 */

// ===== Finding Types =====

export interface Finding {
  id: string;
  cve_id?: string;
  vulnerability_type?: string;
  severity: string;
  resource_type: string;
  resource_id: string;
  package_name: string;
  package_version: string;
  fixed_version?: string;
  inspector_score: number;
  description?: string;
  file_path?: string;
  source_lambda_layer_arn?: string;
  lambda_layers?: string; // JSON string
  status?: string;
  first_seen?: string;
  last_seen?: string;
  // AWS Inspector metadata (NOT arbitrary tags)
  resource_name?: string;  // Derived from Name tag OR function name
  platform?: string;  // AWS platform/runtime info
  image_id?: string;  // AMI ID or container image hash
  has_public_ip?: boolean;  // Network exposure
  repository_name?: string;  // ECR repository
  // Generic tags (completely arbitrary, user-defined)
  resource_tags?: string; // JSON string of all tags
  resource_tags_parsed?: Record<string, string>;  // Parsed tags dictionary
  // CVSS adjustments from AWS Inspector
  cvss_adjustments?: string; // JSON string
  cvss_adjustments_parsed?: any[];
  cvss_adjustments_summary?: string;
}

export interface FindingWithDecision extends Finding {
  decision?: string;
  rationale?: string;
  analyst_name?: string;
  decided_at?: string;
  ticket_url?: string;
  ticket_id?: string;
}

export interface FindingsListResponse {
  findings: FindingWithDecision[];
  total_count: number;
  page: number;
  total_pages: number;
  page_size: number;
}

export interface FindingGroup {
  pattern_type: string;
  pattern_data: Record<string, any>;
  title: string;
  count: number;
  findings: Finding[];
  resource_types: string[];
  score_range: {
    min: number;
    max: number;
  };
  severity_counts: Record<string, number>;
}

export interface GroupedFindingsResponse {
  groups: FindingGroup[];
  ungrouped: Finding[];
  total_count: number;
}

// ===== Triage Types =====

export type Decision = 'relevant' | 'irrelevant' | 'mitigated';

export interface TriageDecisionRequest {
  finding_id: string;
  decision: Decision;
  rationale: string;
  remediation_steps?: string;
  confidence?: number;
  time_spent?: number;
}

export interface BulkPreviewRequest {
  pattern_type: string;
  cve_id?: string;
  package_name?: string;
  package_version?: string;
  resource_type?: string;
  source_lambda_layer_arn?: string;
}

export interface BulkPreviewResponse {
  total: number;
  findings: Finding[];
  breakdown: Array<{ resource_type: string; count: number }>;
}

export interface BulkActionRequest extends BulkPreviewRequest {
  decision: Decision;
  rationale: string;
}

export interface BulkActionResponse {
  count: number;
  finding_ids: string[];
  resources: string[];
}

export interface PreTriageSuggestion {
  suggested_decision: Decision;
  suggested_rationale: string;
  confidence: number;
  reasoning?: string;
}

// ===== Ticket Types =====

export interface CreateTicketRequest {
  finding_ids: string[];
  remediation_steps: string;
  mode: 'individual' | 'single_bulk';
  plugin?: string;
}

export interface CreateTicketResponse {
  success: boolean;
  ticket_key?: string;
  ticket_url?: string;
  tickets_created?: number;
  error?: string;
}

export interface TicketDetails {
  id: string;
  status: string;
  summary: string;
  description: string;
  url: string;
  created: string;
  updated: string;
  is_closed: boolean;
}

export interface ValidateTicketRequest {
  ticket_id: string;
  plugin?: string;
}

export interface ValidateTicketResponse {
  valid: boolean;
  ticket?: TicketDetails;
  error?: string;
}

export interface LinkTicketRequest {
  finding_id?: string;
  finding_ids?: string[];
  ticket_id: string;
  plugin?: string;
  remediation_steps?: string;
}

export interface LinkTicketResponse {
  success: boolean;
  count?: number;
  error?: string;
}

// ===== Stats Types =====

export interface StatsResponse {
  total_findings: number;
  triaged_count: number;
  untriaged_count: number;
  archived_count: number;
  by_decision: Record<string, number>;
  by_severity: Record<string, number>;
  by_resource_type: Record<string, number>;
  recent_decisions: Array<{
    finding_id: string;
    decision: string;
    analyst_name: string;
    decided_at: string;
    cve_id: string;
    package_name: string;
    severity: string;
  }>;
}

export interface PreTriageStatsResponse {
  total_auto_triaged: number;
  by_decision: Record<string, number>;
  confidence_distribution: Record<string, number>;
  recent_pre_triaged: Array<{
    finding_id: string;
    suggested_decision: string;
    confidence: number;
    created_at: string;
    cve_id: string;
    package_name: string;
    severity: string;
  }>;
}

// ===== Auth Types =====

export interface UserInfo {
  email: string;
  name?: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: UserInfo;
}

// ===== Remediation Types =====

export interface RemediationRequest {
  finding_id: string;
  is_bulk?: boolean;
  pattern_type?: string;
}

export interface RemediationResponse {
  remediation: string;
  source: string;
}

// ===== Filter Types =====

export interface FilterOptions {
  severities: string[];
  resource_types: string[];
}

// ===== Pattern Types =====

export type PatternType =
  | 'cve_and_resource_type'
  | 'same_cve_all_resources'
  | 'same_package_and_version'
  | 'same_lambda_layer'
  | 'same_package_version_and_layer';

// ===== Rule Recommendation Types =====

export interface RuleRecommendation {
  type: string;
  pattern: string;
  condition: Record<string, any>;
  decision: string;
  confidence: number;
  sample_size: number;
  rationale: string;
  rule_code: string;
}

export interface ApproveRuleRequest {
  recommendation: RuleRecommendation;
}
