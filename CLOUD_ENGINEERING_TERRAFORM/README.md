# V19 — Real AWS deployment engineering (ERP V18.4)

**Candidate patch; not yet executed against AWS.** Use only with the validated V18.4 project. All 11 AWS modules contain real Terraform resources or managed-resource integration; the 9 agreed root Terraform files remain in this directory. The deployment runner and cloud-only application files are additional implementation files, not placeholders.

## 1. Install and run

1. Preserve your validated local project backup. Merge the enclosed project folder into the actual root (rename the outer `ERP` archive folder to your local project name if necessary). The existing `Run_Project.cmd` and local services do not need to be stopped or changed. The only existing file modified is `.dockerignore`, which now excludes the Terraform directory from local Docker images. A separate cloud Django settings file is added.
2. Start Docker Desktop (Linux engine). Verify Python 3.12 (`py -3.12 --version`), AWS CLI v2 (`aws --version`), Terraform >=1.8 (`terraform version`), and `kubectl` (`kubectl version --client`). Install missing tools from their official vendor pages. `locks/dev.txt` must be the actual validated local dependency lock. If missing, use the existing local setup to generate it; no unpinned cloud dependencies are substituted.
3. Open the `CLOUD_ENGINEERING_TERRAFORM` folder in Explorer, type `cmd` in its address bar and press Enter. Run `Deploy_AWS.cmd plan` for a **non-provisioning first pass**. This authenticates, checks account/region and resource options, initializes, validates and creates a saved Terraform plan. No apply occurs. Upload only redacted summary/validation evidence, not plan/state/config/credentials.
4. Run `Deploy_AWS.cmd` when ready for actual deployment. Answer Y, confirm automatically detected folder and public IPv4, and prepare the credential configuration. Before any chargeable infrastructure creation, a local Docker build/import/pip check is performed. Inspect the real Terraform plan, AWS Billing/credits and estimated charges, then separately confirm Y and type `APPLY`. A failed mandatory check stops the workflow; no fabricated PASS.
5. The runner creates infrastructure, verifies exact resource IDs/statuses using AWS CLI, uploads the image to ECR, initializes PostgreSQL roles/migrations, seeds synthetic companies, rotates seeded demo credentials, deploys Django/Celery, tests load balancing, actual DB/cache/Celery/billing and tenant isolation, performs planned replica maintenance, and offers an optional actual EC2 node replacement test. It then opens the application in Chrome (or default browser if Chrome is not installed). Cloud resources are not destroyed automatically unless you separately approve it.
6. When finished, approve deletion in the CMD, or later run `Deploy_AWS.cmd destroy`. Inspect saved destruction plan, answer Y and type `DESTROY`. Do not delete Terraform state first. Confirm actual AWS deletion and review Billing for remaining or delayed charges. The deletion is intended ONLY for disposable synthetic demo data; RDS is configured to skip its final snapshot, ECR images are removed, and nonempty S3 buckets block deletion. Back up any needed data beforehand.

## 2. Credential file (generated only on first run)

`Credential_file.json` contains exactly `aws_profile`, `aws_account_id` (12-digit string), `authentication_method` (`sso` or `profile`). Fill the three blank strings. The profile must be configured on this computer with AWS CLI. If an SSO profile is not present, the runner offers `aws configure sso`; expired sessions use `aws sso login`. Sign in through AWS's browser flow. Never type AWS access keys, password, secret tokens or a private PEM key into this JSON. The account ID is checked against STS and Terraform provider `allowed_account_ids`. Credentials, generated tfvars, local state, plans, access details, evidence and kubeconfig are gitignored. State and saved plans can contain generated secrets in plaintext: keep them private, preserve them for cleanup, and never upload them to ChatGPT/GitHub. Root folder name and path are detected automatically; the AWS resource prefix is independently stable in `terraform.tfvars`.

## 3. Actual prefilled demo values

| Setting | Configured default |
|---|---|
| AWS region | Mumbai, ap-south-1 |
| Stable AWS resource prefix | erp-saas-v19 |
| VPC CIDR | 10.72.0.0/16 |
| Availability zones | First two available standard AZs, verified against EC2 offerings |
| EKS worker nodes | 2 (one managed node group per AZ; min 1 and max 2 each) |
| Worker instance | t3.medium, 2 vCPU/4 GiB each |
| Worker AMI | EKS-managed AL2023 x86_64 standard; no invented AMI ID |
| EKS | Kubernetes 1.35, standard support; checked live before provisioning |
| RDS | PostgreSQL 18, newest orderable minor matching configured db.t4g.micro/gp3 |
| RDS storage | 20 GiB encrypted gp3, private; single-AZ default; TLS verify-full |
| Redis | ElastiCache Redis OSS 7.1, cache.t4g.micro; encryption and generated AUTH |
| ALB | 1, two AZs, NodePort 30080 via ALB security group only |
| ECR | Immutable image tags, scan-on-push; deployment by image digest |
| S3 | Private/versioned/encrypted bucket, account and region in name |
| CloudWatch | EKS API/audit/authenticator logs, 7-day retention, ALB and RDS alarms |
| Browser access | Source IP /32; HTTPS with pre-existing issued ACM cert/domain if configured, otherwise authenticated Kubernetes port-forward |

No dummy account number, IP, AMI, database host or certificate ARN is invented. Actual values come from AWS CLI, Terraform outputs or user's authorized configuration. Empty certificate/domain are intentional optional settings, not simulated resources. `terraform.tfvars` is the configuration source; generated `runtime.auto.tfvars.json` supplies verified account ID, public IPv4 and selected PostgreSQL minor version. If you change settings, use one JSON-compatible literal per line. The existing internal `p06_erp` database name and role names must remain because Django migrations require them.

### Architecture / cost decisions

- EKS creates EC2 workers; `ec2` module attaches both managed node group ASGs to the ALB, and permits only the ALB security group to reach the NodePort. No redundant stand-alone EC2 instances. Public worker IPv4 enables AWS API/ECR/SSM egress without a NAT Gateway, but no public SSH/NodePort ingress is allowed. PostgreSQL and Redis are on isolated private subnets. EKS API public endpoint is limited to operator IPv4 /32, with private endpoint enabled for nodes.
- No SSH key required. EKS AL2023 optimized images normally include SSM Agent; IAM managed SSM policy is attached. Actual SSM online status and a read-only Linux command are verified. Missing agent registration or denied permission stops the test honestly.
- Default RDS/Redis are single-AZ for demo cost control; this is **application-tier HA only**, not full database/cache HA. To request data-tier HA, change `db_multi_az` and `redis_replicas` before planning, verify availability and approve additional cost. No cluster autoscaler/HPA is enabled; managed node groups replace failed nodes, and the max capacity is configured for future scaling. V20 backup/disaster recovery and V22 performance/autoscaling are separate milestones.
- AWS Free Tier or credits are not guaranteed. The runner attempts Free Tier plan metadata and checks service API access, EC2 standard vCPU quota, available AZ offerings, RDS orderability, EKS standard support and Redis version. Billing balance, every write permission, service-specific Free Plan restrictions and real capacity cannot all be verified in advance. Review your AWS Billing console before apply. No automatic plan upgrade, paid resource substitution or open ingress. EKS/ALB/RDS/cache/public IPv4 etc may incur charges during provisioning/deletion even if the actual demo is only minutes long.
- Default ALB HTTP listener forwards only GET/HEAD `/health/`. No passwords traverse public plaintext HTTP. For the browser demo, `kubectl port-forward` listens only on localhost:18000 and transports traffic through authenticated EKS API. The deployed application stays running when your PC/tunnel closes, but the local tunnel must be reopened to access it. A real issued ACM certificate and matching domain can be supplied in tfvars; DNS must already be or be made to point to the ALB (not automatically managed because domain/hosted-zone ownership is unspecified). With HTTPS, use the actual domain. No invented certificate or DNS record. `AWS_Access_Details.txt` records both EC2 public/private IPv4, AZ, actual ALB hostname and actual application access path.
- Cloud image builds from actual validated Python 3.12 dependency lock and includes app code, templates, configuration, CODES and cloud runtime helpers. It excludes local `.env`, database volumes, media, credential/state files, logs, docs and Git. It downloads the official RDS CA bundle when building, fails if unavailable. No existing local client DB is uploaded. Cloud DB is newly seeded with synthetic data only. S3 is provisioned/verified as a resource, but no new business document-storage feature is added to V18.4.
- Secrets Manager stores generated DB/Redis/Django credentials and demo password. The RDS master secret is available only to the bootstrap job, and migration/probe secrets are removed after use. Web/worker mount runtime secrets only. Synthetic local default passwords are rotated before app exposure. Retrieve cloud demo login via the explicit `credentials` option; no password in access details or evidence. This is a short-lived demo, not production security certification. Use a dedicated sandbox account and do not enter real client data.
- CloudWatch control-plane logs and infrastructure alarms are provisioned; application logs are retrieved from Kubernetes for runtime verification. Continuous application log forwarding and alarm notification delivery are not included. Alarm metrics may be warming up.

## 4. One CMD, optional modes

| Command | Effect |
|---|---|
| `Deploy_AWS.cmd` | Consent, preflight, init, validate, local image build, plan, approval, apply, verify, deployment, tests, browser, optional cleanup |
| `Deploy_AWS.cmd plan` | Read-only preflight, init, validate and saved plan; no infrastructure creation |
| `Deploy_AWS.cmd verify` | Independently check an existing deployment and run runtime/billing/ALB checks |
| `Deploy_AWS.cmd tunnel` | Reopen secure browser tunnel (or HTTPS) and run actual login smoke |
| `Deploy_AWS.cmd credentials` | Explicit private-console display of synthetic cloud login password |
| `Deploy_AWS.cmd destroy` | Exact saved destroy plan, separate confirmation, independent AWS deletion checks |

### Troubleshooting

The launcher is intentionally small and well commented; `cloud_deploy.py` is the commented standard-library controller. Share the failed stage number and **redacted** `evidence/<timestamp>/summary.txt` and relevant log. Do not share JSON credentials, Terraform state, kubeconfig, plans, secret outputs or screenshots showing passwords. If Terraform apply partially fails, keep state and identify failed resource; run `destroy` for cleanup rather than deleting local files. If a public IPv4 changes, replan using the approved profile; do not open unrestricted ingress. If a provider/CLI version or AWS restriction blocks provisioning, do not mark the check PASS. The saved plan can contain sensitive material, even when Terraform text masks it.

## 5. Validation and evidence

Real checks included: VPC; EKS active, node groups Ready, two EC2 AZs; ALB active and two backend IDs; RDS PostgreSQL encrypted/private with TLS and restricted role DDL denial; Redis authenticated TLS read/write; actual Celery worker and isolated Beat scheduled task; SSM remote command; ECR image digest; S3 public access block; Secrets Manager metadata; IAM; CloudWatch resources; tenant/owner privilege separation, real HTTP tenant login, rollback-only V18.4 billing/entitlement test; planned replica maintenance; optional separately approved actual EC2 replacement; independent deletion and residual tagged storage/address/database snapshots checks. Unapproved optional EC2 test is explicitly NOT RUN. Tests are sampled and do not prove production SLA. The full local V01–V18.4 suite was validated by the Owner before this patch; V19's cloud probe is a targeted cloud smoke, not a claim that every local regression was rerun in AWS.

See `VALIDATION_REPORT.md` for what was actually checked during package generation. Terraform/provider validation, Docker build, live AWS execution, actual cloud test results and cleanup remain pending until the runner is executed on the Owner's computer.

## Official references used
- EKS endpoint controls: https://docs.aws.amazon.com/eks/latest/userguide/config-cluster-endpoint.html
- EKS version lifecycle: https://docs.aws.amazon.com/eks/latest/userguide/kubernetes-versions.html
- EKS managed node groups: https://docs.aws.amazon.com/eks/latest/userguide/managed-node-groups.html
- RDS PostgreSQL versions: https://docs.aws.amazon.com/AmazonRDS/latest/PostgreSQLReleaseNotes/postgresql-versions.html
- ElastiCache TLS: https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/in-transit-encryption.html
- SSM preinstalled AMIs: https://docs.aws.amazon.com/systems-manager/latest/userguide/ami-preinstalled-agent.html
- Terraform ASG attachment: https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/autoscaling_attachment
- AWS Free Tier API: https://docs.aws.amazon.com/cli/latest/reference/freetier/

