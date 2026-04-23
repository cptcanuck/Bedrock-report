from __future__ import annotations

import logging

import boto3
import botocore.exceptions

from bedrock_audit.core.accounts import Account
from bedrock_audit.config import Config

logger = logging.getLogger(__name__)

_SESSION_NAME = "BedrockAudit"


def get_cli_session(account: Account) -> boto3.Session:
    """Return a boto3 Session using the account's SSO profile (CLI mode)."""
    profile = account.profile or None
    return boto3.Session(profile_name=profile)


def get_lambda_session(account: Account, config: Config, base_session: boto3.Session) -> boto3.Session:
    """
    Assume BedrockAuditRole (or per-account override) in the target account
    and return a scoped boto3 Session (Lambda mode).
    """
    role_name = account.role_name or config.role_name
    role_arn = f"arn:aws:iam::{account.account_id}:role/{role_name}"
    sts = base_session.client("sts")
    try:
        resp = sts.assume_role(RoleArn=role_arn, RoleSessionName=_SESSION_NAME)
    except botocore.exceptions.ClientError as exc:
        raise RuntimeError(
            f"Cannot assume {role_arn}: {exc.response['Error']['Message']}"
        ) from exc

    creds = resp["Credentials"]
    return boto3.Session(
        aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],
        aws_session_token=creds["SessionToken"],
    )
