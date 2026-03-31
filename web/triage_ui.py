import sys
import os

# Add the parent directory to the Python path to allow importing modules from 'src'
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

"""
Fast manual vulnerability triage interface.

Goal: Make manual review as fast as possible while capturing high-quality
training data for future DeBERTa model.
"""

from flask import (
    Flask,
    render_template,
    request,
    jsonify,
    redirect,
    Response,
    stream_with_context,
    session,
    url_for,
)
import sqlite3
import json
import os
import time
import queue
import threading
from datetime import datetime, timedelta
from src.integrations import PluginManager, TicketData, TicketCreationMode
from src.auth import OAuthManager, get_current_user, is_authenticated

app = Flask(__name__)

# Make Python's min function available in Jinja templates
app.jinja_env.globals['min'] = min

# Configure Flask session
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
app.config['SESSION_COOKIE_SECURE'] = os.environ.get('FLASK_ENV') == 'production'
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(
    hours=int(os.environ.get('SESSION_LIFETIME_HOURS', '8'))
)

# Initialize OAuth if authentication is enabled
AUTH_ENABLED = os.environ.get('ENABLE_AUTH', 'false').lower() == 'true'
oauth_manager = None

if AUTH_ENABLED:
    provider = os.environ.get('OAUTH_PROVIDER', 'okta')
    oauth_manager = OAuthManager(app, provider=provider)

# Database path from environment variable
# Defaults to 'output/triage.db' for local development
# Set to '/mnt/efs/triage.db' for Lambda deployment
DB_PATH = os.environ.get("DB_PATH", "output/triage.db")

# Plugin manager for ticketing integrations
plugin_manager = PluginManager()

# Global queue for streaming logs to frontend
log_queue = queue.Queue()
log_lock = threading.Lock()


def init_db():
    """Initialize SQLite database for triage decisions."""
    # Ensure directory exists
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # Store all findings
    c.execute("""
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
            imported_at DATETIME DEFAULT CURRENT_TIMESTAMP,

            -- Finding lifecycle tracking
            archived BOOLEAN DEFAULT 0,
            archived_at DATETIME,
            previous_status TEXT,
            status_updated_at DATETIME,

            -- Rich context fields for pre-triage
            description TEXT,
            cvss_adjustments TEXT,
            package_remediation TEXT,
            resource_tags TEXT,
            vpc_id TEXT,
            subnet_id TEXT,
            has_public_ip BOOLEAN,
            iam_role TEXT,
            platform TEXT,
            image_id TEXT,
            resource_name TEXT,
            repository_name TEXT,
            image_tags TEXT,
            raw_finding TEXT
        )
    """)

    # Store analyst decisions
    c.execute("""
        CREATE TABLE IF NOT EXISTS triage_decisions (
            finding_id TEXT PRIMARY KEY,
            decision TEXT NOT NULL,
            rationale TEXT NOT NULL,
            remediation_steps TEXT,
            confidence REAL,
            analyst_name TEXT,
            time_spent_seconds INTEGER,
            decided_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (finding_id) REFERENCES findings(id)
        )
    """)

    # Track common rationale patterns for templates
    c.execute("""
        CREATE TABLE IF NOT EXISTS rationale_templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pattern TEXT UNIQUE,
            template TEXT,
            use_count INTEGER DEFAULT 0
        )
    """)

    # Track ticket integrations (which findings have tickets)
    c.execute("""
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
    """)

    # Log all ticket operations for debugging
    c.execute("""
        CREATE TABLE IF NOT EXISTS ticket_operations_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            operation_type TEXT NOT NULL,
            plugin_name TEXT,
            message TEXT NOT NULL,
            level TEXT DEFAULT 'info',
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            details TEXT
        )
    """)

    # Pre-triage suggestions (AI-generated recommendations)
    c.execute("""
        CREATE TABLE IF NOT EXISTS pre_triage_suggestions (
            finding_id TEXT PRIMARY KEY,
            suggested_decision TEXT NOT NULL,
            suggested_rationale TEXT NOT NULL,
            confidence REAL NOT NULL,
            group_key TEXT NOT NULL,
            representative_finding_id TEXT,
            similar_findings_count INTEGER,
            historical_examples_count INTEGER,
            bedrock_cost REAL,
            bedrock_input_tokens INTEGER,
            bedrock_output_tokens INTEGER,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (finding_id) REFERENCES findings(id)
        )
    """)

    c.execute("CREATE INDEX IF NOT EXISTS idx_group_key ON pre_triage_suggestions(group_key)")

    # Track accuracy of pre-triage suggestions
    c.execute("""
        CREATE TABLE IF NOT EXISTS suggestion_accuracy (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            finding_id TEXT NOT NULL,
            suggested_decision TEXT NOT NULL,
            actual_decision TEXT NOT NULL,
            confidence REAL NOT NULL,
            was_correct BOOLEAN NOT NULL,
            group_key TEXT NOT NULL,
            analyst_name TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (finding_id) REFERENCES findings(id)
        )
    """)

    c.execute("CREATE INDEX IF NOT EXISTS idx_was_correct ON suggestion_accuracy(was_correct)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_confidence ON suggestion_accuracy(confidence)")

    # Track finding status changes for audit trail
    c.execute("""
        CREATE TABLE IF NOT EXISTS finding_status_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            finding_id TEXT NOT NULL,
            old_status TEXT,
            new_status TEXT NOT NULL,
            changed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            changed_by TEXT NOT NULL,
            notes TEXT,
            FOREIGN KEY (finding_id) REFERENCES findings(id)
        )
    """)

    c.execute("CREATE INDEX IF NOT EXISTS idx_finding_history ON finding_status_history(finding_id)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_status_changed_at ON finding_status_history(changed_at)")

    conn.commit()
    conn.close()


# Initialize database when module is loaded
init_db()


# ============================================================================
# Authentication Middleware
# ============================================================================


@app.before_request
def check_authentication():
    """
    Enforce authentication on all routes (production only).

    Skips if AUTH_ENABLED=false (local development).
    Allows unauthenticated access to login/callback/static routes.
    """
    if not AUTH_ENABLED:
        return None  # Skip auth in development

    # Allow unauthenticated access to these routes
    if request.endpoint in ['login', 'auth_callback', 'logout', 'static']:
        return None

    # Check if user is authenticated
    if not is_authenticated():
        # Store the original URL to redirect after login
        session['next_url'] = request.url
        return redirect('/login')


# ============================================================================
# Authentication Routes
# ============================================================================


@app.route('/login')
def login():
    """Display login page or redirect to OAuth if already authenticated."""
    if is_authenticated():
        return redirect('/')

    if AUTH_ENABLED:
        provider = os.environ.get('OAUTH_PROVIDER', 'okta').title()
        return render_template('login.html', provider_name=provider)
    else:
        # Auth not enabled, redirect to home
        return redirect('/')


@app.route('/auth/start_oauth')
def start_oauth():
    """Initiate OAuth flow by redirecting to provider."""
    if not AUTH_ENABLED:
        return redirect('/')

    # Build callback URL
    callback_url = url_for('auth_callback', _external=True)

    # Redirect to OAuth provider
    return oauth_manager.client.authorize_redirect(callback_url)


@app.route('/auth/callback')
def auth_callback():
    """Handle OAuth callback and create session."""
    if not AUTH_ENABLED:
        return redirect('/')

    try:
        # Exchange code for token and get user info
        user_info = oauth_manager.handle_callback()

        # Validate email domain
        if not OAuthManager.validate_email_domain(user_info['email']):
            return render_template(
                'error.html',
                error_title='Access Denied',
                error_message=f"Email domain not allowed: {user_info['email']}"
            ), 403

        # Create session
        session.permanent = True  # Use PERMANENT_SESSION_LIFETIME
        session['user_email'] = user_info['email']
        session['user_name'] = user_info.get('name', user_info['email'])
        session['user_sub'] = user_info.get('sub', '')

        # Redirect to original URL or home
        next_url = session.pop('next_url', '/')
        return redirect(next_url)

    except Exception as e:
        return render_template(
            'error.html',
            error_title='Authentication Failed',
            error_message=str(e)
        ), 500


@app.route('/logout')
def logout():
    """Clear session and redirect to login."""
    session.clear()
    return redirect('/login' if AUTH_ENABLED else '/')


def log_ticket_operation(
    operation_type, plugin_name, message, level="info", details=None
):
    """
    Log ticket operation to database and stream to frontend.

    Args:
        operation_type: Type of operation (e.g., 'create_ticket', 'oauth', 'bulk_create')
        plugin_name: Name of the plugin (e.g., 'jira')
        message: Log message
        level: Log level (info, warning, error, debug)
        details: Additional JSON-serializable details
    """
    # Write to database
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        """
        INSERT INTO ticket_operations_log (operation_type, plugin_name, message, level, details)
        VALUES (?, ?, ?, ?, ?)
    """,
        (
            operation_type,
            plugin_name,
            message,
            level,
            json.dumps(details) if details else None,
        ),
    )
    conn.commit()
    conn.close()

    # Send to log queue for real-time streaming
    log_entry = {
        "timestamp": datetime.now().isoformat(),
        "operation": operation_type,
        "plugin": plugin_name,
        "level": level,
        "message": message,
    }
    try:
        log_queue.put_nowait(log_entry)
    except queue.Full:
        pass  # Don't block if queue is full


def enrich_finding(finding_row):
    """
    Enrich a finding dict with parsed JSON fields and derived values.

    Args:
        finding_row: sqlite3.Row object from database query

    Returns:
        Dict with enriched finding data
    """
    if not finding_row:
        return None

    finding = dict(finding_row)

    # Parse JSON fields
    try:
        finding['resource_tags_parsed'] = json.loads(finding.get('resource_tags', '{}'))
    except (json.JSONDecodeError, TypeError):
        finding['resource_tags_parsed'] = {}

    try:
        finding['cvss_adjustments_parsed'] = json.loads(finding.get('cvss_adjustments', '[]'))
    except (json.JSONDecodeError, TypeError):
        finding['cvss_adjustments_parsed'] = []

    try:
        finding['image_tags_parsed'] = json.loads(finding.get('image_tags', '[]'))
    except (json.JSONDecodeError, TypeError):
        finding['image_tags_parsed'] = []

    # Create a summary of CVSS adjustments for display
    if finding['cvss_adjustments_parsed']:
        adjustments_summary = []
        for adj in finding['cvss_adjustments_parsed']:
            metric = adj.get('metric', '')
            reason = adj.get('reason', '')
            if reason:
                adjustments_summary.append(reason)
        finding['cvss_adjustments_summary'] = '; '.join(adjustments_summary)
    else:
        finding['cvss_adjustments_summary'] = ''

    return finding


@app.route("/")
def index():
    """Main triage interface."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # Get statistics
    c.execute("SELECT COUNT(*) as total FROM findings")
    total = c.fetchone()["total"]

    c.execute("SELECT COUNT(*) as done FROM triage_decisions")
    done = c.fetchone()["done"]

    c.execute("""
        SELECT COUNT(*) as auto_classified
        FROM findings
        WHERE rule_decision IS NOT NULL
    """)
    auto_classified = c.fetchone()["auto_classified"]

    # Get finding to review
    finding_id = request.args.get("finding_id")
    skip = request.args.get("skip") == "true"

    if finding_id:
        # Load specific finding by ID (for deeplinks)
        c.execute("SELECT f.* FROM findings f WHERE f.id = ?", (finding_id,))
        current_finding = c.fetchone()

        # If not found or already triaged, fall back to next untriaged
        if not current_finding:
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
            current_finding = c.fetchone()
    else:
        # Get next untriaged finding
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
            # Default: highest priority (by score, prioritizing non-rule findings)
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
        current_finding = c.fetchone()

    # Get recent decisions for reference
    c.execute("""
        SELECT f.package_name, f.cve_id, td.decision, td.rationale
        FROM triage_decisions td
        JOIN findings f ON td.finding_id = f.id
        ORDER BY td.decided_at DESC
        LIMIT 5
    """)
    recent_decisions = c.fetchall()

    # Get rationale templates
    c.execute("""
        SELECT pattern, template
        FROM rationale_templates
        ORDER BY use_count DESC
        LIMIT 10
    """)
    templates = c.fetchall()

    # Check for pre-triage suggestion
    suggestion = None
    if current_finding:
        c.execute("""
            SELECT
                suggested_decision,
                suggested_rationale,
                confidence,
                group_key,
                similar_findings_count,
                historical_examples_count
            FROM pre_triage_suggestions
            WHERE finding_id = ?
        """, (current_finding['id'],))
        suggestion = c.fetchone()

    conn.close()

    stats = {
        "total": total,
        "done": done,
        "remaining": total - done,
        "auto_classified": auto_classified,
        "manual_needed": total - auto_classified,
        "percent_complete": round(done / total * 100, 1) if total > 0 else 0,
    }

    # Check if Jira is configured
    jira_configured = False
    try:
        jira_plugin = plugin_manager.get_plugin("jira")
        jira_configured = jira_plugin is not None
    except Exception:
        pass

    return render_template(
        "triage.html",
        finding=enrich_finding(current_finding),
        stats=stats,
        recent=recent_decisions,
        templates=templates,
        suggestion=dict(suggestion) if suggestion else None,
        jira_configured=jira_configured,
    )


@app.route("/findings")
def findings_list():
    """List all findings with filtering and pagination."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # Get query parameters
    section = request.args.get("section", "untriaged")  # untriaged or triaged
    grouped = request.args.get("grouped", "false").lower() == "true"
    page = int(request.args.get("page", 1))
    severity = request.args.get("severity", "")
    resource_type = request.args.get("resource_type", "")
    package_name = request.args.get("package_name", "")

    page_size = 50
    offset = (page - 1) * page_size

    # Base query parts
    where_clauses = []
    params = []

    # Section filter (untriaged vs triaged)
    if section == "untriaged":
        join_clause = "LEFT JOIN triage_decisions td ON f.id = td.finding_id"
        where_clauses.append("td.finding_id IS NULL")
    else:  # triaged
        join_clause = "INNER JOIN triage_decisions td ON f.id = td.finding_id"

    # Apply filters
    if severity:
        where_clauses.append("f.severity = ?")
        params.append(severity)

    if resource_type:
        where_clauses.append("f.resource_type = ?")
        params.append(resource_type)

    if package_name:
        where_clauses.append("f.package_name LIKE ?")
        params.append(f"%{package_name}%")

    # Build WHERE clause
    where_sql = "WHERE " + " AND ".join(where_clauses) if where_clauses else ""

    # Handle grouped view for untriaged findings
    if grouped and section == "untriaged":
        # Fetch ALL untriaged findings (with filters) for grouping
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
        all_findings = [dict(row) for row in c.fetchall()]

        # Build groups
        groups, ungrouped = build_untriaged_groups(all_findings, c)

        # Get total count
        total_count = len(all_findings)

        # Get unique values for filter dropdowns
        c.execute("SELECT DISTINCT severity FROM findings ORDER BY severity")
        severities = [row["severity"] for row in c.fetchall() if row["severity"]]

        c.execute("SELECT DISTINCT resource_type FROM findings ORDER BY resource_type")
        resource_types = [
            row["resource_type"] for row in c.fetchall() if row["resource_type"]
        ]

        conn.close()

        return render_template(
            "findings_list.html",
            groups=groups,
            ungrouped=ungrouped,
            section=section,
            grouped=True,
            total_count=total_count,
            # Filters
            severity=severity,
            resource_type=resource_type,
            package_name=package_name,
            # Filter options
            severities=severities,
            resource_types=resource_types,
        )

    # Standard paginated view (ungrouped or triaged)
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

    # Get unique values for filter dropdowns
    c.execute("SELECT DISTINCT severity FROM findings ORDER BY severity")
    severities = [row["severity"] for row in c.fetchall() if row["severity"]]

    c.execute("SELECT DISTINCT resource_type FROM findings ORDER BY resource_type")
    resource_types = [
        row["resource_type"] for row in c.fetchall() if row["resource_type"]
    ]

    conn.close()

    return render_template(
        "findings_list.html",
        findings=findings,
        section=section,
        grouped=False,
        page=page,
        total_pages=total_pages,
        total_count=total_count,
        page_size=page_size,
        # Filters
        severity=severity,
        resource_type=resource_type,
        package_name=package_name,
        # Filter options
        severities=severities,
        resource_types=resource_types,
    )


@app.route("/submit_decision", methods=["POST"])
def submit_decision():
    """Record analyst's triage decision."""
    data = request.json

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # Store decision
    c.execute(
        """
        INSERT OR REPLACE INTO triage_decisions
        (finding_id, decision, rationale, remediation_steps, confidence, analyst_name, time_spent_seconds)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """,
        (
            data["finding_id"],
            data["decision"],
            data["rationale"],
            data.get("remediation_steps", ""),
            data.get("confidence", 1.0),
            get_current_user(),  # Get from OAuth session or 'analyst' if not authenticated
            data.get("time_spent", 0),
        ),
    )

    # Update finding status
    c.execute(
        """
        UPDATE findings
        SET status = 'reviewed'
        WHERE id = ?
    """,
        (data["finding_id"],),
    )

    # Update or create rationale template
    if data.get("save_as_template"):
        c.execute(
            """
            INSERT INTO rationale_templates (pattern, template, use_count)
            VALUES (?, ?, 1)
            ON CONFLICT(pattern) DO UPDATE SET use_count = use_count + 1
        """,
            (data.get("template_name", "Custom"), data["rationale"]),
        )

    # Track accuracy of pre-triage suggestion (if one existed)
    c.execute(
        """
        SELECT suggested_decision, confidence, group_key
        FROM pre_triage_suggestions
        WHERE finding_id = ?
    """,
        (data["finding_id"],),
    )
    suggestion = c.fetchone()

    if suggestion:
        suggested_decision, confidence, group_key = suggestion
        was_correct = (suggested_decision == data["decision"])

        c.execute(
            """
            INSERT INTO suggestion_accuracy
            (finding_id, suggested_decision, actual_decision, confidence,
             was_correct, group_key, analyst_name)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
            (
                data["finding_id"],
                suggested_decision,
                data["decision"],
                confidence,
                was_correct,
                group_key,
                get_current_user(),
            ),
        )

        logger.info(
            f"Suggestion accuracy tracked: {'✓' if was_correct else '✗'} "
            f"(confidence: {confidence:.2f}, group: {group_key})"
        )

    conn.commit()

    # Get next finding count
    c.execute("""
        SELECT COUNT(*) as remaining
        FROM findings f
        LEFT JOIN triage_decisions td ON f.id = td.finding_id
        WHERE td.finding_id IS NULL
    """)
    remaining = c.fetchone()[0]

    conn.close()

    return jsonify({"status": "success", "remaining": remaining})


@app.route("/bulk_preview", methods=["POST"])
def bulk_preview():
    """Preview how many findings would be affected by bulk action."""
    data = request.json

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # Query to get full finding details (not just counts)
    if data["pattern_type"] == "cve_and_resource_type":
        c.execute(
            """
            SELECT id, package_name, package_version, cve_id, resource_id, severity, resource_type
            FROM findings
            WHERE cve_id = ? AND resource_type = ?
            LIMIT 100
        """,
            (data["cve_id"], data["resource_type"]),
        )

    elif data["pattern_type"] == "same_cve_all_resources":
        c.execute(
            """
            SELECT id, package_name, package_version, cve_id, resource_id, severity, resource_type
            FROM findings
            WHERE cve_id = ?
            LIMIT 100
        """,
            (data["cve_id"],),
        )

    elif data["pattern_type"] == "same_package_and_resource":
        c.execute(
            """
            SELECT id, package_name, package_version, cve_id, resource_id, severity, resource_type
            FROM findings
            WHERE package_name = ? AND cve_id = ? AND resource_type = ?
            LIMIT 100
        """,
            (data["package_name"], data["cve_id"], data["resource_type"]),
        )

    elif data["pattern_type"] == "same_lambda_layer":
        # Match all findings from the same Lambda layer
        c.execute(
            """
            SELECT id, package_name, package_version, cve_id, resource_id, severity, resource_type
            FROM findings
            WHERE source_lambda_layer_arn = ? AND source_lambda_layer_arn != ''
            LIMIT 100
        """,
            (data.get("source_lambda_layer_arn", ""),),
        )

    findings = c.fetchall()

    # Convert to list of dicts
    findings_list = [dict(f) for f in findings]

    # Calculate breakdown by resource type
    breakdown = {}
    for f in findings_list:
        rt = f["resource_type"]
        breakdown[rt] = breakdown.get(rt, 0) + 1

    breakdown_list = [
        {"resource_type": rt, "count": count} for rt, count in breakdown.items()
    ]

    # Get total count (may be more than 100 if we hit the limit)
    total_count = len(findings_list)

    conn.close()

    return jsonify(
        {
            "total": total_count,
            "breakdown": breakdown_list,
            "findings": findings_list,  # NEW: Full finding details for tooltip
        }
    )


def find_similar_findings_by_pattern(pattern_type, pattern_data, cursor, columns="id, resource_id"):
    """
    Reusable function to find similar findings based on pattern type.

    Args:
        pattern_type: Type of pattern to match
        pattern_data: Dict with pattern parameters (cve_id, package_name, etc.)
        cursor: SQLite cursor
        columns: Columns to select (default: "id, resource_id")

    Returns:
        List of matching findings
    """
    if pattern_type == "cve_and_resource_type":
        cursor.execute(
            f"""
            SELECT {columns} FROM findings
            WHERE cve_id = ? AND resource_type = ?
        """,
            (pattern_data["cve_id"], pattern_data["resource_type"]),
        )

    elif pattern_type == "same_cve_all_resources":
        cursor.execute(
            f"""
            SELECT {columns} FROM findings
            WHERE cve_id = ?
        """,
            (pattern_data["cve_id"],),
        )

    elif pattern_type == "same_package_and_resource":
        cursor.execute(
            f"""
            SELECT {columns} FROM findings
            WHERE package_name = ? AND cve_id = ? AND resource_type = ?
        """,
            (pattern_data["package_name"], pattern_data["cve_id"], pattern_data["resource_type"]),
        )

    elif pattern_type == "same_package_version":
        cursor.execute(
            f"""
            SELECT {columns} FROM findings
            WHERE package_name = ? AND package_version = ? AND resource_type = ?
        """,
            (pattern_data["package_name"], pattern_data["package_version"], pattern_data["resource_type"]),
        )

    elif pattern_type == "same_package_and_version":
        cursor.execute(
            f"""
            SELECT {columns} FROM findings
            WHERE package_name = ? AND package_version = ?
        """,
            (pattern_data["package_name"], pattern_data["package_version"]),
        )

    elif pattern_type == "same_lambda_layer":
        cursor.execute(
            f"""
            SELECT {columns} FROM findings
            WHERE source_lambda_layer_arn = ? AND source_lambda_layer_arn != ''
        """,
            (pattern_data.get("source_lambda_layer_arn", ""),),
        )

    elif pattern_type == "same_package_version_and_layer":
        cursor.execute(
            f"""
            SELECT {columns} FROM findings
            WHERE package_name = ?
              AND package_version = ?
              AND source_lambda_layer_arn = ?
              AND source_lambda_layer_arn != ''
        """,
            (
                pattern_data["package_name"],
                pattern_data["package_version"],
                pattern_data.get("source_lambda_layer_arn", ""),
            ),
        )

    return cursor.fetchall()


def build_untriaged_groups(findings, cursor):
    """
    Group untriaged findings by similarity patterns.

    Groups findings using pattern-matching logic in priority order:
    1. Same Lambda layer (most specific)
    2. Same CVE + Package + Resource type
    3. Same CVE + Resource type
    4. Same Package/Version + Resource type

    Args:
        findings: List of findings to group
        cursor: SQLite cursor for querying similar findings

    Returns:
        List of group dicts with metadata
    """
    groups = []
    processed_ids = set()

    # Convert findings to dict for easier access
    findings_dict = {f['id']: dict(f) for f in findings}

    # Priority 1: Group by Lambda layer
    for finding in findings:
        if finding['id'] in processed_ids:
            continue

        if finding.get('source_lambda_layer_arn'):
            layer_arn = finding['source_lambda_layer_arn']

            # Find all findings with same layer
            similar = find_similar_findings_by_pattern(
                "same_lambda_layer",
                {"source_lambda_layer_arn": layer_arn},
                cursor,
                columns="*"
            )

            if len(similar) > 1:  # Only group if multiple findings
                group_findings = [dict(f) for f in similar]
                for f in group_findings:
                    processed_ids.add(f['id'])

                # Build group metadata
                groups.append(_build_group_metadata(
                    group_findings,
                    "same_lambda_layer",
                    f"Lambda Layer: ...{layer_arn[-20:]}",
                    {"source_lambda_layer_arn": layer_arn}
                ))

    # Priority 2: Group by CVE + Package + Resource
    for finding in findings:
        if finding['id'] in processed_ids:
            continue

        if finding.get('cve_id') and finding.get('package_name'):
            similar = find_similar_findings_by_pattern(
                "same_package_and_resource",
                {
                    "cve_id": finding['cve_id'],
                    "package_name": finding['package_name'],
                    "resource_type": finding['resource_type']
                },
                cursor,
                columns="*"
            )

            if len(similar) > 1:
                group_findings = [dict(f) for f in similar]
                for f in group_findings:
                    processed_ids.add(f['id'])

                groups.append(_build_group_metadata(
                    group_findings,
                    "same_package_and_resource",
                    f"{finding['cve_id']} in {finding['package_name']} ({finding['resource_type']})",
                    {
                        "cve_id": finding['cve_id'],
                        "package_name": finding['package_name'],
                        "resource_type": finding['resource_type']
                    }
                ))

    # Priority 3: Group by CVE + Resource type
    for finding in findings:
        if finding['id'] in processed_ids:
            continue

        if finding.get('cve_id'):
            similar = find_similar_findings_by_pattern(
                "cve_and_resource_type",
                {
                    "cve_id": finding['cve_id'],
                    "resource_type": finding['resource_type']
                },
                cursor,
                columns="*"
            )

            if len(similar) > 1:
                group_findings = [dict(f) for f in similar]
                for f in group_findings:
                    processed_ids.add(f['id'])

                groups.append(_build_group_metadata(
                    group_findings,
                    "cve_and_resource_type",
                    f"{finding['cve_id']} ({finding['resource_type']})",
                    {
                        "cve_id": finding['cve_id'],
                        "resource_type": finding['resource_type']
                    }
                ))

    # Priority 4: Group by Package/Version + Resource type
    for finding in findings:
        if finding['id'] in processed_ids:
            continue

        if finding.get('package_name') and finding.get('package_version'):
            similar = find_similar_findings_by_pattern(
                "same_package_version",
                {
                    "package_name": finding['package_name'],
                    "package_version": finding['package_version'],
                    "resource_type": finding['resource_type']
                },
                cursor,
                columns="*"
            )

            if len(similar) > 1:
                group_findings = [dict(f) for f in similar]
                for f in group_findings:
                    processed_ids.add(f['id'])

                groups.append(_build_group_metadata(
                    group_findings,
                    "same_package_version",
                    f"{finding['package_name']} {finding['package_version']} ({finding['resource_type']})",
                    {
                        "package_name": finding['package_name'],
                        "package_version": finding['package_version'],
                        "resource_type": finding['resource_type']
                    }
                ))

    # Add ungrouped findings as individual "groups" (optional - for completeness)
    ungrouped = [dict(f) for f in findings if f['id'] not in processed_ids]

    return groups, ungrouped


def _build_group_metadata(group_findings, pattern_type, title, pattern_data):
    """Helper to build group metadata from findings list."""
    # Calculate inspector score range
    scores = [f['inspector_score'] for f in group_findings if f.get('inspector_score')]
    score_range = {
        'min': min(scores) if scores else 0,
        'max': max(scores) if scores else 0,
        'avg': sum(scores) / len(scores) if scores else 0
    }

    # Get unique resource types
    resource_types = sorted(set(f['resource_type'] for f in group_findings if f.get('resource_type')))

    # Get severity breakdown
    severity_counts = {}
    for f in group_findings:
        sev = f.get('severity', 'UNKNOWN')
        severity_counts[sev] = severity_counts.get(sev, 0) + 1

    return {
        'pattern_type': pattern_type,
        'pattern_data': pattern_data,
        'title': title,
        'count': len(group_findings),
        'findings': group_findings,
        'resource_types': resource_types,
        'score_range': score_range,
        'severity_counts': severity_counts
    }


@app.route("/bulk_action", methods=["POST"])
def bulk_action():
    """Apply decision to similar findings."""
    data = request.json

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # Find similar findings using reusable function
    similar_findings = find_similar_findings_by_pattern(data["pattern_type"], data, c)

    # Apply decision to all
    for finding in similar_findings:
        c.execute(
            """
            INSERT OR REPLACE INTO triage_decisions
            (finding_id, decision, rationale, analyst_name)
            VALUES (?, ?, ?, ?)
        """,
            (
                finding["id"],
                data["decision"],
                data["rationale"] + " [bulk applied]",
                get_current_user(),  # Get from OAuth session or 'analyst' if not authenticated
            ),
        )

        c.execute(
            'UPDATE findings SET status = "reviewed" WHERE id = ?', (finding["id"],)
        )

    conn.commit()

    # Get details of affected findings for response
    affected_resources = [f["resource_id"] for f in similar_findings]
    affected_finding_ids = [f["id"] for f in similar_findings]

    conn.close()

    return jsonify(
        {
            "status": "success",
            "count": len(similar_findings),
            "resources": affected_resources[:5],  # Return first 5 for display
            "finding_ids": affected_finding_ids,  # All finding IDs for ticket creation
        }
    )


@app.route("/export_training_data")
def export_training_data():
    """Export triage decisions as training data for DeBERTa."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    c.execute("""
        SELECT
            f.package_name,
            f.package_version,
            f.cve_id,
            f.severity,
            f.resource_type,
            f.vulnerability_type,
            f.inspector_score,
            td.decision as label,
            td.rationale
        FROM triage_decisions td
        JOIN findings f ON td.finding_id = f.id
    """)

    training_data = []
    for row in c.fetchall():
        # Format for text classification
        text = f"Package: {row['package_name']} {row['package_version']}, CVE: {row['cve_id']}, Severity: {row['severity']}, Resource: {row['resource_type']}, Type: {row['vulnerability_type']}"

        training_data.append(
            {"text": text, "label": row["label"], "rationale": row["rationale"]}
        )

    conn.close()

    # Save as JSON for Hugging Face datasets
    with open("output/training_data.json", "w") as f:
        json.dump(training_data, f, indent=2)

    return jsonify(
        {
            "status": "success",
            "count": len(training_data),
            "file": "output/training_data.json",
        }
    )


@app.route("/stats")
def stats():
    """Analytics on triage progress and patterns."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # Decision breakdown
    c.execute("""
        SELECT decision, COUNT(*) as count
        FROM triage_decisions
        GROUP BY decision
    """)
    decision_counts = dict(c.fetchall())

    # Average time per finding
    c.execute("""
        SELECT AVG(time_spent_seconds) as avg_time
        FROM triage_decisions
        WHERE time_spent_seconds > 0
    """)
    avg_time = c.fetchone()[0] or 0

    # Rule effectiveness
    c.execute("""
        SELECT
            f.rule_decision,
            td.decision as analyst_decision,
            COUNT(*) as count
        FROM findings f
        JOIN triage_decisions td ON f.id = td.finding_id
        WHERE f.rule_decision IS NOT NULL
        GROUP BY f.rule_decision, td.decision
    """)
    rule_accuracy = c.fetchall()

    conn.close()

    return jsonify(
        {
            "decisions": decision_counts,
            "avg_time_seconds": round(avg_time, 1),
            "rule_accuracy": rule_accuracy,
        }
    )


@app.route("/rule_recommendations")
def rule_recommendations():
    """Show recommended rules based on triage patterns."""
    from src.rule_recommender import RuleRecommender

    recommender = RuleRecommender()
    recommendations = recommender.analyze_patterns()

    return render_template("rule_recommendations.html", recommendations=recommendations)


@app.route("/pre_triage_stats")
def pre_triage_stats():
    """Dashboard showing pre-triage performance and cost savings."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # Overall accuracy
    c.execute("""
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN was_correct THEN 1 ELSE 0 END) as correct,
            AVG(confidence) as avg_confidence
        FROM suggestion_accuracy
    """)
    overall = c.fetchone()

    # Accuracy by decision type
    c.execute("""
        SELECT
            suggested_decision,
            COUNT(*) as total,
            SUM(CASE WHEN was_correct THEN 1 ELSE 0 END) as correct,
            ROUND(AVG(confidence), 2) as avg_confidence
        FROM suggestion_accuracy
        GROUP BY suggested_decision
    """)
    by_decision = c.fetchall()

    # Accuracy by confidence bucket
    c.execute("""
        SELECT
            CASE
                WHEN confidence >= 0.90 THEN '90-100%'
                WHEN confidence >= 0.80 THEN '80-90%'
                WHEN confidence >= 0.70 THEN '70-80%'
                ELSE '<70%'
            END as bucket,
            COUNT(*) as total,
            SUM(CASE WHEN was_correct THEN 1 ELSE 0 END) as correct
        FROM suggestion_accuracy
        GROUP BY bucket
        ORDER BY bucket DESC
    """)
    by_confidence = c.fetchall()

    # Cost statistics
    c.execute("""
        SELECT
            COUNT(DISTINCT group_key) as unique_groups,
            COUNT(*) as total_suggestions,
            SUM(bedrock_cost) as total_cost,
            AVG(similar_findings_count) as avg_group_size
        FROM pre_triage_suggestions
    """)
    cost_stats = c.fetchone()

    conn.close()

    # Calculate cost savings
    total_cost = cost_stats['total_cost'] if cost_stats['total_cost'] else 0
    total_suggestions = cost_stats['total_suggestions'] if cost_stats['total_suggestions'] else 0

    if total_suggestions > 0:
        without_grouping_cost = total_suggestions * 0.015  # Estimate per-finding cost
        savings = without_grouping_cost - total_cost
        savings_pct = (savings / without_grouping_cost) * 100 if without_grouping_cost > 0 else 0
    else:
        savings = 0
        savings_pct = 0
        without_grouping_cost = 0

    return render_template(
        'pre_triage_stats.html',
        overall=overall,
        by_decision=by_decision,
        by_confidence=by_confidence,
        cost_stats=cost_stats,
        savings=savings,
        savings_pct=savings_pct,
        without_grouping_cost=without_grouping_cost
    )


@app.route("/approve_rule", methods=["POST"])
def approve_rule():
    """Approve a recommended rule."""
    from src.rule_recommender import RuleRecommender

    data = request.json
    recommender = RuleRecommender()
    recommender.save_recommendation(data["recommendation"], approved=True)

    return jsonify({"status": "success"})


# ============================================================================
# Ticketing Integration Endpoints
# ============================================================================


@app.route("/jira_oauth_start")
def jira_oauth_start():
    """Start Jira OAuth 2.0 flow."""
    try:
        log_ticket_operation("oauth", "jira", "Starting OAuth flow", "info")

        plugin = plugin_manager.get_plugin("jira")
        auth_url = plugin.get_auth_url()

        if not auth_url:
            log_ticket_operation(
                "oauth", "jira", "Failed to generate auth URL", "error"
            )
            return jsonify({"error": "Failed to generate auth URL"}), 500

        log_ticket_operation("oauth", "jira", f"Redirecting to: {auth_url}", "debug")
        return redirect(auth_url)

    except Exception as e:
        log_ticket_operation("oauth", "jira", f"OAuth start failed: {str(e)}", "error")
        return jsonify({"error": str(e)}), 500


@app.route("/jira_oauth_callback")
def jira_oauth_callback():
    """Handle Jira OAuth 2.0 callback."""
    try:
        log_ticket_operation("oauth", "jira", "Received OAuth callback", "info")

        # Get authorization code from callback
        code = request.args.get("code")
        if not code:
            error = request.args.get("error", "Unknown error")
            log_ticket_operation(
                "oauth", "jira", f"OAuth callback error: {error}", "error"
            )
            return f"OAuth failed: {error}", 400

        # Exchange code for token
        plugin = plugin_manager.get_plugin("jira")
        success = plugin.handle_auth_callback(
            {"code": code, "authorization_response": request.url}
        )

        if success:
            log_ticket_operation(
                "oauth", "jira", "OAuth completed successfully", "info"
            )
            return """
                <html>
                    <body>
                        <h2>Jira Authentication Successful!</h2>
                        <p>You can now close this window and return to Castalia.</p>
                        <script>
                            setTimeout(() => window.close(), 2000);
                        </script>
                    </body>
                </html>
            """
        else:
            log_ticket_operation(
                "oauth", "jira", "OAuth token exchange failed", "error"
            )
            return "OAuth failed: Could not exchange token", 500

    except Exception as e:
        log_ticket_operation(
            "oauth", "jira", f"OAuth callback failed: {str(e)}", "error"
        )
        return f"OAuth failed: {str(e)}", 500


@app.route("/suggest_remediation", methods=["POST"])
def suggest_remediation():
    """Generate AI-assisted remediation suggestion using AWS Bedrock."""
    try:
        data = request.json
        finding_id = data.get("finding_id")

        log_ticket_operation(
            "suggest_remediation",
            "bedrock",
            f"Generating suggestion for {finding_id}",
            "info",
        )

        # Get finding details
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute("SELECT * FROM findings WHERE id = ?", (finding_id,))
        finding = c.fetchone()
        conn.close()

        if not finding:
            log_ticket_operation(
                "suggest_remediation",
                "bedrock",
                f"Finding not found: {finding_id}",
                "error",
            )
            return jsonify({"error": "Finding not found"}), 404

        # Build finding data dict
        finding_data = {
            "cve_id": finding["cve_id"],
            "package_name": finding["package_name"],
            "package_version": finding["package_version"],
            "severity": finding["severity"],
            "resource_type": finding["resource_type"],
            "resource_id": finding["resource_id"],
            "file_path": finding.get("file_path"),
            "fixed_version": finding.get("fixed_version"),
            "source_lambda_layer_arn": finding.get("source_lambda_layer_arn"),
        }

        # Generate suggestion
        from src.remediation_suggester import BedrockRemediationSuggester

        suggester = BedrockRemediationSuggester(db_path=DB_PATH)
        suggestion = suggester.generate_suggestion(finding_data)

        log_ticket_operation(
            "suggest_remediation",
            "bedrock",
            "Suggestion generated successfully",
            "info",
        )

        return jsonify({"status": "success", "suggestion": suggestion})

    except Exception as e:
        log_ticket_operation(
            "suggest_remediation", "bedrock", f"Exception: {str(e)}", "error"
        )
        return jsonify({"error": str(e)}), 500


@app.route("/create_ticket", methods=["POST"])
def create_ticket():
    """Create a single ticket for a finding."""
    try:
        data = request.json
        plugin_name = data.get("plugin", "jira")

        log_ticket_operation(
            "create_ticket",
            plugin_name,
            f"Creating ticket for finding {data['finding_id']}",
            "info",
        )

        # Get finding details
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute("SELECT * FROM findings WHERE id = ?", (data["finding_id"],))
        finding = c.fetchone()
        conn.close()

        if not finding:
            log_ticket_operation(
                "create_ticket",
                plugin_name,
                f"Finding not found: {data['finding_id']}",
                "error",
            )
            return jsonify({"error": "Finding not found"}), 404

        # Create logger callback
        def logger_callback(message, level):
            log_ticket_operation("create_ticket", plugin_name, message, level)

        # Get plugin and create ticket
        plugin = plugin_manager.get_plugin(plugin_name, logger_callback)

        ticket_data = TicketData(
            finding_id=finding["id"],
            package_name=finding["package_name"],
            package_version=finding["package_version"],
            cve_id=finding["cve_id"],
            severity=finding["severity"],
            resource_type=finding["resource_type"],
            resource_id=finding["resource_id"],
            file_path=finding.get("file_path"),
            source_lambda_layer_arn=finding.get("source_lambda_layer_arn"),
            inspector_score=finding["inspector_score"],
            inspector_arn=finding["id"],
            remediation_steps=data.get("remediation_steps", ""),
            analyst_name=get_current_user(),
        )

        result = plugin.create_ticket(ticket_data)

        if result.success:
            # Store in database
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute(
                """
                INSERT INTO ticket_integrations
                (finding_id, plugin_name, ticket_id, ticket_url, created_by, is_bulk_ticket)
                VALUES (?, ?, ?, ?, ?, 0)
            """,
                (
                    finding["id"],
                    plugin_name,
                    result.ticket_id,
                    result.ticket_url,
                    get_current_user(),  # Get from OAuth session or 'analyst' if not authenticated
                ),
            )

            # Save remediation steps to triage_decisions
            if data.get("remediation_steps"):
                c.execute(
                    """
                    UPDATE triage_decisions
                    SET remediation_steps = ?
                    WHERE finding_id = ?
                """,
                    (data["remediation_steps"], finding["id"]),
                )

            conn.commit()
            conn.close()

            log_ticket_operation(
                "create_ticket",
                plugin_name,
                f"Ticket created: {result.ticket_id}",
                "info",
            )

            return jsonify(
                {
                    "status": "success",
                    "ticket_id": result.ticket_id,
                    "ticket_url": result.ticket_url,
                }
            )
        else:
            log_ticket_operation(
                "create_ticket",
                plugin_name,
                f"Ticket creation failed: {result.error}",
                "error",
            )
            return jsonify({"error": result.error}), 500

    except Exception as e:
        log_ticket_operation(
            "create_ticket", plugin_name, f"Exception: {str(e)}", "error"
        )
        return jsonify({"error": str(e)}), 500


@app.route("/bulk_create_tickets", methods=["POST"])
def bulk_create_tickets():
    """Create tickets for multiple findings."""
    try:
        data = request.json
        plugin_name = data.get("plugin", "jira")
        mode = TicketCreationMode(data.get("mode", "individual"))
        finding_ids = data.get("finding_ids", [])

        log_ticket_operation(
            "bulk_create",
            plugin_name,
            f"Creating {mode.value} tickets for {len(finding_ids)} findings",
            "info",
        )

        # Get findings
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()

        placeholders = ",".join("?" * len(finding_ids))
        c.execute(f"SELECT * FROM findings WHERE id IN ({placeholders})", finding_ids)
        findings = c.fetchall()
        conn.close()

        if not findings:
            log_ticket_operation(
                "bulk_create", plugin_name, "No findings found", "error"
            )
            return jsonify({"error": "No findings found"}), 404

        # Create logger callback
        def logger_callback(message, level):
            log_ticket_operation("bulk_create", plugin_name, message, level)

        # Get plugin
        plugin = plugin_manager.get_plugin(plugin_name, logger_callback)

        # Build ticket data list
        tickets_data = []
        for finding in findings:
            ticket_data = TicketData(
                finding_id=finding["id"],
                package_name=finding["package_name"],
                package_version=finding["package_version"],
                cve_id=finding["cve_id"],
                severity=finding["severity"],
                resource_type=finding["resource_type"],
                resource_id=finding["resource_id"],
                file_path=finding.get("file_path"),
                source_lambda_layer_arn=finding.get("source_lambda_layer_arn"),
                inspector_score=finding["inspector_score"],
                inspector_arn=finding["id"],
                remediation_steps=data.get("remediation_steps", ""),
                analyst_name=get_current_user(),
            )
            tickets_data.append(ticket_data)

        # Create tickets
        results = plugin.bulk_create_tickets(
            tickets_data,
            mode,
            bulk_title=data.get("bulk_title"),
            bulk_description=data.get("bulk_description"),
        )

        # Store results in database
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()

        success_count = 0
        for result in results:
            if result.success:
                c.execute(
                    """
                    INSERT INTO ticket_integrations
                    (finding_id, plugin_name, ticket_id, ticket_url, created_by, is_bulk_ticket)
                    VALUES (?, ?, ?, ?, ?, ?)
                """,
                    (
                        result.finding_id,
                        plugin_name,
                        result.ticket_id,
                        result.ticket_url,
                        get_current_user(),  # Get from OAuth session or 'analyst' if not authenticated
                        mode == TicketCreationMode.SINGLE_BULK,
                    ),
                )

                # Save remediation steps to triage_decisions
                if data.get("remediation_steps"):
                    c.execute(
                        """
                        UPDATE triage_decisions
                        SET remediation_steps = ?
                        WHERE finding_id = ?
                    """,
                        (data["remediation_steps"], result.finding_id),
                    )

                success_count += 1

        conn.commit()
        conn.close()

        log_ticket_operation(
            "bulk_create",
            plugin_name,
            f"Bulk creation complete: {success_count}/{len(results)} successful",
            "info",
        )

        return jsonify(
            {
                "status": "success",
                "success_count": success_count,
                "total_count": len(results),
                "results": [
                    {
                        "finding_id": r.finding_id,
                        "success": r.success,
                        "ticket_id": r.ticket_id,
                        "ticket_url": r.ticket_url,
                        "error": r.error,
                    }
                    for r in results
                ],
            }
        )

    except Exception as e:
        log_ticket_operation(
            "bulk_create", plugin_name, f"Exception: {str(e)}", "error"
        )
        return jsonify({"error": str(e)}), 500


@app.route("/ticket_status/<path:finding_id>")
def ticket_status(finding_id):
    """Get ticket status for a finding."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    c.execute(
        """
        SELECT * FROM ticket_integrations
        WHERE finding_id = ?
        ORDER BY created_at DESC
        LIMIT 1
    """,
        (finding_id,),
    )

    ticket = c.fetchone()
    conn.close()

    if ticket:
        return jsonify(
            {
                "has_ticket": True,
                "ticket_id": ticket["ticket_id"],
                "ticket_url": ticket["ticket_url"],
                "plugin": ticket["plugin_name"],
                "created_at": ticket["created_at"],
            }
        )
    else:
        return jsonify({"has_ticket": False})


@app.route("/validate_existing_ticket", methods=["POST"])
def validate_existing_ticket():
    """Validate an existing ticket and return its details."""
    try:
        data = request.json
        ticket_id = data.get("ticket_id")
        plugin_name = data.get("plugin", "jira")

        if not ticket_id:
            return jsonify({"error": "Ticket ID is required"}), 400

        log_ticket_operation(
            "validate_ticket",
            plugin_name,
            f"Validating ticket {ticket_id}",
            "info",
        )

        plugin = plugin_manager.get_plugin(plugin_name)
        if not plugin:
            return jsonify({"error": f"Plugin {plugin_name} not found"}), 404

        # Get ticket details
        ticket_details = plugin.get_ticket_details(ticket_id)

        if not ticket_details:
            log_ticket_operation(
                "validate_ticket",
                plugin_name,
                f"Ticket {ticket_id} not found",
                "error",
            )
            return jsonify({"error": "Ticket not found", "valid": False}), 404

        log_ticket_operation(
            "validate_ticket",
            plugin_name,
            f"Ticket {ticket_id} validated successfully",
            "info",
        )

        return jsonify({"valid": True, "ticket": ticket_details})

    except Exception as e:
        log_ticket_operation(
            "validate_ticket", plugin_name, f"Validation error: {str(e)}", "error"
        )
        return jsonify({"error": str(e), "valid": False}), 500


@app.route("/link_to_existing_ticket", methods=["POST"])
def link_to_existing_ticket():
    """Link a finding to an existing ticket."""
    try:
        data = request.json
        finding_id = data.get("finding_id")
        ticket_id = data.get("ticket_id")
        plugin_name = data.get("plugin", "jira")

        if not finding_id or not ticket_id:
            return jsonify({"error": "Finding ID and Ticket ID are required"}), 400

        log_ticket_operation(
            "link_existing",
            plugin_name,
            f"Linking finding {finding_id} to ticket {ticket_id}",
            "info",
        )

        # Get finding details
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute("SELECT * FROM findings WHERE id = ?", (finding_id,))
        finding = c.fetchone()

        if not finding:
            conn.close()
            log_ticket_operation(
                "link_existing",
                plugin_name,
                f"Finding not found: {finding_id}",
                "error",
            )
            return jsonify({"error": "Finding not found"}), 404

        # Get plugin
        plugin = plugin_manager.get_plugin(plugin_name)
        if not plugin:
            conn.close()
            return jsonify({"error": f"Plugin {plugin_name} not found"}), 404

        # Create TicketData object
        from src.integrations.base import TicketData

        ticket_data = TicketData(
            finding_id=finding["id"],
            cve_id=finding["cve_id"] or "N/A",
            package_name=finding["package_name"] or "Unknown",
            package_version=finding["package_version"] or "Unknown",
            severity=finding["severity"] or "MEDIUM",
            resource_type=finding["resource_type"] or "Unknown",
            resource_id=finding["resource_id"] or "Unknown",
            inspector_arn=finding["id"],
            inspector_score=finding.get("inspector_score", 0.0),
            file_path=finding.get("file_path"),
            source_lambda_layer_arn=finding.get("source_lambda_layer_arn"),
            remediation_steps="",  # Not needed for appending
            analyst_name=session.get("user_email", "unknown"),
        )

        # Append finding to existing ticket
        success = plugin.append_findings_to_ticket(ticket_id, [ticket_data])

        if not success:
            conn.close()
            log_ticket_operation(
                "link_existing",
                plugin_name,
                f"Failed to append finding to ticket {ticket_id}",
                "error",
            )
            return jsonify({"error": "Failed to append finding to ticket"}), 500

        # Get ticket URL
        ticket_details = plugin.get_ticket_details(ticket_id)
        ticket_url = ticket_details["url"] if ticket_details else None

        # Record in database
        c.execute(
            """
            INSERT INTO ticket_integrations
            (finding_id, plugin_name, ticket_id, ticket_url, created_by, is_bulk_ticket)
            VALUES (?, ?, ?, ?, ?, 0)
        """,
            (finding_id, plugin_name, ticket_id, ticket_url, session.get("user_email")),
        )

        # Optionally save remediation steps to triage_decisions
        if data.get("remediation_steps"):
            c.execute(
                """
                UPDATE triage_decisions
                SET remediation_steps = ?
                WHERE finding_id = ?
            """,
                (data["remediation_steps"], finding_id),
            )

        conn.commit()
        conn.close()

        log_ticket_operation(
            "link_existing",
            plugin_name,
            f"Successfully linked finding {finding_id} to ticket {ticket_id}",
            "info",
        )

        return jsonify({"success": True, "ticket_id": ticket_id, "ticket_url": ticket_url})

    except Exception as e:
        log_ticket_operation(
            "link_existing", plugin_name, f"Error linking to ticket: {str(e)}", "error"
        )
        return jsonify({"error": str(e)}), 500


@app.route("/bulk_link_to_existing_ticket", methods=["POST"])
def bulk_link_to_existing_ticket():
    """Link multiple findings to an existing ticket."""
    try:
        data = request.json
        finding_ids = data.get("finding_ids", [])
        ticket_id = data.get("ticket_id")
        plugin_name = data.get("plugin", "jira")

        if not finding_ids or not ticket_id:
            return jsonify({"error": "Finding IDs and Ticket ID are required"}), 400

        log_ticket_operation(
            "bulk_link_existing",
            plugin_name,
            f"Linking {len(finding_ids)} findings to ticket {ticket_id}",
            "info",
        )

        # Get findings
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()

        placeholders = ",".join("?" * len(finding_ids))
        c.execute(f"SELECT * FROM findings WHERE id IN ({placeholders})", finding_ids)
        findings = c.fetchall()

        if not findings:
            conn.close()
            log_ticket_operation(
                "bulk_link_existing", plugin_name, "No findings found", "error"
            )
            return jsonify({"error": "No findings found"}), 404

        # Get plugin
        plugin = plugin_manager.get_plugin(plugin_name)
        if not plugin:
            conn.close()
            return jsonify({"error": f"Plugin {plugin_name} not found"}), 404

        # Create TicketData objects
        from src.integrations.base import TicketData

        tickets_data = []
        for finding in findings:
            ticket_data = TicketData(
                finding_id=finding["id"],
                cve_id=finding["cve_id"] or "N/A",
                package_name=finding["package_name"] or "Unknown",
                package_version=finding["package_version"] or "Unknown",
                severity=finding["severity"] or "MEDIUM",
                resource_type=finding["resource_type"] or "Unknown",
                resource_id=finding["resource_id"] or "Unknown",
                inspector_arn=finding["id"],
                inspector_score=finding.get("inspector_score", 0.0),
                file_path=finding.get("file_path"),
                source_lambda_layer_arn=finding.get("source_lambda_layer_arn"),
                remediation_steps="",
                analyst_name=session.get("user_email", "unknown"),
            )
            tickets_data.append(ticket_data)

        # Append findings to existing ticket
        success = plugin.append_findings_to_ticket(ticket_id, tickets_data)

        if not success:
            conn.close()
            log_ticket_operation(
                "bulk_link_existing",
                plugin_name,
                f"Failed to append findings to ticket {ticket_id}",
                "error",
            )
            return jsonify({"error": "Failed to append findings to ticket"}), 500

        # Get ticket URL
        ticket_details = plugin.get_ticket_details(ticket_id)
        ticket_url = ticket_details["url"] if ticket_details else None

        # Record in database for all findings
        for finding_id in finding_ids:
            c.execute(
                """
                INSERT INTO ticket_integrations
                (finding_id, plugin_name, ticket_id, ticket_url, created_by, is_bulk_ticket)
                VALUES (?, ?, ?, ?, ?, 1)
            """,
                (finding_id, plugin_name, ticket_id, ticket_url, session.get("user_email")),
            )

            # Optionally save remediation steps to triage_decisions
            if data.get("remediation_steps"):
                c.execute(
                    """
                    UPDATE triage_decisions
                    SET remediation_steps = ?
                    WHERE finding_id = ?
                """,
                    (data["remediation_steps"], finding_id),
                )

        conn.commit()
        conn.close()

        log_ticket_operation(
            "bulk_link_existing",
            plugin_name,
            f"Successfully linked {len(finding_ids)} findings to ticket {ticket_id}",
            "info",
        )

        return jsonify(
            {
                "success": True,
                "ticket_id": ticket_id,
                "ticket_url": ticket_url,
                "count": len(finding_ids),
            }
        )

    except Exception as e:
        log_ticket_operation(
            "bulk_link_existing",
            plugin_name,
            f"Error bulk linking to ticket: {str(e)}",
            "error",
        )
        return jsonify({"error": str(e)}), 500


@app.route("/ticket_log_stream")
def ticket_log_stream():
    """Server-Sent Events stream for real-time ticket operation logs."""

    def generate():
        """Generate SSE events from log queue."""
        # Send initial connection message
        yield f"data: {json.dumps({'message': 'Connected to log stream', 'level': 'info'})}\n\n"

        while True:
            try:
                # Wait for log entry with timeout
                log_entry = log_queue.get(timeout=30)
                yield f"data: {json.dumps(log_entry)}\n\n"
            except queue.Empty:
                # Send keepalive
                yield f": keepalive\n\n"
            except GeneratorExit:
                break

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


if __name__ == "__main__":
    init_db()
    print("\n=== Vulnerability Triage Interface ===")
    print("Starting on http://localhost:5000")
    print("\nKeyboard shortcuts:")
    print("  1 = Relevant")
    print("  2 = Irrelevant")
    print("  3 = Mitigated")
    print("  n = Next finding")
    print("  b = Bulk apply to similar")
    print("\n")
    app.run(debug=True, port=6500)
