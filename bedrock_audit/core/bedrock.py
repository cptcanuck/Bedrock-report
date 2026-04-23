from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import List, Optional

import boto3
import botocore.exceptions

logger = logging.getLogger(__name__)


@dataclass
class ModelInfo:
    model_id: str
    model_name: str
    provider: str
    region: str
    lifecycle_status: str
    input_modalities: List[str] = field(default_factory=list)
    output_modalities: List[str] = field(default_factory=list)
    supports_streaming: bool = False
    inference_types: List[str] = field(default_factory=list)
    # Populated later if CloudTrail is enabled
    invocation_count: Optional[int] = None


def list_available_models(session: boto3.Session, region: str) -> List[ModelInfo]:
    """
    Return all ACTIVE Bedrock foundation models visible in this account/region.

    NOTE ON "ENABLED" STATUS:
    AWS Bedrock model access (marketplace subscriptions) is not yet exposed via a
    stable public API. This function returns all ACTIVE models available in the
    region. Actual account-level enablement verification (marketplace subscription
    checks) is planned for a future version. CloudTrail invocation counts, when
    enabled, provide the most reliable signal for models actively in use.
    """
    client = session.client("bedrock", region_name=region)
    models: List[ModelInfo] = []

    try:
        paginator = client.get_paginator("list_foundation_models")
        for page in paginator.paginate():
            for m in page.get("modelSummaries", []):
                if m.get("modelLifecycleStatus") != "ACTIVE":
                    continue
                models.append(
                    ModelInfo(
                        model_id=m["modelId"],
                        model_name=m.get("modelName", m["modelId"]),
                        provider=m.get("providerName", "Unknown"),
                        region=region,
                        lifecycle_status=m.get("modelLifecycleStatus", "UNKNOWN"),
                        input_modalities=m.get("inputModalities", []),
                        output_modalities=m.get("outputModalities", []),
                        supports_streaming=m.get("responseStreamingSupported", False),
                        inference_types=m.get("inferenceTypesSupported", []),
                    )
                )
    except botocore.exceptions.ClientError as exc:
        code = exc.response["Error"]["Code"]
        if code == "AccessDeniedException":
            raise PermissionError(
                f"Access denied listing Bedrock models in {region}. "
                "Ensure the role has bedrock:ListFoundationModels permission."
            ) from exc
        raise

    models.sort(key=lambda m: (m.provider, m.model_name))
    return models
