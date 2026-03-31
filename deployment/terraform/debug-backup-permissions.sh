#!/usr/bin/env bash
# Comprehensive debugging for backup vault creation issues

set -e

AWS_CMD="${AWS_CMD:-aws}"
REGION="us-east-2"

echo "=== AWS Backup Permissions Debugging ==="
echo ""

# Check if account is in an organization
echo "1. Checking if account is in an AWS Organization..."
if $AWS_CMD organizations describe-organization 2>/dev/null; then
    echo ""
    echo "⚠️  Account is in an organization. Checking for SCPs..."
    echo ""

    # List policies
    echo "Organization policies:"
    $AWS_CMD organizations list-policies --filter SERVICE_CONTROL_POLICY --query 'Policies[*].[Name,Id]' --output table || echo "Cannot list policies (need organization admin access)"
    echo ""
    echo "To check if SCPs are blocking backup:CreateBackupVault, you'll need"
    echo "organization admin access to review policy contents."
else
    echo "✅ Account is not in an organization (no SCPs to worry about)"
fi

echo ""
echo "2. Checking AWS Backup service quotas..."
$AWS_CMD service-quotas get-service-quota \
    --service-code backup \
    --quota-code L-A3C7GJB1 \
    --region "$REGION" \
    --query 'Quota.[QuotaName,Value]' \
    --output table 2>/dev/null || echo "Could not fetch quota for backup vaults"

echo ""
echo "3. Listing existing backup vaults in region..."
$AWS_CMD backup list-backup-vaults \
    --region "$REGION" \
    --query 'BackupVaultList[*].[BackupVaultName,NumberOfRecoveryPoints]' \
    --output table

echo ""
echo "4. Checking AWS Backup service availability..."
$AWS_CMD backup list-backup-vaults --region "$REGION" --max-results 1 > /dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ AWS Backup service is accessible in $REGION"
else
    echo "❌ Cannot access AWS Backup service in $REGION"
fi

echo ""
echo "5. Getting current identity..."
$AWS_CMD sts get-caller-identity --output table

echo ""
echo "6. Checking for any deny policies on current role..."
ROLE_NAME="CastaliaTerraformDeployer"
echo "Inline policies for $ROLE_NAME:"
$AWS_CMD iam list-role-policies --role-name "$ROLE_NAME" --output table

echo ""
echo "=== Next Step: Try Manual Vault Creation ==="
echo "Run: ./test-backup-vault.sh"
echo ""
echo "If manual creation also fails with the same generic error,"
echo "the issue is likely:"
echo "  - SCP blocking the action"
echo "  - Service quota reached"
echo "  - AWS Backup service issue in region"
echo ""
echo "If manual creation SUCCEEDS, the issue is Terraform-specific."
