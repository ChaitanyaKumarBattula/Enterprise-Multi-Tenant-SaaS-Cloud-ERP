# Real demo settings. Live account and operator IPv4 are supplied by the runner.
# RDS and Redis start single-AZ for cost control; set HA options before planning.
project_id = "erp-saas-v19"
aws_region = "ap-south-1"
vpc_cidr = "10.72.0.0/16"
instance_type = "t3.medium"
node_max_per_zone = 2
kubernetes_version = "1.35"
postgres_version = "18"
db_instance_class = "db.t4g.micro"
db_multi_az = false
db_backup_days = 0
redis_version = "7.1"
redis_node_type = "cache.t4g.micro"
redis_replicas = 0
log_retention_days = 7
# Optional real ACM certificate and matching DNS name. Blank = restricted health endpoint + secure local tunnel.
certificate_arn = ""
application_domain = ""
