# ADR 0020: The demo runs on one Fargate task and Aurora Serverless v2, behind API Gateway

- **Status:** Accepted when the pull request that adds it is merged.
  Since [ADR 0023](0023-public-demo-on-vercel-and-neon.md) this is not the public demo: it is applied
  once, as evidence
- **Date:** 2026-12-25
- **Decider:** JCesarC

## Context

M1 asks for a demo environment on AWS with Terraform: the same MCP server over HTTP with a key and
the fictional profile, on only when needed. It has to cost little while nobody uses it. The server
holds an embedding model of 1.1 GB, generates a CV in the background for longer than one request,
needs PostgreSQL with pgvector, and calls the Anthropic API.

## Decision

- **Compute: one Fargate task** (1 vCPU, 4 GB), or none. The `demo_on` variable is the switch.
- **Database: Aurora Serverless v2** for PostgreSQL 16, from 0 to 1 ACU. It pauses after five
  minutes without connections, and resumes in about 15 seconds.
- **Ingress: an API Gateway HTTP API** with a VPC link to the task, found through Cloud Map. It gives
  HTTPS without a domain or a load balancer. The server checks a bearer key.
- **No NAT gateway.** The task is in a public subnet, and its security group only lets the VPC link
  in. The database is in private subnets.
- **The image has the model and the fictional profile.** The task migrates and seeds the database
  when it starts, because nothing outside the VPC reaches it.
- **Secrets** are not in the Terraform state: two SSM parameters made by hand, and the database
  password that RDS keeps in Secrets Manager.
- **CVs** go to a private S3 bucket and are returned as links that expire in one hour.

## Cost

List prices of us-east-1 on 2026-12-25 ([Fargate](https://aws.amazon.com/fargate/pricing/),
[Aurora](https://aws.amazon.com/rds/aurora/pricing/), [public
IPv4](https://aws.amazon.com/vpc/pricing/), [Route 53](https://aws.amazon.com/route53/pricing/),
[Secrets Manager](https://aws.amazon.com/secrets-manager/pricing/)). These are estimates: nothing has
been deployed.

| While off, per month | US$ |
| --- | --- |
| Database secret | 0.40 |
| Private DNS zone of Cloud Map | 0.50 |
| Image in ECR (about 3 GB) and storage of Aurora and S3 | about 0.40 |
| **Total** | **about 1.30** |

| While on, per hour | US$ |
| --- | --- |
| Fargate, 1 vCPU and 4 GB | 0.058 |
| Public IPv4 address | 0.005 |
| Aurora at 0.5 to 1 ACU | 0.06 to 0.12 |
| **Total** | **0.12 to 0.18** |

API Gateway, logs and traffic add cents at demo volume. The model calls are apart.

## Options considered

| Option | Why not |
| --- | --- |
| Lambda | It freezes after it answers, so a CV could not be generated in the background. In a VPC, reaching the model API takes a NAT gateway (about US$33 a month), or else a public database. Loading the model makes each cold start slow |
| RDS `db.t4g.micro` | About US$14 a month with its disk, used or not. A stopped instance starts again after seven days |
| An application load balancer | About US$16 a month before traffic, and HTTPS needs a domain |
| The task's public address, with no gateway | No HTTPS, so the key would travel in the clear, and the address changes on every start |
| PostgreSQL in a container of the same task | The cheapest, but it is not a managed database, which the spec asks to compare |

## Consequences

- A request that takes more than 30 seconds fails at the gateway, so `generate_cv` answers `running`
  after 20. A slow `analyze_posting` or `coverage_report` finishes on the server, and repeating the
  call returns what it stored.
- While the server is on, its connections keep Aurora from pausing.
- RDS changes the database password every seven days. A task that runs longer has to be restarted.
- One task, so an update stops the server for a few minutes and loses a CV that is being generated.
- The demo cannot approve a CV (ADR 0014), so it shows the flow up to the draft.
- The seed approves the texts of the fictional profile without asking. It reads no other file, and
  refuses a database with other contact details or another verified fact. Credentials proposed
  with `add_credential` stay unverified, which nothing in the demo can change.
- The key is shared and has no user. Rotate it by changing the parameter and restarting the task.
- The budget only warns. The limit on spending is the one of the Anthropic key, and turning the
  server off.
