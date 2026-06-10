import json
import os
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    env_path = _PROJECT_ROOT / ".env"
    if not env_path.is_file():
        return
    try:
        from dotenv import load_dotenv
    except ImportError:
        raise RuntimeError(
            "Found .env file but python-dotenv is not installed. Run: pip install python-dotenv"
        ) from None
    load_dotenv(env_path)


_load_dotenv()


def _require(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def load_service_account_info() -> dict:
    """Load Google service account JSON from env or local file."""
    raw = os.getenv("SERVICE_ACCOUNT", "").strip()
    if raw:
        return json.loads(raw)

    path = os.getenv("SERVICE_ACCOUNT_FILE", "").strip()
    if path and os.path.isfile(path):
        with open(path, encoding="utf-8") as file:
            return json.load(file)

    project_root = str(_PROJECT_ROOT)
    local_path = os.path.join(project_root, "service_account.json")
    if os.path.isfile(local_path):
        with open(local_path, encoding="utf-8") as file:
            return json.load(file)

    raise RuntimeError(
        "Google credentials not found. Set SERVICE_ACCOUNT secret or place "
        "service_account.json in the project root."
    )


def get_spreadsheet_ids() -> dict[str, str]:
    """Return spreadsheet IDs from environment (validated on first access)."""
    return {
        "SS_ID_FROM": _require("SS_ID_FROM"),
        "SS_ID_FROM_T": _require("SS_ID_FROM_T"),
        "SS_ID_TO": _require("SS_ID_TO"),
        "SS_ID_T_TO": _require("SS_ID_T_TO"),
    }


# Limits tuned for GitHub Actions (see readme.md for minute budget)
PARSER_PAUSE_SECONDS = int(os.getenv("PARSER_PAUSE_SECONDS", "120"))
SESSION_COOLDOWN_SECONDS = int(os.getenv("SESSION_COOLDOWN_SECONDS", str(3600 * 24)))
