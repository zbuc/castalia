#!/bin/bash
set -e

# Configuration
AWS_REGION=${AWS_REGION:-us-east-1}
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
ECR_REPO_NAME="castalia"
IMAGE_TAG=${IMAGE_TAG:-latest}

echo "=== Castalia ECS Deployment ==="
echo "AWS Account: $AWS_ACCOUNT_ID"
echo "Region: $AWS_REGION"
echo "Image Tag: $IMAGE_TAG"
echo ""

# Step 1: Create ECR repository if it doesn't exist
echo "Step 1: Setting up ECR repository..."
if ! aws ecr describe-repositories --repository-names $ECR_REPO_NAME --region $AWS_REGION 2>/dev/null; then
    echo "Creating ECR repository..."
    aws ecr create-repository \
        --repository-name $ECR_REPO_NAME \
        --region $AWS_REGION \
        --image-scanning-configuration scanOnPush=true \
        --encryption-configuration encryptionType=AES256
else
    echo "ECR repository already exists"
fi

# Step 2: Build and push Docker image
echo ""
echo "Step 2: Building Docker image..."
cd ../..
docker build -t $ECR_REPO_NAME:$IMAGE_TAG .

# Login to ECR
echo "Logging in to ECR..."
aws ecr get-login-password --region $AWS_REGION | \
    docker login --username AWS --password-stdin $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com

# Tag and push
echo "Pushing image to ECR..."
docker tag $ECR_REPO_NAME:$IMAGE_TAG \
    $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$ECR_REPO_NAME:$IMAGE_TAG

docker push $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$ECR_REPO_NAME:$IMAGE_TAG

# Step 3: Update task definition with account ID and region
echo ""
echo "Step 3: Updating task definition..."
cd deployment/ecs

# Replace placeholders in task definition
sed -e "s/ACCOUNT_ID/$AWS_ACCOUNT_ID/g" \
    -e "s/REGION/$AWS_REGION/g" \
    task-definition.json > task-definition-resolved.json

# Register task definition
echo "Registering task definition..."
TASK_DEF_ARN=$(aws ecs register-task-definition \
    --cli-input-json file://task-definition-resolved.json \
    --region $AWS_REGION \
    --query 'taskDefinition.taskDefinitionArn' \
    --output text)

echo "Task definition registered: $TASK_DEF_ARN"

# Step 4: Update or create ECS service
echo ""
echo "Step 4: Updating ECS service..."

# Check if service exists
if aws ecs describe-services \
    --cluster castalia-cluster \
    --services castalia-service \
    --region $AWS_REGION \
    --query 'services[0].status' \
    --output text 2>/dev/null | grep -q ACTIVE; then

    echo "Updating existing service..."
    aws ecs update-service \
        --cluster castalia-cluster \
        --service castalia-service \
        --task-definition $TASK_DEF_ARN \
        --region $AWS_REGION \
        --force-new-deployment
else
    echo "Service not found. Please create it using the AWS Console or create-service.sh"
fi

echo ""
echo "=== Deployment Complete ==="
echo "Service will be updated in 2-5 minutes"
echo ""
echo "Monitor deployment:"
echo "  aws ecs describe-services --cluster castalia-cluster --services castalia-service --region $AWS_REGION"
echo ""
echo "View logs:"
echo "  aws logs tail /ecs/castalia --follow --region $AWS_REGION"
