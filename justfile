# Castalia Development Tasks
# Install just: https://github.com/casey/just
# Run `just` or `just --list` to see available commands

# Default recipe to list all commands
default:
    @just --list

# Setup local development environment
setup:
    #!/usr/bin/env bash
    set -euo pipefail
    echo "🔧 Setting up Castalia development environment..."

    # Create virtual environment
    python3 -m venv venv
    source venv/bin/activate

    # Install Python dependencies
    pip install -r requirements.txt

    # Install frontend dependencies
    cd frontend
    npm install
    cd ..

    # Create necessary directories
    mkdir -p data output

    # Copy sample data
    cp data/sample_inspector_findings.json data/inspector_findings.json || true

    echo "✅ Setup complete!"
    echo "   Backend: source venv/bin/activate && cd backend && uvicorn main:app --reload"
    echo "   Frontend: cd frontend && npm run dev"
    echo "   Or use: just dev"

# Start local development servers (backend + frontend)
dev:
    #!/usr/bin/env bash
    set -euo pipefail
    echo "🚀 Starting development servers..."
    echo "   Backend: http://localhost:8000"
    echo "   Frontend: http://localhost:5173"
    echo ""
    echo "Press Ctrl+C to stop both servers"

    # Start backend in background
    source venv/bin/activate
    cd backend
    uvicorn main:app --reload --host 0.0.0.0 --port 8000 &
    BACKEND_PID=$!
    cd ..

    # Start frontend in background
    cd frontend
    npm run dev &
    FRONTEND_PID=$!
    cd ..

    # Wait for both processes
    trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null || true" EXIT
    wait

# Start backend only
dev-backend:
    #!/usr/bin/env bash
    set -euo pipefail
    echo "🚀 Starting FastAPI backend..."
    source venv/bin/activate
    cd backend
    uvicorn main:app --reload --host 0.0.0.0 --port 8000

# Start frontend only
dev-frontend:
    #!/usr/bin/env bash
    set -euo pipefail
    echo "🚀 Starting React frontend..."
    cd frontend
    npm run dev

# Start with Docker Compose (production-like)
up:
    @echo "🐳 Starting Castalia with Docker Compose..."
    docker compose up --build

# Start in background
up-detached:
    @echo "🐳 Starting Castalia in background..."
    docker compose up -d --build
    @echo "✅ Backend running at http://localhost:8000"
    @echo "   Frontend running at http://localhost:5173"
    @echo "   Logs: just logs"
    @echo "   Stop: just down"

# Stop Docker Compose services
down:
    @echo "🛑 Stopping Castalia..."
    docker compose down

# View logs
logs:
    docker compose logs -f

# Build Docker image (for local use)
build:
    @echo "🔨 Building Docker image..."
    docker build -t castalia .

# Build Docker image for Lambda (x86_64)
build-lambda:
    @echo "🔨 Building Docker image for Lambda (x86_64/amd64)..."
    docker build --platform linux/amd64 -t castalia .

# Run tests
test:
    #!/usr/bin/env bash
    set -euo pipefail
    source venv/bin/activate || true
    pytest tests/ -v

# Lint code
lint:
    #!/usr/bin/env bash
    set -euo pipefail
    source venv/bin/activate || true
    echo "🔍 Linting Python code..."
    flake8 src/ backend/ --max-line-length=120 || true
    black --check src/ backend/ || true

    echo "🔍 Linting TypeScript code..."
    cd frontend
    npm run lint || true
    cd ..

# Format code
format:
    #!/usr/bin/env bash
    set -euo pipefail
    source venv/bin/activate || true
    echo "✨ Formatting Python code..."
    black src/ backend/

    echo "✨ TypeScript formatting (run eslint --fix manually if needed)"

# Build frontend for production
build-frontend:
    #!/usr/bin/env bash
    set -euo pipefail
    echo "🔨 Building frontend for production..."
    cd frontend
    npm run build
    cd ..
    echo "✅ Frontend built to frontend/dist/"

# Load sample Inspector data
load-sample-data:
    #!/usr/bin/env bash
    set -euo pipefail
    source venv/bin/activate || true
    echo "📥 Loading sample Inspector data..."
    python scripts/load_sample_data.py

# Generate rule recommendations
recommend-rules:
    #!/usr/bin/env bash
    set -euo pipefail
    source venv/bin/activate || true
    echo "🤖 Analyzing triage patterns for rule recommendations..."
    python src/rule_recommender.py --analyze --min-confidence 0.85 --min-samples 5

# Export training data for DeBERTa
export-training:
    #!/usr/bin/env bash
    set -euo pipefail
    source venv/bin/activate || true
    echo "📤 Exporting training data..."
    curl -s http://localhost:8000/api/stats/export-training-data -o output/training_data.json
    echo "✅ Exported to output/training_data.json"

# Clean up generated files
clean:
    @echo "🧹 Cleaning up..."
    rm -rf __pycache__
    find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
    find . -type f -name "*.pyc" -delete
    rm -rf .pytest_cache
    rm -rf frontend/dist
    rm -rf frontend/node_modules/.vite

# Deep clean (including venv and data)
clean-all: clean
    @echo "🧹 Deep cleaning..."
    rm -rf venv
    rm -rf frontend/node_modules
    rm -rf output/*.db output/*.json
    docker compose down -v

# Shell into running container
shell:
    @echo "🐚 Opening shell in Castalia container..."
    docker compose exec castalia /bin/bash

# Database backup
backup-db:
    #!/usr/bin/env bash
    set -euo pipefail
    BACKUP_FILE="output/triage-backup-$(date +%Y%m%d-%H%M%S).db"
    if [ -f "output/triage.db" ]; then
        cp output/triage.db "$BACKUP_FILE"
        echo "✅ Database backed up to $BACKUP_FILE"
    else
        echo "❌ No database found at output/triage.db"
        exit 1
    fi

# Deploy infrastructure with Terraform (Lambda-based deployment)
# Note: There's also a legacy ECS deployment option in deployment/ecs/
# The commands below are for the Lambda deployment (deployment/terraform/)
deploy-terraform:
    #!/usr/bin/env bash
    set -euo pipefail
    cd deployment/terraform
    TERRAFORM_CMD="${TERRAFORM_CMD:-terraform}"
    echo "🚀 Deploying to AWS with Terraform..."
    $TERRAFORM_CMD plan
    read -p "Apply changes? (y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        $TERRAFORM_CMD apply
        echo "✅ Deployment complete!"
        echo ""
        $TERRAFORM_CMD output alb_url
    fi

# Build and push to ECR
push-ecr:
    #!/usr/bin/env bash
    set -euo pipefail
    cd deployment/terraform

    # Use op plugin run if AWS_CMD is set, otherwise use aws directly
    AWS_CMD="${AWS_CMD:-aws}"
    TERRAFORM_CMD="${TERRAFORM_CMD:-terraform}"

    ECR_URL=$($TERRAFORM_CMD output -raw ecr_repository_url)
    REGION="us-east-2"  # Hardcoded to match your deployment

    echo "🔨 Building Docker image for Lambda (x86_64/amd64)..."
    cd ../..
    docker build --platform linux/amd64 -t castalia .

    echo "🔐 Logging into ECR..."
    $AWS_CMD ecr get-login-password --region $REGION | \
        docker login --username AWS --password-stdin $ECR_URL

    echo "📤 Pushing to ECR..."
    docker tag castalia:latest $ECR_URL:latest
    docker push $ECR_URL:latest

    echo "✅ Image pushed to $ECR_URL:latest"

# Update Lambda functions with new image
# Note: This is for the Lambda deployment (deployment/terraform/)
# For the ECS deployment option (deployment/ecs/), see that directory's scripts
deploy-lambda:
    #!/usr/bin/env bash
    set -euo pipefail
    cd deployment/terraform

    AWS_CMD="${AWS_CMD:-aws}"
    TERRAFORM_CMD="${TERRAFORM_CMD:-terraform}"

    ECR_URL=$($TERRAFORM_CMD output -raw ecr_repository_url)
    WEB_FUNCTION=$($TERRAFORM_CMD output -raw web_lambda_function_name)
    SYNC_FUNCTION=$($TERRAFORM_CMD output -raw sync_lambda_function_name)
    REGION="us-east-2"

    echo "🔄 Updating Lambda functions with new image..."

    echo "   Updating web function..."
    $AWS_CMD lambda update-function-code \
        --function-name $WEB_FUNCTION \
        --image-uri $ECR_URL:latest \
        --region $REGION

    echo "   Updating sync function..."
    $AWS_CMD lambda update-function-code \
        --function-name $SYNC_FUNCTION \
        --image-uri $ECR_URL:latest \
        --region $REGION

    echo "✅ Lambda functions updated. Deployment complete!"
    echo "   Monitor: just aws-logs"

# Full deployment (build + push + deploy)
deploy: push-ecr deploy-lambda

# View AWS CloudWatch logs (web Lambda)
aws-logs:
    #!/usr/bin/env bash
    set -euo pipefail
    cd deployment/terraform
    AWS_CMD="${AWS_CMD:-aws}"
    TERRAFORM_CMD="${TERRAFORM_CMD:-terraform}"
    WEB_LOG_GROUP=$($TERRAFORM_CMD output -raw web_log_group)
    REGION="us-east-2"
    echo "📋 Tailing logs for web Lambda..."
    $AWS_CMD logs tail $WEB_LOG_GROUP --follow --region $REGION

# View sync Lambda logs
aws-logs-sync:
    #!/usr/bin/env bash
    set -euo pipefail
    cd deployment/terraform
    AWS_CMD="${AWS_CMD:-aws}"
    TERRAFORM_CMD="${TERRAFORM_CMD:-terraform}"
    SYNC_LOG_GROUP=$($TERRAFORM_CMD output -raw sync_log_group)
    REGION="us-east-2"
    echo "📋 Tailing logs for sync Lambda..."
    $AWS_CMD logs tail $SYNC_LOG_GROUP --follow --region $REGION

# Check Lambda function status
aws-status:
    #!/usr/bin/env bash
    set -euo pipefail
    cd deployment/terraform

    AWS_CMD="${AWS_CMD:-aws}"
    TERRAFORM_CMD="${TERRAFORM_CMD:-terraform}"

    WEB_FUNCTION=$($TERRAFORM_CMD output -raw web_lambda_function_name)
    SYNC_FUNCTION=$($TERRAFORM_CMD output -raw sync_lambda_function_name)
    REGION="us-east-2"

    echo "📊 Lambda Function Status:"
    echo ""
    echo "Web Function:"
    $AWS_CMD lambda get-function \
        --function-name $WEB_FUNCTION \
        --region $REGION \
        --query '{State:Configuration.State,LastModified:Configuration.LastModified,Runtime:Configuration.PackageType,Memory:Configuration.MemorySize,Timeout:Configuration.Timeout}' \
        --output table

    echo ""
    echo "Sync Function:"
    $AWS_CMD lambda get-function \
        --function-name $SYNC_FUNCTION \
        --region $REGION \
        --query '{State:Configuration.State,LastModified:Configuration.LastModified,Runtime:Configuration.PackageType,Memory:Configuration.MemorySize,Timeout:Configuration.Timeout}' \
        --output table

# Check EFS backup status
aws-backup-status:
    #!/usr/bin/env bash
    set -euo pipefail
    cd deployment/terraform

    AWS_CMD="${AWS_CMD:-aws}"
    TERRAFORM_CMD="${TERRAFORM_CMD:-terraform}"

    BACKUP_VAULT=$($TERRAFORM_CMD output -raw efs_backup_vault)
    REGION="us-east-2"

    if [ "$BACKUP_VAULT" = "null" ] || [ -z "$BACKUP_VAULT" ]; then
        echo "❌ Backups are not enabled"
        echo "   Enable with: enable_efs_backups = true in terraform.tfvars"
        exit 1
    fi

    echo "🔒 EFS Backup Status"
    echo ""
    echo "Backup Vault: $BACKUP_VAULT"
    echo ""

    echo "📋 Recent Backup Jobs (last 5):"
    $AWS_CMD backup list-backup-jobs \
        --by-backup-vault-name $BACKUP_VAULT \
        --max-results 5 \
        --region $REGION \
        --query 'BackupJobs[*].{CompletionDate:CompletionDate,State:State,Size:BackupSizeInBytes,ResourceType:ResourceType}' \
        --output table

    echo ""
    echo "💾 Available Recovery Points:"
    $AWS_CMD backup list-recovery-points-by-backup-vault \
        --backup-vault-name $BACKUP_VAULT \
        --region $REGION \
        --query 'RecoveryPoints[*].{CreationDate:CreationDate,Status:Status,Size:BackupSizeInBytes}' \
        --output table

# Destroy AWS infrastructure
destroy:
    #!/usr/bin/env bash
    set -euo pipefail
    cd deployment/terraform

    TERRAFORM_CMD="${TERRAFORM_CMD:-terraform}"

    echo "⚠️  WARNING: This will destroy all AWS infrastructure!"
    echo "   This includes:"
    echo "   - Lambda functions (web and sync)"
    echo "   - EFS filesystem and data"
    echo "   - Backup vault and recovery points"
    echo "   - API Gateway"
    echo "   - VPC and networking"
    echo ""
    echo "💡 Tip: Check backup status first with: just aws-backup-status"
    echo ""
    read -p "Are you sure? Type 'destroy' to confirm: " CONFIRM

    if [ "$CONFIRM" = "destroy" ]; then
        $TERRAFORM_CMD destroy
        echo "✅ Infrastructure destroyed"
    else
        echo "❌ Cancelled"
    fi

# Install development tools
install-tools:
    @echo "🔧 Installing development tools..."
    pip install black flake8 pytest pytest-mock
    @echo "✅ Tools installed"

# Check for updates
check-updates:
    @echo "🔍 Checking for updates..."
    pip list --outdated

# Run security scan
security-scan:
    #!/usr/bin/env bash
    set -euo pipefail
    source venv/bin/activate || true
    echo "🔒 Running security scan..."
    pip install safety
    safety check

# Database stats
db-stats:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ ! -f "output/triage.db" ]; then
        echo "❌ No database found"
        exit 1
    fi

    echo "📊 Database Statistics:"
    sqlite3 output/triage.db <<'EOF'
    .mode column
    .headers on
    SELECT 'Total Findings' as Metric, COUNT(*) as Count FROM findings
    UNION ALL
    SELECT 'Triaged', COUNT(*) FROM triage_decisions
    UNION ALL
    SELECT 'Pending Review', COUNT(*) FROM findings f
        LEFT JOIN triage_decisions td ON f.id = td.finding_id
        WHERE td.finding_id IS NULL;

    SELECT '---' as '', '---' as '';

    SELECT decision, COUNT(*) as count
    FROM triage_decisions
    GROUP BY decision;
    EOF

# Quick health check
health:
    #!/usr/bin/env bash
    set -euo pipefail
    echo "🏥 Health Check:"
    echo ""

    # Check if venv exists
    if [ -d "venv" ]; then
        echo "✅ Virtual environment exists"
    else
        echo "❌ Virtual environment missing (run: just setup)"
    fi

    # Check if frontend dependencies installed
    if [ -d "frontend/node_modules" ]; then
        echo "✅ Frontend dependencies installed"
    else
        echo "❌ Frontend dependencies missing (run: cd frontend && npm install)"
    fi

    # Check if database exists
    if [ -f "output/triage.db" ]; then
        echo "✅ Database exists"
    else
        echo "⚠️  No database (run: just load-sample-data)"
    fi

    # Check if Docker is running
    if docker info >/dev/null 2>&1; then
        echo "✅ Docker is running"
    else
        echo "❌ Docker is not running"
    fi

    # Check if containers are running
    if docker compose ps | grep -q "Up"; then
        echo "✅ Containers are running"
    else
        echo "⚠️  No containers running (run: just up)"
    fi

    # Check if backend is responding
    if curl -s http://localhost:8000/api/health > /dev/null 2>&1; then
        echo "✅ Backend API responding (http://localhost:8000)"
    else
        echo "⚠️  Backend not responding (run: just dev-backend)"
    fi

    # Check if frontend is responding
    if curl -s http://localhost:5173 > /dev/null 2>&1; then
        echo "✅ Frontend responding (http://localhost:5173)"
    else
        echo "⚠️  Frontend not responding (run: just dev-frontend)"
    fi
