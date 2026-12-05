terraform {
  required_version = "~> 1.17"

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
      project = "analytics-agent-proof"
      module  = "mcp-aws"
      ttl     = "1h"
    }
  }
}
