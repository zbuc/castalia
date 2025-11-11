#!/usr/bin/env bash
# Script to delete IAM role and Terraform deployment policies
# Usage: ./cleanup-policies.sh
#
# For 1Password or other AWS wrappers, set AWS_CMD environment variable:
#   export AWS_CMD="op plugin run -- aws"
#   ./cleanup-policies.sh

set -e

ACCOUNT_ID="851725647446"
POLICY_PREFIX="CastaliaTerraform"
ROLE_NAME="CastaliaTerraformDeployer"

# Allow AWS command to be overridden via environment variable
AWS_CMD="${AWS_CMD:-aws}"

echo "Cleaning up Terraform deployment IAM resources"
echo "Account ID: $ACCOUNT_ID"
echo "Role: $ROLE_NAME"
echo ""

# Function to detach and delete a policy
cleanup_policy() {
    local policy_name=$1
    local policy_arn="arn:aws:iam::${ACCOUNT_ID}:policy/${policy_name}"

    echo "Processing policy: $policy_name"

    # Check if policy exists
    if ! $AWS_CMD iam get-policy --policy-arn "$policy_arn" &>/dev/null; then
        echo "  → Policy does not exist, skipping"
        echo ""
        return
    fi

    # Detach from role if attached
    if $AWS_CMD iam list-attached-role-policies --role-name "$ROLE_NAME" 2>/dev/null | grep -q "$policy_arn"; then
        echo "  → Detaching policy from role..."
        $AWS_CMD iam detach-role-policy \
            --role-name "$ROLE_NAME" \
            --policy-arn "$policy_arn"
        echo "  → Detached policy from role"
    else
        echo "  → Policy not attached to role"
    fi

    # Delete all non-default versions
    echo "  → Deleting non-default policy versions..."
    NON_DEFAULT_VERSIONS=$($AWS_CMD iam list-policy-versions --policy-arn "$policy_arn" --query 'Versions[?!IsDefaultVersion].VersionId' --output text)
    if [ -n "$NON_DEFAULT_VERSIONS" ]; then
        for version in $NON_DEFAULT_VERSIONS; do
            $AWS_CMD iam delete-policy-version --policy-arn "$policy_arn" --version-id "$version"
            echo "    → Deleted version: $version"
        done
    fi

    # Delete the policy
    echo "  → Deleting policy..."
    $AWS_CMD iam delete-policy --policy-arn "$policy_arn"
    echo "  → Deleted policy"
    echo ""
}

# Delete the role first
echo "=== Deleting IAM Role ==="
echo ""

if $AWS_CMD iam get-role --role-name "$ROLE_NAME" &>/dev/null; then
    echo "Deleting role: $ROLE_NAME"

    # Detach all policies from role first
    echo "  → Detaching all policies from role..."
    ATTACHED_POLICIES=$($AWS_CMD iam list-attached-role-policies --role-name "$ROLE_NAME" --query 'AttachedPolicies[].PolicyArn' --output text)

    if [ -n "$ATTACHED_POLICIES" ]; then
        for policy_arn in $ATTACHED_POLICIES; do
            echo "    → Detaching $(basename $policy_arn)"
            $AWS_CMD iam detach-role-policy \
                --role-name "$ROLE_NAME" \
                --policy-arn "$policy_arn"
        done
    fi

    # Delete inline policies if any
    INLINE_POLICIES=$($AWS_CMD iam list-role-policies --role-name "$ROLE_NAME" --query 'PolicyNames[]' --output text)
    if [ -n "$INLINE_POLICIES" ]; then
        for policy_name in $INLINE_POLICIES; do
            echo "    → Deleting inline policy: $policy_name"
            $AWS_CMD iam delete-role-policy \
                --role-name "$ROLE_NAME" \
                --policy-name "$policy_name"
        done
    fi

    # Delete the role
    echo "  → Deleting role..."
    $AWS_CMD iam delete-role --role-name "$ROLE_NAME"
    echo "  → Deleted role"
else
    echo "Role '$ROLE_NAME' does not exist, skipping"
fi

echo ""
echo "=== Deleting IAM Policies ==="
echo ""

# Process each policy
cleanup_policy "${POLICY_PREFIX}Networking"
cleanup_policy "${POLICY_PREFIX}Compute"
cleanup_policy "${POLICY_PREFIX}IAM"
cleanup_policy "${POLICY_PREFIX}ApiLogging"

echo "✓ All resources cleaned up successfully!"
