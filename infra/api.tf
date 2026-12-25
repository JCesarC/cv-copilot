# HTTPS with a name of AWS, without a domain or a certificate of our own. The server checks the
# key; the throttle limits how fast somebody can try, and what a leaked key can spend.

resource "aws_apigatewayv2_api" "main" {
  name          = var.name
  protocol_type = "HTTP"
}

resource "aws_apigatewayv2_vpc_link" "main" {
  name               = var.name
  subnet_ids         = aws_subnet.public[*].id
  security_group_ids = [aws_security_group.link.id]
}

resource "aws_apigatewayv2_integration" "server" {
  api_id             = aws_apigatewayv2_api.main.id
  integration_type   = "HTTP_PROXY"
  integration_method = "ANY"
  integration_uri    = aws_service_discovery_service.server.arn
  connection_type    = "VPC_LINK"
  connection_id      = aws_apigatewayv2_vpc_link.main.id
}

# Only the tools. The health check is for ECS, from inside the task.
resource "aws_apigatewayv2_route" "mcp" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "ANY /mcp"
  target    = "integrations/${aws_apigatewayv2_integration.server.id}"
}

resource "aws_cloudwatch_log_group" "api" {
  name              = "/apigateway/${var.name}"
  retention_in_days = 7
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.main.id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_burst_limit = 10
    throttling_rate_limit  = 5
  }

  # No header is logged, so the key never is.
  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.api.arn
    format = jsonencode({
      time   = "$context.requestTime"
      ip     = "$context.identity.sourceIp"
      method = "$context.httpMethod"
      status = "$context.status"
      error  = "$context.integrationErrorMessage"
    })
  }
}
