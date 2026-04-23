from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List


@dataclass
class Config:
    regions: List[str] = field(default_factory=lambda: ["us-west-2", "us-east-1"])
    lookback_hours: int = 24
    enable_cloudtrail: bool = False
    role_name: str = "BedrockAuditRole"
    accounts_file: str = "accounts.csv"
    # Lambda / S3 output
    s3_bucket: str = ""
    s3_prefix: str = "reports"
    # CLI output options
    output_text: bool = False

    @classmethod
    def from_env(cls) -> Config:
        raw_regions = os.environ.get("AUDIT_REGIONS", "us-west-2,us-east-1")
        return cls(
            regions=[r.strip() for r in raw_regions.split(",") if r.strip()],
            lookback_hours=int(os.environ.get("AUDIT_LOOKBACK_HOURS", "24")),
            enable_cloudtrail=os.environ.get("AUDIT_ENABLE_CLOUDTRAIL", "false").lower() == "true",
            role_name=os.environ.get("AUDIT_ROLE_NAME", "BedrockAuditRole"),
            accounts_file=os.environ.get("AUDIT_ACCOUNTS_FILE", "accounts.csv"),
            s3_bucket=os.environ.get("AUDIT_S3_BUCKET", ""),
            s3_prefix=os.environ.get("AUDIT_S3_PREFIX", "reports"),
        )
