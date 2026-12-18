variable "name" { type = string }
variable "redis_password" {
 type = string
 sensitive = true
}
