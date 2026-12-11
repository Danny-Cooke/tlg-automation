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

# ---------------------------------------------------------------------------
# Stage 2: posts to the Facebook Page with the AI writer.
# ---------------------------------------------------------------------------

variable "posts_page_id" {
  description = "The Facebook Page posts go to: The Looking Glass Shrewsbury (same id as meta_page_id in terraform/salon.auto.tfvars)."
  type        = string
  default     = "625244944014434"
}

variable "anthropic_aws_workspace_id" {
  description = "Claude Platform on AWS workspace id, the bot's (GitHub secret ANTHROPIC_AWS_WORKSPACE_ID). Empty: the AI writer cannot call Claude."
  type        = string
  default     = ""
}

variable "posts_model" {
  description = "Model the AI post writer uses. Opus, as for the bot: the user prefers its writing."
  type        = string
  default     = "claude-opus-5-5"
}

variable "posts_ad_account" {
  description = "Ad account boosts are paid from (Tlg beauty limited Ad account, card on file). The TLG Posts system user has Manage campaigns on it."
  type        = string
  default     = "act_1258678249237825"
}

variable "posts_instagram_id" {
  description = "Instagram profile boosts also show on (@lookingglassbeautysalons). The TLG Posts system user has Ads on it."
  type        = string
  default     = "17841402024851523"
}

variable "posts_salon_latlng" {
  description = "The salon's position for the 'miles from the salon' radius (4a Roushill, SY1 1PQ)."
  type        = string
  default     = "52.709065,-2.75532"
}
