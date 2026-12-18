# vpc

Creates a dedicated VPC, two public worker/ALB subnets and two isolated private data subnets, internet gateway and routing. No NAT Gateway.

Use the root Terraform configuration, not an independent apply. Inputs and outputs are declared in the companion files.
