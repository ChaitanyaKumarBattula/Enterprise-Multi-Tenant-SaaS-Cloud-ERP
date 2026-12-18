# Enterprise Multi-Tenant SaaS Cloud ERP

**By Chaitanya Kumar Battula**

A Django-based ERP platform that allows multiple companies to manage their business operations within a shared application while keeping their records, users and permissions separate. The project brings purchasing, inventory, sales, accounting, workforce management and reporting together with a SaaS administration layer for company onboarding and annual subscriptions.

It is designed around business needs common to manufacturing, retail, logistics, trading, distribution and professional services.

## Enterprise modules

| Module | Business functionality |
|---|---|
| Company Management | Company registration, provisioning, branches, departments and module configuration |
| Human Resources | Leave allocation, requests, approvals and entitlement tracking |
| Employee Management | Employee registration, profiles, directory and onboarding submission |
| CRM | Customer records, lead qualification and opportunity management |
| Procurement | Suppliers, purchase orders, independent approval and stock receipts |
| Inventory | Stock receipts, issues, warehouse transfers and movement history |
| Sales | Customer orders, approval and inventory dispatch |
| Finance | Ledger accounts, balanced journals, accounting periods, reversals and order-linked invoices |
| Projects | Task assignment, deadlines, progress and activity history |
| Workflow | Versioned approval definitions, maker-checker controls and decision history |
| Reporting | Business metrics, trial balance, stock balances and CSV exports |
| Security and Audit | Tenant permissions, account revocation and audit history |

## Application architecture

The SaaS owner manages company provisioning, service activation, module entitlements and subscription billing. Each client operates within an independently scoped workspace. Annual plans control module access and licensed user admission, with simulated invoice payments, renewals and expiry-based access control.

```mermaid
flowchart TD
    O[SaaS Owner] --> D[Django Application]
    A[Company A] --> D
    B[Company B] --> D
    C[Company C] --> D
    D --> G[Authentication and Tenant Access]
    G --> M[ERP Business Modules]
    G --> S[SaaS Administration and Audit]
    M --> P[(PostgreSQL)]
    S --> P
    D --> R[(Redis)]
    R <--> W[Celery Worker]
```

## Engineering highlights

- **Tenant isolation:** PostgreSQL row-level security, tenant-scoped queries and composite foreign keys restrict records to their authorised company.
- **Database integrity:** Transactions, row locking, advisory locks and database triggers protect stock movements, approval decisions and financial postings.
- **Access control:** Django authentication, role-based permissions, module entitlements and subscription validity govern access to company workspaces.
- **Workflow controls:** Independent approvers, revision checks and recorded transitions protect approval histories against conflicting actions.
- **Financial consistency:** Balanced double-entry journals, monthly period controls and immutable posting records support traceable accounting.
- **Operational reporting:** Transaction records feed management dashboards, stock balances, order metrics and the combined trial balance.

## Integrated business workflow

Receiving an approved purchase order updates stock within the same database transaction. Dispatching an approved sales order reduces available inventory. Received purchases and dispatched sales become eligible for separate finance invoice posting, and the resulting records feed management reports.

```mermaid
flowchart LR
    PO[Purchase Order] --> AP[Approval]
    AP --> GR[Stock Receipt]
    GR --> I[Inventory]
    SO[Sales Order] --> SA[Approval]
    SA --> SD[Dispatch]
    I --> SD
    GR --> F[Finance Invoice Posting]
    SD --> F
    F --> R[Management Reporting]
    I --> R
```

## AWS and infrastructure engineering

The Terraform deployment configuration builds an AWS environment in two availability zones. EKS runs containerised Django and Celery workloads on managed EC2 node groups, with an Application Load Balancer, private RDS PostgreSQL and encrypted ElastiCache Redis. Public worker subnets provide outbound connectivity through an Internet Gateway.

The infrastructure also includes ECR for container images, S3 storage, IAM roles, Secrets Manager and CloudWatch infrastructure monitoring. Browser access uses an authenticated Kubernetes tunnel or HTTPS when configured. The deployment runner covers infrastructure planning, application deployment and runtime verification.

```mermaid
flowchart TD
    subgraph V[Amazon VPC - Two Availability Zones]
        L[Application Load Balancer] --> E1[EKS EC2 Node - AZ 1]
        L --> E2[EKS EC2 Node - AZ 2]
        E1 --> DB[(Private RDS PostgreSQL)]
        E2 --> DB
        E1 --> R[(Private ElastiCache Redis)]
        E2 --> R
    end
    U[Authorised Client] --> L
    ECR[ECR] --> E1
    ECR --> E2
    SM[Secrets Manager] --> E1
    SM --> E2
    L -.-> CW[CloudWatch monitoring]
    DB -.-> CW
```

## Technology stack

| Layer | Technologies |
|---|---|
| Application | Python 3.12, Django 5.2, HTML, CSS, JavaScript |
| Data and processing | PostgreSQL 18, Redis, Celery |
| Local deployment | Docker, Docker Compose |
| Cloud infrastructure | AWS, Kubernetes, Terraform, Gunicorn |
| Testing | pytest, application and database integration probes |

## Testing

The validation suite covers cross-tenant access denial, duplicate transactions, independent approvals, stock reconciliation, balanced journals, subscription rules and HTTP access controls. It also checks PostgreSQL privileges, Redis connectivity and Celery task execution.

## Running the project

On Windows, install Python 3.12, Git and Docker Desktop with Linux containers. Start Docker Desktop and open Command Prompt in the project directory.

```cmd
Run_Project.cmd
```

Select option 1 for environment setup, option 2 for integrated system validation and option 3 to open the application at `http://127.0.0.1:8000/`.

For AWS infrastructure planning, use an authorised AWS account with AWS CLI, Terraform and kubectl configured:

```cmd
cd CLOUD_ENGINEERING_TERRAFORM
Deploy_AWS.cmd plan
```

Review the plan and estimated charges before approving any deployment.

## Project walkthrough

[Visual project report](ERP_Visual_Project_Glimpse_Professional_Edition.pdf) provides an illustrated overview of the ERP modules, tenant architecture and business workflows.

