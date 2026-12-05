output "function_url" {
  value = aws_lambda_function_url.mcp.function_url
}

output "function_name" {
  value = aws_lambda_function.mcp.function_name
}

output "log_group" {
  value = aws_cloudwatch_log_group.mcp.name
}

output "role_name" {
  value = aws_iam_role.exec.name
}
