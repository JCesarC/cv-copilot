# Aurora Serverless v2 that pauses when nothing is connected (docs/adr/0020). Its data is the
# fictional profile, which the server loads again, so nothing here is protected from deletion.

data "aws_rds_engine_version" "postgres" {
  engine  = "aurora-postgresql"
  version = "16"
  latest  = true
}

resource "aws_db_subnet_group" "main" {
  name       = var.name
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_rds_cluster" "main" {
  cluster_identifier = var.name
  engine             = data.aws_rds_engine_version.postgres.engine
  engine_version     = data.aws_rds_engine_version.postgres.version_actual
  engine_mode        = "provisioned"
  database_name      = "copilot"
  master_username    = "copilot"
  # RDS writes the password in Secrets Manager: it is never in the Terraform state.
  manage_master_user_password = true

  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.database.id]
  storage_encrypted      = true
  skip_final_snapshot    = true

  serverlessv2_scaling_configuration {
    min_capacity             = 0
    max_capacity             = 1
    seconds_until_auto_pause = 300
  }
}

resource "aws_rds_cluster_instance" "main" {
  identifier         = var.name
  cluster_identifier = aws_rds_cluster.main.id
  instance_class     = "db.serverless"
  engine             = aws_rds_cluster.main.engine
  engine_version     = aws_rds_cluster.main.engine_version
}
