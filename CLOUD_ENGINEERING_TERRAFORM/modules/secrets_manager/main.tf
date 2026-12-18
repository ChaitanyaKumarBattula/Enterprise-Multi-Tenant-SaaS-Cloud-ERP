resource "random_password" "app" {
  for_each = toset(["db_migrator","db_runtime","django_key","demo_password"])
  length = 64
  special = false
}
resource "aws_secretsmanager_secret" "app" {
  name = "${var.name}/application"
  recovery_window_in_days = 0
}
resource "aws_secretsmanager_secret_version" "app" {
  secret_id = aws_secretsmanager_secret.app.id
  secret_string = jsonencode(merge({for k,v in random_password.app : k => v.result},{redis_password=var.redis_password}))
}
