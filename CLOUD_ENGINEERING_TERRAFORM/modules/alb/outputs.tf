output "arn" {
  value = aws_lb.this.arn
}
output "dns" {
  value = aws_lb.this.dns_name
}
output "zone_id" {
  value = aws_lb.this.zone_id
}
output "sg" {
  value = aws_security_group.alb.id
}
output "target_group" {
  value = aws_lb_target_group.web.arn
}
