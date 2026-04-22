variable "name"              { type = string }
variable "cluster_arn"       { type = string }
variable "image"             { type = string }
variable "container_port"    { type = number }
variable "desired_count"     { type = number, default = 1 }
variable "cpu"               { type = number, default = 512 }
variable "memory"            { type = number, default = 1024 }
variable "subnet_ids"        { type = list(string) }
variable "vpc_id"            { type = string }
variable "environment"       { type = map(string), default = {} }
variable "expose_publicly"   { type = bool, default = false }
variable "health_check_path" { type = string, default = "/healthz" }

# Placeholder skeleton: this module is deliberately abbreviated for
# brevity. A real implementation would provision:
#   - an ALB target group + listener rule (when expose_publicly = true)
#   - a Service Discovery namespace entry (when internal)
#   - CloudWatch log group
#   - IAM execution + task roles
#   - ECS task definition + service with CODE_DEPLOY controller
#   - Blue/green CodeDeploy application + deployment group
# See docs/DEPLOYMENT.md for the full plan.

resource "aws_cloudwatch_log_group" "this" {
  name              = "/company-atlas/${var.name}"
  retention_in_days = 14
}

output "public_url"     { value = var.expose_publicly ? "https://${var.name}.example.com" : null }
output "discovery_url"  { value = "${var.name}.local" }
