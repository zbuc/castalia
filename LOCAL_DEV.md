# Local Development Guide

Production-like local development environment without AWS dependencies.

## Why This Approach?

**Goal**: Catch bugs before deployment by developing in an environment that closely mirrors AWS production.

### Environment Parity

| Component | Production (AWS) | Local Development |
|-----------|------------------|-------------------|
| **Container** | ECS Fargate | Docker Compose |
| **Database** | SQLite on EFS | SQLite on local volume |
| **Inspector Data** | AWS Inspector API | Sample JSON files |
| **Networking** | VPC, ALB | Docker network |
| **Environment Vars** | ECS Task Definition | docker-compose.yml |
| **Code** | Immutable container | Hot-reload volumes |

**Result**: 95% environment parity = fewer production bugs.

## Quick Start

### Prerequisites

1. **Install just** (task runner)
   ```bash
   # macOS
   brew install just

   # Linux
   curl --proto '=https' --tlsv1.2 -sSf https://just.systems/install.sh | bash

   # Or via cargo
   cargo install just
   ```

2. **Install Docker**
   ```bash
   # macOS: Docker Desktop
   # Linux: docker.io + docker-compose
   ```

3. **Python 3.9+** (for native development)

### Option 1: Docker Compose (Recommended)

**Closest to production** - Uses same container as AWS.

```bash
# See all available commands
just

# Start everything
just up

# View at http://localhost:5000
```

That's it! The container automatically:
- Loads sample Inspector data
- Initializes database
- Starts Flask app with hot-reload

### Option 2: Native Python

**Faster iteration** - No container rebuild needed.

```bash
# One-time setup
just setup

# Activate virtual environment
source venv/bin/activate

# Load sample data
just load-sample-data

# Start development server
just dev
```

## Common Tasks (via Justfile)

### Development

```bash
# Start application
just dev              # Native Python (fast iteration)
just up               # Docker Compose (production-like)
just up-detached      # Docker in background

# Stop
just down             # Stop containers

# View logs
just logs             # Stream logs

# Shell into container
just shell            # Open bash in running container
```

### Data Management

```bash
# Load sample findings
just load-sample-data

# View database stats
just db-stats

# Backup database
just backup-db

# Export training data
just export-training

# Generate rule recommendations
just recommend-rules
```

### AI Pre-Triage (NEW)

```bash
# Run pre-triage classification on recent findings
python src/pre_triage_classifier.py --days 7 --min-confidence 0.70

# View statistics dashboard
open http://localhost:5000/pre_triage_stats

# Run with custom settings
python src/pre_triage_classifier.py --days 30 --min-confidence 0.85

# Dry run (no database changes)
python src/pre_triage_classifier.py --days 7 --dry-run
```

### Code Quality

```bash
# Format code
just format

# Lint code
just lint

# Run tests
just test

# Security scan
just security-scan
```

### Deployment

```bash
# Deploy to AWS
just deploy             # Build, push ECR, update ECS
just deploy-terraform   # Full Terraform deployment

# Individual steps
just build              # Build Docker image
just push-ecr           # Push to ECR
just deploy-ecs         # Update ECS service

# AWS operations
just aws-logs           # View CloudWatch logs
just aws-shell          # SSH into ECS container
just aws-status         # Check deployment status
```

### Utilities

```bash
# Health check
just health

# Clean up
just clean              # Remove cache files
just clean-all          # Remove venv, data, containers

# Check for updates
just check-updates
```

## Sample Data

### What's Included

`data/sample_inspector_findings.json` contains 10 realistic findings:

- **Severities**: Critical, High, Medium, Low
- **Resource types**: Lambda, EC2, ECS
- **Vulnerabilities**: Real CVE patterns (axios, openssl, log4j, etc.)
- **Variety**: Different packages, versions, architectures

### Loading Sample Data

Automatic (Docker):
```bash
just up  # Automatically loads on startup
```

Manual (Native):
```bash
python scripts/load_sample_data.py
```

With extra test scenarios:
```bash
python scripts/load_sample_data.py --with-extras
```

### Creating Custom Sample Data

Add your own findings to `data/sample_inspector_findings.json`:

```json
{
  "findingArn": "arn:aws:inspector2:...",
  "awsAccountId": "123456789012",
  "type": "PACKAGE_VULNERABILITY",
  "severity": "HIGH",
  "status": "ACTIVE",
  "firstObservedAt": "2024-01-20T10:00:00Z",
  "lastObservedAt": "2024-01-20T10:00:00Z",
  "inspectorScore": 8.5,
  "resources": [{
    "id": "arn:aws:lambda:us-east-1:123456789012:function:my-function",
    "type": "AWS_LAMBDA_FUNCTION"
  }],
  "packageVulnerabilityDetails": {
    "vulnerabilityId": "CVE-2024-12345",
    "vulnerablePackages": [{
      "name": "package-name",
      "version": "1.0.0",
      "architecture": "noarch",
      "fixedInVersion": "1.1.0"
    }]
  }
}
```

Then reload:
```bash
just load-sample-data
```

## Development Workflow

### Typical Day

```bash
# Morning: Start environment
just up-detached

# Code changes (auto-reload with volumes)
vim src/rules.py

# Test changes
open http://localhost:5000

# Triage some findings, test bulk operations
# Check rule recommendations
open http://localhost:5000/rule_recommendations

# Afternoon: Code quality
just format
just lint
just test

# Backup work
just backup-db

# Evening: Stop environment
just down
```

### Testing a Feature End-to-End

Example: Testing new rule recommendation logic

```bash
# 1. Start fresh
just clean-all
just up

# 2. Load sample data
just load-sample-data --with-extras

# 3. Triage ~20 findings with consistent patterns

# 4. Generate recommendations
just recommend-rules

# 5. View in UI
open http://localhost:5000/rule_recommendations

# 6. Approve a rule

# 7. Reload findings to test auto-classification
```

### Testing Pre-Triage (AI Suggestions)

Example: Testing AI-assisted triage workflow

```bash
# 1. Enable pre-triage (edit .env)
ENABLE_PRE_TRIAGE=true
AWS_BEDROCK_REGION=us-east-1
BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20241022-v2:0

# 2. Load sample data and triage some findings
just up
just load-sample-data
# Triage 10-15 findings with consistent patterns

# 3. Run pre-triage classification
python src/pre_triage_classifier.py --days 7 --min-confidence 0.70

# 4. View suggestions in triage UI
open http://localhost:5000
# Should see 💡 AI suggestions with pre-filled decisions

# 5. Check accuracy dashboard
open http://localhost:5000/pre_triage_stats

# 6. Triage more findings to see accuracy tracking
# Accept/modify suggestions, submit decisions

# 7. Re-run classification to see improvement
python src/pre_triage_classifier.py --days 7
```

**Note**: Pre-triage requires AWS credentials with Bedrock access. For local dev without AWS, pre-triage suggestions will not be generated (manual triage still works).

### Testing Bedrock Features Locally

Castalia has three features that use AWS Bedrock:
1. **Pre-Triage Classifier**: AI-suggested triage decisions (relevant/irrelevant/investigate)
2. **Remediation Suggester**: AI-generated remediation steps for vulnerabilities
3. **Bedrock Classifier**: Standalone classification fallback (not actively used)

#### Option 1: Testing Without AWS Credentials (Default)

Both Bedrock features are **disabled by default** with graceful fallbacks:

```bash
# .env (default behavior)
ENABLE_PRE_TRIAGE=false                  # Pre-triage disabled
ENABLE_REMEDIATION_SUGGESTIONS=false     # Remediation AI disabled

# Start development - everything works without AWS
just dev

# Test manual triage workflow
open http://localhost:5000
```

**What works without AWS Bedrock:**
- ✅ Manual triage with keyboard shortcuts (1/2/3 for decisions)
- ✅ Bulk apply operations
- ✅ Rule recommendations based on triage patterns
- ✅ Jira ticket integration
- ✅ All database operations
- ✅ Remediation templates (fallback suggestions without AI)

**What doesn't work:**
- ❌ AI-generated pre-triage suggestions
- ❌ AI-generated remediation steps

#### Option 2: Testing With AWS Bedrock Access

If you have AWS credentials with Bedrock access:

```bash
# 1. Configure environment (.env)
ENABLE_PRE_TRIAGE=true
ENABLE_REMEDIATION_SUGGESTIONS=true
AWS_BEDROCK_REGION=us-east-1
BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20241022-v2:0

# 2. Set AWS credentials
export AWS_ACCESS_KEY_ID=your_key
export AWS_SECRET_ACCESS_KEY=your_secret
# Or use AWS_PROFILE=your-profile

# 3. Load sample data WITH triage history for AI learning
python scripts/load_sample_data.py --with-triage-history

# 4. Run pre-triage classification
ENABLE_PRE_TRIAGE=true python src/pre_triage_classifier.py --days 30 --min-confidence 0.70

# 5. Test AI features in UI
just dev
open http://localhost:5000
```

**What the --with-triage-history flag does:**
- Generates ~70% of findings with realistic triage decisions
- Creates consistent patterns for AI to learn from:
  - Specific CVEs marked "irrelevant" consistently
  - Critical packages (openssl, boto3) marked "relevant"
  - Lambda layer findings marked "mitigated"
  - Variety of analysts and rationales
- Leaves ~30% untriaged for testing AI suggestions

**Testing workflow with Bedrock:**
```bash
# 1. Load data with history
python scripts/load_sample_data.py --with-triage-history

# 2. View pre-triage stats
open http://localhost:5000/pre_triage_stats

# 3. Triage remaining findings with AI suggestions
open http://localhost:5000
# Look for 💡 icons showing AI suggestions

# 4. Test remediation suggester
# Click "Suggest Remediation" button on a finding

# 5. Check accuracy tracking
# Accept/modify AI suggestions and submit
# View accuracy dashboard to see how AI is learning
```

#### Option 3: Unit Tests With Mocking (No AWS Required)

The codebase includes comprehensive mocked tests for Bedrock features:

```bash
# Run all pre-triage tests (uses mocking, no AWS needed)
pytest tests/test_pre_triage.py -v

# Run specific test
pytest tests/test_pre_triage.py::test_classify_with_bedrock_success -v

# All tests use unittest.mock - no real Bedrock calls
just test
```

**Using the Bedrock mock helper in your own tests:**
```python
from tests.helpers.bedrock_mock import (
    create_bedrock_response,
    create_bedrock_mock,
    get_template
)

# Create a custom mock response
mock_response = create_bedrock_response(
    decision='irrelevant',
    confidence=0.85,
    rationale='VPC isolated, no public exposure'
)

# Use pre-built templates
mock_bedrock = create_bedrock_mock(get_template('irrelevant_vpc_isolation'))

# Multiple responses for integration tests
from tests.helpers.bedrock_mock import create_bedrock_multi_response

mock_bedrock = create_bedrock_multi_response(
    create_bedrock_response('irrelevant', 0.88, 'First group'),
    create_bedrock_response('relevant', 0.75, 'Second group')
)
```

**Available mock templates:**
- `irrelevant_vpc_isolation` - Instance in isolated VPC
- `relevant_public_facing` - Public Lambda requiring patch
- `mitigated_waf` - WAF rules deployed
- `investigate_uncertain` - Requires further analysis
- `low_confidence` - Insufficient context

#### Cost Considerations for Bedrock Testing

**Pricing** (AWS Bedrock Claude 3.5 Sonnet):
- Input: $0.003 per 1K tokens
- Output: $0.015 per 1K tokens

**Estimated local development costs:**
```bash
# Pre-triage classifier (groups findings efficiently)
100 findings in 10 groups = 10 Bedrock calls
~2K input, ~150 output tokens each = ~$0.08 total

# Remediation suggester (per finding)
20 suggestions = 20 Bedrock calls
~2K input, ~150 output tokens each = ~$0.16 total

# Typical dev session: ~$0.25
```

**Cost optimization in pre-triage:**
- Findings grouped by `package|resource_type`
- 1 API call classifies 5-50 findings
- 90% cost reduction vs per-finding classification

#### Troubleshooting Bedrock Features

**"Pre-triage suggestions not appearing":**
```bash
# 1. Check if enabled
grep ENABLE_PRE_TRIAGE .env
# Should be: ENABLE_PRE_TRIAGE=true

# 2. Check AWS credentials
aws sts get-caller-identity

# 3. Verify historical data exists
sqlite3 output/triage.db "SELECT COUNT(*) FROM triage_decisions;"
# Should have 5+ decisions for patterns

# 4. Check Bedrock model access
aws bedrock list-foundation-models --region us-east-1 | grep claude-3

# 5. Run pre-triage manually with verbose output
ENABLE_PRE_TRIAGE=true python src/pre_triage_classifier.py --days 30 -v
```

**"Bedrock API errors":**
```bash
# Check region configuration
echo $AWS_BEDROCK_REGION
# Should match where Claude 3.5 Sonnet is available

# Verify IAM permissions
aws bedrock invoke-model --model-id anthropic.claude-3-haiku-20240307-v1:0 \
  --body '{"prompt":"test"}' --region us-east-1
# Should require: bedrock:InvokeModel permission
```

**"Tests failing with parameter errors":**
```bash
# Fixed in recent update: use_aws -> use_bedrock
# Update tests if you see this error:
# TypeError: __init__() got an unexpected keyword argument 'use_aws'

# Should be:
PreTriageClassifier(db_path=db, use_bedrock=False)  # Correct
# Not:
PreTriageClassifier(db_path=db, use_aws=False)      # Old, incorrect
```

## Hot Reload

### What Auto-Reloads?

**Docker Compose** (with volumes):
- ✅ Python code (`src/`, `web/`)
- ✅ Templates (`web/templates/`)
- ✅ Database changes
- ❌ `requirements.txt` changes (need rebuild)
- ❌ `Dockerfile` changes (need rebuild)

**Native Python** (with Flask debug):
- ✅ Everything except dependencies

### When to Rebuild

Rebuild required when you change:
- `Dockerfile`
- `requirements.txt`
- Environment variables

```bash
just down
just up  # Rebuilds automatically
```

## Environment Variables

### Local Development

Set in `docker-compose.yml` or `.env`:

```bash
# .env file (create in project root)
FLASK_ENV=development
FLASK_DEBUG=1
LOCAL_DEV=true
USE_SAMPLE_DATA=true

# Optional: Real AWS credentials for testing Inspector sync
# AWS_REGION=us-east-1
# AWS_ACCESS_KEY_ID=...
# AWS_SECRET_ACCESS_KEY=...

# Pre-Triage AI Suggestions (requires AWS Bedrock access)
ENABLE_PRE_TRIAGE=false  # Set true to enable
PRE_TRIAGE_MIN_CONFIDENCE=0.70
PRE_TRIAGE_BATCH_DAYS=7
PRE_TRIAGE_MAX_HISTORICAL=10
AWS_BEDROCK_REGION=us-east-1
BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20241022-v2:0
```

### Production Parity

Match production environment variables:

```bash
# Get from Terraform
cd deployment/terraform
terraform output task_definition_env_vars
```

## Debugging

### View Logs

```bash
# Docker Compose
just logs

# Filter for errors
docker-compose logs | grep ERROR

# Native Python
# Logs appear in terminal where you ran `just dev`
```

### Interactive Debugging

```bash
# Add breakpoint in code
import pdb; pdb.set_trace()

# Docker: Attach to container
docker attach castalia-web

# Native: Already interactive in terminal
```

### Database Inspection

```bash
# Open SQLite CLI
sqlite3 output/triage.db

# Example queries
.tables
SELECT COUNT(*) FROM findings;
SELECT decision, COUNT(*) FROM triage_decisions GROUP BY decision;
.quit
```

### Common Issues

#### Port 5000 Already in Use

```bash
# Find process
lsof -i :5000

# Kill it
kill -9 <PID>

# Or use different port
# Edit docker-compose.yml: "5001:5000"
```

#### Container Won't Start

```bash
# View detailed logs
docker-compose logs web

# Common fixes:
just down
just clean
just up
```

#### Database Locked

```bash
# Close all connections
just down

# Remove lock file
rm output/triage.db-wal
rm output/triage.db-shm

# Restart
just up
```

#### Sample Data Not Loading

```bash
# Manual load
python scripts/load_sample_data.py

# Check file exists
ls -la data/sample_inspector_findings.json

# Verify JSON is valid
cat data/sample_inspector_findings.json | python -m json.tool
```

## Testing Like Production

### Simulate Production Scenarios

#### 1. Test Inspector Sync (with sample data)

```python
# scripts/test_inspector_sync.py
from src.inspector_sync import InspectorSync

syncer = InspectorSync()
# Uses sample data instead of AWS API
syncer.sync_all(days_back=30)
```

#### 2. Test Multi-Container Setup

Uncomment sync service in `docker-compose.yml`:

```yaml
sync:
  build: .
  # ... (see file for full config)
```

Then:
```bash
just up
# Now have both web and sync containers running
```

#### 3. Test Resource Limits

Add to `docker-compose.yml`:

```yaml
web:
  deploy:
    resources:
      limits:
        cpus: '0.5'      # Same as ECS
        memory: 1024M    # Same as ECS
```

#### 4. Test Database Persistence

```bash
# Triage some findings
just up
# ... triage work ...

# Destroy and recreate
just down
just up

# Data should persist (in ./output volume)
```

## Performance Profiling

### Measure Triage Time

Built into UI - tracks `time_spent_seconds` in database.

```sql
SELECT AVG(time_spent_seconds) as avg_time_per_finding
FROM triage_decisions
WHERE time_spent_seconds > 0;
```

### Profile Python Code

```bash
pip install py-spy

# Profile running server
py-spy top --pid $(pgrep -f "python.*triage_ui")

# Generate flamegraph
py-spy record -o profile.svg --pid $(pgrep -f "python.*triage_ui")
```

## Pre-Deployment Checklist

Before deploying to AWS:

- [ ] All tests passing (`just test`)
- [ ] Code formatted (`just format`)
- [ ] No lint errors (`just lint`)
- [ ] Tested with Docker Compose (`just up`)
- [ ] Sample data works (`just load-sample-data`)
- [ ] Rule recommendations work (`just recommend-rules`)
- [ ] Database backup works (`just backup-db`)
- [ ] Health check passes (`just health`)
- [ ] Reviewed changes (`git diff`)

## CI/CD Integration

### GitHub Actions Example

```yaml
# .github/workflows/test.yml
name: Test

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3

      - uses: extractions/setup-just@v1

      - name: Setup Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.11'

      - name: Setup environment
        run: just setup

      - name: Load sample data
        run: just load-sample-data

      - name: Run tests
        run: just test

      - name: Lint
        run: just lint
```

## Advanced Usage

### Custom Justfile Recipes

Add your own commands to `justfile`:

```just
# My custom task
my-task:
    echo "Running my custom task..."
    python scripts/my_script.py
```

### Multiple Environments

```bash
# docker-compose.dev.yml
# docker-compose.staging.yml

# Use specific config
docker-compose -f docker-compose.dev.yml up
```

### Database Migrations

```bash
# Create migration
cat > scripts/migrations/001_add_column.sql <<EOF
ALTER TABLE findings ADD COLUMN new_field TEXT;
EOF

# Apply
sqlite3 output/triage.db < scripts/migrations/001_add_column.sql
```

## Differences from Production

| Aspect | Local Dev | AWS Production |
|--------|-----------|----------------|
| Inspector data | Static JSON | Live API |
| Database | Local SQLite file | SQLite on EFS |
| Scaling | Single container | Auto-scaling ECS |
| HTTPS | HTTP only | HTTPS via ALB |
| Logs | Console/Docker logs | CloudWatch |
| Secrets | Environment vars | Secrets Manager (optional) |
| Monitoring | Manual | CloudWatch + Insights |
| Backups | Manual (`just backup-db`) | Automatic (EFS backups) |

## Tips

### Speed Up Docker Builds

```dockerfile
# Dockerfile - use build cache
# Order matters: least to most frequently changed
COPY requirements.txt .
RUN pip install -r requirements.txt  # Cached unless requirements change
COPY . .  # Last, changes frequently
```

### Reduce Disk Usage

```bash
# Remove old images
docker system prune -a

# Remove unused volumes
docker volume prune
```

### Work Offline

```bash
# Pull images first
docker-compose pull

# Then work offline with cached images
just up
```

## Getting Help

1. Check this guide
2. Run `just health` for diagnostics
3. Check logs: `just logs`
4. Review sample data: `cat data/sample_inspector_findings.json | jq`
5. Test components individually:
   ```bash
   python src/inspector_sync.py --help
   python src/rule_recommender.py --analyze
   ```

## Resources

- [Justfile Documentation](https://just.systems/man/en/)
- [Docker Compose Reference](https://docs.docker.com/compose/)
- [Flask Debug Mode](https://flask.palletsprojects.com/en/latest/debugging/)
- [SQLite CLI](https://sqlite.org/cli.html)
