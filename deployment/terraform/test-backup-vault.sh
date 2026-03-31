#!/usr/bin/env bash
# Test script to manually create backup vault using AWS CLI
# This helps isolate whether the issue is Terraform-specific or permissions-based

set -e

AWS_CMD="${AWS_CMD:-aws}"
REGION="us-east-2"
VAULT_NAME="castalia-test-manual-vault"

echo "Testing backup vault creation with assumed role..."
echo ""

# Try creating a minimal backup vault
echo "Creating backup vault: $VAULT_NAME"
$AWS_CMD backup create-backup-vault \
    --backup-vault-name "$VAULT_NAME" \
    --region "$REGION" \
    2>&1 | tee /tmp/backup-vault-test.log

EXIT_CODE=$?

if [ $EXIT_CODE -eq 0 ]; then
    echo ""
    echo "✅ Success! Vault created successfully."
    echo "This means permissions are correct - issue might be Terraform-specific."
    echo ""
    echo "Cleaning up test vault..."
    $AWS_CMD backup delete-backup-vault \
        --backup-vault-name "$VAULT_NAME" \
        --region "$REGION"
else
    echo ""
    echo "❌ Failed to create vault"
    echo "Error output saved to /tmp/backup-vault-test.log"
    echo ""
    echo "Next steps:"
    echo "1. Check for Service Control Policies (SCPs) in your AWS Organization"
    echo "2. Check if there are resource quotas for AWS Backup in this region"
    echo "3. Try in a different region to rule out regional issues"
fi
