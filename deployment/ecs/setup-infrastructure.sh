#!/bin/bash
set -e

# Configuration
AWS_REGION=${AWS_REGION:-us-east-1}
VPC_CIDR="10.0.0.0/16"
CLUSTER_NAME="castalia-cluster"

echo "=== Castalia Infrastructure Setup ==="
echo "This will create:"
echo "  - VPC with public and private subnets"
echo "  - ECS Cluster (Fargate)"
echo "  - EFS filesystem for SQLite database"
echo "  - Application Load Balancer"
echo "  - IAM roles and policies"
echo "  - Security groups"
echo ""
read -p "Continue? (y/n) " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    exit 1
fi

AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)

# Step 1: Create VPC
echo ""
echo "Step 1: Creating VPC..."
VPC_ID=$(aws ec2 create-vpc \
    --cidr-block $VPC_CIDR \
    --tag-specifications "ResourceType=vpc,Tags=[{Key=Name,Value=castalia-vpc}]" \
    --query 'Vpc.VpcId' \
    --output text \
    --region $AWS_REGION)

echo "VPC created: $VPC_ID"

# Enable DNS hostnames
aws ec2 modify-vpc-attribute \
    --vpc-id $VPC_ID \
    --enable-dns-hostnames \
    --region $AWS_REGION

# Step 2: Create Internet Gateway
echo "Step 2: Creating Internet Gateway..."
IGW_ID=$(aws ec2 create-internet-gateway \
    --tag-specifications "ResourceType=internet-gateway,Tags=[{Key=Name,Value=castalia-igw}]" \
    --query 'InternetGateway.InternetGatewayId' \
    --output text \
    --region $AWS_REGION)

aws ec2 attach-internet-gateway \
    --vpc-id $VPC_ID \
    --internet-gateway-id $IGW_ID \
    --region $AWS_REGION

# Step 3: Create subnets
echo "Step 3: Creating subnets..."
PUBLIC_SUBNET_1=$(aws ec2 create-subnet \
    --vpc-id $VPC_ID \
    --cidr-block 10.0.1.0/24 \
    --availability-zone ${AWS_REGION}a \
    --tag-specifications "ResourceType=subnet,Tags=[{Key=Name,Value=castalia-public-1}]" \
    --query 'Subnet.SubnetId' \
    --output text \
    --region $AWS_REGION)

PUBLIC_SUBNET_2=$(aws ec2 create-subnet \
    --vpc-id $VPC_ID \
    --cidr-block 10.0.2.0/24 \
    --availability-zone ${AWS_REGION}b \
    --tag-specifications "ResourceType=subnet,Tags=[{Key=Name,Value=castalia-public-2}]" \
    --query 'Subnet.SubnetId' \
    --output text \
    --region $AWS_REGION)

PRIVATE_SUBNET_1=$(aws ec2 create-subnet \
    --vpc-id $VPC_ID \
    --cidr-block 10.0.10.0/24 \
    --availability-zone ${AWS_REGION}a \
    --tag-specifications "ResourceType=subnet,Tags=[{Key=Name,Value=castalia-private-1}]" \
    --query 'Subnet.SubnetId' \
    --output text \
    --region $AWS_REGION)

PRIVATE_SUBNET_2=$(aws ec2 create-subnet \
    --vpc-id $VPC_ID \
    --cidr-block 10.0.11.0/24 \
    --availability-zone ${AWS_REGION}b \
    --tag-specifications "ResourceType=subnet,Tags=[{Key=Name,Value=castalia-private-2}]" \
    --query 'Subnet.SubnetId' \
    --output text \
    --region $AWS_REGION)

# Step 4: Create route tables
echo "Step 4: Creating route tables..."
PUBLIC_RT=$(aws ec2 create-route-table \
    --vpc-id $VPC_ID \
    --tag-specifications "ResourceType=route-table,Tags=[{Key=Name,Value=castalia-public-rt}]" \
    --query 'RouteTable.RouteTableId' \
    --output text \
    --region $AWS_REGION)

aws ec2 create-route \
    --route-table-id $PUBLIC_RT \
    --destination-cidr-block 0.0.0.0/0 \
    --gateway-id $IGW_ID \
    --region $AWS_REGION

aws ec2 associate-route-table \
    --subnet-id $PUBLIC_SUBNET_1 \
    --route-table-id $PUBLIC_RT \
    --region $AWS_REGION

aws ec2 associate-route-table \
    --subnet-id $PUBLIC_SUBNET_2 \
    --route-table-id $PUBLIC_RT \
    --region $AWS_REGION

# Step 5: Create security groups
echo "Step 5: Creating security groups..."

# ALB security group
ALB_SG=$(aws ec2 create-security-group \
    --group-name castalia-alb-sg \
    --description "Security group for Castalia ALB" \
    --vpc-id $VPC_ID \
    --query 'GroupId' \
    --output text \
    --region $AWS_REGION)

aws ec2 authorize-security-group-ingress \
    --group-id $ALB_SG \
    --protocol tcp \
    --port 80 \
    --cidr 0.0.0.0/0 \
    --region $AWS_REGION

aws ec2 authorize-security-group-ingress \
    --group-id $ALB_SG \
    --protocol tcp \
    --port 443 \
    --cidr 0.0.0.0/0 \
    --region $AWS_REGION

# ECS task security group
ECS_SG=$(aws ec2 create-security-group \
    --group-name castalia-ecs-sg \
    --description "Security group for Castalia ECS tasks" \
    --vpc-id $VPC_ID \
    --query 'GroupId' \
    --output text \
    --region $AWS_REGION)

aws ec2 authorize-security-group-ingress \
    --group-id $ECS_SG \
    --protocol tcp \
    --port 5000 \
    --source-group $ALB_SG \
    --region $AWS_REGION

# EFS security group
EFS_SG=$(aws ec2 create-security-group \
    --group-name castalia-efs-sg \
    --description "Security group for Castalia EFS" \
    --vpc-id $VPC_ID \
    --query 'GroupId' \
    --output text \
    --region $AWS_REGION)

aws ec2 authorize-security-group-ingress \
    --group-id $EFS_SG \
    --protocol tcp \
    --port 2049 \
    --source-group $ECS_SG \
    --region $AWS_REGION

# Step 6: Create EFS filesystem
echo "Step 6: Creating EFS filesystem..."
EFS_ID=$(aws efs create-file-system \
    --performance-mode generalPurpose \
    --throughput-mode bursting \
    --encrypted \
    --tags Key=Name,Value=castalia-db \
    --query 'FileSystemId' \
    --output text \
    --region $AWS_REGION)

echo "Waiting for EFS to be available..."
aws efs wait file-system-available --file-system-id $EFS_ID --region $AWS_REGION

# Create mount targets
aws efs create-mount-target \
    --file-system-id $EFS_ID \
    --subnet-id $PRIVATE_SUBNET_1 \
    --security-groups $EFS_SG \
    --region $AWS_REGION

aws efs create-mount-target \
    --file-system-id $EFS_ID \
    --subnet-id $PRIVATE_SUBNET_2 \
    --security-groups $EFS_SG \
    --region $AWS_REGION

# Step 7: Create IAM roles
echo "Step 7: Creating IAM roles..."

# Task execution role
cat > /tmp/ecs-task-execution-trust-policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Service": "ecs-tasks.amazonaws.com"
      },
      "Action": "sts:AssumeRole"
    }
  ]
}
EOF

if ! aws iam get-role --role-name ecsTaskExecutionRole 2>/dev/null; then
    aws iam create-role \
        --role-name ecsTaskExecutionRole \
        --assume-role-policy-document file:///tmp/ecs-task-execution-trust-policy.json \
        --region $AWS_REGION

    aws iam attach-role-policy \
        --role-name ecsTaskExecutionRole \
        --policy-arn arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy \
        --region $AWS_REGION
fi

# Task role
if ! aws iam get-role --role-name castalia-task-role 2>/dev/null; then
    aws iam create-role \
        --role-name castalia-task-role \
        --assume-role-policy-document file:///tmp/ecs-task-execution-trust-policy.json \
        --region $AWS_REGION

    aws iam put-role-policy \
        --role-name castalia-task-role \
        --policy-name castalia-permissions \
        --policy-document file://iam-task-role-policy.json \
        --region $AWS_REGION
fi

# Step 8: Create ECS cluster
echo "Step 8: Creating ECS cluster..."
aws ecs create-cluster \
    --cluster-name $CLUSTER_NAME \
    --region $AWS_REGION

# Step 9: Create CloudWatch log group
echo "Step 9: Creating CloudWatch log group..."
aws logs create-log-group \
    --log-group-name /ecs/castalia \
    --region $AWS_REGION 2>/dev/null || true

# Output configuration
echo ""
echo "=== Infrastructure Setup Complete ==="
echo ""
echo "Save these values for deployment:"
echo "VPC_ID=$VPC_ID"
echo "PUBLIC_SUBNET_1=$PUBLIC_SUBNET_1"
echo "PUBLIC_SUBNET_2=$PUBLIC_SUBNET_2"
echo "PRIVATE_SUBNET_1=$PRIVATE_SUBNET_1"
echo "PRIVATE_SUBNET_2=$PRIVATE_SUBNET_2"
echo "ALB_SG=$ALB_SG"
echo "ECS_SG=$ECS_SG"
echo "EFS_ID=$EFS_ID"
echo "CLUSTER_NAME=$CLUSTER_NAME"
echo ""
echo "Update task-definition.json with:"
echo "  - EFS filesystem ID: $EFS_ID"
echo ""
echo "Next steps:"
echo "  1. Update task-definition.json with the EFS_ID"
echo "  2. Run ./deploy.sh to deploy the application"
