resource "aws_db_subnet_group" "this" {
  name = var.name
  subnet_ids = var.subnets
}
resource "aws_security_group" "db" {
  name_prefix = "${var.name}-db-"
  vpc_id = var.vpc_id
  ingress {
    from_port = 5432
    to_port = 5432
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
resource "aws_db_instance" "this" {
  identifier = var.name
  engine = "postgres"
  engine_version = var.engine_version
  instance_class = var.instance_class
  allocated_storage = 20
  storage_type = "gp3"
  storage_encrypted = true
  db_name = "p06_erp"
  username = "erpadmin"
  manage_master_user_password = true
  db_subnet_group_name = aws_db_subnet_group.this.name
  vpc_security_group_ids = [aws_security_group.db.id]
  publicly_accessible = false
  multi_az = var.multi_az
  backup_retention_period = var.backup_days
  deletion_protection = false
  skip_final_snapshot = true
  delete_automated_backups = true
  auto_minor_version_upgrade = true
}
