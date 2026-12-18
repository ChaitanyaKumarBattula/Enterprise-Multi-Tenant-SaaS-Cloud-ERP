variable "name" {
  type = string
}
variable "cluster_role" {
  type = string
}
variable "node_role" {
  type = string
}
variable "subnets" {
  type = list(string)
}
variable "operator_cidr" {
  type = string
}
variable "instance_type" {
  type = string
}
variable "kubernetes_version" {
  type = string
}
variable "node_max_per_zone" {
  type = number
}
