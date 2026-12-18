# ec2

Attaches the two EKS-created EC2 Auto Scaling Groups to the ALB target group and grants ALB-only NodePort ingress. Does not create redundant standalone EC2 servers.

Use the root Terraform configuration, not an independent apply. Inputs and outputs are declared in the companion files.
