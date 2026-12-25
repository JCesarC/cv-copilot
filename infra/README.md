# Demo environment

The MCP server over HTTPS on AWS, with the fictional profile and nothing else. The design and its
costs are in [ADR 0020](../docs/adr/0020-demo-on-fargate-and-aurora.md).

```text
MCP client ── HTTPS + key ──> API Gateway ── VPC link ──> Fargate task ──> Aurora (private)
                                                          │        └────> S3 (CV links)
                                                          └─> Anthropic API
```

Nothing here has been applied yet. The first deployment, and doing it from GitHub Actions, is the
next task, and it needs an AWS account and the maintainer's approval. Until then the state is local.

## Checking without AWS

```sh
terraform -chdir=infra init -backend=false
terraform -chdir=infra fmt -check
terraform -chdir=infra validate
docker build -t cv-copilot-demo .
```

## Before the first apply

1. An Anthropic API key for the demo only, with its own spend limit in the Console.
2. The two secrets, as `SecureString` parameters. Terraform only names them, so their values are
   never in its state. Read the key from the Console without putting it in the shell history.

   ```sh
   aws ssm put-parameter --type SecureString --name /cv-copilot-demo/mcp-key \
     --value "$(openssl rand -hex 32)"
   read -rs ANTHROPIC_KEY
   aws ssm put-parameter --type SecureString --name /cv-copilot-demo/anthropic-api-key \
     --value "$ANTHROPIC_KEY"
   unset ANTHROPIC_KEY
   ```

3. `cp terraform.tfvars.example terraform.tfvars` and set the email of the budget alerts.

## Deploying

The server is off by default, so the first apply creates everything without needing an image.

```sh
terraform -chdir=infra init
terraform -chdir=infra apply

REPOSITORY=$(terraform -chdir=infra output -raw repository_url)
TAG=$(git rev-parse --short HEAD)
aws ecr get-login-password | docker login --username AWS --password-stdin "${REPOSITORY%/*}"
docker build --platform linux/amd64 -t "$REPOSITORY:$TAG" .
docker push "$REPOSITORY:$TAG"
```

## Turning it on and off

```sh
terraform -chdir=infra apply -var image_tag=$TAG -var demo_on=true   # a few minutes
terraform -chdir=infra apply -var image_tag=$TAG                     # off
```

`demo_on` is the only switch: leaving it out turns the server off. The database pauses by itself
five minutes later.

## Connecting a client

```sh
KEY=$(aws ssm get-parameter --with-decryption --name /cv-copilot-demo/mcp-key \
  --query Parameter.Value --output text)
claude mcp add --transport http cv-copilot-demo "$(terraform -chdir=infra output -raw mcp_url)" \
  --header "Authorization: Bearer $KEY"
```

What differs from the local server:

- `generate_cv` answers `running` after 20 seconds, and the same call picks the CV up.
- The PDF and the Markdown come as links that work for one hour.
- Nothing can approve a CV, so `record_application` has nothing to record.
- `add_credential` stores a proposal that nothing can verify, so no CV ever uses it.
- A call that takes more than 30 seconds gets an error from API Gateway while the server finishes
  it. Repeating the call returns what was stored.

## Removing everything

```sh
terraform -chdir=infra destroy
aws ssm delete-parameters --names /cv-copilot-demo/mcp-key /cv-copilot-demo/anthropic-api-key
```
