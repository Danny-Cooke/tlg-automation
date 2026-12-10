output "site_bucket" {
  description = "Sync team-app/web here after every apply."
  value       = aws_s3_bucket.site.bucket
}

output "cloudfront_distribution_id" {
  description = "For the cache invalidation after a sync."
  value       = aws_cloudfront_distribution.site.id
}

output "site_url" {
  description = "Where the app is served right now (custom domain once team_domain_ready is true)."
  value       = local.site_url
}

output "facebook_redirect_uri" {
  description = "Add this to the Meta app: Facebook Login > Settings > Valid OAuth Redirect URIs."
  value       = "${local.site_url}/api/auth/callback"
}

output "team_secret_arn" {
  description = "Written by scripts/team_app_setup.py in the workflow."
  value       = aws_secretsmanager_secret.team.arn
}

output "certificate_validation_record" {
  description = "Add this CNAME in Krystal's Zone Editor, then set TLG_TEAM_DOMAIN_READY=true and deploy again."
  value = local.has_domain ? {
    for o in aws_acm_certificate.site[0].domain_validation_options : o.domain_name => {
      name  = o.resource_record_name
      type  = o.resource_record_type
      value = o.resource_record_value
    }
  } : {}
}

output "domain_record" {
  description = "The second Krystal record: the app's host name as a CNAME to CloudFront."
  value = local.has_domain ? {
    name  = var.team_domain
    type  = "CNAME"
    value = aws_cloudfront_distribution.site.domain_name
  } : {}
}

output "install_url" {
  description = "The page the team install the app from (and the QR code's target)."
  value       = "${local.site_url}/install"
}
