# secrets_manager

Generates cloud DB role passwords, Django key and synthetic demo password; stores them and Redis AUTH in Secrets Manager. Terraform state is sensitive.

Use the root Terraform configuration, not an independent apply. Inputs and outputs are declared in the companion files.
