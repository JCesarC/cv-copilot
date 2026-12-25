# The demo environment (docs/spec.md, section 11, and docs/adr/0020). See README.md.
terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      project = var.name
    }
  }
}

data "aws_availability_zones" "available" {
  state = "available"
  # The VPC link of an HTTP API cannot be created in this zone of us-east-1.
  exclude_zone_ids = ["use1-az3"]
}

data "aws_caller_identity" "current" {}

locals {
  port = 8000
  azs  = slice(data.aws_availability_zones.available.names, 0, 2)
}
