# monitoring

Creates CloudWatch alarms for ALB healthy hosts and RDS CPU. The root creates the EKS control-plane log group before the EKS module; metrics may be warming up.

Use the root Terraform configuration, not an independent apply. Inputs and outputs are declared in the companion files.
