# EKS creates the EC2 instances; attach its two managed ASGs to the ALB.
# No third EC2 instance and no SSH ingress are needed.
resource "aws_autoscaling_attachment" "web" {
  count = 2
  autoscaling_group_name = var.node_asgs[count.index]
  lb_target_group_arn = var.target_group
}
resource "aws_vpc_security_group_ingress_rule" "alb_to_nodes" {
  security_group_id = var.node_security_group
  referenced_security_group_id = var.alb_security_group
  ip_protocol = "tcp"
  from_port = 30080
  to_port = 30080
}
