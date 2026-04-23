from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional

from jinja2 import BaseLoader, Environment

from bedrock_audit.config import Config
from bedrock_audit.core.accounts import Account
from bedrock_audit.core.bedrock import ModelInfo


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class RegionResult:
    region: str
    models: List[ModelInfo] = field(default_factory=list)
    error: Optional[str] = None

    @property
    def model_count(self) -> int:
        return len(self.models)

    @property
    def providers(self) -> List[str]:
        return sorted({m.provider for m in self.models})


@dataclass
class AccountResult:
    account: Account
    regions: List[RegionResult] = field(default_factory=list)
    error: Optional[str] = None  # auth / assume-role failure

    @property
    def total_models(self) -> int:
        return sum(r.model_count for r in self.regions if r.error is None)


@dataclass
class ReportData:
    generated_at: datetime
    scan_period_hours: int
    config: Config
    account_results: List[AccountResult] = field(default_factory=list)

    @property
    def accounts_scanned(self) -> int:
        return len([a for a in self.account_results if a.error is None])

    @property
    def accounts_errored(self) -> int:
        return len([a for a in self.account_results if a.error is not None])

    @property
    def total_models(self) -> int:
        return sum(a.total_models for a in self.account_results)

    @property
    def unique_providers(self) -> List[str]:
        providers = set()
        for ar in self.account_results:
            for rr in ar.regions:
                for m in rr.models:
                    providers.add(m.provider)
        return sorted(providers)


# ---------------------------------------------------------------------------
# HTML template
# ---------------------------------------------------------------------------

_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>AWS Bedrock Audit &mdash; {{ data.generated_at.strftime('%Y-%m-%d') }}</title>
  <style>
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      font-size: 14px;
      background: #f0f2f5;
      color: #1a1a2e;
    }

    /* ── Header ── */
    .site-header {
      background: #232f3e;
      color: #fff;
      padding: 0 32px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      height: 60px;
      border-bottom: 3px solid #ff9900;
    }
    .site-header h1 { font-size: 18px; font-weight: 600; letter-spacing: 0.3px; }
    .site-header h1 span { color: #ff9900; }
    .site-header .meta { font-size: 12px; color: #aab7c4; text-align: right; line-height: 1.6; }

    /* ── Layout ── */
    .container { max-width: 1400px; margin: 0 auto; padding: 28px 24px; }

    /* ── Summary cards ── */
    .summary-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 16px;
      margin-bottom: 32px;
    }
    .card {
      background: #fff;
      border-radius: 6px;
      padding: 20px 24px;
      box-shadow: 0 1px 4px rgba(0,0,0,.08);
      border-top: 3px solid #ff9900;
    }
    .card .label { font-size: 11px; text-transform: uppercase; letter-spacing: 0.8px; color: #6c757d; margin-bottom: 6px; }
    .card .value { font-size: 32px; font-weight: 700; color: #232f3e; line-height: 1; }
    .card.error-card { border-top-color: #c0392b; }
    .card.error-card .value { color: #c0392b; }

    /* ── Notice banner ── */
    .notice {
      background: #fff8e1;
      border: 1px solid #ffe082;
      border-left: 4px solid #ff9900;
      border-radius: 4px;
      padding: 12px 16px;
      margin-bottom: 24px;
      font-size: 13px;
      color: #5d4037;
    }

    /* ── Account section ── */
    .account-section {
      background: #fff;
      border-radius: 6px;
      box-shadow: 0 1px 4px rgba(0,0,0,.08);
      margin-bottom: 24px;
      overflow: hidden;
    }
    .account-header {
      background: #232f3e;
      color: #fff;
      padding: 14px 20px;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }
    .account-header .account-name { font-size: 15px; font-weight: 600; }
    .account-header .account-id { font-size: 12px; color: #aab7c4; font-family: monospace; }
    .account-header .badge {
      background: #ff9900;
      color: #000;
      font-size: 11px;
      font-weight: 700;
      padding: 3px 8px;
      border-radius: 10px;
    }

    /* ── Region subsection ── */
    .region-section { border-top: 1px solid #e9ecef; }
    .region-header {
      padding: 10px 20px;
      background: #f8f9fa;
      font-size: 12px;
      font-weight: 600;
      color: #495057;
      text-transform: uppercase;
      letter-spacing: 0.6px;
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .region-header .region-pill {
      background: #e3f2fd;
      color: #1565c0;
      padding: 2px 8px;
      border-radius: 10px;
      font-size: 11px;
    }
    .region-header .count-pill {
      background: #e8f5e9;
      color: #2e7d32;
      padding: 2px 8px;
      border-radius: 10px;
      font-size: 11px;
    }

    /* ── Tables ── */
    .table-wrap { overflow-x: auto; }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
    }
    thead th {
      background: #37474f;
      color: #fff;
      padding: 10px 14px;
      text-align: left;
      font-weight: 600;
      font-size: 12px;
      letter-spacing: 0.4px;
      cursor: pointer;
      white-space: nowrap;
      user-select: none;
    }
    thead th:hover { background: #455a64; }
    thead th::after { content: " ⇅"; opacity: 0.4; font-size: 10px; }
    thead th.sort-asc::after  { content: " ↑"; opacity: 1; }
    thead th.sort-desc::after { content: " ↓"; opacity: 1; }

    tbody tr:nth-child(odd)  { background: #fff; }
    tbody tr:nth-child(even) { background: #f8f9fa; }
    tbody tr:hover { background: #e3f2fd; }
    tbody td { padding: 9px 14px; vertical-align: middle; border-bottom: 1px solid #f0f0f0; }

    .provider-badge {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 10px;
      font-size: 11px;
      font-weight: 600;
      white-space: nowrap;
    }
    .provider-amazon    { background: #fff3e0; color: #e65100; }
    .provider-anthropic { background: #f3e5f5; color: #6a1b9a; }
    .provider-meta      { background: #e8eaf6; color: #283593; }
    .provider-mistral   { background: #e0f2f1; color: #00695c; }
    .provider-cohere    { background: #fce4ec; color: #880e4f; }
    .provider-ai21      { background: #e0f7fa; color: #006064; }
    .provider-stability { background: #f9fbe7; color: #558b2f; }
    .provider-writer    { background: #fff8e1; color: #f57f17; }
    .provider-default   { background: #eceff1; color: #37474f; }

    .modality-pill {
      display: inline-block;
      background: #eceff1;
      color: #546e7a;
      padding: 1px 6px;
      border-radius: 4px;
      font-size: 11px;
      margin: 1px;
    }

    .status-active { color: #2e7d32; font-weight: 600; }
    .tick  { color: #2e7d32; }
    .cross { color: #c62828; }

    .model-id { font-family: monospace; font-size: 11px; color: #607d8b; }

    /* ── Error states ── */
    .error-box {
      padding: 14px 20px;
      background: #fff5f5;
      border-left: 4px solid #c0392b;
      color: #c0392b;
      font-size: 13px;
      margin: 0;
    }
    .empty-state {
      padding: 14px 20px;
      color: #9e9e9e;
      font-style: italic;
      font-size: 13px;
    }

    /* ── Footer ── */
    footer {
      margin-top: 32px;
      padding: 20px 24px;
      background: #232f3e;
      color: #aab7c4;
      font-size: 12px;
      border-radius: 6px;
    }
    footer strong { color: #fff; }
    .footer-grid { display: flex; flex-wrap: wrap; gap: 24px; }
    .footer-item { min-width: 160px; }
    .footer-item .fl { color: #6c7a8a; font-size: 11px; text-transform: uppercase; letter-spacing: 0.5px; }

    @media print {
      body { background: #fff; }
      .account-section { box-shadow: none; border: 1px solid #ddd; }
    }
  </style>
</head>
<body>

<header class="site-header">
  <h1>AWS <span>Bedrock</span> Audit Report</h1>
  <div class="meta">
    Generated: {{ data.generated_at.strftime('%Y-%m-%d %H:%M:%S UTC') }}<br>
    Regions: {{ data.config.regions | join(', ') }}
  </div>
</header>

<div class="container">

  <!-- Summary cards -->
  <div class="summary-grid">
    <div class="card">
      <div class="label">Accounts Scanned</div>
      <div class="value">{{ data.accounts_scanned }}</div>
    </div>
    <div class="card">
      <div class="label">Regions per Account</div>
      <div class="value">{{ data.config.regions | length }}</div>
    </div>
    <div class="card">
      <div class="label">Total Models Found</div>
      <div class="value">{{ data.total_models }}</div>
    </div>
    <div class="card">
      <div class="label">Unique Providers</div>
      <div class="value">{{ data.unique_providers | length }}</div>
    </div>
    {% if data.accounts_errored > 0 %}
    <div class="card error-card">
      <div class="label">Account Errors</div>
      <div class="value">{{ data.accounts_errored }}</div>
    </div>
    {% endif %}
  </div>

  <!-- Model access notice -->
  <div class="notice">
    <strong>Note on model availability:</strong> This report shows all <em>ACTIVE</em>
    Bedrock foundation models available in each region. AWS does not yet expose
    account-level model access (marketplace subscription status) via a public API.
    Invocation counts (when CloudTrail is enabled) are the most reliable indicator
    of models actively in use. Subscription-level filtering is planned for a future release.
  </div>

  <!-- Per-account sections -->
  {% for ar in data.account_results %}
  <div class="account-section">
    <div class="account-header">
      <div>
        <div class="account-name">{{ ar.account.account_name }}</div>
        <div class="account-id">{{ ar.account.account_id }}</div>
      </div>
      {% if ar.error is none %}
      <span class="badge">{{ ar.total_models }} models</span>
      {% else %}
      <span class="badge" style="background:#c0392b;color:#fff;">ERROR</span>
      {% endif %}
    </div>

    {% if ar.error %}
    <div class="error-box">&#9888; {{ ar.error }}</div>
    {% else %}
      {% for rr in ar.regions %}
      <div class="region-section">
        <div class="region-header">
          <span class="region-pill">{{ rr.region }}</span>
          {% if rr.error is none %}
          <span class="count-pill">{{ rr.model_count }} model{{ 's' if rr.model_count != 1 }}</span>
          {% if rr.providers %}
          &mdash; {{ rr.providers | join(' &middot; ') }}
          {% endif %}
          {% endif %}
        </div>

        {% if rr.error %}
        <div class="error-box">&#9888; {{ rr.error }}</div>
        {% elif rr.models | length == 0 %}
        <div class="empty-state">No active Bedrock models found in this region.</div>
        {% else %}
        <div class="table-wrap">
          <table id="tbl-{{ ar.account.account_id }}-{{ rr.region }}">
            <thead>
              <tr>
                <th data-col="0">Model Name</th>
                <th data-col="1">Provider</th>
                <th data-col="2">Model ID</th>
                <th data-col="3">Input</th>
                <th data-col="4">Output</th>
                <th data-col="5">Streaming</th>
                <th data-col="6">On-Demand</th>
                {% if data.config.enable_cloudtrail %}
                <th data-col="7">Invocations ({{ data.scan_period_hours }}h)</th>
                {% endif %}
              </tr>
            </thead>
            <tbody>
              {% for m in rr.models %}
              <tr>
                <td>{{ m.model_name }}</td>
                <td>
                  <span class="provider-badge provider-{{ m.provider | lower | replace(' ', '') | replace('.', '') | truncate(12, false, '') }}">
                    {{ m.provider }}
                  </span>
                </td>
                <td class="model-id">{{ m.model_id }}</td>
                <td>
                  {% for mod in m.input_modalities %}
                  <span class="modality-pill">{{ mod }}</span>
                  {% endfor %}
                </td>
                <td>
                  {% for mod in m.output_modalities %}
                  <span class="modality-pill">{{ mod }}</span>
                  {% endfor %}
                </td>
                <td>{{ '✓' if m.supports_streaming else '–' }}</td>
                <td>{{ '✓' if 'ON_DEMAND' in m.inference_types else '–' }}</td>
                {% if data.config.enable_cloudtrail %}
                <td>
                  {% if m.invocation_count is not none %}
                    {{ m.invocation_count }}
                  {% else %}
                    <span style="color:#9e9e9e">—</span>
                  {% endif %}
                </td>
                {% endif %}
              </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
        {% endif %}
      </div>
      {% endfor %}
    {% endif %}
  </div>
  {% endfor %}

  <footer>
    <div class="footer-grid">
      <div class="footer-item">
        <div class="fl">Generated</div>
        <strong>{{ data.generated_at.strftime('%Y-%m-%d %H:%M:%S UTC') }}</strong>
      </div>
      <div class="footer-item">
        <div class="fl">Regions</div>
        <strong>{{ data.config.regions | join(', ') }}</strong>
      </div>
      <div class="footer-item">
        <div class="fl">CloudTrail</div>
        <strong>{{ 'Enabled (' ~ data.scan_period_hours ~ 'h window)' if data.config.enable_cloudtrail else 'Disabled' }}</strong>
      </div>
      <div class="footer-item">
        <div class="fl">Accounts in config</div>
        <strong>{{ data.account_results | length }}</strong>
      </div>
    </div>
  </footer>

</div><!-- /container -->

<script>
(function () {
  "use strict";
  document.querySelectorAll("table").forEach(function (table) {
    var sortState = { col: -1, asc: true };
    table.querySelectorAll("thead th").forEach(function (th) {
      th.addEventListener("click", function () {
        var col = parseInt(th.getAttribute("data-col"), 10);
        sortState.asc = sortState.col === col ? !sortState.asc : true;
        sortState.col = col;
        table.querySelectorAll("thead th").forEach(function (h) {
          h.classList.remove("sort-asc", "sort-desc");
        });
        th.classList.add(sortState.asc ? "sort-asc" : "sort-desc");
        var tbody = table.querySelector("tbody");
        var rows = Array.from(tbody.querySelectorAll("tr"));
        rows.sort(function (a, b) {
          var aVal = a.cells[col] ? a.cells[col].innerText.trim() : "";
          var bVal = b.cells[col] ? b.cells[col].innerText.trim() : "";
          var n = parseFloat(aVal), m = parseFloat(bVal);
          if (!isNaN(n) && !isNaN(m)) return sortState.asc ? n - m : m - n;
          return sortState.asc ? aVal.localeCompare(bVal) : bVal.localeCompare(aVal);
        });
        rows.forEach(function (r) { tbody.appendChild(r); });
      });
    });
  });
})();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Text template
# ---------------------------------------------------------------------------

_TEXT_TEMPLATE = """AWS Bedrock Audit Report
========================
Generated : {{ data.generated_at.strftime('%Y-%m-%d %H:%M:%S UTC') }}
Regions   : {{ data.config.regions | join(', ') }}
Accounts  : {{ data.accounts_scanned }} scanned{% if data.accounts_errored > 0 %}, {{ data.accounts_errored }} errors{% endif %}

Total models found: {{ data.total_models }}

{% for ar in data.account_results %}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Account: {{ ar.account.account_name }} ({{ ar.account.account_id }})
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{% if ar.error %}
  ERROR: {{ ar.error }}
{% else %}
{% for rr in ar.regions %}
  Region: {{ rr.region }}
  {% if rr.error %}
    ERROR: {{ rr.error }}
  {% elif rr.models | length == 0 %}
    No active models found.
  {% else %}
  {% for m in rr.models %}
    - {{ "%-50s" | format(m.model_name) }} {{ m.provider }} | {{ m.model_id }}
  {% endfor %}
  {% endif %}
{% endfor %}
{% endif %}
{% endfor %}
"""


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def _make_env() -> Environment:
    env = Environment(loader=BaseLoader(), autoescape=False)
    return env


def generate_html(data: ReportData) -> str:
    env = _make_env()
    template = env.from_string(_HTML_TEMPLATE)
    return template.render(data=data)


def generate_text(data: ReportData) -> str:
    env = _make_env()
    template = env.from_string(_TEXT_TEMPLATE)
    return template.render(data=data)


def build_report_data(
    account_results: list,
    config: Config,
    generated_at: Optional[datetime] = None,
) -> ReportData:
    if generated_at is None:
        generated_at = datetime.now(tz=timezone.utc)
    return ReportData(
        generated_at=generated_at,
        scan_period_hours=config.lookback_hours,
        config=config,
        account_results=account_results,
    )
