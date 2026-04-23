from __future__ import annotations

"""
Core scanning logic shared by CLI and Lambda.
Iterates accounts × regions, collects Bedrock model data, and returns ReportData.
"""

import logging
from typing import Callable, List, Optional

import boto3

from bedrock_audit.config import Config
from bedrock_audit.core.accounts import Account, load_accounts
from bedrock_audit.core.bedrock import list_available_models
from bedrock_audit.core.cloudtrail import get_invocation_counts
from bedrock_audit.core.report import (
    AccountResult,
    RegionResult,
    ReportData,
    build_report_data,
)

logger = logging.getLogger(__name__)

# Type alias: a callable that takes an Account and returns a boto3 Session
SessionFactory = Callable[[Account], boto3.Session]


def scan_region(
    session: boto3.Session,
    account: Account,
    region: str,
    config: Config,
) -> RegionResult:
    result = RegionResult(region=region)
    try:
        models = list_available_models(session, region)
        if config.enable_cloudtrail:
            counts = get_invocation_counts(session, region, config.lookback_hours)
            for m in models:
                m.invocation_count = counts.get(m.model_id, 0)
        result.models = models
    except PermissionError as exc:
        logger.warning("Permission error in %s / %s: %s", account.account_id, region, exc)
        result.error = str(exc)
    except Exception as exc:
        logger.error("Unexpected error in %s / %s: %s", account.account_id, region, exc, exc_info=True)
        result.error = f"Unexpected error: {exc}"
    return result


def scan_account(
    account: Account,
    config: Config,
    session_factory: SessionFactory,
) -> AccountResult:
    result = AccountResult(account=account)
    try:
        session = session_factory(account)
        for region in config.regions:
            logger.info("Scanning %s / %s", account.account_name, region)
            result.regions.append(scan_region(session, account, region, config))
    except Exception as exc:
        logger.error("Cannot access account %s: %s", account.account_id, exc)
        result.error = str(exc)
    return result


def run_scan(
    config: Config,
    session_factory: SessionFactory,
    accounts: Optional[List[Account]] = None,
) -> ReportData:
    """
    Execute a full scan and return a ReportData object ready for rendering.

    Args:
        config:          Runtime configuration.
        session_factory: Callable that accepts an Account and returns a boto3.Session.
        accounts:        Pre-loaded account list; if None, loaded from config.accounts_file.
    """
    if accounts is None:
        accounts = load_accounts(config.accounts_file)

    logger.info(
        "Starting scan: %d accounts, regions=%s, cloudtrail=%s",
        len(accounts),
        config.regions,
        config.enable_cloudtrail,
    )

    account_results = [
        scan_account(account, config, session_factory)
        for account in accounts
    ]

    return build_report_data(account_results, config)
