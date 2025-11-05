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
            imported_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Store analyst decisions
    c.execute("""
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
        # Get next untriaged finding (default behavior)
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

    conn.close()

    stats = {
        "total": total,
        "done": done,
        "remaining": total - done,
        "auto_classified": auto_classified,
        "manual_needed": total - auto_classified,
        "percent_complete": round(done / total * 100, 1) if total > 0 else 0,
    }

    return render_template(
        "triage.html",
        finding=current_finding,
        stats=stats,
        recent=recent_decisions,
        templates=templates,
    )


@app.route("/findings")
def findings_list():
    """List all findings with filtering and pagination."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # Get query parameters
    section = request.args.get("section", "untriaged")  # untriaged or triaged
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
                   td.decision, td.analyst_name, td.decided_at
            FROM findings f
            {join_clause}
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
        (finding_id, decision, rationale, confidence, analyst_name, time_spent_seconds)
        VALUES (?, ?, ?, ?, ?, ?)
    """,
        (
            data["finding_id"],
            data["decision"],
            data["rationale"],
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


@app.route("/bulk_action", methods=["POST"])
def bulk_action():
    """Apply decision to similar findings."""
    data = request.json

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # Find similar findings based on pattern
    # Default: CVE + resource_type (most common safe pattern)
    if data["pattern_type"] == "cve_and_resource_type":
        c.execute(
            """
            SELECT id, resource_id FROM findings
            WHERE cve_id = ? AND resource_type = ?
        """,
            (data["cve_id"], data["resource_type"]),
        )

    elif data["pattern_type"] == "same_cve_all_resources":
        # Use with caution - applies across all resource types
        c.execute(
            """
            SELECT id, resource_id FROM findings
            WHERE cve_id = ?
        """,
            (data["cve_id"],),
        )

    elif data["pattern_type"] == "same_package_and_resource":
        c.execute(
            """
            SELECT id, resource_id FROM findings
            WHERE package_name = ? AND cve_id = ? AND resource_type = ?
        """,
            (data["package_name"], data["cve_id"], data["resource_type"]),
        )

    elif data["pattern_type"] == "same_package_version":
        # Same package/version across same resource type
        c.execute(
            """
            SELECT id, resource_id FROM findings
            WHERE package_name = ? AND package_version = ? AND resource_type = ?
        """,
            (data["package_name"], data["package_version"], data["resource_type"]),
        )

    elif data["pattern_type"] == "same_lambda_layer":
        # Match all findings from the same Lambda layer
        c.execute(
            """
            SELECT id, resource_id FROM findings
            WHERE source_lambda_layer_arn = ? AND source_lambda_layer_arn != ''
        """,
            (data.get("source_lambda_layer_arn", ""),),
        )

    similar_findings = c.fetchall()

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
