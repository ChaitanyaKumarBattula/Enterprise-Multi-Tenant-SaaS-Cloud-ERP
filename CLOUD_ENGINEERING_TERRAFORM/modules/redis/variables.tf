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
variable "node_type" {
  type = string
}
variable "engine_version" {
  type = string
}
variable "replicas" {
  type = number
}
