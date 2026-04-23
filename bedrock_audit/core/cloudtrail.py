from __future__ import annotations

"""
CloudTrail invocation count queries — not yet implemented.

Planned approach:
  - Use cloudtrail.lookup_events() with AttributeKey=EventName for each of:
      InvokeModel, InvokeModelWithResponseStream, Converse, ConverseStream
  - Paginate over the configured lookback window
  - Parse requestParameters.modelId from each event
  - Return {model_id: count} aggregated across all Bedrock invoke event types

Rate limit note: lookup_events is throttled at ~2 req/s per region. For
accounts with high Bedrock call volumes, consider migrating to CloudTrail Lake
(SQL queries) for better performance and completeness.
"""

import logging
from typing import Dict

import boto3

logger = logging.getLogger(__name__)

# Bedrock event names that represent model invocations
_INVOKE_EVENT_NAMES = [
    "InvokeModel",
    "InvokeModelWithResponseStream",
    "Converse",
    "ConverseStream",
]


def get_invocation_counts(
    session: boto3.Session,
    region: str,
    lookback_hours: int,
) -> Dict[str, int]:
    """
    Return {model_id: invocation_count} for the given lookback window.
    Currently returns an empty dict — CloudTrail integration is not yet implemented.
    """
    logger.debug(
        "CloudTrail lookup not yet implemented; returning empty counts "
        "(region=%s, lookback_hours=%d)",
        region,
        lookback_hours,
    )
    return {}
