output "host" {
  value = aws_db_instance.this.address
}
output "id" {
  value = aws_db_instance.this.identifier
}
output "master_secret_arn" {
  value = aws_db_instance.this.master_user_secret[0].secret_arn
}
