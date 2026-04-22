# Terraform for Company Atlas

This is a reference deployment on AWS ECS Fargate + Elastic Cloud + ElastiCache.

It is intentionally **opt-in**. The project runs fully locally via
`make up` without any cloud account; you use this directory when you
want a real environment.

## Layout

```
terraform/
├── envs/
│   └── dev/                main.tf, terraform.tfvars
├── modules/
│   ├── ecr/
│   ├── ecs_service/        reusable ECS Fargate service
│   ├── elastic_cloud/      Elastic Cloud deployment via official provider
│   └── redis/              ElastiCache Redis replication group
└── README.md
```

## Prerequisites

- Terraform >= 1.8
- AWS credentials (profile or env vars)
- Elastic Cloud API key (`ec_api_key` variable)

## Usage

```bash
cd infra/terraform/envs/dev
terraform init
terraform plan -var="openai_api_key=sk-..."
terraform apply
```

Outputs include the ALB URL, Elastic Cloud endpoint, and Redis endpoint.
