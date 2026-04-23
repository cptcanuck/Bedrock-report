# Bedrock Audit Tool — Agent & Developer Reference

## Purpose

Daily governance report across a fleet of AWS accounts showing which Bedrock
foundation models are active in each region. Two execution environments share
the same core logic:

- **CLI** — developer / on-demand use, authenticates via AWS SSO profiles
- **Lambda** — runs on a schedule (EventBridge), writes HTML to S3 for a web server

---

## Repository layout

```
bedrock_audit/
├── __init__.py
├── config.py             Runtime configuration (dataclass + env-var loader)
├── scanner.py            Shared scan orchestration (accounts × regions)
├── cli.py                Click CLI entry point
├── lambda_handler.py     Lambda entry point → writes HTML/text to S3
└── core/
    ├── accounts.py       CSV parser → List[Account]
    ├── auth.py           Session factory: SSO profile (CLI) / role assumption (Lambda)
    ├── bedrock.py        ListFoundationModels, ModelInfo dataclass
    ├── cloudtrail.py     Invocation-count stub (not yet implemented)
    └── report.py         ReportData dataclass, HTML template, text template

iam/
├── BedrockAuditRole-policy.json        Permissions the role needs in each spoke account
└── BedrockAuditRole-trust-policy.json  Trust policy template (update principal ARN)

accounts_sample.csv   Example CSV format
requirements.txt
setup.py
```

---

## Data flow

```
accounts.csv
     │
     ▼
load_accounts()  →  List[Account]
     │
     ├── for each Account
     │       │
     │       ├── session_factory(account)
     │       │       CLI:    boto3.Session(profile_name=account.profile)
     │       │       Lambda: sts.assume_role → scoped Session
     │       │
     │       └── for each region
     │               │
     │               ├── bedrock.list_available_models()  → List[ModelInfo]
     │               └── cloudtrail.get_invocation_counts()  → Dict[model_id, count]
     │                   (currently returns {} — not yet implemented)
     ▼
ReportData
     │
     ├── generate_html()  →  self-contained .html
     └── generate_text()  →  plain text

CLI:    write to file / stdout
Lambda: write to s3://<bucket>/<prefix>/<date>/bedrock-report.{html,txt}
        write to s3://<bucket>/<prefix>/latest.html   (stable URL)
```

---

## Accounts CSV format

```csv
account_id,account_name,profile,role_name
123456789012,prod-payments,prod,
234567890123,dev-platform,dev,
345678901234,staging-ml,staging,BedrockReadOnlyRole
```

| Column | Required | Description |
|---|---|---|
| `account_id` | yes | 12-digit AWS account ID |
| `account_name` | no | Human-readable label (falls back to account_id) |
| `profile` | CLI only | AWS SSO profile name from `~/.aws/config` |
| `role_name` | no | Per-account role override; falls back to `Config.role_name` (`BedrockAuditRole`) |

Future: CSV loading will be extended to pull account data from a Backstage catalog API.

---

## Configuration

### CLI flags

```
bedrock-audit [OPTIONS]

  --accounts / -a    Path to accounts CSV             [default: accounts.csv]
  --regions  / -r    Comma-separated regions           [default: us-west-2,us-east-1]
  --output   / -o    HTML output file (stdout if omitted)
  --text             Also emit a .txt version
  --cloudtrail       Enable CloudTrail invocation counts (not yet implemented)
  --lookback-hours   CloudTrail window in hours        [default: 24]
  --role-name        Default IAM role to assume        [default: BedrockAuditRole]
  --verbose  / -v    Debug logging to stderr
```

### Lambda environment variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `AUDIT_S3_BUCKET` | **yes** | — | Output bucket |
| `AUDIT_ACCOUNTS_FILE` | no | `accounts.csv` | Local path **or** `s3://bucket/key` |
| `AUDIT_REGIONS` | no | `us-west-2,us-east-1` | Comma-separated |
| `AUDIT_ROLE_NAME` | no | `BedrockAuditRole` | Default role in each spoke account |
| `AUDIT_S3_PREFIX` | no | `reports` | S3 key prefix |
| `AUDIT_ENABLE_CLOUDTRAIL` | no | `false` | Set `true` to enable CloudTrail queries |
| `AUDIT_LOOKBACK_HOURS` | no | `24` | CloudTrail window |

---

## Authentication

### CLI (SSO profiles)

The CSV `profile` column maps to a named profile in `~/.aws/config` configured
for AWS SSO. Each profile should have access to the relevant account.

```ini
# ~/.aws/config example
[profile prod]
sso_start_url  = https://my-org.awsapps.com/start
sso_region     = us-east-1
sso_account_id = 123456789012
sso_role_name  = ReadOnly
```

### Lambda (role assumption)

The Lambda execution role assumes `BedrockAuditRole` (or the per-account
override) in each target account via STS. The execution role needs:

```json
{
  "Effect": "Allow",
  "Action": "sts:AssumeRole",
  "Resource": "arn:aws:iam::*:role/BedrockAuditRole"
}
```

`BedrockAuditRole` must exist in every spoke account with the trust policy
in `iam/BedrockAuditRole-trust-policy.json` (update the principal ARN to match
your Lambda execution role). The permissions policy is in
`iam/BedrockAuditRole-policy.json`.

---

## IAM permissions required by BedrockAuditRole

| Permission | Why |
|---|---|
| `bedrock:ListFoundationModels` | Enumerate available models |
| `bedrock:GetFoundationModel` | Reserved for future access-status checks |
| `cloudtrail:LookupEvents` | Future: invocation count queries |

---

## HTML report

The report is **self-contained** (inline CSS + vanilla JS, no CDN calls) so it
renders correctly when served directly from S3 or a static web server.

### S3 output layout

```
s3://<bucket>/reports/
    2026-04-23/
        bedrock-report.html   ← dated archive
        bedrock-report.txt    ← text version
    latest.html               ← overwritten each run; stable URL for web server
```

### Report sections

1. **Summary cards** — accounts scanned, regions, total models, unique providers, errors
2. **Notice banner** — transparency note on model access detection limitations
3. **Account sections** — one per account; shows auth errors if role assumption failed
4. **Region subsections** — sortable model table per region
5. **Footer** — config summary, generation timestamp

### Model table columns

| Column | Source |
|---|---|
| Model Name | `modelName` from ListFoundationModels |
| Provider | `providerName` |
| Model ID | `modelId` (monospace) |
| Input modalities | `inputModalities` (TEXT, IMAGE, …) |
| Output modalities | `outputModalities` |
| Streaming | `responseStreamingSupported` |
| On-Demand | `inferenceTypesSupported` contains ON_DEMAND |
| Invocations (Nh) | CloudTrail count — shown only when `enable_cloudtrail=true` |

Tables support click-to-sort on any column (client-side JS, no dependencies).

---

## Known limitations / design notes

### Model "enabled" status

`bedrock:ListFoundationModels` returns **all ACTIVE models available in the
region**, not just models the account has subscribed to. AWS does not currently
expose account-level Bedrock model subscription status through a stable public
API. Under the hood, enablement involves AWS Marketplace subscriptions for
third-party models; a marketplace entitlement check is the intended future
approach.

The report is transparent about this via the notice banner. Once CloudTrail
queries are implemented, invocation counts will serve as a reliable proxy for
"actively enabled and in use."

### CloudTrail lookup-events scale

`lookup-events` returns events paginated at 50 per call and is throttled at
~2 req/s per region. For accounts with high Bedrock call volumes the pagination
cost grows linearly. The code is structured so the CloudTrail backend can be
swapped to **CloudTrail Lake** (SQL queries) without changes to the rest of the
codebase — only `core/cloudtrail.py` needs updating.

### Lambda timeout

With 10 accounts × 2 regions: expect 30–90 s. Set Lambda timeout to at least
5 minutes. For 50+ accounts, consider splitting by account group or moving
orchestration to Step Functions.

---

## Planned extensions

| Feature | Notes |
|---|---|
| CloudTrail invocation counts | `core/cloudtrail.py` is stubbed with the right interface; implement `get_invocation_counts()` |
| Backstage account source | Replace / supplement CSV loading in `core/accounts.py`; the `Account` dataclass is the contract |
| Marketplace subscription check | Add to `core/bedrock.py`; tag `ModelInfo.subscription_active: Optional[bool]` |
| Per-provider summary table | Add to `core/report.py` HTML template |
| Multi-region parallelism | `scanner.py` `scan_account()` currently iterates regions serially; `concurrent.futures.ThreadPoolExecutor` is a straightforward drop-in |

---

## Development setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Run against real accounts (requires SSO login first)
aws sso login --profile prod
bedrock-audit --accounts accounts_sample.csv --regions us-east-1 --verbose
```

## Lambda packaging

```bash
pip install -r requirements.txt -t dist/
cp -r bedrock_audit dist/
cd dist && zip -r ../bedrock-audit-lambda.zip .
```

Set handler to: `bedrock_audit.lambda_handler.handler`
