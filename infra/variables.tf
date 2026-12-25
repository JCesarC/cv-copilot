variable "region" {
  type    = string
  default = "us-east-1"
}

variable "name" {
  description = "Prefix of the names of every resource."
  type        = string
  default     = "cv-copilot-demo"
}

variable "demo_on" {
  description = "Whether the server runs. Off by default: it is turned on only when needed."
  type        = bool
  default     = false
}

variable "image_tag" {
  description = "Tag of the image in the ECR repository. Tags cannot be moved."
  type        = string
  default     = "initial"
}

variable "models_mode" {
  description = "COPILOT_MODELS of the demo. Economy is the cheaper one (docs/adr/0015)."
  type        = string
  default     = "economy"

  validation {
    condition     = contains(["economy", "quality"], var.models_mode)
    error_message = "Use economy or quality."
  }
}

variable "budget_usd" {
  description = "Monthly cost of the whole AWS account that sends an alert. It stops nothing."
  type        = number
  default     = 10
}

variable "budget_email" {
  description = "Where the budget alerts go. Set it in terraform.tfvars, which Git ignores."
  type        = string
}
