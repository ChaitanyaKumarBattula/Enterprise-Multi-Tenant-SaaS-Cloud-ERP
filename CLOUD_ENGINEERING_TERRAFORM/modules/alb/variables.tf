variable "name" {
  type = string
}
variable "vpc_id" {
  type = string
}
variable "subnets" {
  type = list(string)
}
variable "operator_cidr" {
  type = string
}
variable "certificate_arn" {
  type = string
}
