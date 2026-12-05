variable "region" {
  description = "AWS region. The price list and the credit are read for us-east-1."
  type        = string
  default     = "us-east-1"
}

variable "function_name" {
  description = "Lambda name. Must start with aap- so the deploy identity can only touch these functions."
  type        = string
  default     = "aap-mcp-warehouse"

  validation {
    condition     = startswith(var.function_name, "aap-")
    error_message = "function_name must start with aap-."
  }
}

variable "zip_path" {
  description = "Zip built by `python -m mcp_aws.package` (code, sqlglot, duckdb for arm64, the packaged database)."
  type        = string
  default     = "build/mcp-aws.zip"
}

variable "memory_mb" {
  description = "Smallest memory that loads DuckDB and answers the question set."
  type        = number
  default     = 256
}

variable "timeout_s" {
  type    = number
  default = 10
}
