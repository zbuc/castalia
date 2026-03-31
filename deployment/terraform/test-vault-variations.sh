#!/usr/bin/env bash
# Test different backup vault creation scenarios to isolate the issue

set -e

AWS_CMD="${AWS_CMD:-aws}"
REGION="us-east-2"

echo "Testing different backup vault creation scenarios..."
echo ""

# Test 1: Minimal vault (no tags, no KMS)
echo "=== Test 1: Minimal vault (no tags) ==="
VAULT1="castalia-test-minimal"
echo "Creating: $VAULT1"
if $AWS_CMD backup create-backup-vault \
    --backup-vault-name "$VAULT1" \
    --region "$REGION" 2>&1; then
    echo "✅ SUCCESS: Minimal vault created"
    $AWS_CMD backup delete-backup-vault --backup-vault-name "$VAULT1" --region "$REGION"
else
    echo "❌ FAILED: Cannot create even minimal vault"
    echo "This suggests a fundamental permission or SCP issue"
fi

echo ""
echo "=== Test 2: Vault with tags ==="
VAULT2="castalia-test-with-tags"
echo "Creating: $VAULT2"
if $AWS_CMD backup create-backup-vault \
    --backup-vault-name "$VAULT2" \
    --backup-vault-tags "Name=$VAULT2,Environment=test" \
    --region "$REGION" 2>&1; then
    echo "✅ SUCCESS: Vault with tags created"
    $AWS_CMD backup delete-backup-vault --backup-vault-name "$VAULT2" --region "$REGION"
else
    echo "❌ FAILED: Tags are causing the issue"
    echo "Check tag-based conditions in policies or SCPs"
fi

echo ""
echo "=== Test 3: Check if castalia-production-efs-backup already exists ==="
if $AWS_CMD backup describe-backup-vault \
    --backup-vault-name "castalia-production-efs-backup" \
    --region "$REGION" 2>/dev/null; then
    echo "⚠️  VAULT ALREADY EXISTS!"
    echo "Terraform might be failing because the vault exists from a previous run"
    echo "This could happen if Terraform state is out of sync"
else
    echo "✅ Vault does not exist (good)"
fi

echo ""
echo "=== Summary ==="
echo "If Test 1 succeeds: Permissions are OK, issue is with tags or Terraform"
echo "If Test 1 fails: Fundamental permission issue (SCP, quota, or missing permission)"
