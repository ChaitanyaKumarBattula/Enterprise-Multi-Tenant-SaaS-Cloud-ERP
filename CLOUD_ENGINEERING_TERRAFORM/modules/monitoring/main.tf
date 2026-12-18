resource "aws_cloudwatch_metric_alarm" "targets" {
  alarm_name = "${var.name}-unhealthy-targets"
  namespace = "AWS/ApplicationELB"
  metric_name = "HealthyHostCount"
  dimensions = { LoadBalancer=var.alb_arn_suffix,TargetGroup=var.target_arn_suffix }
  statistic = "Minimum"
  period = 60
  evaluation_periods = 2
  threshold = 2
  comparison_operator = "LessThanThreshold"
  treat_missing_data = "notBreaching"
}
resource "aws_cloudwatch_metric_alarm" "db_cpu" {
  alarm_name = "${var.name}-db-cpu"
  namespace = "AWS/RDS"
  metric_name = "CPUUtilization"
  dimensions = { DBInstanceIdentifier=var.db_id }
  statistic = "Average"
  period = 60
  evaluation_periods = 2
  threshold = 80
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data = "notBreaching"
}
