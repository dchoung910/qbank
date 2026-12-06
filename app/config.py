"""Settings, read from the environment (and a local .env file if present)."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip().strip('"').strip("'")
        if value:
            os.environ.setdefault(key.strip(), value)


_load_dotenv(ROOT / ".env")

DATA_DIR = Path(os.environ.get("QBANK_DATA_DIR", ROOT / "data"))
DATABASE_URL = os.environ.get("QBANK_DATABASE_URL") or f"sqlite:///{DATA_DIR / 'qbank.db'}"
HTTPS_ONLY = os.environ.get("QBANK_HTTPS_ONLY", "") == "1"

MODEL = os.environ.get("QBANK_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("QBANK_EFFORT", "high")

NEW_PER_DAY = int(os.environ.get("QBANK_NEW_PER_DAY", "20"))

# Uploads: per-file size, and how much extracted text one source may hold.
MAX_UPLOAD_BYTES = 40 * 1024 * 1024
MAX_SOURCE_CHARS = int(os.environ.get("QBANK_MAX_SOURCE_CHARS", "600000"))
# Text sent to the model per request; longer sources are split at page breaks.
CHUNK_CHARS = 45_000


def secret_key() -> str:
    """The cookie-signing key: from the environment, else generated once on disk."""
    key = os.environ.get("QBANK_SECRET_KEY")
    if key:
        return key
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / "secret.key"
    if not path.exists():
        path.write_text(secrets.token_urlsafe(48))
        path.chmod(0o600)
    return path.read_text().strip()


def generation_configured() -> bool:
    """Whether the Claude SDK has any credential to work with."""
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    return (Path.home() / ".config" / "anthropic").is_dir()
