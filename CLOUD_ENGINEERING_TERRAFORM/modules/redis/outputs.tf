output "host" {
  value = aws_elasticache_replication_group.this.primary_endpoint_address
}
output "id" {
  value = aws_elasticache_replication_group.this.id
}
output "password" {
 value = random_password.auth.result
 sensitive = true
}
