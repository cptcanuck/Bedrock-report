#!/usr/bin/env python3
from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Optional

import click

from bedrock_audit.config import Config
from bedrock_audit.core.accounts import Account
from bedrock_audit.core.auth import get_cli_session
from bedrock_audit.core.report import generate_html, generate_text
from bedrock_audit.scanner import run_scan


def _configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stderr,
    )


@click.command()
@click.option(
    "--accounts", "-a",
    default="accounts.csv",
    show_default=True,
    help="Path to accounts CSV file.",
)
@click.option(
    "--regions", "-r",
    default="us-west-2,us-east-1",
    show_default=True,
    help="Comma-separated list of AWS regions to scan.",
)
@click.option(
    "--output", "-o",
    default=None,
    help="Write HTML output to this file. Defaults to stdout.",
)
@click.option(
    "--text", "output_text",
    is_flag=True,
    default=False,
    help="Also write a plain-text version (uses --output basename with .txt extension, or stderr if --output is not set).",
)
@click.option(
    "--cloudtrail",
    is_flag=True,
    default=False,
    help="Enable CloudTrail invocation count queries (not yet implemented).",
)
@click.option(
    "--lookback-hours",
    default=24,
    show_default=True,
    help="How many hours back to query CloudTrail (when --cloudtrail is set).",
)
@click.option(
    "--role-name",
    default="BedrockAuditRole",
    show_default=True,
    help="Default IAM role name to assume (overridden per-account by CSV role_name column).",
)
@click.option(
    "--verbose", "-v",
    is_flag=True,
    default=False,
    help="Enable debug logging to stderr.",
)
def main(
    accounts: str,
    regions: str,
    output: Optional[str],
    output_text: bool,
    cloudtrail: bool,
    lookback_hours: int,
    role_name: str,
    verbose: bool,
) -> None:
    """Audit AWS Bedrock model availability across multiple accounts and regions."""
    _configure_logging(verbose)

    config = Config(
        regions=[r.strip() for r in regions.split(",") if r.strip()],
        lookback_hours=lookback_hours,
        enable_cloudtrail=cloudtrail,
        role_name=role_name,
        accounts_file=accounts,
        output_text=output_text,
    )

    def session_factory(account: Account):
        return get_cli_session(account)

    report_data = run_scan(config, session_factory)

    html = generate_html(report_data)
    if output:
        Path(output).write_text(html, encoding="utf-8")
        click.echo(f"HTML report written to: {output}", err=True)
    else:
        click.echo(html)

    if output_text:
        text = generate_text(report_data)
        if output:
            text_path = Path(output).with_suffix(".txt")
            text_path.write_text(text, encoding="utf-8")
            click.echo(f"Text report written to: {text_path}", err=True)
        else:
            click.echo(text, err=True)


if __name__ == "__main__":
    main()
