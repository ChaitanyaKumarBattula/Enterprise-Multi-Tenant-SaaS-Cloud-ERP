output "region" {
 value = var.aws_region
}
output "account" {
 value = var.aws_account_id
}
output "project_id" {
 value = var.project_id
}
output "vpc_id" {
 value = module.vpc.id
}
output "zones" {
 value = module.vpc.zones
}
output "cluster_name" {
 value = module.eks.name
}
output "node_groups" {
 value = module.eks.node_groups
}
output "node_asgs" {
 value = module.eks.asg_names
}
output "alb_arn" {
 value = module.alb.arn
}
output "alb_dns" {
 value = module.alb.dns
}
output "alb_zone_id" {
 value = module.alb.zone_id
}
output "target_group" {
 value = module.alb.target_group
}
output "db_id" {
 value = module.rds.id
}
output "db_host" {
 value = module.rds.host
}
output "db_master_secret_arn" {
 value = module.rds.master_secret_arn
}
output "redis_id" {
 value = module.redis.id
}
output "redis_host" {
 value = module.redis.host
}
output "bucket" {
 value = module.s3.bucket
}
output "ecr_url" {
 value = module.ecr.url
}
output "ecr_name" {
 value = module.ecr.name
}
output "app_secret_arn" {
 value = module.secrets_manager.arn
}
output "monitoring_alarms" {
 value = module.monitoring.alarms
}
output "log_group" {
 value = aws_cloudwatch_log_group.eks.name
}
output "application_domain" {
 value = var.application_domain
}
output "https_enabled" {
 value = var.certificate_arn != ""
}
