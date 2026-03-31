# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Castalia is an AWS Inspector vulnerability triage assistant that combines fast manual triage with ML-driven automation. The system builds training data while analysts work, then uses that data to auto-classify future findings.

**Two-Phase Approach:**
- Phase 1: Manual triage tool with rule-based pre-filtering (60-70% auto-classified)
- Phase 2: Fine-tuned DeBERTa classifier trained on analyst decisions (80-90% automation)

## Development Commands

### Local Development (Recommended: Justfile)

```bash
# See all available commands
just

# Setup environment (first time)
just setup

# Start native Python dev server (fastest iteration)
just dev

# Start production-like environment with Docker
just up

# Load sample data for local testing
just load-sample-data

# View database statistics
just db-stats
```

### Manual Setup (without Just)

```bash
# Setup
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Load sample data
python scripts/load_sample_data.py

# Start server
python web/triage_ui.py
# Open http://localhost:5000
```

### Testing and Code Quality

```bash
# Run tests
just test
# or: pytest tests/ -v

# Lint code
just lint

# Format code
just format
# or: black src/ web/
```

### Rule Recommendations and Training Data

```bash
# Generate rule recommendations from triage patterns
just recommend-rules
# or: python src/rule_recommender.py --analyze --min-confidence 0.85 --min-samples 5

# Export training data for DeBERTa
just export-training
```

### Database Management

```bash
# View database statistics
just db-stats

# Backup database
just backup-db
```

### AWS Deployment

**With standard AWS credentials:**

```bash
# Deploy infrastructure with Terraform (recommended)
just deploy-terraform

# Build and push Docker image to ECR
just push-ecr

# Update ECS service with new deployment
just deploy-ecs

# Full deployment (build + push + update)
just deploy

# View CloudWatch logs
just aws-logs

# Check deployment status
just aws-status

# Shell into running ECS container
just aws-shell
```

**With 1Password AWS plugin:**

All `just` commands support 1Password. Set environment variables before running:

```bash
# Set wrappers for AWS and Terraform commands
export AWS_CMD="op plugin run -- aws"
export TERRAFORM_CMD="op plugin run -- terraform"

# Now run any just command
just push-ecr
just deploy-terraform
just aws-logs
```

**Or run just through op plugin wrapper:**

```bash
op plugin run -- just push-ecr
op plugin run -- just deploy-terraform
```

The justfile recipes automatically use `$AWS_CMD` and `$TERRAFORM_CMD` if set, otherwise default to standard `aws` and `terraform` commands.

## Architecture

### Core Components

**Flask Web Application** (`web/triage_ui.py`)
- Main entry point and all route handlers
- Database initialization and schema (tables: findings, triage_decisions, rationale_templates, ticket_integrations, ticket_operations_log)
- Session management and authentication middleware
- Jira ticketing integration
- SSE (Server-Sent Events) for real-time logging

**AWS Inspector Integration** (`src/inspector_sync.py`)
- Pulls findings from AWS Inspector API using boto3
- Normalizes Inspector data format for database
- Pushes suppression rules back to Inspector based on triage decisions
- Configurable sync interval and date range

**Rule Recommendation Engine** (`src/rule_recommender.py`)
- Analyzes triage decision patterns
- Generates rule recommendations with confidence scores
- Four pattern types: CVE-based, package+CVE, environment-based, severity-based
- Requires 85% agreement and 5+ samples by default
- Generates executable Python code for approved rules

**OAuth Authentication** (`src/auth.py`)
- Supports Okta and Auth0 providers
- Email domain restriction for access control
- Environment-based enforcement (ENABLE_AUTH flag)
- Session management with configurable expiry

**Ticketing System Integration** (`src/integrations/`)
- Plugin architecture for extensibility
- Base class: `TicketingPlugin` (`base.py`)
- Jira implementation: `JiraPlugin` with OAuth 2.0 (`jira_plugin.py`)
- Plugin manager: Factory pattern for loading plugins (`plugin_manager.py`)
- Real-time operation logging via SSE

**Bedrock Integration** (`src/bedrock_classifier.py`)
- Optional AI-assisted classification using AWS Bedrock
- Fallback for edge cases in Phase 2

**Remediation Suggester** (`src/remediation_suggester.py`)
- Generates remediation suggestions using AWS Bedrock
- Context-aware recommendations based on vulnerability details

### Database Schema

SQLite database at `output/triage.db`:

**findings** - Vulnerability findings from AWS Inspector
- id (TEXT PRIMARY KEY) - Finding UUID
- package_name, package_version, cve_id, severity
- resource_type (e.g., "AWS::Lambda::Function")
- vulnerability_type, inspector_score
- first_observed_at, last_observed_at
- resource_id, raw_finding (JSON)

**triage_decisions** - Analyst triage decisions
- finding_id (TEXT PRIMARY KEY, FK to findings.id)
- decision (TEXT) - "relevant", "irrelevant", "investigate"
- rationale (TEXT) - Explanation for decision
- confidence (REAL) - 0.0-1.0
- analyst_name (TEXT) - OAuth email or 'analyst'
- created_at (TIMESTAMP)

**rationale_templates** - Common rationale patterns
- Auto-learned from analyst input
- use_count tracks frequency

**ticket_integrations** - Tracking for created tickets
- finding_id, plugin_name, ticket_id, ticket_url
- created_at, created_by

**ticket_operations_log** - Real-time operation logs
- Streamed to frontend via SSE for debugging

### Frontend Architecture

**Triage UI** (`web/templates/triage.html`)
- Keyboard-driven interface (1/2/3 for decisions, Enter to submit)
- Bulk apply feature with resource-type safety
- Sticky tooltips with 500ms delay
- CVE links to NIST database
- Real-time progress tracking
- Deeplinks for finding navigation

**Findings List** (`web/templates/findings_list.html`)
- Paginated list view (50 per page)
- Toggle between Untriaged/Triaged sections
- Filters: severity, resource type, package name
- Sorting by Inspector score
- Deeplinks to triage UI

**Rule Recommendations** (`web/templates/rule_recommendations.html`)
- Human-in-the-loop approval for auto-generated rules
- Shows pattern type, confidence, sample size
- Generated Python code preview

**Login Page** (`web/templates/login.html`)
- OAuth provider integration (Okta/Auth0)
- Dark theme consistent with triage UI

**Error Page** (`web/templates/error.html`)
- Authentication and general error handling

## Important Design Patterns

### Bulk Apply Safety

The bulk apply feature matches findings by **CVE + resource type** (not CVE alone). This prevents unsafe cross-resource application where vulnerability exploitability differs by environment.

Example: File write CVE on Lambda (safe, read-only FS) vs EC2 (exploitable).

See `BULK_APPLY_DESIGN.md` for full rationale and implementation.

### Rule Recommendation Workflow

1. Analysts triage findings manually (builds pattern data)
2. System detects consistent patterns (e.g., CVE-2023-12345 → irrelevant, 95% agreement)
3. Analysts review and approve suggested rules
4. Approved rules auto-classify future findings

Pattern detection requires:
- Minimum 85% agreement (configurable: RULE_MIN_CONFIDENCE)
- Minimum 5 samples (configurable: RULE_MIN_SAMPLES)

See `RULE_RECOMMENDATIONS_DESIGN.md` for algorithm details.

### Authentication Flow

When `ENABLE_AUTH=true`:
1. Unauthenticated requests redirect to `/login`
2. User clicks "Login with [Provider]" → `/auth/start_oauth`
3. OAuth provider handles authentication
4. Callback to `/auth/callback` validates email domain
5. Session created with user_email, expires after SESSION_LIFETIME_HOURS

All triage decisions and tickets track the authenticated user's email.

### Ticketing Plugin Architecture

Plugins implement `TicketingPlugin` base class with methods:
- `create_ticket(finding_data)` - Create individual ticket
- `create_bulk_ticket(findings_data)` - Create single ticket for multiple findings
- `test_connection()` - Verify credentials/config

Plugin manager handles:
- Loading configuration from env vars or `~/.castalia/plugins_config.json`
- Validating required fields
- Caching plugin instances
- Real-time logging via callback

### Database Initialization

The `init_db()` function in `web/triage_ui.py` creates all tables on first run. Schema uses:
- `CREATE TABLE IF NOT EXISTS` for idempotency
- Foreign keys with ON DELETE CASCADE for cleanup
- Timestamps with DEFAULT CURRENT_TIMESTAMP
- JSON columns for raw_finding and details

## Environment Configuration

See `.env.example` for all configuration options.

### Critical Settings

**Local Development:**
- `LOCAL_DEV=true` - Enables sample data mode
- `USE_SAMPLE_DATA=true` - Uses sample findings instead of AWS
- `FLASK_DEBUG=1` - Enables Flask debug mode

**AWS Integration:**
- `AWS_REGION` - AWS region for Inspector API
- `SYNC_INTERVAL_SECONDS` - How often to pull findings (production)
- `SYNC_DAYS_BACK` - Date range for initial sync

**Authentication (Production):**
- `ENABLE_AUTH=true` - Require OAuth login
- `OAUTH_PROVIDER=okta` or `auth0`
- `OKTA_DOMAIN`, `OKTA_CLIENT_ID`, `OKTA_CLIENT_SECRET`
- `ALLOWED_EMAIL_DOMAINS` - Comma-separated whitelist
- `SECRET_KEY` - Flask session secret (generate with: `python -c "import secrets; print(secrets.token_hex(32))"`)
- `SESSION_LIFETIME_HOURS=8` - Session expiry

**Jira Integration:**
- `JIRA_URL` - e.g., https://your-domain.atlassian.net
- `JIRA_PROJECT_KEY` - Project key for tickets
- `JIRA_OAUTH_CLIENT_ID`, `JIRA_OAUTH_CLIENT_SECRET`
- `JIRA_ISSUE_TYPE=Task` - Default issue type

**AWS Bedrock (Optional):**
- `ENABLE_REMEDIATION_SUGGESTIONS=true`
- `BEDROCK_MODEL_ID=anthropic.claude-3-haiku-20240307-v1:0`

## Common Workflows

### Adding a New Ticketing Plugin

1. Create `src/integrations/{name}_plugin.py` extending `TicketingPlugin`
2. Implement `create_ticket()`, `create_bulk_ticket()`, `test_connection()`
3. Register in `PluginManager.PLUGINS` dict
4. Add validation in `_validate_config()`
5. Document environment variables in `.env.example`

### Adding a New Triage Decision Type

1. Update database schema in `init_db()` if needed
2. Add decision button in `triage.html` decision panel
3. Update decision handling in `/triage` POST route
4. Update bulk apply logic in `/bulk_apply` if applicable
5. Update export format in `/export_training_data` for ML training

### Adding OAuth Provider

1. Add provider config in `src/auth.py` `OAuthManager._setup_{provider}()`
2. Use authlib's `oauth.register()` with provider's metadata URL
3. Update environment variables in `.env.example`
4. Test callback flow and user info extraction

### Debugging Jira Integration

Real-time logs stream to frontend via SSE:
1. Check browser console for SSE connection
2. Monitor docked log panel in triage UI
3. Review `ticket_operations_log` table for history
4. Use `just db-stats` to verify ticket_integrations records

## AWS Deployment Notes

**Infrastructure:** Terraform modules in `deployment/terraform/`
- **Lambda Functions** for serverless web app and Inspector sync (cost-optimized)
- **API Gateway HTTP API** for public access
- **VPC** with private subnets only (no NAT Gateway)
- **VPC Endpoints** for AWS service access (Inspector, CloudWatch, ECR, S3)
- **EFS** for SQLite database persistence with automatic backups
- **IAM roles** with least-privilege permissions
- **EventBridge** for real-time Inspector findings sync
- **CloudWatch** logging

**Alternative:** Legacy ECS Fargate deployment available in `deployment/ecs/` (shell scripts).

**Key Outputs:**
- `api_gateway_url` - Application URL
- `ecr_repository_url` - Docker image repository
- `web_lambda_function_name`, `sync_lambda_function_name` - For CLI operations
- `efs_backup_vault` - Backup vault name

**Database Persistence:**
EFS mount at `/mnt/efs/` ensures SQLite database (`triage.db`) persists across Lambda invocations.

**Backups:**
- **Automatic daily backups** via AWS Backup (5 AM UTC)
- **Configurable retention** (default: 35 days)
- **Point-in-time recovery** for disaster scenarios
- **Cost:** ~$0.05/GB-month for backup storage
- See `deployment/terraform/README.md` "Backup and Disaster Recovery" section for restore procedures

**Cost Optimization:**
Lambda deployment: **$2-8/month** (vs $102/month for ECS Fargate)
- 92-98% cost reduction for low-traffic workloads
- True scale-to-zero with Lambda
- No NAT Gateway or ALB costs

## File Organization

**Application Code:**
- `web/triage_ui.py` - Flask app, all routes, database operations
- `src/` - Core logic (Inspector sync, rule engine, integrations)
- `web/templates/` - HTML templates with inline CSS/JS

**Configuration:**
- `justfile` - Task automation (preferred over bash scripts)
- `docker-compose.yml` - Local development environment
- `Dockerfile` - Production container
- `.env.example` - Environment variable template

**Documentation:**
- `README.md` - High-level overview
- `LOCAL_DEV.md` - Local development guide
- `INSPECTOR_DATA_EXPORT.md` - Export real Inspector data for local dev
- `BULK_APPLY_DESIGN.md` - Bulk operations safety design
- `RULE_RECOMMENDATIONS_DESIGN.md` - Pattern detection algorithm
- `deployment/terraform/README.md` - Infrastructure deployment

**Data:**
- `data/sample_inspector_findings.json` - Sample data for local dev
- `output/triage.db` - SQLite database (auto-created)
- `output/training_data.json` - Exported ML training data

## Important Conventions

### Database Access
- Always use `sqlite3.connect(DB_PATH)` from triage_ui.py
- Set `row_factory = sqlite3.Row` for dict-like access
- Use context managers or explicit close() to prevent locks

### User Identity
- Get current user with `get_current_user()` from `src/auth`
- Returns OAuth email if authenticated, else 'analyst'
- Track in triage_decisions.analyst_name and ticket_integrations.created_by

### Template Rendering
- Session available as `session.user_email` in templates
- Stats passed to all triage views: `stats.remaining`, `stats.done`, `stats.percent_complete`
- Use Jinja2 filters: `min()` registered globally in triage_ui.py

### Logging
- Use Python logging module, not print statements
- Stream ticket operations to `ticket_operations_log` table
- SSE endpoint `/ticket_logs_stream` for real-time frontend updates

### Deeplinks
- Format: `/?finding_id={id}` opens specific finding in triage UI
- Used in bulk apply tooltips and findings list

## Testing Notes

Test files in `tests/`:
- Use pytest fixtures for database setup
- Mock AWS API calls with pytest-mock
- Sample data in `data/sample_inspector_findings.json`

Run specific test: `pytest tests/test_rules.py::test_cve_pattern -v`
