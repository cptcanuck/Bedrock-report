from __future__ import annotations

"""
Lambda entry point for the Bedrock audit tool.

Expected environment variables:
  AUDIT_ACCOUNTS_FILE   Path or s3://bucket/key to the accounts CSV.
                        Defaults to "accounts.csv" (bundled with the deployment package).
  AUDIT_REGIONS         Comma-separated regions. Default: us-west-2,us-east-1
  AUDIT_ROLE_NAME       IAM role to assume in each account. Default: BedrockAuditRole
  AUDIT_S3_BUCKET       (required) S3 bucket for report output.
  AUDIT_S3_PREFIX       S3 key prefix. Default: reports
  AUDIT_ENABLE_CLOUDTRAIL  Set to "true" to enable CloudTrail queries. Default: false
  AUDIT_LOOKBACK_HOURS  Hours back for CloudTrail. Default: 24

Output layout in S3:
  <prefix>/YYYY-MM-DD/bedrock-report.html    — dated archive
  <prefix>/latest.html                        — always the most recent run
  <prefix>/YYYY-MM-DD/bedrock-report.txt     — text version (always written)

Timeout guidance:
  With 10 accounts × 2 regions, expect ~30–90 s depending on model counts
  and CloudTrail pagination. Set Lambda timeout to at least 5 minutes.
  For 50+ accounts consider moving to Step Functions or splitting by account.
"""

import io
import logging
import os
import tempfile
from datetime import datetime, timezone
from typing import Any, Dict

import boto3

from bedrock_audit.config import Config
from bedrock_audit.core.accounts import Account, load_accounts
from bedrock_audit.core.auth import get_lambda_session
from bedrock_audit.core.report import generate_html, generate_text
from bedrock_audit.scanner import run_scan

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def _load_accounts_file(accounts_file: str) -> str:
    """
    Return a local filesystem path to the accounts CSV.
    If the value starts with s3://, download to a temp file first.
    """
    if not accounts_file.startswith("s3://"):
        return accounts_file

    # s3://bucket/key/path.csv
    without_scheme = accounts_file[5:]
    bucket, _, key = without_scheme.partition("/")
    s3 = boto3.client("s3")
    tmp = tempfile.NamedTemporaryFile(suffix=".csv", delete=False)
    logger.info("Downloading accounts file from s3://%s/%s", bucket, key)
    s3.download_fileobj(bucket, key, tmp)
    tmp.close()
    return tmp.name


def _write_to_s3(
    s3_client,
    bucket: str,
    key: str,
    body: str,
    content_type: str,
) -> None:
    s3_client.put_object(
        Bucket=bucket,
        Key=key,
        Body=body.encode("utf-8"),
        ContentType=content_type,
        CacheControl="no-cache, no-store, must-revalidate",
    )
    logger.info("Written s3://%s/%s", bucket, key)


def handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """Lambda handler. `event` is ignored; all config comes from env vars."""
    config = Config.from_env()
    run_date = datetime.now(tz=timezone.utc)
    date_str = run_date.strftime("%Y-%m-%d")

    if not config.s3_bucket:
        raise ValueError("AUDIT_S3_BUCKET environment variable is required.")

    # Resolve accounts file (local or S3)
    local_accounts_path = _load_accounts_file(config.accounts_file)
    config.accounts_file = local_accounts_path
    accounts = load_accounts(local_accounts_path)

    # Lambda uses its own execution role as the base session for STS
    base_session = boto3.Session()

    def session_factory(account: Account):
        return get_lambda_session(account, config, base_session)

    report_data = run_scan(config, session_factory, accounts=accounts)

    html = generate_html(report_data)
    text = generate_text(report_data)

    s3 = boto3.client("s3")
    prefix = config.s3_prefix.rstrip("/")

    dated_html_key = f"{prefix}/{date_str}/bedrock-report.html"
    dated_text_key = f"{prefix}/{date_str}/bedrock-report.txt"
    latest_html_key = f"{prefix}/latest.html"

    _write_to_s3(s3, config.s3_bucket, dated_html_key, html, "text/html; charset=utf-8")
    _write_to_s3(s3, config.s3_bucket, dated_text_key, text, "text/plain; charset=utf-8")
    _write_to_s3(s3, config.s3_bucket, latest_html_key, html, "text/html; charset=utf-8")

    summary = {
        "date": date_str,
        "accounts_scanned": report_data.accounts_scanned,
        "accounts_errored": report_data.accounts_errored,
        "total_models": report_data.total_models,
        "s3_html": f"s3://{config.s3_bucket}/{dated_html_key}",
        "s3_text": f"s3://{config.s3_bucket}/{dated_text_key}",
        "s3_latest": f"s3://{config.s3_bucket}/{latest_html_key}",
    }
    logger.info("Scan complete: %s", summary)
    return summary
