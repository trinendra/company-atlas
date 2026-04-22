terraform {
  required_version = ">= 1.8.0"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.50" }
    ec  = { source = "elastic/ec", version = "~> 0.12" }
  }
}

provider "aws" {
  region = var.aws_region
}

provider "ec" {
  apikey = var.ec_api_key
}

variable "aws_region" { type = string, default = "us-east-1" }
variable "env"        { type = string, default = "dev" }
variable "ec_api_key" { type = string, sensitive = true }
variable "openai_api_key" { type = string, sensitive = true, default = "" }
variable "image_tag"  { type = string, default = "latest" }

# ----- Networking -----
data "aws_vpc" "default" { default = true }
data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
}

# ----- ECR (one repo per image) -----
module "ecr_api" {
  source = "../../modules/ecr"
  name   = "company-atlas/api"
}
module "ecr_embedder" {
  source = "../../modules/ecr"
  name   = "company-atlas/embedder"
}
module "ecr_web" {
  source = "../../modules/ecr"
  name   = "company-atlas/web"
}

# ----- Elastic Cloud -----
module "elastic_cloud" {
  source  = "../../modules/elastic_cloud"
  name    = "company-atlas-${var.env}"
  version = "8.13.4"
  region  = var.aws_region
}

# ----- Redis -----
module "redis" {
  source             = "../../modules/redis"
  name               = "company-atlas-${var.env}"
  subnet_ids         = data.aws_subnets.default.ids
  vpc_id             = data.aws_vpc.default.id
  node_type          = "cache.t4g.micro"
}

# ----- ECS cluster + services -----
resource "aws_ecs_cluster" "this" {
  name = "company-atlas-${var.env}"
}

module "svc_embedder" {
  source                = "../../modules/ecs_service"
  name                  = "embedder"
  cluster_arn           = aws_ecs_cluster.this.arn
  image                 = "${module.ecr_embedder.repository_url}:${var.image_tag}"
  container_port        = 8100
  desired_count         = 2
  cpu                   = 1024
  memory                = 2048
  subnet_ids            = data.aws_subnets.default.ids
  vpc_id                = data.aws_vpc.default.id
  environment = {
    LOG_LEVEL = "INFO"
  }
  expose_publicly = false
}

module "svc_api" {
  source                = "../../modules/ecs_service"
  name                  = "api"
  cluster_arn           = aws_ecs_cluster.this.arn
  image                 = "${module.ecr_api.repository_url}:${var.image_tag}"
  container_port        = 8000
  desired_count         = 3
  cpu                   = 1024
  memory                = 2048
  subnet_ids            = data.aws_subnets.default.ids
  vpc_id                = data.aws_vpc.default.id
  environment = {
    ES_HOSTS                            = module.elastic_cloud.endpoint
    ES_USERNAME                         = module.elastic_cloud.username
    ES_PASSWORD                         = module.elastic_cloud.password
    REDIS_URL                           = module.redis.connection_url
    EMBEDDER_URL                        = "http://${module.svc_embedder.discovery_url}:8100"
    OPENAI_API_KEY                      = var.openai_api_key
    FEATURE_LLM_QUERY_UNDERSTANDING     = "true"
    FEATURE_SEMANTIC_RERANK             = "true"
  }
  expose_publicly = true
  health_check_path = "/healthz"
}

module "svc_web" {
  source                = "../../modules/ecs_service"
  name                  = "web"
  cluster_arn           = aws_ecs_cluster.this.arn
  image                 = "${module.ecr_web.repository_url}:${var.image_tag}"
  container_port        = 3000
  desired_count         = 2
  cpu                   = 512
  memory                = 1024
  subnet_ids            = data.aws_subnets.default.ids
  vpc_id                = data.aws_vpc.default.id
  environment = {
    NEXT_PUBLIC_API_BASE = module.svc_api.public_url
  }
  expose_publicly = true
}

# ----- Outputs -----
output "api_url"      { value = module.svc_api.public_url }
output "web_url"      { value = module.svc_web.public_url }
output "es_endpoint"  { value = module.elastic_cloud.endpoint, sensitive = true }
output "redis_url"    { value = module.redis.connection_url, sensitive = true }
