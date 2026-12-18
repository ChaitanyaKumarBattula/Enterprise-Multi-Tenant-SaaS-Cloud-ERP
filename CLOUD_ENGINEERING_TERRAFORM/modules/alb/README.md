# alb

Internet-facing application load balancer restricted to the operator IP. HTTP GET/HEAD health only; optional HTTPS with real ACM certificate. Instance targets port 30080.

Use the root Terraform configuration, not an independent apply. Inputs and outputs are declared in the companion files.
