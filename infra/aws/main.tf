# MCP server over the warehouse: one Lambda behind a Function URL with AWS_IAM auth. Nothing else (no VPC, no
# network appliance, no container service, no virtual machine, no database, no REST gateway). No inline policy on the role.

locals {
  log_group_name = "/aws/lambda/${var.function_name}"
  role_name      = "${var.function_name}-exec"
}

# Explicit log group so `terraform destroy` removes it (a group created by Lambda itself would stay behind).
resource "aws_cloudwatch_log_group" "mcp" {
  name              = local.log_group_name
  retention_in_days = 1
}

data "aws_iam_policy_document" "lambda_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "exec" {
  name               = local.role_name
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

resource "aws_iam_role_policy_attachment" "basic_execution" {
  role       = aws_iam_role.exec.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_lambda_function" "mcp" {
  function_name    = var.function_name
  role             = aws_iam_role.exec.arn
  runtime          = "python3.13"
  architectures    = ["arm64"]
  handler          = "mcp_aws.handler.handler"
  filename         = var.zip_path
  source_code_hash = filebase64sha256(var.zip_path)
  memory_size      = var.memory_mb
  timeout          = var.timeout_s

  environment {
    variables = {
      AAP_DB = "/var/task/warehouse.duckdb"
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.mcp,
    aws_iam_role_policy_attachment.basic_execution,
  ]
}

resource "aws_lambda_function_url" "mcp" {
  function_name      = aws_lambda_function.mcp.function_name
  authorization_type = "AWS_IAM"
}
