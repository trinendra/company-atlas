variable "name"    { type = string }
variable "version" { type = string, default = "8.13.4" }
variable "region"  { type = string, default = "us-east-1" }

data "ec_stack" "latest" {
  version_regex = "^${var.version}$"
  region        = "aws-${var.region}"
}

resource "ec_deployment" "this" {
  name                   = var.name
  region                 = "aws-${var.region}"
  version                = data.ec_stack.latest.version
  deployment_template_id = "aws-io-optimized-v3"

  elasticsearch = {
    hot = { autoscaling = { max_size = "128g" } }
  }

  kibana = {}
}

output "endpoint" { value = ec_deployment.this.elasticsearch.https_endpoint, sensitive = true }
output "username" { value = ec_deployment.this.elasticsearch_username, sensitive = true }
output "password" { value = ec_deployment.this.elasticsearch_password, sensitive = true }
