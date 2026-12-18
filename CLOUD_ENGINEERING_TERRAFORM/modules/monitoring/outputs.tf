output "alarms" { value = [aws_cloudwatch_metric_alarm.targets.alarm_name,aws_cloudwatch_metric_alarm.db_cpu.alarm_name] }
