variable "aws_region" {
  description = "AWS region for everything except the CloudFront certificate. London by default."
  type        = string
  default     = "eu-west-2"
}

variable "name_prefix" {
  description = "Prefix for resource names."
  type        = string
  default     = "tlg"
}

variable "environment" {
  description = "dev or prod. Only affects names and tags."
  type        = string
  default     = "prod"
}

variable "owner_email" {
  description = "Owner tag on every resource."
  type        = string
  default     = ""
}

# ---------------------------------------------------------------------------
# Team app (plan job 22). Every GitHub variable for this stack is prefixed
# TLG_TEAM_ and arrives here as TF_VAR_team_*.
# ---------------------------------------------------------------------------

variable "team_domain" {
  description = "The app's own host name, e.g. team.tlg-beauty.co.uk (GitHub variable TLG_TEAM_DOMAIN). Empty: CloudFront's own domain only."
  type        = string
  default     = ""
}

variable "team_domain_ready" {
  description = "true once the two CNAME records (certificate validation, and the host name to CloudFront) exist in Krystal's DNS (TLG_TEAM_DOMAIN_READY)."
  type        = bool
  default     = false
}

variable "escalation_topic_name" {
  description = "The bot stack's escalations SNS topic (terraform/main.tf aws_sns_topic.escalations). Empty: <prefix>-<environment>-escalations."
  type        = string
  default     = ""
}
