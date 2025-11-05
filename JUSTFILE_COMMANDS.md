# Justfile Commands Quick Reference

Common commands for Castalia development.

## Installation

```bash
# macOS
brew install just

# Linux
curl --proto '=https' --tlsv1.2 -sSf https://just.systems/install.sh | bash

# Via cargo
cargo install just

# Windows
cargo install just
# or: scoop install just
```

## Most Used Commands

```bash
just                # List all commands
just setup          # One-time setup (venv, dependencies)
just up             # Start with Docker (production-like)
just dev            # Start native Python (fast iteration)
just down           # Stop containers
just logs           # View logs
```

## Development Commands

| Command | Description |
|---------|-------------|
| `just setup` | Create venv and install dependencies |
| `just dev` | Start native Python development server |
| `just up` | Start with Docker Compose |
| `just up-detached` | Start Docker in background |
| `just down` | Stop Docker containers |
| `just logs` | Stream container logs |
| `just shell` | Open shell in running container |
| `just build` | Build Docker image |

## Data Commands

| Command | Description |
|---------|-------------|
| `just load-sample-data` | Load sample Inspector findings |
| `just db-stats` | Show database statistics |
| `just backup-db` | Backup database to timestamped file |
| `just export-training` | Export data for DeBERTa training |
| `just recommend-rules` | Analyze patterns and suggest rules |

## Code Quality

| Command | Description |
|---------|-------------|
| `just format` | Format code with Black |
| `just lint` | Check code style with flake8 |
| `just test` | Run pytest suite |
| `just security-scan` | Scan dependencies for vulnerabilities |

## AWS Deployment

| Command | Description |
|---------|-------------|
| `just deploy` | Full deployment (build + push + deploy) |
| `just deploy-terraform` | Deploy with Terraform |
| `just push-ecr` | Build and push image to ECR |
| `just deploy-ecs` | Update ECS service |
| `just aws-logs` | View CloudWatch logs |
| `just aws-shell` | SSH into ECS container |
| `just aws-status` | Check deployment status |
| `just destroy` | Destroy AWS infrastructure (⚠️ dangerous) |

## Utilities

| Command | Description |
|---------|-------------|
| `just health` | Run health check diagnostics |
| `just clean` | Remove cache files |
| `just clean-all` | Remove venv, data, containers |
| `just install-tools` | Install development tools |
| `just check-updates` | Check for outdated packages |

## Common Workflows

### First Time Setup

```bash
just setup
just load-sample-data
just dev
# Visit http://localhost:5000
```

### Daily Development

```bash
just up-detached           # Start in background
# ... code changes ...
just logs                  # Check for errors
just format                # Format before commit
just down                  # Stop when done
```

### Before Committing

```bash
just format
just lint
just test
git add .
git commit -m "Your message"
```

### Deploy to AWS

```bash
# First time
cd deployment/terraform
terraform init
terraform apply
cd ../..

# Subsequent deployments
just deploy  # Builds, pushes, and updates ECS
```

### Debug Production Issue

```bash
just aws-logs              # See what's happening
just aws-shell             # SSH in to investigate
just aws-status            # Check service health
```

## Customizing

### Add Your Own Commands

Edit `justfile`:

```just
# My custom command
my-command arg1 arg2:
    echo "Running with {{arg1}} and {{arg2}}"
    python scripts/my_script.py --arg1={{arg1}}
```

Usage:
```bash
just my-command value1 value2
```

### Environment Variables

Create `.env` file:

```bash
cp .env.example .env
vim .env
```

Variables are automatically loaded by docker-compose.

## Tips

1. **Tab completion**: `just --completions bash > /etc/bash_completion.d/just`

2. **List recipes**: `just --list` or just `just`

3. **Dry run**: `just --dry-run command` to see what would run

4. **Working directory**: `just --working-directory /path/to/dir command`

5. **Help for recipe**: `just --show command` to see the code

## Troubleshooting

### "just: command not found"

Install just: `brew install just` or see Installation above

### "docker: command not found"

Install Docker Desktop or docker.io

### "Permission denied"

Add execute permission: `chmod +x justfile`

### Recipe fails

- Check you're in project root: `pwd`
- View the recipe code: `just --show command-name`
- Run with verbose output: `just --verbose command-name`

## Documentation

- Full guide: [LOCAL_DEV.md](LOCAL_DEV.md)
- Justfile docs: https://just.systems/man/en/
- All recipes: `just --list`
