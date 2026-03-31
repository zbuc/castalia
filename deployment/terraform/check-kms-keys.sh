#!/usr/bin/env bash
# Check KMS key availability for AWS Backup

set -e

AWS_CMD="${AWS_CMD:-aws}"
REGION="us-east-2"

echo "=== Checking KMS Keys in $REGION ==="
echo ""

echo "1. Looking for AWS-managed backup key (aws/backup)..."
$AWS_CMD kms list-aliases \
    --region "$REGION" \
    --query "Aliases[?AliasName=='alias/aws/backup'].[AliasName,TargetKeyId]" \
    --output table

if $AWS_CMD kms list-aliases --region "$REGION" --query "Aliases[?AliasName=='alias/aws/backup'].TargetKeyId" --output text | grep -q .; then
    echo "✅ aws/backup key exists in $REGION"
    KEY_ID=$($AWS_CMD kms list-aliases --region "$REGION" --query "Aliases[?AliasName=='alias/aws/backup'].TargetKeyId" --output text)
    echo "   Key ID: $KEY_ID"
    echo ""
    echo "   Checking key details..."
    $AWS_CMD kms describe-key --key-id "$KEY_ID" --region "$REGION" --query 'KeyMetadata.[KeyState,KeyManager,Enabled]' --output table
else
    echo "⚠️  aws/backup key does NOT exist in $REGION"
    echo "   This is likely why backup vault creation is failing!"
    echo ""
    echo "   Solution: Create a customer-managed KMS key for backups"
fi

echo ""
echo "2. Looking for AWS-managed EFS key (aws/elasticfilesystem)..."
$AWS_CMD kms list-aliases \
    --region "$REGION" \
    --query "Aliases[?AliasName=='alias/aws/elasticfilesystem'].[AliasName,TargetKeyId]" \
    --output table

echo ""
echo "3. Listing all AWS-managed keys in region..."
$AWS_CMD kms list-aliases \
    --region "$REGION" \
    --query "Aliases[?starts_with(AliasName, 'alias/aws/')].[AliasName,TargetKeyId]" \
    --output table

echo ""
echo "=== Analysis ==="
echo "AWS Backup vaults require KMS encryption."
echo "If the aws/backup key doesn't exist, you need to either:"
echo "  1. Create a customer-managed KMS key for backups (RECOMMENDED)"
echo "  2. Trigger creation of aws/backup by creating a vault manually first"
echo ""
echo "The article you found is correct - backup keys must exist in each region."
