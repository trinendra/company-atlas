variable "name"        { type = string }
variable "subnet_ids"  { type = list(string) }
variable "vpc_id"      { type = string }
variable "node_type"   { type = string, default = "cache.t4g.micro" }

resource "aws_security_group" "this" {
  name   = "${var.name}-redis"
  vpc_id = var.vpc_id
  egress {
    from_port = 0, to_port = 0, protocol = "-1", cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_elasticache_subnet_group" "this" {
  name       = var.name
  subnet_ids = var.subnet_ids
}

resource "aws_elasticache_replication_group" "this" {
  replication_group_id       = var.name
  description                = "Company Atlas Redis"
  engine                     = "redis"
  engine_version             = "7.1"
  node_type                  = var.node_type
  num_cache_clusters         = 2
  automatic_failover_enabled = true
  subnet_group_name          = aws_elasticache_subnet_group.this.name
  security_group_ids         = [aws_security_group.this.id]
  port                       = 6379
}

output "connection_url" {
  value     = "redis://${aws_elasticache_replication_group.this.primary_endpoint_address}:6379/0"
  sensitive = true
}
