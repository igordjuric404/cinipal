"""Settings, the .env loader and the token scrubber.

The scripts run in the `e2e` container (env from `env_file: ../.env`)
or on the host. On the host we read `.env` from the repo root ourselves.
"""
import json
import os
import re
from pathlib import Path

E2E_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = E2E_DIR.parent
RUNS_DIR = E2E_DIR / "runs"
FIXTURE_CLICK = E2E_DIR / "fixtures" / "real-block-actions.json"

TOKEN_KEYS = ["SLACK_BOT_TOKEN", "SLACK_APP_TOKEN", "STANDIN_SLACK_BOT_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"]
TOKEN_PATTERN = re.compile(r"(xox[abposre]-[A-Za-z0-9-]+|xapp-[A-Za-z0-9-]+|sk-ant-[A-Za-z0-9_-]+)")

ALERT_NAME = "StalePrices"


def load_dotenv(path: Path = REPO_ROOT / ".env") -> dict:
    """Read KEY=VALUE lines. Values already in the environment win."""
    found = {}
    if not path.is_file():
        return found
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        found[key] = value
        os.environ.setdefault(key, value)
    return found


def env(key: str, default: str | None = None) -> str | None:
    value = os.environ.get(key)
    if value is None or value == "":
        return default
    return value


def service_urls() -> dict:
    return {
        "orders_sync": env("ORDERS_SYNC_URL", "http://orders-sync:8080").rstrip("/"),
        "standin": env("STANDIN_URL", "http://standin:8090").rstrip("/"),
        "connector": env("CONNECTOR_URL", "http://connector:8070").rstrip("/"),
        "grafana": env("GRAFANA_URL", "http://lgtm:3000").rstrip("/"),
        "loki": (env("LOKI_URL") or "").rstrip("/"),
        "prom": (env("PROM_URL") or "").rstrip("/"),
    }


def token_values() -> list[str]:
    return [v for v in (env(k) for k in TOKEN_KEYS) if v and len(v) > 8]


def redact(text: str) -> str:
    """Remove token values and anything that looks like a token."""
    for value in token_values():
        text = text.replace(value, "[redacted-token]")
    return TOKEN_PATTERN.sub("[redacted-token]", text)


def has_token_text(text: str) -> bool:
    return bool(TOKEN_PATTERN.search(text)) or any(v in text for v in token_values())


def write_json(path: Path, data) -> None:
    path.write_text(redact(json.dumps(data, indent=2, default=str)) + "\n")
