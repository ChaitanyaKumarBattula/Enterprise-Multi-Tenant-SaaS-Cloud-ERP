variable "name" {
  type = string
}
variable "vpc_id" {
  type = string
}
variable "subnets" {
  type = list(string)
}
variable "node_sg" {
  type = string
}
variable "instance_class" {
  type = string
}
variable "engine_version" {
  type = string
}
variable "multi_az" {
  type = bool
}
variable "backup_days" {
  type = number
}
