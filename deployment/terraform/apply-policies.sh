#!/usr/bin/env bash
# Script to create IAM role with Terraform deployment policies
# Usage: ./apply-policies.sh <iam-user-name>
#
# For 1Password or other AWS wrappers, set AWS_CMD environment variable:
#   export AWS_CMD="op plugin run -- aws"
#   ./apply-policies.sh castalia_dev

set -e

if [ -z "$1" ]; then
    echo "Usage: $0 <iam-user-name>"
    echo "Example: $0 castalia_dev"
    exit 1
fi

IAM_USER="$1"
ACCOUNT_ID="851725647446"
POLICY_PREFIX="CastaliaTerraform"
ROLE_NAME="CastaliaTerraformDeployer"

# Allow AWS command to be overridden via environment variable
AWS_CMD="${AWS_CMD:-aws}"

echo "Setting up Terraform deployment permissions"
echo "Account ID: $ACCOUNT_ID"
echo "Role: $ROLE_NAME"
echo "User allowed to assume role: $IAM_USER"
echo ""

# Function to create or update a policy
create_or_update_policy() {
    local policy_file=$1
    local policy_name=$2
    local policy_arn="arn:aws:iam::${ACCOUNT_ID}:policy/${policy_name}"

    echo "Processing policy: $policy_name" >&2

    # Check if policy exists
    if $AWS_CMD iam get-policy --policy-arn "$policy_arn" &>/dev/null; then
        echo "  → Policy exists, creating new version..." >&2

        # Get current default version
        DEFAULT_VERSION=$($AWS_CMD iam get-policy --policy-arn "$policy_arn" --query 'Policy.DefaultVersionId' --output text)

        # Try to create new version, capturing output and exit code
        ERROR_OUTPUT=$($AWS_CMD iam create-policy-version \
            --policy-arn "$policy_arn" \
            --policy-document "file://$policy_file" \
            --set-as-default 2>&1)
        EXIT_CODE=$?

        # Check if command failed
        if [ $EXIT_CODE -ne 0 ]; then
            echo "$ERROR_OUTPUT" >&2

            # Check if error is due to version limit
            if echo "$ERROR_OUTPUT" | grep -q "LimitExceeded"; then
                echo "  → Hit 5-version limit, deleting oldest non-default version..." >&2

                # Get all versions sorted by creation date (oldest first)
                OLDEST_VERSION=$($AWS_CMD iam list-policy-versions \
                    --policy-arn "$policy_arn" \
                    --query 'Versions[?IsDefaultVersion==`false`] | sort_by(@, &CreateDate)[0].VersionId' \
                    --output text)

                if [ -n "$OLDEST_VERSION" ] && [ "$OLDEST_VERSION" != "None" ]; then
                    echo "  → Deleting version: $OLDEST_VERSION" >&2
                    $AWS_CMD iam delete-policy-version \
                        --policy-arn "$policy_arn" \
                        --version-id "$OLDEST_VERSION" >&2

                    echo "  → Retrying version creation..." >&2
                    $AWS_CMD iam create-policy-version \
                        --policy-arn "$policy_arn" \
                        --policy-document "file://$policy_file" \
                        --set-as-default >&2

                    echo "  → Successfully created new version after cleanup" >&2
                else
                    echo "  ✗ Error: Could not find non-default version to delete" >&2
                    return 1
                fi
            else
                # Different error, propagate it
                return 1
            fi
        fi

        echo "  → Created new policy version (old default: $DEFAULT_VERSION)" >&2
    else
        echo "  → Creating new policy..." >&2
        $AWS_CMD iam create-policy \
            --policy-name "$policy_name" \
            --policy-document "file://$policy_file" \
            --description "Terraform deployment permissions for Castalia - $(basename $policy_file .json)" >&2

        echo "  → Created policy: $policy_arn" >&2
    fi

    echo "" >&2
    # Only output the ARN to stdout (for capture)
    echo "$policy_arn"
}

# Create or update all policies and collect their ARNs
echo "=== Creating/Updating IAM Policies ==="
echo ""

POLICY_ARNS=()
POLICY_ARNS+=( $(create_or_update_policy "policy-networking.json" "${POLICY_PREFIX}Networking") )
POLICY_ARNS+=( $(create_or_update_policy "policy-compute.json" "${POLICY_PREFIX}Compute") )
POLICY_ARNS+=( $(create_or_update_policy "policy-iam.json" "${POLICY_PREFIX}IAM") )
POLICY_ARNS+=( $(create_or_update_policy "policy-api-logging.json" "${POLICY_PREFIX}ApiLogging") )

echo "=== Creating IAM Role ==="
echo ""

# Create trust policy document
TRUST_POLICY=$(cat <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "AWS": "arn:aws:iam::${ACCOUNT_ID}:user/${IAM_USER}"
      },
      "Action": "sts:AssumeRole"
    }
  ]
}
EOF
)

ROLE_ARN="arn:aws:iam::${ACCOUNT_ID}:role/${ROLE_NAME}"

# Create role if it doesn't exist
if $AWS_CMD iam get-role --role-name "$ROLE_NAME" &>/dev/null; then
    echo "Role '$ROLE_NAME' already exists"
    echo "  → Updating trust policy..."
    $AWS_CMD iam update-assume-role-policy \
        --role-name "$ROLE_NAME" \
        --policy-document "$TRUST_POLICY"
    echo "  → Trust policy updated"
else
    echo "Creating role '$ROLE_NAME'..."
    $AWS_CMD iam create-role \
        --role-name "$ROLE_NAME" \
        --assume-role-policy-document "$TRUST_POLICY" \
        --description "Role for Terraform deployment of Castalia infrastructure"
    echo "  → Created role: $ROLE_ARN"
fi

echo ""
echo "=== Attaching Policies to Role ==="
echo ""

# Attach all policies to the role
for policy_arn in "${POLICY_ARNS[@]}"; do
    policy_name=$(basename "$policy_arn")

    if $AWS_CMD iam list-attached-role-policies --role-name "$ROLE_NAME" | grep -q "$policy_arn"; then
        echo "Policy $policy_name already attached to role"
    else
        echo "Attaching policy $policy_name to role..."
        $AWS_CMD iam attach-role-policy \
            --role-name "$ROLE_NAME" \
            --policy-arn "$policy_arn"
        echo "  → Attached"
    fi
done

echo ""
echo "✓ Setup complete!"
echo ""
echo "=========================================="
echo "To use this role for Terraform deployment:"
echo "=========================================="
echo ""
echo "1. Add this profile to ~/.aws/config:"
echo ""
echo "   [profile castalia-deployer]"
echo "   role_arn = $ROLE_ARN"
echo "   source_profile = default"
echo "   region = us-east-2"
echo ""
echo "2. Verify it works:"
echo "   AWS_PROFILE=castalia-deployer aws sts get-caller-identity"
echo ""
echo "3. Run terraform with the profile:"
echo "   AWS_PROFILE=castalia-deployer terraform plan"
echo "   AWS_PROFILE=castalia-deployer terraform apply"
echo ""
echo "   With 1Password (no profile needed):"
echo "   op plugin run -- terraform plan"
echo "   op plugin run -- terraform apply"
echo ""
echo "Role Details:"
echo "  Role ARN: $ROLE_ARN"
echo "  User allowed to assume: arn:aws:iam::${ACCOUNT_ID}:user/${IAM_USER}"
echo "  Policies attached:"
$AWS_CMD iam list-attached-role-policies --role-name "$ROLE_NAME" --query 'AttachedPolicies[?starts_with(PolicyName, `'$POLICY_PREFIX'`)].PolicyName' --output table
echo ""
echo "See README.md for more deployment options (aws-vault, manual role assumption, etc.)"
echo ""
echo "Optional: To require MFA for role assumption, add this condition to the trust policy:"
echo '  "Condition": { "Bool": { "aws:MultiFactorAuthPresent": "true" } }'
