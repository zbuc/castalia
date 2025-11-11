terraform {
  required_version = ">= 1.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # Uncomment to use S3 backend for state management
  # backend "s3" {
  #   bucket         = "your-terraform-state-bucket"
  #   key            = "castalia/terraform.tfstate"
  #   region         = "us-east-2"
  #   encrypt        = true
  #   dynamodb_table = "terraform-state-lock"
  # }
}

provider "aws" {
  region = var.aws_region

  # Assume the deployment role using credentials from environment
  # This works with:
  # - 1Password: op plugin run -- terraform plan
  # - AWS profiles: AWS_PROFILE=castalia-deployer terraform plan
  # - Direct credentials: AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY
  #
  # The provider uses your base credentials to assume this role automatically,
  # giving Terraform elevated permissions for infrastructure deployment.
  assume_role {
    role_arn     = "arn:aws:iam::851725647446:role/CastaliaTerraformDeployer"
    session_name = "terraform-${var.environment}"
  }

  default_tags {
    tags = {
      Project     = "Castalia"
      Environment = var.environment
      ManagedBy   = "Terraform"
    }
  }
}

# VPC Module (Lambda optimized - no NAT Gateway)
module "vpc" {
  source = "./modules/vpc-lambda"

  project_name         = var.project_name
  environment          = var.environment
  vpc_cidr             = var.vpc_cidr
  availability_zones   = var.availability_zones
  private_subnet_cidrs = var.private_subnet_cidrs
  enable_flow_logs     = var.enable_flow_logs
}

# Lambda IAM Module
module "lambda_iam" {
  source = "./modules/lambda-iam"

  project_name           = var.project_name
  environment            = var.environment
  vpc_id                 = module.vpc.vpc_id
  efs_arn                = module.efs.file_system_arn
  efs_security_group_id  = module.efs.security_group_id
}

# EFS Module
module "efs" {
  source = "./modules/efs"

  project_name              = var.project_name
  environment               = var.environment
  vpc_id                    = module.vpc.vpc_id
  private_subnet_ids        = module.vpc.private_subnet_ids
  lambda_security_group_id  = module.lambda_iam.lambda_security_group_id
}

# Lambda Module
module "lambda" {
  source = "./modules/lambda"

  project_name     = var.project_name
  environment      = var.environment

  # Networking
  private_subnet_ids        = module.vpc.private_subnet_ids
  lambda_security_group_id  = module.lambda_iam.lambda_security_group_id

  # IAM
  lambda_execution_role_arn = module.lambda_iam.lambda_execution_role_arn

  # EFS
  efs_access_point_arn = module.efs.access_point_arn

  # Container images
  web_image_uri  = var.web_image_uri
  sync_image_uri = var.sync_image_uri

  # Lambda configuration
  web_memory_size       = var.web_memory_size
  web_timeout           = var.web_timeout
  sync_memory_size      = var.sync_memory_size
  sync_timeout          = var.sync_timeout

  # EventBridge and Inspector configuration
  enable_scheduled_sync      = var.enable_scheduled_sync
  sync_schedule_expression   = var.scheduled_sync_expression
  inspector_severity_filter  = var.inspector_severity_filter
}
