resource "aws_elasticache_subnet_group" "this" {
  name = var.name
  subnet_ids = var.subnets
}
resource "aws_security_group" "cache" {
  name_prefix = "${var.name}-cache-"
  vpc_id = var.vpc_id
  ingress {
    from_port = 6379
    to_port = 6379
    protocol = "tcp"
    security_groups = [var.node_sg]
  }
  egress {
    from_port = 0
    to_port = 0
    protocol = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
resource "random_password" "auth" {
  length = 48
  special = false
}
resource "aws_elasticache_replication_group" "this" {
  replication_group_id = var.name
  description = "ERP Redis broker and cache"
  engine = "redis"
  engine_version = var.engine_version
  node_type = var.node_type
  num_cache_clusters = 1 + var.replicas
  automatic_failover_enabled = var.replicas > 0
  multi_az_enabled = var.replicas > 0
  subnet_group_name = aws_elasticache_subnet_group.this.name
  security_group_ids = [aws_security_group.cache.id]
  at_rest_encryption_enabled = true
  transit_encryption_enabled = true
  auth_token = random_password.auth.result
  snapshot_retention_limit = 0
  apply_immediately = true
}
