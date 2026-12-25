output "mcp_url" {
  value = "${aws_apigatewayv2_api.main.api_endpoint}/mcp"
}

output "repository_url" {
  value = aws_ecr_repository.server.repository_url
}

output "cvs_bucket" {
  value = aws_s3_bucket.cvs.bucket
}
