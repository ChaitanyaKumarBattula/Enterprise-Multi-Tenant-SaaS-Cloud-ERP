resource "aws_security_group" "alb" {
  name_prefix = "${var.name}-alb-"
  vpc_id = var.vpc_id
  ingress {
    from_port = 80
    to_port = 80
    protocol = "tcp"
    cidr_blocks = [var.operator_cidr]
  }
  dynamic "ingress" {
    for_each = var.certificate_arn == "" ? [] : [1]
    content {
      from_port = 443
      to_port = 443
      protocol = "tcp"
      cidr_blocks = [var.operator_cidr]
    }
  }
  egress {
    from_port = 0
    to_port = 0
    protocol = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
resource "aws_lb" "this" {
  name = var.name
  load_balancer_type = "application"
  internal = false
  security_groups = [aws_security_group.alb.id]
  subnets = var.subnets
}
resource "aws_lb_target_group" "web" {
  name = "${var.name}-web"
  port = 30080
  protocol = "HTTP"
  vpc_id = var.vpc_id
  target_type = "instance"
  deregistration_delay = 15
  health_check {
    path = "/health/"
    interval = 15
    timeout = 5
    healthy_threshold = 2
    unhealthy_threshold = 2
    matcher = "200"
  }
}
resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.this.arn
  port = 80
  protocol = "HTTP"
  default_action {
    type = "fixed-response"
    fixed_response {
      content_type = "text/plain"
      message_body = "Use HTTPS or the secure kubectl browser tunnel for ERP login."
      status_code = "403"
    }
  }
}
resource "aws_lb_listener_rule" "health" {
  listener_arn = aws_lb_listener.http.arn
  priority = 10
  action {
    type = "forward"
    target_group_arn = aws_lb_target_group.web.arn
  }
  condition {
    path_pattern { values = ["/health/"] }
  }
  condition {
    http_request_method { values = ["GET", "HEAD"] }
  }
}
resource "aws_lb_listener" "https" {
  count = var.certificate_arn == "" ? 0 : 1
  load_balancer_arn = aws_lb.this.arn
  port = 443
  protocol = "HTTPS"
  certificate_arn = var.certificate_arn
  ssl_policy = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  default_action {
    type = "forward"
    target_group_arn = aws_lb_target_group.web.arn
  }
}
