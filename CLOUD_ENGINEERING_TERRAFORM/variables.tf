variable "project_id" {
 type = string
 validation {
  condition = can(regex("^[a-z][a-z0-9-]{2,18}[a-z0-9]$", var.project_id))
  error_message = "Use a stable 4–20 character lowercase AWS resource prefix."
 }
}
variable "aws_region" {
 type = string
}
variable "aws_account_id" {
 type = string
}
variable "operator_cidr" {
 type = string
 validation {
  condition = can(cidrnetmask(var.operator_cidr)) && endswith(var.operator_cidr,"/32")
  error_message = "Use your verified public IPv4 /32; never unrestricted access."
 }
}
variable "vpc_cidr" {
 type = string
}
variable "instance_type" {
 type = string
}
variable "node_max_per_zone" {
 type = number
}
variable "kubernetes_version" {
 type = string
}
variable "postgres_version" {
 type = string
}
variable "db_instance_class" {
 type = string
}
variable "db_multi_az" {
 type = bool
}
variable "db_backup_days" {
 type = number
}
variable "redis_version" {
 type = string
}
variable "redis_node_type" {
 type = string
}
variable "redis_replicas" {
 type = number
}
variable "log_retention_days" {
 type = number
}
variable "certificate_arn" {
 type = string
}
variable "application_domain" {
 type = string
}
