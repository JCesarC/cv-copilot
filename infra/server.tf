# One Fargate task, or none. Its address is published in Cloud Map, where the API finds it, so
# there is no load balancer to pay for.

resource "aws_cloudwatch_log_group" "server" {
  name              = "/ecs/${var.name}"
  retention_in_days = 7
}

resource "aws_ecs_cluster" "main" {
  name = var.name
}

resource "aws_service_discovery_private_dns_namespace" "main" {
  name = "${var.name}.internal"
  vpc  = aws_vpc.main.id
}

resource "aws_service_discovery_service" "server" {
  name          = "server"
  force_destroy = true

  dns_config {
    namespace_id = aws_service_discovery_private_dns_namespace.main.id

    # SRV and not A, because the API needs the port too.
    dns_records {
      type = "SRV"
      ttl  = 10
    }
  }

  health_check_custom_config {}
}

resource "aws_ecs_task_definition" "server" {
  family                   = var.name
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  # The embedding model and its runtime used 3 GB at their peak in a local container.
  cpu                = 1024
  memory             = 4096
  execution_role_arn = aws_iam_role.execution.arn
  task_role_arn      = aws_iam_role.task.arn

  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "X86_64"
  }

  container_definitions = jsonencode([{
    name      = "server"
    image     = "${aws_ecr_repository.server.repository_url}:${var.image_tag}"
    essential = true

    portMappings = [{ containerPort = local.port, protocol = "tcp" }]

    environment = [
      {
        name = "COPILOT_DATABASE_URL"
        # The password arrives apart, in the variable that libpq reads.
        value = "postgresql://${aws_rds_cluster.main.master_username}@${aws_rds_cluster.main.endpoint}:5432/${aws_rds_cluster.main.database_name}?sslmode=require"
      },
      { name = "COPILOT_DEMO_BUCKET", value = aws_s3_bucket.cvs.bucket },
      { name = "COPILOT_MODELS", value = var.models_mode },
      { name = "AWS_REGION", value = var.region },
    ]

    secrets = [
      {
        name      = "PGPASSWORD"
        valueFrom = "${aws_rds_cluster.main.master_user_secret[0].secret_arn}:password::"
      },
      { name = "COPILOT_MCP_KEY", valueFrom = local.secret_arns["mcp-key"] },
      { name = "ANTHROPIC_API_KEY", valueFrom = local.secret_arns["anthropic-api-key"] },
    ]

    healthCheck = {
      command     = ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:${local.port}/health')"]
      interval    = 15
      timeout     = 5
      retries     = 3
      startPeriod = 180
    }

    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = aws_cloudwatch_log_group.server.name
        "awslogs-region"        = var.region
        "awslogs-stream-prefix" = "server"
      }
    }
  }])
}

resource "aws_ecs_service" "server" {
  name            = var.name
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.server.arn
  desired_count   = var.demo_on ? 1 : 0
  launch_type     = "FARGATE"

  # Never two at once: a CV that is being generated lives in the memory of one server.
  deployment_minimum_healthy_percent = 0
  deployment_maximum_percent         = 100

  deployment_circuit_breaker {
    enable   = true
    rollback = false
  }

  network_configuration {
    subnets          = aws_subnet.public[*].id
    security_groups  = [aws_security_group.task.id]
    assign_public_ip = true
  }

  service_registries {
    registry_arn   = aws_service_discovery_service.server.arn
    container_name = "server"
    container_port = local.port
  }

  depends_on = [aws_iam_role_policy.secrets, aws_rds_cluster_instance.main]
}
