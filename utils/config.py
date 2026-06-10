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


def _require_any(*names: str) -> str:
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value
    raise RuntimeError(
        f"Missing required environment variable (set one of): {', '.join(names)}"
    )


def _teacher_destination_id() -> str:
    # GitHub secret is SS_ID_TO_T; SS_ID_T_TO kept as alias
    return _require_any("SS_ID_TO_T", "SS_ID_T_TO")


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
        "SS_ID_T_TO": _teacher_destination_id(),
    }


REQUIRED_ENV_VARS = (
    "SS_ID_FROM",
    "SS_ID_FROM_T",
    "SS_ID_TO",
    "SS_ID_TO_T",
)


def validate_config() -> None:
    """Validate all required settings before parsing starts."""
    missing = [name for name in ("SS_ID_FROM", "SS_ID_FROM_T", "SS_ID_TO") if not os.getenv(name, "").strip()]
    if not os.getenv("SS_ID_TO_T", "").strip() and not os.getenv("SS_ID_T_TO", "").strip():
        missing.append("SS_ID_TO_T")

    if missing:
        raise RuntimeError(
            "Missing required environment variables: "
            + ", ".join(missing)
            + ". Add them to GitHub Secrets or .env file."
        )

    try:
        load_service_account_info()
    except RuntimeError as error:
        raise RuntimeError(f"Google credentials error: {error}") from error

    logger = __import__("logging").getLogger(__name__)
    logger.info(
        "Config OK: spreadsheets=%s, service_account loaded",
        ", ".join(REQUIRED_ENV_VARS),
    )


# Limits tuned for GitHub Actions (see readme.md for minute budget)
PARSER_PAUSE_SECONDS = int(os.getenv("PARSER_PAUSE_SECONDS", "120"))
SESSION_COOLDOWN_SECONDS = int(os.getenv("SESSION_COOLDOWN_SECONDS", str(3600 * 24)))
