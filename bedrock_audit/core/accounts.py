from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import List


@dataclass
class Account:
    account_id: str
    account_name: str
    profile: str = ""       # SSO profile name for CLI auth
    role_name: str = ""     # per-account role override; falls back to Config.role_name


def load_accounts(csv_path: str) -> List[Account]:
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"Accounts file not found: {csv_path}")

    accounts: List[Account] = []
    with open(path, newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            account_id = row.get("account_id", "").strip()
            if not account_id:
                continue
            accounts.append(
                Account(
                    account_id=account_id,
                    account_name=row.get("account_name", account_id).strip(),
                    profile=row.get("profile", "").strip(),
                    role_name=row.get("role_name", "").strip(),
                )
            )
    return accounts
