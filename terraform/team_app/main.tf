# ---------------------------------------------------------------------------
# TLG team app (plan job 22): the bot's hand-overs as notifications on the
# team's phones, Facebook sign-in, a preferences page per person.
#
# One CloudFront distribution serves both the static app (S3) and the API
# (/api/* to an HTTP API), so the session cookie is first-party. A second
# Lambda subscribes to the bot stack's escalations SNS topic; the bot itself
# is not called by anything here.
#
# The custom domain comes up in two deploys, as for the academy: the first
# (team_domain_ready = false) creates the certificate and outputs the CNAME
# records for Krystal's DNS; the second attaches the domain.
# ---------------------------------------------------------------------------

locals {
  name       = "${var.name_prefix}-${var.environment}"
  has_domain = var.team_domain != ""
  use_domain = local.has_domain && var.team_domain_ready
  site_url   = local.use_domain ? "https://${var.team_domain}" : "https://${aws_cloudfront_distribution.site.domain_name}"
  topic_name = var.escalation_topic_name != "" ? var.escalation_topic_name : "${local.name}-escalations"
  api_host   = replace(aws_apigatewayv2_api.team.api_endpoint, "https://", "")
  # Named here, not read off the resource, so the Lambda does not depend on
  # the parameter (which depends on CloudFront, which depends on the API).
  site_url_param = "/${local.name}/team-app/site-url"

  # Populated by `scripts/build_lambda.sh team_app` before terraform apply.
  lambda_build_dir = "${path.module}/../../build/team_app"
}

data "aws_caller_identity" "current" {}

data "aws_sns_topic" "escalations" {
  name = local.topic_name
}

data "archive_file" "team_app" {
  type        = "zip"
  source_dir  = local.lambda_build_dir
  output_path = "${path.module}/../../build/team_app.zip"
}

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

# ---------------------------------------------------------------------------
# The site: private bucket behind CloudFront, plus /api/* to the HTTP API
# ---------------------------------------------------------------------------

resource "aws_s3_bucket" "site" {
  bucket = "${local.name}-team-app-site-${data.aws_caller_identity.current.account_id}"
}

resource "aws_s3_bucket_public_access_block" "site" {
  bucket                  = aws_s3_bucket.site.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_cloudfront_origin_access_control" "site" {
  name                              = "${local.name}-team-app-site"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

data "aws_iam_policy_document" "site_bucket" {
  statement {
    sid       = "CloudFrontRead"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.site.arn}/*"]
    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.site.arn]
    }
  }
}

resource "aws_s3_bucket_policy" "site" {
  bucket = aws_s3_bucket.site.id
  policy = data.aws_iam_policy_document.site_bucket.json
}

# Photos for posts (stage 2), served at /media/* by the same distribution.
# Kept apart from the site bucket because the deploy syncs that one with --delete.
resource "aws_s3_bucket" "media" {
  bucket = "${local.name}-team-app-media-${data.aws_caller_identity.current.account_id}"
}

resource "aws_s3_bucket_public_access_block" "media" {
  bucket                  = aws_s3_bucket.media.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

data "aws_iam_policy_document" "media_bucket" {
  statement {
    sid       = "CloudFrontRead"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.media.arn}/media/*"]
    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.site.arn]
    }
  }
}

resource "aws_s3_bucket_policy" "media" {
  bucket = aws_s3_bucket.media.id
  policy = data.aws_iam_policy_document.media_bucket.json
}

resource "aws_acm_certificate" "site" {
  count             = local.has_domain ? 1 : 0
  provider          = aws.us_east_1
  domain_name       = var.team_domain
  validation_method = "DNS"

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_acm_certificate_validation" "site" {
  count                   = local.use_domain ? 1 : 0
  provider                = aws.us_east_1
  certificate_arn         = aws_acm_certificate.site[0].arn
  validation_record_fqdns = [for o in aws_acm_certificate.site[0].domain_validation_options : o.resource_record_name]

  timeouts {
    create = "60m"
  }
}

resource "aws_cloudfront_distribution" "site" {
  enabled             = true
  comment             = "${local.name} team app"
  default_root_object = "index.html"
  price_class         = "PriceClass_100"
  http_version        = "http2and3"
  is_ipv6_enabled     = true
  aliases             = local.use_domain ? [var.team_domain] : []

  origin {
    domain_name              = aws_s3_bucket.site.bucket_regional_domain_name
    origin_id                = "site"
    origin_access_control_id = aws_cloudfront_origin_access_control.site.id
  }

  origin {
    domain_name              = aws_s3_bucket.media.bucket_regional_domain_name
    origin_id                = "media"
    origin_access_control_id = aws_cloudfront_origin_access_control.site.id
  }

  origin {
    domain_name = local.api_host
    origin_id   = "api"
    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "https-only"
      origin_ssl_protocols   = ["TLSv1.2"]
    }
  }

  default_cache_behavior {
    target_origin_id           = "site"
    viewer_protocol_policy     = "redirect-to-https"
    allowed_methods            = ["GET", "HEAD", "OPTIONS"]
    cached_methods             = ["GET", "HEAD"]
    compress                   = true
    cache_policy_id            = "658327ea-f89d-4fab-a63d-7e88639e58f6" # CachingOptimized
    response_headers_policy_id = aws_cloudfront_response_headers_policy.site.id

    function_association {
      event_type   = "viewer-request"
      function_arn = aws_cloudfront_function.pretty_paths.arn
    }
  }

  # The API: never cached, every header but Host, cookies and query strings
  # passed through. No custom error pages on this distribution, so the API's
  # own 401/403/404 reach the app unchanged (the app routes by hash).
  ordered_cache_behavior {
    path_pattern             = "/api/*"
    target_origin_id         = "api"
    viewer_protocol_policy   = "https-only"
    allowed_methods          = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods           = ["GET", "HEAD"]
    compress                 = true
    cache_policy_id          = "4135ea2d-6df8-44a3-9df3-4b5a84be39ad" # CachingDisabled
    origin_request_policy_id = "b689b0a8-53d0-40ab-baf2-68738e2966ac" # AllViewerExceptHostHeader
  }

  ordered_cache_behavior {
    path_pattern               = "/media/*"
    target_origin_id           = "media"
    viewer_protocol_policy     = "redirect-to-https"
    allowed_methods            = ["GET", "HEAD"]
    cached_methods             = ["GET", "HEAD"]
    compress                   = true
    cache_policy_id            = "658327ea-f89d-4fab-a63d-7e88639e58f6" # CachingOptimized
    response_headers_policy_id = aws_cloudfront_response_headers_policy.site.id
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = local.use_domain ? false : true
    acm_certificate_arn            = local.use_domain ? aws_acm_certificate_validation.site[0].certificate_arn : null
    ssl_support_method             = local.use_domain ? "sni-only" : null
    minimum_protocol_version       = local.use_domain ? "TLSv1.2_2021" : "TLSv1"
  }
}

# /install is the address people are given (and the QR code points at); the
# file in the bucket is install.html. S3 behind OAC has no index documents.
resource "aws_cloudfront_function" "pretty_paths" {
  name    = "${local.name}-team-app-paths"
  runtime = "cloudfront-js-2.0"
  comment = "TLG team app: /install to /install.html"
  publish = true
  code    = <<-JS
    function handler(event) {
      var request = event.request;
      if (request.uri === "/install" || request.uri === "/install/") {
        request.uri = "/install.html";
      }
      return request;
    }
  JS
}

resource "aws_cloudfront_response_headers_policy" "site" {
  name = "${local.name}-team-app-headers"

  security_headers_config {
    strict_transport_security {
      access_control_max_age_sec = 31536000
      include_subdomains         = false
      override                   = true
    }
    content_type_options {
      override = true
    }
    frame_options {
      frame_option = "DENY"
      override     = true
    }
    referrer_policy {
      referrer_policy = "strict-origin-when-cross-origin"
      override        = true
    }
    content_security_policy {
      content_security_policy = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self'; manifest-src 'self'; worker-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
      override                = true
    }
  }
}

# The Lambda reads the site's address from here: passing it in the
# environment would be a cycle (Lambda -> CloudFront -> API -> Lambda).
resource "aws_ssm_parameter" "site_url" {
  name  = local.site_url_param
  type  = "String"
  value = local.site_url
}

# ---------------------------------------------------------------------------
# Data and secrets
# ---------------------------------------------------------------------------

resource "aws_dynamodb_table" "team" {
  name         = "${local.name}-team-app"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "PK"
  range_key    = "SK"

  attribute {
    name = "PK"
    type = "S"
  }
  attribute {
    name = "SK"
    type = "S"
  }
  attribute {
    name = "GSI1PK"
    type = "S"
  }
  attribute {
    name = "GSI1SK"
    type = "S"
  }

  global_secondary_index {
    name            = "GSI1"
    hash_key        = "GSI1PK"
    range_key       = "GSI1SK"
    projection_type = "ALL"
  }

  ttl {
    attribute_name = "ttl"
    enabled        = true
  }

  point_in_time_recovery {
    enabled = true
  }
}

# {"meta_app_id", "meta_app_secret", "meta_login_config_id", "vapid_private_key",
# "vapid_public_key"}. Terraform makes the container only;
# scripts/team_app_setup.py writes the value in the deploy workflow, so no
# secret is ever in state.
resource "aws_secretsmanager_secret" "team" {
  name        = "${local.name}/team-app"
  description = "TLG team app: Meta app id and secret for Facebook sign-in, web-push (VAPID) keys (written by the Team app workflow)"
}

# ---------------------------------------------------------------------------
# Lambdas: the API, and the SNS subscriber that turns hand-overs into pushes
# ---------------------------------------------------------------------------

resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/${local.name}-team-app-api"
  retention_in_days = 30
}

resource "aws_cloudwatch_log_group" "ingest" {
  name              = "/aws/lambda/${local.name}-team-app-ingest"
  retention_in_days = 30
}

resource "aws_iam_role" "api" {
  name               = "${local.name}-team-app-api"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "api" {
  statement {
    sid       = "Logs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.api.arn}:*"]
  }
  statement {
    sid       = "Table"
    actions   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:DeleteItem", "dynamodb:Query"]
    resources = [aws_dynamodb_table.team.arn, "${aws_dynamodb_table.team.arn}/index/*"]
  }
  statement {
    sid       = "Secret"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_secretsmanager_secret.team.arn]
  }
  statement {
    sid       = "SiteUrl"
    actions   = ["ssm:GetParameter"]
    resources = ["arn:aws:ssm:${var.aws_region}:${data.aws_caller_identity.current.account_id}:parameter${local.site_url_param}"]
  }
  statement {
    sid       = "Media"
    actions   = ["s3:PutObject", "s3:GetObject"]
    resources = ["${aws_s3_bucket.media.arn}/media/*"]
  }
  # The AI writer runs as a background call of this same function. Named, not
  # referenced, to keep the role policy out of a cycle with the function.
  statement {
    sid       = "SelfInvoke"
    actions   = ["lambda:InvokeFunction"]
    resources = ["arn:aws:lambda:${var.aws_region}:${data.aws_caller_identity.current.account_id}:function:${local.name}-team-app-api"]
  }
  # Claude Platform on AWS, the same two grants as the bot (terraform/main.tf).
  dynamic "statement" {
    for_each = var.anthropic_aws_workspace_id == "" ? [] : [1]
    content {
      sid       = "Claude"
      actions   = ["aws-external-anthropic:CreateInference"]
      resources = ["arn:aws:aws-external-anthropic:${var.aws_region}:${data.aws_caller_identity.current.account_id}:workspace/${var.anthropic_aws_workspace_id}"]
    }
  }
  dynamic "statement" {
    for_each = var.anthropic_aws_workspace_id == "" ? [] : [1]
    content {
      sid       = "ClaudeWebIdentityToken"
      actions   = ["sts:GetWebIdentityToken", "sts:TagGetWebIdentityToken"]
      resources = ["arn:aws:sts::${data.aws_caller_identity.current.account_id}:self"]
    }
  }
}

resource "aws_iam_role_policy" "api" {
  name   = "team-app-api"
  role   = aws_iam_role.api.id
  policy = data.aws_iam_policy_document.api.json
}

resource "aws_lambda_function" "api" {
  function_name    = "${local.name}-team-app-api"
  description      = "TLG team app API: Facebook sign-in, preferences, hand-over list, push subscriptions, team admin"
  role             = aws_iam_role.api.arn
  runtime          = "python3.12"
  handler          = "team_app.handler.lambda_handler"
  filename         = data.archive_file.team_app.output_path
  source_code_hash = data.archive_file.team_app.output_base64sha256
  timeout          = 120 # the API itself is cut at 30 s; the AI writer runs as a background self-invoke
  memory_size      = 512
  architectures    = ["arm64"]

  environment {
    variables = {
      TABLE_NAME         = aws_dynamodb_table.team.name
      TEAM_SECRET_ARN    = aws_secretsmanager_secret.team.arn
      SITE_URL_PARAM     = local.site_url_param
      MEDIA_BUCKET       = aws_s3_bucket.media.id
      POSTS_PAGE_ID      = var.posts_page_id
      POSTS_MODEL        = var.posts_model
      POSTS_AD_ACCOUNT   = var.posts_ad_account
      POSTS_INSTAGRAM_ID = var.posts_instagram_id
      POSTS_SALON_LATLNG = var.posts_salon_latlng

      ANTHROPIC_AWS_WORKSPACE_ID = var.anthropic_aws_workspace_id
      LOG_LEVEL                  = "INFO"
    }
  }

  depends_on = [aws_cloudwatch_log_group.api]
}

resource "aws_iam_role" "ingest" {
  name               = "${local.name}-team-app-ingest"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "ingest" {
  statement {
    sid       = "Logs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.ingest.arn}:*"]
  }
  statement {
    sid       = "Table"
    actions   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:DeleteItem", "dynamodb:Query"]
    resources = [aws_dynamodb_table.team.arn, "${aws_dynamodb_table.team.arn}/index/*"]
  }
  statement {
    sid       = "Secret"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_secretsmanager_secret.team.arn]
  }
}

resource "aws_iam_role_policy" "ingest" {
  name   = "team-app-ingest"
  role   = aws_iam_role.ingest.id
  policy = data.aws_iam_policy_document.ingest.json
}

resource "aws_lambda_function" "ingest" {
  function_name    = "${local.name}-team-app-ingest"
  description      = "TLG team app: the bot's hand-overs from SNS into the app, pushed to the people whose categories match"
  role             = aws_iam_role.ingest.arn
  runtime          = "python3.12"
  handler          = "team_app.ingest.lambda_handler"
  filename         = data.archive_file.team_app.output_path
  source_code_hash = data.archive_file.team_app.output_base64sha256
  timeout          = 30
  memory_size      = 256
  architectures    = ["arm64"]

  environment {
    variables = {
      TABLE_NAME      = aws_dynamodb_table.team.name
      TEAM_SECRET_ARN = aws_secretsmanager_secret.team.arn
      VAPID_SUBJECT   = local.site_url
      LOG_LEVEL       = "INFO"
    }
  }

  depends_on = [aws_cloudwatch_log_group.ingest]
}

resource "aws_sns_topic_subscription" "ingest" {
  topic_arn = data.aws_sns_topic.escalations.arn
  protocol  = "lambda"
  endpoint  = aws_lambda_function.ingest.arn
}

resource "aws_lambda_permission" "ingest_sns" {
  statement_id  = "AllowEscalationsTopic"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.ingest.function_name
  principal     = "sns.amazonaws.com"
  source_arn    = data.aws_sns_topic.escalations.arn
}

# ---------------------------------------------------------------------------
# API: HTTP API, one catch-all route under /api; the Lambda checks the
# session cookie (Facebook sign-in is not something API Gateway can verify).
# ---------------------------------------------------------------------------

resource "aws_apigatewayv2_api" "team" {
  name          = "${local.name}-team-app"
  protocol_type = "HTTP"
  description   = "TLG team app API (reached through the app's CloudFront under /api)"
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.team.id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_burst_limit = 20
    throttling_rate_limit  = 10
  }
}

resource "aws_apigatewayv2_integration" "api" {
  api_id                 = aws_apigatewayv2_api.team.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.api.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "api" {
  api_id    = aws_apigatewayv2_api.team.id
  route_key = "ANY /api/{proxy+}"
  target    = "integrations/${aws_apigatewayv2_integration.api.id}"
}

resource "aws_lambda_permission" "api_apigw" {
  statement_id  = "AllowAPIGateway"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.team.execution_arn}/*/*"
}
