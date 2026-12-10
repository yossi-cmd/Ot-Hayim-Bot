from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"
ENV_PATH = PROJECT_ROOT / ".env"
GOOGLE_CREDENTIALS = CONFIG_DIR / "google-credentials.json"
GOOGLE_TOKEN = CONFIG_DIR / "google-token.json"
DEFAULT_LIBRARY = Path("/Users/yossibiton/אות חיים")
DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]


def load_env() -> None:
    if not ENV_PATH.exists():
        return
    for raw in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def library_root() -> Path:
    load_env()
    raw = os.environ.get("OT_LIBRARY", "").strip()
    return Path(raw).expanduser() if raw else DEFAULT_LIBRARY


def wordpress_settings() -> dict:
    load_env()
    url = os.environ.get("WP_URL", "").strip().rstrip("/")
    user = os.environ.get("WP_USER", "").strip()
    password = os.environ.get("WP_APP_PASSWORD", "").replace(" ", "").strip()
    missing = [
        name
        for name, value in (("WP_URL", url), ("WP_USER", user), ("WP_APP_PASSWORD", password))
        if not value
    ]
    if missing:
        raise SystemExit(
            "חסרים פרטי וורדפרס בקובץ .env: " + ", ".join(missing) + ". ראו .env.example."
        )
    return {"url": url, "user": user, "password": password}


def figma_port() -> int:
    load_env()
    raw = os.environ.get("FIGMA_BRIDGE_PORT", "8765").strip()
    return int(raw)


def figma_file_key() -> str:
    load_env()
    key = os.environ.get("FIGMA_FILE_KEY", "").strip()
    if not key:
        raise SystemExit("חסר FIGMA_FILE_KEY בקובץ .env. זה מזהה הקובץ מלינק הפיגמה.")
    return key
