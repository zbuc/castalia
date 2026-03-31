export AWS_CMD="op plugin run -- aws"

echo "=== Checking IAM Policy Permissions ==="
echo ""

# Get the policy ARN
POLICY_ARN=$($AWS_CMD iam list-policies --scope Local --query "Policies[?PolicyName=='CastaliaTerraformApiLogging'].Arn" --output text)
echo "Policy ARN: $POLICY_ARN"
echo ""

# Get the default version
DEFAULT_VERSION=$($AWS_CMD iam get-policy --policy-arn "$POLICY_ARN" --query 'Policy.DefaultVersionId' --output text)
echo "Default Version: $DEFAULT_VERSION"
echo ""

# Get the full policy document
echo "=== Full Policy Document (Backup and KMS statements) ==="
$AWS_CMD iam get-policy-version \
--policy-arn "$POLICY_ARN" \
--version-id "$DEFAULT_VERSION" \
--query 'PolicyVersion.Document.Statement[?contains(Sid, `Backup`) || contains(Sid, `KMS`)]' \
--output json

echo ""
echo "=== Testing if role can assume ==="
$AWS_CMD sts assume-role \
--role-arn arn:aws:iam::851725647446:role/CastaliaTerraformDeployer \
--role-session-name test-permissions \
--duration-seconds 900 \
--query 'Credentials.AccessKeyId' \
--output text > /dev/null && echo "✅ Can assume role" || echo "❌ Cannot assume role"
